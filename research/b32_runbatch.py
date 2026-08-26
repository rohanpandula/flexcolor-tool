#!/usr/bin/env python3
import subprocess, time, os, re
WP="/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE=WP+"/drive_c"; FCDIR=DRIVE+"/FlexColor"; TMP="/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
SCR=DRIVE+"/users/rohan/Pictures/Scratchpad"
env=dict(os.environ,WINEPREFIX=WP)
def sh(*a,t=60): return subprocess.run(["wine"]+list(a),cwd=DRIVE,env=env,capture_output=True,text=True,timeout=t).stdout
def full_kill():
    for pat in ["FlexColor.exe","HasDeviceLink","winedevice","services.exe",
                "plugplay","rpcss","explorer.exe","wineserver"]:
        subprocess.run(["pkill","-9","-f",pat],capture_output=True)
    time.sleep(2)
full_kill()
log=f"{TMP}/b32.log"; open(log,"w").close()
app=subprocess.Popen(["wine","FlexColor.exe"],cwd=FCDIR,env=env,
    stdout=open(log,"a"),stderr=subprocess.STDOUT)
t0=time.time()
while time.time()-t0<60:
    sz=os.path.getsize(log); f=open(log,errors="replace"); f.seek(max(0,sz-200000)); c=f.read()
    if "AnimateWindow" in c: break
    if app.poll() is not None: print("DIED"); break
    time.sleep(2)
time.sleep(8)
bs=None
for l in sh("enumwin.exe").splitlines():
    if "Batch Scan" in l: bs=l.split("|")[0].strip().lstrip("0")
print("batch:",bs,flush=True)
sh("msgtool2.exe","show",bs); time.sleep(3)
ch=sh("enumchild.exe",bs)
add=[l.split("|")[0].strip().lstrip("0") for l in ch.splitlines() if "id=57602" in l]
scanb=[l.split("|")[0].strip().lstrip("0") for l in ch.splitlines() if "'Scan' | Button" in l]
lb=[l.split("|")[0].strip().lstrip("0") for l in ch.splitlines() if "id=1043" in l]
print("add:",add,"scan:",scanb,"list:",lb,flush=True)
before=set(os.listdir(SCR))
# click Add -> expect file dialog
sh("msgtool.exe","send",add[0],"BM_CLICK","0","0"); print("clicked Add",flush=True); time.sleep(8)
dlg=None
wins=sh("enumwin.exe").splitlines()
for l in wins:
    if "#32770" in l and "vis=1" in l.replace(" ",""):
        h=l.split("|")[0].strip().lstrip("0")
        if h!=bs: dlg=h; print("DIALOG:",l[:120])
if dlg:
    dch=sh("enumchild.exe",dlg)
    print(dch[:700])
    edt=None; ok=None
    for l in dch.splitlines():
        cls=l.split("|")[4].strip() if "|" in l else ""
        if cls.endswith("Edit") and edt is None: edt=l.split("|")[0].strip().lstrip("0")
        if "'&Open' | Button" in l or "'Open' | Button" in l: ok=l.split("|")[0].strip().lstrip("0")
    print("edit:",edt,"open:",ok,flush=True)
    if edt:
        sh("msgtool.exe","settext",edt,"C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff"); time.sleep(2)
        if ok:
            sh("msgtool.exe","send",ok,"BM_CLICK","0","0"); print("clicked Open",flush=True)
        time.sleep(10)
        ch=sh("enumchild.exe",bs)
        lbtxt=[l for l in sh("gettext.exe",lb[0]).splitlines()] if lb else []
        print("listbox after add:",sh("gettext.exe",lb[0]).strip()[:200] if lb else "?")
        # click Scan
        if scanb:
            sh("msgtool.exe","send",scanb[0],"BM_CLICK","0","0"); print("clicked SCAN",flush=True)
            for i in range(12):
                time.sleep(5)
                now=set(os.listdir(SCR))
                nw=now-before
                if nw: print("NEW FILES:",nw,flush=True); break
                alive = app.poll() is None
                if not alive: print("app died during batch"); break
            else: print("no new files yet")
else:
    print("no dialog appeared after Add")
print("--- scratch dir now:",sorted(os.listdir(SCR))[:20])
app.kill(); full_kill()
