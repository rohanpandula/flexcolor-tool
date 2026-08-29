#!/usr/bin/env python3
"""Clean-boot FlexColor and watch the boot-thread SaveFrom3f oracle attempt."""

import os
import re
import socket
import struct
import subprocess
import time

import pefile


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE = f"{WP}/drive_c"
FLEXCOLOR = f"{DRIVE}/FlexColor"
DLL = f"{FLEXCOLOR}/DLLS/FlexColor.dll"
SERVER_LOG = f"{FLEXCOLOR}/FCRPServerLog.txt"
APP_LOG = "/tmp/fc_b120.log"
SCRATCHPAD = f"{DRIVE}/users/rohan/Pictures/Scratchpad"
OUTPUT = f"{SCRATCHPAD}/ox_oracle.tif"
STAGE_MARKER = f"{DRIVE}/b121.bin"
ENTER_MARKER = f"{DRIVE}/ent"
RETURN_MARKER = f"{DRIVE}/ret"
BOMB_LOG = f"{DRIVE}/users/rohan/AppData/Roaming/FlexColor/FCLogs/fcbomblog.txt"


def kill_all():
    patterns = [
        "FlexColor.exe", "winedbg", "wineserver", "services.exe", "plugplay",
        "rpcss", "explorer.exe", "HasDeviceLink", "winedevice",
    ]
    for pattern in patterns:
        subprocess.run(["pkill", "-9", "-f", pattern], capture_output=True)
    try:
        os.remove(BOMB_LOG)
    except OSError:
        pass
    time.sleep(6)


def verify_hook():
    image = open(DLL, "rb").read()
    pe = pefile.PE(data=image, fast_load=True)
    offset = lambda va: pe.get_offset_from_rva(va - 0x70000000)
    hook = image[offset(0x7043860D):offset(0x70438616)]
    assert hook[:1] == b"\xe9" and hook[5:] == b"\x90" * 4, hook.hex()
    assert any(image[offset(0x706D0A90):offset(0x706D0B90)])


def event_header(event_type, name_size=0):
    size = 0x16 + name_size if event_type == 1 else 19
    return struct.pack("<IIBIBB", 1, int(event_type == 1), 0x0B, size, 1, event_type) + struct.pack(
        ">I", 0
    )


def ndk_frame(payload):
    return struct.pack("<ii", 1, 1) + b"\x0b" + struct.pack("<I", len(payload)) + payload


verify_hook()
kill_all()
for path in (OUTPUT, SERVER_LOG, STAGE_MARKER, ENTER_MARKER, RETURN_MARKER, f"{DRIVE}/o.tif"):
    try:
        os.remove(path)
    except OSError:
        pass

with open(APP_LOG, "w") as app_log:
    app = subprocess.Popen(
        ["wine", "FlexColor.exe"],
        cwd=FLEXCOLOR,
        env=dict(os.environ, WINEPREFIX=WP),
        stdout=app_log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

started = time.time()
listener = False
session = None
last_ping = 0.0
while time.time() - started < 120:
    if os.path.exists(OUTPUT):
        break
    if app.poll() is not None:
        break
    if not listener:
        result = subprocess.run(
            ["lsof", "-nP", "-iTCP:6000"], capture_output=True, text=True
        )
        listener = "LISTEN" in result.stdout
    if listener and session is None:
        try:
            session = socket.create_connection(("127.0.0.1", 6000), timeout=1)
            session.settimeout(0.2)
            name = b"oracle-keepalive"
            session.sendall(
                ndk_frame(event_header(1, len(name)) + b"\x01" + struct.pack(">H", len(name)) + name)
            )
        except OSError:
            session = None
    if session is not None and time.time() - last_ping >= 5:
        try:
            session.sendall(ndk_frame(event_header(17)))
            try:
                session.recv(4096)
            except (OSError, TimeoutError):
                pass
            last_ping = time.time()
        except OSError:
            session = None
    time.sleep(1)

server_log = ""
try:
    server_log = open(SERVER_LOG, errors="replace").read().replace("\0", "")
except OSError:
    pass
app_tail = open(APP_LOG, errors="replace").read()[-6000:]
size = os.path.getsize(OUTPUT) if os.path.exists(OUTPUT) else 0
stages = open(STAGE_MARKER, "rb").read().hex() if os.path.exists(STAGE_MARKER) else ""
markers = (os.path.exists(ENTER_MARKER), os.path.exists(RETURN_MARKER))
print(
    f"elapsed={time.time() - started:.0f}s alive={app.poll() is None} "
    f"rc={app.poll()} listener={listener} output_size={size} stages={stages} markers={markers}"
)
print(f"MADED={server_log.count('MADED')} task_lines={re.findall(r'.*MADED.*', server_log)[-5:]}")
print("app_tail:")
print(app_tail)

if session is not None:
    session.close()
kill_all()
