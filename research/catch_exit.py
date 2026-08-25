#!/usr/bin/env python3
"""Catch the self-exit: minimal bps (PostQuitMessage / ExitProcess /
NtTerminateProcess); on first hit dump backtrace. Retry up to 5 boots."""
import subprocess, time, os, re

WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
TMP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
FCDIR = WP + "/drive_c/FlexColor"
env = dict(os.environ, WINEPREFIX=WP)

def full_kill():
    for pat in ["FlexColor.exe","HasDeviceLink","winedevice","services.exe",
                "plugplay","rpcss","explorer.exe","wineserver"]:
        subprocess.run(["pkill","-9","-f",pat],capture_output=True)
    time.sleep(2)

for attempt in range(5):
    full_kill()
    fifo = f"{TMP}/dbgT.fifo"; log = f"{TMP}/dbgT{attempt}.log"
    subprocess.run(["rm","-f",fifo]); os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR)
    dbg = subprocess.Popen(["wine","winedbg","C:\\FlexColor\\FlexColor.exe"],
        stdin=fd, stdout=open(log,"w"), stderr=subprocess.STDOUT,
        cwd=FCDIR, env=env)
    time.sleep(8)
    w = os.fdopen(os.dup(fd),"w")
    def cmd(c,d=0.4): w.write(c+"\n"); w.flush(); time.sleep(d)
    cmd("break user32.PostQuitMessage",0.6)
    cmd("break kernel32.ExitProcess",0.6)
    cmd("break ntdll.NtTerminateProcess",0.6)
    cmd("cont",1.0)
    t0=time.time(); caught=False
    while time.time()-t0<110:
        try: txt=open(log,errors="replace").read()
        except FileNotFoundError: txt=""
        stops=len(re.findall(r"Stopped on breakpoint",txt))
        if stops>0:
            print(f"[attempt {attempt}] STOP after {round(time.time()-t0)}s, stops={stops}",flush=True)
            cmd("bt",0.8)
            cmd("info regs",0.5)
            # let it run to next stop once more for context
            cmd("cont",2.0)
            txt=open(log,errors="replace").read()
            i=txt.rfind("Stopped on breakpoint")
            print(txt[max(0,i-1200):i+1500],flush=True)
            caught=True
            break
        if dbg.poll() is not None:
            print(f"[attempt {attempt}] winedbg exited",flush=True); break
        time.sleep(2)
    cmd("kill",0.4); cmd("quit",0.4)
    try: dbg.wait(timeout=8)
    except Exception: dbg.kill()
    if caught:
        print("[done] caught",flush=True)
        break
    else:
        print(f"[attempt {attempt}] no stop (survived or silent)",flush=True)
full_kill()
