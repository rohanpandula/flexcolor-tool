#!/usr/bin/env python3
"""Oracle mission: cmdline-open C:\4.fff -> fire Save (0x80bf) -> drive dialog
-> verify output TIFF contains real pixels."""
import subprocess, time, os, re, sys

WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DRIVE = WP + "/drive_c"; FCDIR = DRIVE + "/FlexColor"
TMP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
OUT_WIN = "C:\\users\\rohan\\Pictures\\Scratchpad\\ox_oracle.tif"
OUT_HOST = WP + "/drive_c/users/rohan/Pictures/Scratchpad/ox_oracle.tif"
env = dict(os.environ, WINEPREFIX=WP)

def sh(cmd, timeout=40):
    return subprocess.run(["wine"] + cmd, cwd=DRIVE, env=env,
                          capture_output=True, text=True, timeout=timeout).stdout

def full_kill():
    for pat in ["FlexColor.exe","HasDeviceLink","winedevice","services.exe",
                "plugplay","rpcss","explorer.exe","wineserver"]:
        subprocess.run(["pkill","-9","-f",pat],capture_output=True)
    time.sleep(2)

def windows():
    out = sh(["enumwin.exe"])
    return [l.split("|")[0].strip() for l in out.splitlines()], out

full_kill()
if os.path.exists(OUT_HOST): os.remove(OUT_HOST)
log = f"{TMP}/fc_mission2.log"
app = subprocess.Popen(["wine","FlexColor.exe","C:\\4.fff"], cwd=FCDIR, env=env,
                       stdout=open(log,"w"), stderr=subprocess.STDOUT)

t0 = time.time(); ready=False
while time.time()-t0 < 70:
    if app.poll() is not None:
        print(f"[FATAL] app died at {round(time.time()-t0)}s"); sys.exit(1)
    txt = open(log, errors="replace").read()
    if "AnimateWindow" in txt:
        ready=True; break
    time.sleep(3)
print(f"[boot] ready={ready} t={round(time.time()-t0)}s")
time.sleep(10)   # let doc-open settle

hwnds, wtxt = windows()
main = None
for l in wtxt.splitlines():
    if re.search(r"vis=1.*'FlexColor'", l):
        main = l.split("|")[0].strip(); break
print("[main]", main)
if not main: sys.exit(2)

# fire Save
r = sh(["msgtool.exe", "post", main.lstrip("0") or "0", "0x80bf", "0", "0"])
print("[save-cmd]", r.strip())
time.sleep(5)

hwnds2, wtxt2 = windows()
dlg = None
prev = set(hwnds)
for l in wtxt2.splitlines():
    h = l.split("|")[0].strip()
    if h not in prev and "#32770" in l:
        dlg = h
print("[new dialog]", dlg)
if not dlg:
    # maybe an existing-hidden dialog got repurposed; dump all dialogs
    print(wtxt2)
    sys.exit(3)

ch = sh(["enumchild.exe", dlg.lstrip("0") or "0"])
print(ch[:1200])
edit = btn = None
for l in ch.splitlines():
    if "'Edit'" in l or " Edit$" in l or l.rstrip().endswith("Edit"):
        edit = l.split("|")[0].strip()
    m = re.search(r"'(&Save|Save)' \| Button", l)
    if m: btn = l.split("|")[0].strip()
print("[edit]", edit, "[btn]", btn)

if edit:
    r = sh(["msgtool.exe", "settext", edit.lstrip("0"), OUT_WIN])
    print("[settext]", r.strip())
time.sleep(2)
if btn:
    r = sh(["msgtool.exe", "send", btn.lstrip("0"), "BM_CLICK", "0", "0"])
    print("[click]", r.strip())

# wait for write
for i in range(20):
    time.sleep(2)
    if os.path.exists(OUT_HOST) and os.path.getsize(OUT_HOST) > 1000:
        break
print("[output]", os.path.exists(OUT_HOST),
      os.path.getsize(OUT_HOST) if os.path.exists(OUT_HOST) else 0)

app.kill()
full_kill()
