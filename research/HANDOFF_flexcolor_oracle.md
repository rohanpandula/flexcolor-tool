# HANDOFF — Finish the FlexColor Wine Oracle (3F → saved TIFF pixels)

You are taking over a reverse-engineering project mid-flight. Read this fully;
it contains everything needed to finish without re-deriving anything.

## MISSION
Make FlexColor 4.8.9.1 (Hasselblad, running under wine on this macOS host)
open a synthetic 3F-style file, run its real render pipeline, and SAVE a TIFF
to disk. That TIFF is the "oracle" used to validate the Python reimplementation
in this repo (`threef.py` + engine modules). Success = `ox_oracle.tif` in
C:\users\rohan\Pictures\Scratchpad\ containing REAL rendered pixels (not the
zero-frames symptom: 118×118 all-0xFFFC white).

## ENVIRONMENT (all paths absolute; prefix is in macOS temp — migrate if needed)
- Wine prefix: `/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix`
- App: `<prefix>/drive_c/FlexColor/FlexColor.exe`, DLLs in `<prefix>/drive_c/FlexColor/DLLS/`
- Scratch dir (findings, scripts, logs): `/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9/`
- Repo: `/Users/rohan/Downloads/flexcolor-tool-upstream` — push to remote `gitea`
  (= https://git.roflix.club/roflix/flexcolor-tool.git, your personal server)
- Findings doc: `research/WINE_ORACLE_session2.md` + `research/SESSION_FINDINGS_fc9.md` (read both)
- Test file: `C:\4.fff` (= `small4.fff`: uncompressed RGB16, tags incl. **C621**
  UniqueCameraModel → triggers the DNG/3FR reader path). Same file at
  `C:\users\rohan\Pictures\Scratchpad\small4.fff` (the browser's folder).
  Generators: `fc9/make_small4.py`, `make_rgb16_fff.py`, `make_inv3f.py`.

## ⚠️ FIRST ACTIONS
1. Kill competing agents: `ps aux | grep -E "codex|claude|winedbg"` — a Codex
   CLI session previously worked this SAME prefix concurrently and corrupted
   experiments. Verify nothing else touches the prefix before you boot.
2. NEVER trust a boot without checking its log: success marker = `AnimateWindow`
   fixme present AND `import_dll Library mfc90u` ABSENT.

## BOOT DISCIPLINE (violating this caused days of phantom bugs)
Between EVERY run, full-kill:
```
pkill -9 -f FlexColor.exe; pkill -9 -f HasDeviceLink; pkill -9 -f winedevice
pkill -9 -f services.exe; pkill -9 -f plugplay; pkill -9 -f rpcss
pkill -9 -f explorer.exe; pkill -9 -f wineserver
```
Stale wine infra poisons later boots (this WAS the mysterious "silent exit":
NtTerminateProcess(self,0) during half-broken startups — solved, not app logic).
MFC/CRT copies already placed in `drive_c/windows/syswow64/` make DLL loading
deterministic (SxS VC90.MFC binding is flaky; fallback search finds syswow64).

## CURRENT PATCH STATE (installed by `fc9/repatch_wrapper.py`, builds from
## `DLLS/FlexColor.dll.orig`, statically assert-verified; base 0x70000000,
## fileoff = VA − 0x70000000 − 0xC00)
1. **Source wrapper cave @0x706B2525**, replacing the app-factory virtual call
   (13 bytes) at **0x7033D023** inside parse helper FUN_7033CFA0. ABI: caller
   pushed the target's 0x424-byte CFileSpec BY VALUE; wrapper reads it at
   `[ebp+8]`, news 0x448 bytes, calls FUN_704E1270(obj,&spec) [stdcall `ret 8`,
   returns obj], validates via vtable[0x34]=IsOpen (`cmp [ecx+0x440],-1; setne al`),
   on fail calls vtable[0x30](1) and returns NULL. This makes EVERY parse read
   the REAL candidate file instead of the garbage app name-context.
2. **Reset guard @0x706B2580** hooked over call 0x7033C634→FUN_7033D7E0 (the
   bare-0x74 creator). If `[obj+0x4F4]==1 && [obj+0x4F8]!=0 &&
   [[obj+0x4F8]+0x20]!=0` → `mov al,1; ret 4` (skip destructive reset; this
   kills the old doc-open crash 0x7024D4EA). Else tail-jump original.
3. **NOP je @0x7033BC87** (was `0f84f1010000`): FUN_705373F0 returns AL=0 even
   when its validation SUCCEEDED (0x70537548 is a mid-function label, not the
   exit), which failed every C621 ctor. Nop forces the construct path.
DNG reader otherwise pristine. If you rebuild, run repatch_wrapper.py (asserts
all original bytes) — it restores the DLL's embedded manifest from .orig, which
is fine while syswow64 copies exist.

## VERIFIED WORKING (do not re-litigate)
- Wrapper chain observed live: parse-entry → patched callsite → cave MKSOURCE →
  post-parse → c621-lookup(0x7033BBC6) → c621-FOUND(0x7033BBD5) →
  dng-entry(0x705373F0) → internal OK label(0x70537548). Relay proves FlexColor
  opens `Scratchpad\small4.fff` during boot scan (2×).
- Cmdline `wine FlexColor.exe "C:\4.fff"` DOES create a doc frame (MDI child
  id=0xff00 under MDIClient of main frame hwnd — don't grep it away like the
  previous session did).
- FUN_704E1270 ground truth: fields→arg1, stream bound from arg2 (&CFileSpec,
  ANSI path at spec+0x10), `mov eax,esi; …; ret 8`. CFileSpec ctor =
  FUN_70274C70(eax=dest, ecx=ansi_path, push 0, push 0) → vtable 0x706E3D78,
  path byte-copied to +0x10.

## REMAINING BLOCKERS — attack in this order
### B1. Boot-to-boot nondeterminism
Some boots execute 4 full scan parses, others ZERO (ctor bp never fires).
Find the trigger: compare boots with relay file-tracing
(`WINEDEBUG=+relay`, registry `HKCU\Software\Wine\Debug\RelayInclude` currently
set to kernel32 file APIs — keep it, grep CreateFileW for `Scratchpad`) vs
without. Suspects: browser rescan condition, race with app init, first-show of
the hidden "Thumbnails" window (#32770, title `Thumbnails - C:\users\...\Scratchpad\`).
### B2. Listing gate (Images stays 0)
Even with the ctor-fail nop, `Images:` static (child id=1678 of Thumbnails
hwnd) stays 0. The scan ctor's caller is function **0x701A5090** (call site
0x701A548B) — a big browser UI-update routine. Instrument/disassemble what it
checks AFTER the ctor returns (thumbnail extraction? second validation? frames?).
Remember: pristine behaves identically now — this is NOT wrapper-caused.
### B3. Open → Save
Once listed/opened with frames: post `WM_COMMAND 0x80bf` to the MAIN frame
(hwnd of vis=1 'FlexColor' window) → standard Save dialog → drive it with
helpers: `msgtool.exe settext <edit-hwnd> C:\users\rohan\Pictures\Scratchpad\ox_oracle.tif`
then BM_CLICK the Save button. `fc9/mission.py` has the whole flow scripted
(currently inert pre-frames; Save handler gates on [mainwnd+0x4EC]→[+0xF0],
see FUN_700C1260; save routine 0x700F6CB0).
Validate output with python struct/PIL: real pixels ≠ 118×118 0xFFFC white.
### Fallback ideas if B2 resists
- Thumbnails browser buttons: Show(id=1005), Save…(id=1006) via WM_COMMAND.
- Batch Scan window (Add=57602) queues current image.
- Import window (Ixpress browser) with a true Ixpress-layout file.

## TOOLING
- Helpers in `<prefix>/drive_c/*.exe` (sources alongside): enumwin,
  enumchild <hwndhex>, msgtool (settext/post/send), dropfile (posts WM_DROPFILES
  but the app never reacts — unresolved, don't assume it works), gettext,
  getedit, combodump, topwin. menudump/menustate are BROKEN cross-process
  (stale HMENU, count=-1).
- winedbg (launch-under-debug only; attach-by-pid fails error 87):
  fifo pattern `mkfifo f; wine winedbg "C:\\FlexColor\\FlexColor.exe" < f`,
  open the fifo O_RDWR from the driver first (else deadlock). Then:
  `set $CanDeferOnBPByAddr = 1`, `break *0xADDR` (defers until DLL load),
  `cont`. NO symbol breakpoints (syntax error). NO `x` examine command.
  Memory: `print *(int*)0xADDR` / `print *(int*)$esp` — **output is hex**
  (`0x701a5490`); regex decimal and you'll silently lose data (past session lost
  hours to this). `info regs` per stop (EBP:/ESP:/ESI:… colon-no-space format).
  Breakpoint hits freeze ALL threads; always `cont`. Commands typed while
  running queue until the next stop. Working drivers to copy: fc9/run_dbg.py,
  chain_probe.py (per-parse path dump + store ptr + gate outcomes).
- Bugslayer crash log: `C:\users\rohan\AppData\Roaming\FlexColor\FCLogs\fcbomblog.txt`.
- screencapture does NOT work (no permission) — UI state only via helpers.

## KEY ADDRESSES (FlexColor.dll, base 0x70000000)
- CRawImageFile ctor 0x7033B8A0 · ctor DNG-result je 0x7033BC87 (nopped)
- DNG flag [obj+0x4F4]; capture obj [obj+0x4F8]; CRawCaptureInfo [cap+0x20];
  source ptr [obj+0x454]; tag store [obj+0x458]; magic cmp [obj+0x430]=='Ixpr'
- Parse helper FUN_7033CFA0 (~50 callers) · patched factory callsite 0x7033D023
  · original factory FUN_7044BC10 (thiscall, 0x424-byte spec by value, ret 0x424;
  internally ITSELF calls FUN_704E1270 at 0x7044BCE4 using context name)
- FUN_704E1270 mksource (ret 8) · FUN_70274C70 CFileSpec ctor · source vt 0x7072710C
- DNG reader FUN_705373F0 (+FUN_70536B80 prep); label 0x70537548; bps-of-record:
  0x7033CFA0 entry, 0x7033D023 callsite, 0x7033BB5A post-parse, 0x7033BBC6 lookup,
  0x7033BBD5 found, 0x7033BC87 fail-site, 0x70537511/0x705374EE reader fails
- Save handler FUN_700C1260 (gates [mainwnd+0x4EC],[doc+0xF0]) · UI FUN_700C12C0
  · save worker 0x700F6CB0 · output-size fn 0x70304C06 (empty ⇒ −100000.00 cm)
- Browser UI-update fn 0x701A5090 (scan ctor callsite 0x701A548B)

## DELIVERABLES
1. `ox_oracle.tif` with real pixels; quantitative diff vs Python pipeline output
   for the same input (repo has test harnesses).
2. Updated `research/WINE_ORACLE_session2.md` (append, don't rewrite) +
   any new scripts → commit → `git push gitea main`.
3. If the prefix must outlive this session, tar it out of macOS temp first.

You have everything. The wall is thin now — three gates left, all mapped.
