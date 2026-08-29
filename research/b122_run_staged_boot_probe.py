#!/usr/bin/env python3
"""Run the staged boot probe and decode its durable marker records."""

import os
import signal
import struct
import subprocess
import time


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE = f"{WP}/drive_c"
FLEXCOLOR = f"{DRIVE}/FlexColor"
OUTPUT = f"{DRIVE}/users/rohan/Pictures/Scratchpad/ox_oracle.tif"
MARKER = f"{DRIVE}/x"
SERVER_LOG = f"{FLEXCOLOR}/FCRPServerLog.txt"
PROCESS_LOG = "/tmp/fc_b122.log"


def kill_all():
    for pattern in (
        "FlexColor.exe", "winedbg", "wineserver", "services.exe", "plugplay",
        "rpcss", "explorer.exe", "HasDeviceLink", "winedevice",
    ):
        subprocess.run(["pkill", "-9", "-f", pattern], capture_output=True)
    time.sleep(6)


def records():
    try:
        data = open(MARKER, "rb").read()
    except OSError:
        return []
    return [struct.unpack_from("<III", data, offset) for offset in range(0, len(data) - 11, 12)]


def main():
    kill_all()
    for path in (OUTPUT, MARKER, SERVER_LOG, PROCESS_LOG):
        try:
            os.remove(path)
        except OSError:
            pass
    log = open(PROCESS_LOG, "wb")
    app = subprocess.Popen(
        ["/opt/homebrew/bin/wine", "FlexColor.exe"],
        cwd=FLEXCOLOR,
        env=dict(os.environ, WINEPREFIX=WP),
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    started = time.time()
    listener = False
    try:
        while time.time() - started < 60:
            try:
                listener = listener or b"socketserver is started" in open(SERVER_LOG, "rb").read()
            except OSError:
                pass
            if os.path.exists(OUTPUT):
                break
            time.sleep(1)
        print(
            f"elapsed={time.time()-started:.0f}s rc={app.poll()} listener={listener} "
            f"output={os.path.getsize(OUTPUT) if os.path.exists(OUTPUT) else 0}"
        )
        print("records=", records())
        try:
            print("app_tail=", open(PROCESS_LOG, errors="replace").read()[-3000:])
        except OSError:
            pass
    finally:
        if app.poll() is None:
            os.killpg(app.pid, signal.SIGKILL)
        log.close()
        kill_all()


if __name__ == "__main__":
    main()
