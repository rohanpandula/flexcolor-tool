#!/usr/bin/env python3
import subprocess, time, os, re
WP="/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE=WP+"/drive_c"; FCDIR=DRIVE+"/FlexColor"; TMP="/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
env=dict(os.environ,WINEPREFIX=WP)
def sh(*a,t=40): return subprocess.run(["wine"]+list(a),cwd=DRIVE,env=env,capture_output=True,text=True,timeout=t).stdout
def full_kill():
    for pat in ["FlexColor.exe","HasDeviceLink","winedevice","services.exe",
                "plugplay","rpcss","explorer.exe","wineserver"]:
        subprocess.run(["pkill","-9","-f",pat],capture_output=True)
    time.sleep(2)
full_kill()
log=f"{TMP}/b31.log"; open(log,"w").close()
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
if bs:
    sh("msgtool2.exe","show",bs); time.sleep(4)
    print(sh("enumchild.exe",bs))
app.kill(); full_kill()
