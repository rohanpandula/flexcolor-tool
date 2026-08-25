#!/usr/bin/env python3
"""A/B survival trials: pristine vs wrapper+guard DLL, N=3 each, 100s window."""
import subprocess, time, os, sys, shutil

WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DLLS = WP + "/drive_c/FlexColor/DLLS"
TMP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9"
env = dict(os.environ, WINEPREFIX=WP)

def kill_all():
    subprocess.run(["pkill", "-9", "-f", "FlexColor.exe"], capture_output=True)
    subprocess.run(["pkill", "-9", "-f", "HasDeviceLink"], capture_output=True)
    time.sleep(2)

def trial(tag):
    kill_all()
    log = f"{TMP}/trial_{tag}.log"
    app = subprocess.Popen(["wine", "FlexColor.exe", "C:\\4.fff"],
                           cwd=WP + "/drive_c/FlexColor", env=env,
                           stdout=open(log, "w"), stderr=subprocess.STDOUT)
    t0 = time.time()
    death = None
    dl_ok = None
    while time.time() - t0 < 100:
        if dl_ok is None:
            txt = open(log, errors="replace").read()
            if "import_dll Library mfc90u" in txt:
                dl_ok = False
            elif "AnimateWindow" in txt:
                dl_ok = True
        if app.poll() is not None:
            death = time.time() - t0
            break
        time.sleep(3)
    alive = app.poll() is None
    try:
        app.kill()
    except Exception:
        pass
    kill_all()
    print(f"[{tag}] dll_loaded={dl_ok} survived={alive} death_at={death and round(death)}s",
          flush=True)
    return alive

shutil.copyfile(f"{DLLS}/FlexColor.dll", f"{TMP}/FlexColor.dll.wrapped")
res = {}
for cfg in ("P", "W"):
    outcomes = []
    for i in range(3):
        if cfg == "P":
            shutil.copyfile(f"{DLLS}/FlexColor.dll.orig", f"{DLLS}/FlexColor.dll")
        else:
            shutil.copyfile(f"{TMP}/FlexColor.dll.wrapped", f"{DLLS}/FlexColor.dll")
        outcomes.append(trial(f"{cfg}{i}"))
    res[cfg] = outcomes
print("SUMMARY:", res, flush=True)
