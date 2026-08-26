#!/usr/bin/env python3
"""b71: clean run - logon, scan3f etype=19 full payload, poll 60s for results."""
import subprocess, time, os, socket, struct, sys, glob

WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE = WP + "/drive_c"; FCDIR = DRIVE + "/FlexColor"
TMP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
SCRATCH = DRIVE + "/users/rohan/Pictures/Scratchpad"
LOGF = os.path.join(DRIVE, "FlexColor/FCRPServerLog.txt")
env = dict(os.environ, WINEPREFIX=WP)
PORT = 6000

def kill_all():
    for pat in ["FlexColor.exe", "winedbg", "wineserver", "services.exe",
                "plugplay", "rpcss", "explorer.exe", "HasDeviceLink"]:
        subprocess.run(["pkill", "-9", "-f", pat], capture_output=True)
    try:
        os.remove(os.path.join(WP, "drive_c/users/rohan/AppData/Roaming/FlexColor/FCLogs/fcbomblog.txt"))
    except OSError:
        pass
    time.sleep(6)

def hdr(uid, n, dt, esize, ver, etype, tok=0):
    return struct.pack("<IIBIBB", uid, n, dt, esize, ver, etype) + struct.pack(">I", tok)

def ndk(mid, buf):
    return struct.pack("<ii", mid, 1) + b"\x0b" + struct.pack("<I", len(buf)) + buf

def be_str(x):
    b = x.encode(); return struct.pack(">H", len(b)) + b

kill_all()
open(LOGF, "w").close()
app = subprocess.Popen(["wine", "FlexColor.exe"], cwd=FCDIR, env=env,
                       stdout=open(f"{TMP}/b71.log", "w"), stderr=subprocess.STDOUT)
t0 = time.time()
while time.time() - t0 < 150:
    r = subprocess.run(["lsof", "-nP", "-iTCP:6000"], capture_output=True, text=True)
    if "LISTEN" in r.stdout: break
    if app.poll() is not None: print("DIED"); sys.exit(1)
    time.sleep(3)
print("server up")

before = set(glob.glob(SCRATCH + "/*")) if os.path.isdir(SCRATCH) else set()
s = socket.create_connection(("127.0.0.1", PORT), timeout=6)
s.settimeout(6)

s.sendall(ndk(1, hdr(1, 0, 0x0B, 6, 1, 1)))   # logon
time.sleep(1.5)
try: print("logon ack:", s.recv(512).hex()[:80])
except socket.timeout: print("logon silence")

FFF = "C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff"
OUTD = "C:\\users\\rohan\\Pictures\\Scratchpad\\"

# scan3f request: header + payload(3 dwords + 4 strings)
pay = struct.pack(">III", 0, 0, 0) + be_str("job1") + be_str(FFF) + be_str(OUTD) + be_str("tif")
buf = hdr(1, 1, 0x0B, 19 + len(pay), 1, 19) + pay
frame = ndk(1, buf)
assert len(frame) == 8 + 5 + len(buf), (len(frame), len(buf))
print("scan3f frame:", len(frame), "bytes")
s.sendall(frame)

deadline = time.time() + 60
got_reply = False
while time.time() < deadline:
    try:
        d = s.recv(4096)
        if d:
            got_reply = True
            print(f"REPLY {len(d)}B: {d.hex()}")
            continue
        else:
            print("(server closed)")
            break
    except socket.timeout:
        pass
    after = set(glob.glob(SCRATCH + "/*")) if os.path.isdir(SCRATCH) else set()
    new = after - before
    if new:
        print("NEW FILES:", sorted(os.path.basename(x) for x in new))
        break
    time.sleep(2)
if not got_reply:
    print("no reply within 60s")

after = set(glob.glob(SCRATCH + "/*")) if os.path.isdir(SCRATCH) else set()
print("NEW FILES:", sorted(os.path.basename(x) for x in after - before))
with open(LOGF, errors="replace") as f:
    cc = f.read().replace("\x00", "")
for key in ("Scan3f", "Reason", "Error"):
    k = cc.find(key)
    if k >= 0:
        print(f"--- LOG '{key}':\n{cc[max(0,k-300):k+800]}")
        break
else:
    print("--- LOG tail:\n", cc[-1500:])
app.kill(); kill_all()
