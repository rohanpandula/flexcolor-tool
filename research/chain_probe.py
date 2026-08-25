#!/usr/bin/env python3
"""Full chain probe: for each parse during boot+drop, dump candidate path,
tag-store ptr, C621 lookup outcome."""
import subprocess, time, os, re

WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE = WP + "/drive_c"; FCDIR = DRIVE + "/FlexColor"
TMP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
env = dict(os.environ, WINEPREFIX=WP)

BPS = {
    0x7033D023: "callsite",
    0x7033BB5A: "post-parse",
    0x7033BBC6: "c621-lookup",
    0x7033BBD5: "c621-FOUND",
    0x705373F0: "dng-entry",
}

def full_kill():
    for pat in ["FlexColor.exe","HasDeviceLink","winedevice","services.exe",
                "plugplay","rpcss","explorer.exe","wineserver"]:
        subprocess.run(["pkill","-9","-f",pat],capture_output=True)
    time.sleep(2)

full_kill()
fifo=f"{TMP}/dbgW2.fifo"; log=f"{TMP}/dbgW2.log"
subprocess.run(["rm","-f",fifo]); os.mkfifo(fifo)
fd=os.open(fifo,os.O_RDWR)
dbg=subprocess.Popen(["wine","winedbg","C:\\FlexColor\\FlexColor.exe"],stdin=fd,
    stdout=open(log,"a"),stderr=subprocess.STDOUT,cwd=FCDIR,env=env)
time.sleep(8)
def cmd(c,d=0.42): os.write(fd,(c+"\n").encode()); time.sleep(d)
cmd("set $CanDeferOnBPByAddr = 1")
for a in BPS: cmd(f"break *{a:#x}")
cmd("cont",1.5)

def rdword(addr):
    cmd(f"print *(int*){addr:#x}",0.28)
    t=open(log,errors="replace").read()[-500:]
    m=re.findall(r"\)\s*=\s*(-?\d+)",t)
    return int(m[-1]) & 0xffffffff if m else None

def readpath(espp):
    specp=rdword(espp+4)
    if not specp or specp<0x10000 or specp>0x7fff0000: return None
    out=b""
    for i in range(24):
        v=rdword(specp+0x10+i*4)
        out+= (v or 0).to_bytes(4,"little")
        if 0 in (v or 0).to_bytes(4,"little"): break
    return out.split(b"\0")[0].decode("ascii","replace")

def snap():
    t=open(log,errors="replace").read()
    return t.count("Stopped on breakpoint"), re.findall(r"Stopped on breakpoint \d+ at 0x([0-9a-f]+)",t), t

seen=0; t0=time.time(); report=[]
while time.time()-t0<110:
    n,addrs,_=snap()
    if n>seen:
        lbl=BPS.get(int(addrs[-1],16),"?")
        t=open(log,errors="replace").read()
        regs=t[t.rfind("Register dump"):]
        g=lambda nm:(re.search(nm+r":([0-9a-f]{8})",regs) or [None,"0"])[1]
        ebp,esp=int(g("EBP"),16),int(g("ESP"),16)
        line=f"[{lbl}] ebp={ebp:#x}"
        if lbl=="callsite":
            p=readpath(esp); line+=f" path={p}"; report.append(p)
        elif lbl=="post-parse":
            st=rdword(ebp+0x458); line+=f" store={st:#x}" if st else " store=NULL?"
        cmd("cont",0.4)
        seen=n
        print(line,flush=True)
    else: time.sleep(1.5)

# drop phase
r=subprocess.run(["wine","enumwin.exe"],cwd=DRIVE,env=env,capture_output=True,text=True,timeout=30)
thumb=None
for l in r.stdout.splitlines():
    if "Thumbnails" in l: thumb=l.split("|")[0].strip()
subprocess.run(["wine","dropfile.exe",thumb.lstrip("0"),"C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff"],
    cwd=DRIVE,env=env,capture_output=True,text=True,timeout=30)
print("[dropped]",flush=True)
base=snap()[0]; t0=time.time()
while time.time()-t0<45:
    n,addrs,_=snap()
    if n>base:
        lbl=BPS.get(int(addrs[-1],16),"?")
        t=open(log,errors="replace").read()
        regs=t[t.rfind("Register dump"):]
        g=lambda nm:(re.search(nm+r":([0-9a-f]{8})",regs) or [None,"0"])[1]
        ebp,esp=int(g("EBP"),16),int(g("ESP"),16)
        line=f"[post-drop {lbl}] ebp={ebp:#x}"
        if lbl=="callsite":
            p=readpath(esp); line+=f" path={p}"
        elif lbl=="post-parse":
            st=rdword(ebp+0x458); line+=f" store={st:#x}" if st else " store=NULL?"
        print(line,flush=True)
        base=n; cmd("cont",0.4)
    else: time.sleep(1.5)
ch=subprocess.run(["wine","enumchild.exe",thumb.lstrip("0")],cwd=DRIVE,env=env,capture_output=True,text=True,timeout=30).stdout
line=[l for l in ch.splitlines() if "id=1678" in l]
print("Images:",line[0].split("|")[3].strip("' ") if line else "?")
cmd("kill",0.3); cmd("quit",0.3); dbg.kill(); full_kill() if False else None
subprocess.run(["pkill","-9","-f","FlexColor.exe"])
