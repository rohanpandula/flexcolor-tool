#!/usr/bin/env python3
"""b77: per-type probe; decode every reply frame; detect files."""
import subprocess, time, os, socket, struct, sys, glob

WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE = WP + "/drive_c"; FCDIR = DRIVE + "/FlexColor"
TMP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
SCRATCH = DRIVE + "/users/rohan/Pictures/Scratchpad"
LOGF = os.path.join(DRIVE, "FlexColor/FCRPServerLog.txt")
env = dict(os.environ, WINEPREFIX=WP)
PORT = 6000

def hdr(uid,n,dt,esize,ver,etype,tok=0):
    return struct.pack("<IIBIBB",uid,n,dt,esize,ver,etype)+struct.pack(">I",tok)
def ndk(mid,buf):
    return struct.pack("<ii",mid,1)+b"\x0b"+struct.pack("<I",len(buf))+buf
def be_str(x):
    b=x.encode(); return struct.pack(">H",len(b))+b

def drain(s, secs=3.0):
    out = []
    end = time.time()+secs
    while time.time() < end:
        try:
            d = s.recv(65536)
            if not d: return out, True
            out.append(d)
        except socket.timeout:
            break
    return out, False

def reply_types(frames):
    """decode buffered replies -> list of (msgid, eventType, errc)"""
    res = []
    for d in frames:
        b = d
        while len(b) >= 8:
            mid, cnt = struct.unpack_from("<ii", b)
            p = 8
            ok = False
            for _ in range(max(0,cnt)):
                if p+5 > len(b): break
                t = b[p]; ln = struct.unpack_from("<I", b, p+1)[0]
                p += 5
                if t == 11:
                    if p+ln > len(b): break
                    buf = b[p:p+ln]; p += ln
                    if len(buf) >= 19:
                        uid,num,dt,esz,ver,et = struct.unpack_from("<IIBIBB", buf)
                        tok = struct.unpack_from(">I", buf, 15)[0]
                        # payload after 19: try errcode dword at +0? put raw tail hex short
                        res.append((mid, et, tok, buf[19:].hex()[:40]))
                        ok = True
                    break
                else:
                    p += 8
                    ok = True
                    break
            if not ok: break
            b = b[p:]
    return res

for pat in ["FlexColor.exe","winedbg","wineserver","services.exe"]:
    subprocess.run(["pkill","-9","-f",pat],capture_output=True)
try: os.remove(os.path.join(WP,"drive_c/users/rohan/AppData/Roaming/FlexColor/FCLogs/fcbomblog.txt"))
except OSError: pass
time.sleep(6)
open(LOGF,"w").close()
app = subprocess.Popen(["wine","FlexColor.exe"],cwd=FCDIR,env=env,
                       stdout=open(f"{TMP}/b77.log","w"),stderr=subprocess.STDOUT)
t0=time.time()
while time.time()-t0<150:
    r=subprocess.run(["lsof","-nP","-iTCP:6000"],capture_output=True,text=True)
    if "LISTEN" in r.stdout: break
    time.sleep(3)
print("server up")
s = socket.create_connection(("127.0.0.1", PORT), timeout=6)
s.settimeout(1.0)
s.sendall(ndk(1, hdr(1, 0, 0x0B, 6, 1, 1)))  # logon
time.sleep(1.5)
try: s.recv(512)
except Exception: pass

FFF = "C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff"
OUTD = "C:\\users\\rohan\\Pictures\\Scratchpad\\"

results = {}
for et in range(2, 29):
    before = set(glob.glob(SCRATCH+"/*")) if os.path.isdir(SCRATCH) else set()
    pay = struct.pack(">III", 0x11111111, 0x22222222, 0x33333333)
    pay += be_str("job1")+be_str(FFF)+be_str(OUTD)+be_str("tif")
    buf = hdr(1,1,0x0B,19+len(pay),1,et)+pay
    try:
        s.sendall(ndk(1,buf))
    except Exception as e:
        print(f"type {et}: send fail {e}"); break
    frames, closed = drain(s, 3.0)
    rt = reply_types(frames)
    after = set(glob.glob(SCRATCH+"/*")) if os.path.isdir(SCRATCH) else set()
    newf = sorted(os.path.basename(x) for x in after-before)
    results[et] = (rt, newf, closed)
    print(f"type {et:2d}: replies={rt} files={newf} closed={closed}")
    if closed:
        break

app.kill()
for pat in ["FlexColor.exe","wineserver"]:
    subprocess.run(["pkill","-9","-f",pat],capture_output=True)
