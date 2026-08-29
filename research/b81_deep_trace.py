#!/usr/bin/env python3
"""b81: flip readiness flags; bp bridge+dispatch+slot23; fire scan3f; trace."""
import subprocess, time, os, socket, struct, sys, glob, re

WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE = WP + "/drive_c"; FCDIR = DRIVE + "/FlexColor"
TMP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
SCRATCH = DRIVE + "/users/rohan/Pictures/Scratchpad"
LOGF = os.path.join(DRIVE, "FlexColor/FCRPServerLog.txt")
env = dict(os.environ, WINEPREFIX=WP)
PORT = 6000
DBGLOG = f"{TMP}/b81_dbg.log"

def kill_all():
    for pat in ["FlexColor.exe","winedbg","wineserver","services.exe",
                "plugplay","rpcss","explorer.exe","HasDeviceLink"]:
        subprocess.run(["pkill","-9","-f",pat],capture_output=True)
    try: os.remove(os.path.join(WP,"drive_c/users/rohan/AppData/Roaming/FlexColor/FCLogs/fcbomblog.txt"))
    except OSError: pass
    time.sleep(6)

def hdr(uid,n,dt,esize,ver,etype,tok=0):
    return struct.pack("<IIBIBB",uid,n,dt,esize,ver,etype)+struct.pack(">I",tok)
def ndk(mid,buf):
    return struct.pack("<ii",mid,1)+b"\x0b"+struct.pack("<I",len(buf))+buf
def be_str(x):
    b=x.encode(); return struct.pack(">H",len(b))+b

kill_all()
open(DBGLOG,"w").close()
fifo=f"{TMP}/b81.fifo"
if not os.path.exists(fifo): os.mkfifo(fifo)
fd=os.open(fifo,os.O_RDWR|os.O_NONBLOCK)
app=subprocess.Popen(["wine","winedbg","C:\\FlexColor\\FlexColor.exe"],
                     cwd=FCDIR,env=env,stdin=open(fifo),
                     stdout=open(DBGLOG,"a"),stderr=subprocess.STDOUT)
time.sleep(5)

def dbg(cmd,wait=2.0):
    os.write(fd,(cmd+"\n").encode()); time.sleep(wait)
def stopped():
    return "Stopped" in open(DBGLOG,errors="replace").read()[-400:]
def wait_stop(t=15):
    t0=time.time()
    while time.time()-t0<t:
        if stopped(): return True
        time.sleep(0.6)
    return False

dbg("set $CanDeferOnBPByAddr = 1")
dbg("break *0x703e79f0")
dbg("cont")

t0=time.time(); up=False
while time.time()-t0<240:
    r=subprocess.run(["lsof","-nP","-iTCP:6000"],capture_output=True,text=True)
    if "LISTEN" in r.stdout: up=True;break
    time.sleep(3)
print("server up:",up)
if not up: dbg("quit",2); app.kill(); kill_all(); sys.exit(1)
before=set(glob.glob(SCRATCH+"/*")) if os.path.isdir(SCRATCH) else set()
s = None
for _ in range(10):
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=1)
        break
    except OSError:
        time.sleep(0.2)
if s is None:
    raise SystemExit("listener disappeared before connection")
s.settimeout(6)

s.sendall(ndk(1,hdr(1,0,0x0B,6,1,1)))
print("logon stop:",wait_stop())

# flip flags - use int reads for verify
for addr in (0x7099bd4d, 0x7099ac06):
    dbg(f"set *(int*){addr:#x} = 1",1.5)
    v=rd=None
    snap=set(open(DBGLOG,errors="replace").read().splitlines())
    os.write(fd,(f"print *(int*){addr:#x}\n").encode())
    for _ in range(10):
        time.sleep(0.7)
        c=open(DBGLOG,errors="replace").read()
        nl=[l for l in c.splitlines() if l not in snap]
        vals=re.findall(r"0x[0-9a-f]+","\n".join(nl))
        if vals: v=int(vals[-1],16); break
    print(f"flag {addr:#x} -> {v}")
dbg("set *(int*)0x7099b4a0 = 1",1.5)
dbg("cont",2)
try: s.recv(512)
except Exception: pass
print("--- flags set; adding deep bps")
dbg("break *0x703d2220")   # bridge callback
dbg("break *0x703d2680")   # dispatch[18]
dbg("break *0x704ead00")   # slot23
dbg("break *0x7017cf90")   # pump push
dbg("break *0x704e7e70")   # scan3f response builder
print("bps armed")

FFF="C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff"
OUTD="C:\\users\\rohan\\Pictures\\Scratchpad\\"
pay=struct.pack(">III",300,300,0)+be_str("oxjob")+be_str(FFF)+be_str(OUTD)+be_str("tif")
buf=hdr(1,1,0x0B,19+len(pay),1,19)+pay
s.sendall(ndk(1,buf))
print("scan3f sent",flush=True)

names={0x703e79f0:"processor",0x703d2220:"BRIDGE",0x703d2680:"DISPATCH18",
       0x704ead00:"SLOT23",0x7017cf90:"PUMPPUSH",0x704e7e70:"RESPBUILDER"}
for i in range(10):
    if wait_stop(15):
        c=open(DBGLOG,errors="replace").read()[-1400:]
        m=re.search(r"EIP:([0-9a-f]+)",c)
        eip=int(m.group(1),16) if m else 0
        label=names.get(eip,hex(eip))
        print(f"STOP {i}: {label}")
        if eip==0x703d2220 or eip==0x704ead00:
            dbg("info regs",2)
            cc=open(DBGLOG,errors="replace").read()[-500:]
            print("   ",cc[-260:].replace("\n"," | "))
        dbg("cont",2.5)
        time.sleep(1)
    else:
        print(f"STOP {i}: none"); break

after=set(glob.glob(SCRATCH+"/*")) if os.path.isdir(SCRATCH) else set()
print("NEW FILES:",sorted(os.path.basename(x) for x in after-before))
with open(LOGF,errors="replace") as f:
    cc=f.read().replace("\x00","")
k=max(cc.find("Scan3f"),cc.find("coorsponding"))
print("--- LOG:",cc[max(0,k-250):k+700] if k>=0 else "(none)")
dbg("quit",2)
try: s.close()
except Exception: pass
app.kill(); kill_all()
