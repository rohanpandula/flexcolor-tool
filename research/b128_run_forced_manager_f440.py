#!/usr/bin/env python3
"""Boot FlexColor and send the live Scan3f request that triggers b127."""

import os
import shutil
import signal
import socket
import struct
import subprocess
import time

from PIL import Image


WP = os.environ.get("FC_WINEPREFIX", "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix")
WP_REAL = os.path.realpath(WP)
DRIVE = f"{WP}/drive_c"
FLEXCOLOR = f"{DRIVE}/FlexColor"
OUTPUT = f"{DRIVE}/ox_oracle.tif"
RGB_CHAIN = f"{DRIVE}/rgb-chain.bin"
HOTPIX_CHAIN = f"{DRIVE}/hotpix-chain.bin"
FILTER_CHAIN = f"{DRIVE}/filter-chain.bin"
RAW_CORRECTION_STATE = f"{DRIVE}/raw-correction-state.bin"
SATURATION_STATE = f"{DRIVE}/saturation-state.bin"
LIGHTNESS_STATE = f"{DRIVE}/lightness-state.bin"
GRADIENT_STATES = tuple(f"{DRIVE}/gradient-slot{slot}.bin" for slot in (0, 1))
GRADIENT_7E60 = f"{DRIVE}/gradient-7e60-check.bin"
LINKED_CHAINS = tuple(f"{DRIVE}/{name}-chain.bin" for name in ("raw", "load", "outer", "mid", "ap", "defect"))
SOURCE = os.environ.get("FC_SOURCE_PATH", "C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff")
MARKERS = {name: f"{DRIVE}/{name}" for name in ("e", "a", "o", "n", "s", "m", "x", "c", "w", "t", "q", "i", "z", "j", "v", "y", "r", "b", "u", "d", "h", "f", "g", "k", "l", "p")}
SERVER_LOG = f"{FLEXCOLOR}/FCRPServerLog.txt"
PROCESS_LOG = os.environ.get("FC_PROCESS_LOG", f"{WP}/fc_b128.log")
BOM_LOG = f"{DRIVE}/users/rohan/AppData/Roaming/FlexColor/FCLogs/fcbomblog.txt"
POKE = f"{DRIVE}/b129_poke_readiness.exe"
ENVIRONMENT = dict(os.environ, WINEPREFIX=WP)
WINE = os.environ.get("FC_WINE", shutil.which("wine") or "/opt/homebrew/bin/wine")
WINESERVER = os.environ.get("FC_WINESERVER", shutil.which("wineserver") or "/opt/homebrew/bin/wineserver")
EXPECTED_STRIP_COUNT = os.environ.get("FC_EXPECT_STRIP_COUNT")
EXPECTED_OUTPUT_BITS = os.environ.get("FC_EXPECT_OUTPUT_BITS")


def large_alloc_logs():
    try:
        return sorted(
            os.path.join(DRIVE, name)
            for name in os.listdir(DRIVE)
            if len(name) == 9 and name.startswith("l") and all(char in "0123456789ABCDEF" for char in name[1:])
        )
    except OSError:
        return []


def bounds_logs():
    try:
        return sorted(
            os.path.join(DRIVE, name)
            for name in os.listdir(DRIVE)
            if len(name) == 9 and name[0] in "LMNO" and all(char in "0123456789ABCDEF" for char in name[1:])
        )
    except OSError:
        return []


def strip_count_logs():
    try:
        return sorted(
            os.path.join(DRIVE, name)
            for name in os.listdir(DRIVE)
            if len(name) == 9 and name[0] == "S" and all(char in "0123456789ABCDEF" for char in name[1:])
        )
    except OSError:
        return []


def rgb_chain_logs():
    try:
        return sorted(
            os.path.join(DRIVE, name)
            for name in os.listdir(DRIVE)
            if len(name) == 13
            and name.startswith("R")
            and name.endswith(".bin")
            and all(char in "0123456789ABCDEF" for char in name[1:9])
        )
    except OSError:
        return []


def kill_prefix_services():
    if shutil.which("lsof") is None:
        return
    services = subprocess.run(
        ["lsof", "-n", "-P", "-a", "-d", "cwd", "-c", "svchost.e"],
        capture_output=True,
        text=True,
    )
    for line in services.stdout.splitlines():
        fields = line.split(maxsplit=8)
        if len(fields) == 9 and fields[-1].startswith(WP_REAL + "/"):
            try:
                os.kill(int(fields[1]), signal.SIGKILL)
            except (ProcessLookupError, ValueError):
                pass


def kill_all():
    subprocess.run([WINESERVER, "-k"], env=ENVIRONMENT, capture_output=True)
    kill_prefix_services()
    time.sleep(1)
    kill_prefix_services()
    time.sleep(5)
    kill_prefix_services()


def header(uid, number, data_type, event_size, version, event_type, token=0):
    return struct.pack("<IIBIBB", uid, number, data_type, event_size, version, event_type) + struct.pack(">I", token)


def frame(message_id, payload):
    return struct.pack("<ii", message_id, 1) + b"\x0b" + struct.pack("<I", len(payload)) + payload


def be_string(value):
    encoded = value.encode()
    return struct.pack(">H", len(encoded)) + encoded


def open_session():
    session = socket.create_connection(("127.0.0.1", 6000), timeout=5)
    session.settimeout(2)
    session.sendall(frame(1, header(1, 0, 0x0B, 6, 1, 1)))
    return session


def send_scan3f(session):
    destination = "C:\\"
    payload = struct.pack(">III", 300, 300, 0)
    payload += be_string("oxjob") + be_string(SOURCE) + be_string(destination) + be_string("tif")
    event = header(1, 1, 0x0B, 19 + len(payload), 1, 19) + payload
    session.sendall(frame(1, event))


def output_complete():
    try:
        with Image.open(OUTPUT) as image:
            image.load()
            if EXPECTED_OUTPUT_BITS is not None:
                expected = int(EXPECTED_OUTPUT_BITS)
                if tuple(image.tag_v2.get(258, ())) != (expected,) * 3:
                    return False
        return True
    except (OSError, ValueError):
        return False


def advance_output_settle(previous, unchanged_since, current, now, seconds):
    """Require a complete TIFF signature to stop changing before acceptance."""
    if current is None:
        return None, None, False
    if current != previous:
        return current, now, seconds <= 0
    return current, unchanged_since, now - unchanged_since >= seconds


def main():
    timeout = int(os.environ.get("FC_RUN_TIMEOUT", "90"))
    output_settle_seconds = float(os.environ.get("FC_OUTPUT_SETTLE_SECONDS", "2"))
    if output_settle_seconds < 0:
        raise SystemExit("FC_OUTPUT_SETTLE_SECONDS must be nonnegative")
    kill_all()
    for path in (OUTPUT, RGB_CHAIN, HOTPIX_CHAIN, FILTER_CHAIN, RAW_CORRECTION_STATE, SATURATION_STATE, LIGHTNESS_STATE, *GRADIENT_STATES, GRADIENT_7E60, *LINKED_CHAINS, *MARKERS.values(), SERVER_LOG, PROCESS_LOG, BOM_LOG, *large_alloc_logs(), *bounds_logs(), *strip_count_logs(), *rgb_chain_logs()):
        try:
            os.remove(path)
        except OSError:
            pass
    log = open(PROCESS_LOG, "wb")
    app = subprocess.Popen(
        [WINE, "FlexColor.exe"],
        cwd=FLEXCOLOR,
        env=ENVIRONMENT,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    started = time.time()
    listener = False
    sent = False
    poked = False
    poke_attempted = False
    last_poke = 0.0
    last_send = 0.0
    attempts = 0
    worker_started = False
    output_seen = False
    session = None
    sent_at = None
    complete_signature = None
    complete_unchanged_since = None
    try:
        while time.time() - started < timeout:
            try:
                listener = listener or b"socketserver is started" in open(SERVER_LOG, "rb").read()
            except OSError:
                pass
            if listener and session is None:
                try:
                    session = open_session()
                    print("connected and held session")
                except OSError as error:
                    print("logon retry:", error)
            if session is not None and not poked and time.time() - last_poke > 3:
                try:
                    poke_attempted = True
                    last_poke = time.time()
                    try:
                        result = subprocess.run(
                            [WINE, POKE],
                            cwd=DRIVE,
                            env=ENVIRONMENT,
                            capture_output=True,
                            text=True,
                            timeout=10,
                        )
                        poked = result.returncode == 0
                        print("readiness:", result.stdout.strip(), result.stderr.strip())
                    except subprocess.TimeoutExpired:
                        print("readiness helper timed out; attempting trigger")
                except OSError as error:
                    print("readiness helper failed:", error)
            if session is not None and poked and not sent:
                try:
                    send_scan3f(session)
                    sent = True
                    sent_at = time.time()
                    last_send = sent_at
                    attempts += 1
                    print(f"sent Scan3f trigger attempt {attempts}")
                except OSError as error:
                    print("Scan3f retry:", error)
            if os.path.exists(OUTPUT):
                output_seen = True
                if output_complete():
                    status = os.stat(OUTPUT)
                    complete_signature, complete_unchanged_since, settled = (
                        advance_output_settle(
                            complete_signature,
                            complete_unchanged_since,
                            (status.st_size, status.st_mtime_ns),
                            time.monotonic(),
                            output_settle_seconds,
                        )
                    )
                    if settled:
                        break
                else:
                    complete_signature = complete_unchanged_since = None
            if EXPECTED_STRIP_COUNT and strip_count_logs():
                break
            if sent_at is not None and not os.path.exists(MARKERS["e"]) and time.time() - sent_at > 12:
                break
            time.sleep(1)
        chains = rgb_chain_logs()
        complete = [path for path in chains if os.path.getsize(path) == 17280]
        selected = complete[0] if len(complete) == 1 else chains[0] if len(chains) == 1 else None
        if selected is not None:
            shutil.copyfile(selected, RGB_CHAIN)
        worker_started = os.path.exists(MARKERS["w"])
        size = os.path.getsize(OUTPUT) if os.path.exists(OUTPUT) else 0
        stages = "".join(name for name, path in MARKERS.items() if os.path.exists(path))
        print(f"elapsed={time.time()-started:.0f}s rc={app.poll()} listener={listener} poked={poked} worker={worker_started} attempts={attempts} stages={stages} output_seen={output_seen} output={size}")
        print("large_allocs=", [os.path.basename(path) for path in large_alloc_logs()])
        print("bounds=", [os.path.basename(path) for path in bounds_logs()])
        print("strip_counts=", [os.path.basename(path) for path in strip_count_logs()])
        print("rgb_chains=", [(os.path.basename(path), os.path.getsize(path)) for path in chains])
        print("raw_correction_state=", os.path.getsize(RAW_CORRECTION_STATE) if os.path.exists(RAW_CORRECTION_STATE) else 0)
        print("saturation_state=", os.path.getsize(SATURATION_STATE) if os.path.exists(SATURATION_STATE) else 0)
        print("lightness_state=", os.path.getsize(LIGHTNESS_STATE) if os.path.exists(LIGHTNESS_STATE) else 0)
        print("gradient_states=", [os.path.getsize(path) if os.path.exists(path) else 0 for path in GRADIENT_STATES])
        print("gradient_7e60=", os.path.getsize(GRADIENT_7E60) if os.path.exists(GRADIENT_7E60) else 0)
        print("hotpix_chain=", os.path.getsize(HOTPIX_CHAIN) if os.path.exists(HOTPIX_CHAIN) else 0)
        print("filter_chain=", os.path.getsize(FILTER_CHAIN) if os.path.exists(FILTER_CHAIN) else 0)
        if os.path.exists(RGB_CHAIN) and os.path.getsize(RGB_CHAIN) == 17280:
            payload = open(RGB_CHAIN, "rb").read()
            snapshots = [payload[offset:offset + 5760] for offset in range(0, 17280, 5760)]
            print("rgb_chain_byte_diffs=", {
                "1->2": sum(a != b for a, b in zip(snapshots[0], snapshots[1])),
                "2->3": sum(a != b for a, b in zip(snapshots[1], snapshots[2])),
            })
        try:
            server = open(SERVER_LOG, "rb").read().decode("utf-16le", "replace")
        except OSError:
            server = ""
        print("MADED=", server.count("MADED"))
        print("server_tail=", server[-2500:])
        print("app_tail=", open(PROCESS_LOG, errors="replace").read()[-2500:])
    finally:
        if session is not None:
            session.close()
        if app.poll() is None:
            os.killpg(app.pid, signal.SIGKILL)
        log.close()
        kill_all()
    if EXPECTED_STRIP_COUNT:
        counts = [os.path.basename(path) for path in strip_count_logs()]
        if counts != [f"S{EXPECTED_STRIP_COUNT.upper()}"]:
            raise SystemExit(f"unexpected strip-count markers: {counts}")
        return
    if not output_complete():
        raise SystemExit("FlexColor did not produce a complete TIFF")


if __name__ == "__main__":
    main()
