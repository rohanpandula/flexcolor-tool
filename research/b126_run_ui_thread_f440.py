#!/usr/bin/env python3
"""Boot, wait for listener readiness, then trigger the hooked UI WndProc."""

import os
import signal
import subprocess
import time


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE = f"{WP}/drive_c"
FLEXCOLOR = f"{DRIVE}/FlexColor"
OUTPUT = f"{DRIVE}/users/rohan/Pictures/Scratchpad/ox_oracle.tif"
CAPTURE_MARKER = f"{DRIVE}/m"
PRE_MARKER = f"{DRIVE}/z"
POST_MARKER = f"{DRIVE}/q"
SERVER_LOG = f"{FLEXCOLOR}/FCRPServerLog.txt"
PROCESS_LOG = "/tmp/fc_b126.log"
POSTALL = f"{DRIVE}/postall.exe"


def kill_all():
    for pattern in (
        "FlexColor.exe", "winedbg", "wineserver", "services.exe", "plugplay",
        "rpcss", "explorer.exe", "HasDeviceLink", "winedevice",
    ):
        subprocess.run(["pkill", "-9", "-f", pattern], capture_output=True)
    time.sleep(6)


def main():
    kill_all()
    for path in (OUTPUT, CAPTURE_MARKER, PRE_MARKER, POST_MARKER, SERVER_LOG, PROCESS_LOG):
        try:
            os.remove(path)
        except OSError:
            pass
    log = open(PROCESS_LOG, "wb")
    environment = dict(os.environ, WINEPREFIX=WP)
    app = subprocess.Popen(
        ["/opt/homebrew/bin/wine", "FlexColor.exe"],
        cwd=FLEXCOLOR,
        env=environment,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    started = time.time()
    listener = False
    posted = False
    last_post = 0.0
    try:
        while time.time() - started < 60:
            try:
                listener = listener or b"socketserver is started" in open(SERVER_LOG, "rb").read()
            except OSError:
                pass
            if listener and not posted and time.time() - last_post >= 1:
                result = subprocess.run(
                    ["/opt/homebrew/bin/wine", POSTALL, "22ea"],
                    cwd=DRIVE,
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                print("postall=", result.stdout.strip(), result.stderr.strip())
                posted = "to 0 windows" not in result.stdout
                last_post = time.time()
            if os.path.exists(OUTPUT):
                break
            time.sleep(1)
        print(
            f"elapsed={time.time()-started:.0f}s rc={app.poll()} listener={listener} "
            f"posted={posted} capture={os.path.exists(CAPTURE_MARKER)} "
            f"pre={os.path.exists(PRE_MARKER)} post={os.path.exists(POST_MARKER)} "
            f"output={os.path.getsize(OUTPUT) if os.path.exists(OUTPUT) else 0}"
        )
        try:
            server = open(SERVER_LOG, "rb").read().decode("utf-16le", "replace")
        except OSError:
            server = ""
        print("MADED=", server.count("MADED"))
        print("app_tail=", open(PROCESS_LOG, errors="replace").read()[-3000:])
    finally:
        if app.poll() is None:
            os.killpg(app.pid, signal.SIGKILL)
        log.close()
        kill_all()


if __name__ == "__main__":
    main()
