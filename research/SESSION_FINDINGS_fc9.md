# FlexColor 4.8.9.1 — 3F open path RE findings (session fc9)

## The reader chain (FlexColor.dll, base 0x70000000)

```
cmdline/thumbnails → CRawImageFile ctor FUN_7033b8a0 (0x530-byte object)
  ├─ FUN_7033cfa0: if magic[+0x430] != "Ixpr" → CImageFileDirectory parse:
  │    FUN_702e2750 (ctor) → FUN_702e4b60 (TIFF header: size>20, MM/II, magic 42)
  │    → FUN_702e4890 (IFD walk: FUN_702e46f0 reads entries byte-wise via CxFile
  │      wrappers 0x704e0610 seek / 0x704e08d0 read; vtable 0x7072710c)
  │    → FUN_702e5fc0 (VALIDATION, sets +0x62):
  │        NewSubfileType LONG/1; Width/Height LONG|SHORT nonzero;
  │        BitsPerSample SHORT cnt3 equal; Compression ∈ {1,7}  ← NOT SGILOG!
  │        Photometric SHORT/1; StripOffsets type 3|4; SPP ∈ {1,3,4};
  │        RowsPerStrip (or offsets cnt 1); StripByteCounts cnt == offsets cnt;
  │        ResolutionUnit ∈{1,2,3} if present; SubIFDs LONG if present.
  │        photo/spp/bps → pixfmt code at +0x7c (photo2+spp3+bps16 → 1)
  ├─ tag 0xC621 (UniqueCameraModel) present → [+0x4f4]=1 → DNG/3FR reader path
  │    FUN_70536b80 + FUN_705373f0 (reads Exif/DNG tags; gate):
  │      Case A (SubIFDs tag): main.NST&1==1, sub.NST&1==0,
  │                            photometric(sub) ∈ {32803,0,1,2},
  │                            photometric(main)==2, bps(main) ∈ {8,16}
  │      Case B (no SubIFDs, chained next-IFD at [+0x10]): same polarity checks
  │        with IFD1 as "sub". Case B verified reachable & passing (bp 0x70537548).
  │      NOTE: first ctor call per file fails (source factory race?), second succeeds.
  └─ without C621: no pixel path → doc opens with ZERO frames → Output Size
     -100000.00 cm → "zoom factor must be between 1 and 0 %" error.
```

## Empirical results

- **synth2-style (RGB16 uncomp, private tags, NO C621)**: lists in Thumbnails,
  opens (title set), Save dialog works via WM_COMMAND 0x80bf → but 0 frames →
  saves 118×118 all-0xFFFC white (default 60×60mm @50ppi canvas).
- **C621 files (small4/rgb16b/inv3f)**: NOT listed in Thumbnails (first ctor
  fails), but **command-line open (`wine FlexColor.exe C:\...\file.fff`)
  RENDERS the image** (real Output Size 26.01cm for 3000px@~293ppi, visible
  pixels). Save is disabled on that doc ([mainwnd+0x4ec]==0 gate in
  FUN_700c1260; UI-update FUN_700c12c0).
- Batch Scan window (0x80dc → hwnd #32770 "Batch Scan", Add=57602, Scan=407):
  Add queues the currently-loaded image (Save As dialog = output name!);
  Scan → "Scanner not found" modal. Dead without hardware.
- Import window (0x811b, "Import - J:\") = Ixpress camera-back browser;
  did not list our files (search box works but 0 images).

## Key addresses
- Save cmd handler 0x700c1260, UI 0x700c12c0 (msg map 0x706f96c0)
- Output-size fn 0x70304c06 (frames array [ecx+0x40]/[ecx+0x44], stride 0x34;
  empty → -100000.0 both dims; constant at 0x70733ad0)
- Doc loader FUN_7039e860 (frame loop; open via FUN_703c96a0→FUN_703ca100)
- Tag store: getters FUN_702e3b00/3c80/3d10; CTag list at ctx+0x20..0x30
- CRawImageFile ctor 0x7033b8a0; DNG reader 0x705373f0 (fail exits
  0x70537511/0x705374ee, success 0x70537548); ctor fail site 0x7033bc87.

## Tooling (this session)
- PyGhidra works: `/Users/rohan/.pyenv/versions/3.12.7/bin/python -m pyghidra.ghidra_launch --install /opt/homebrew/opt/ghidra/libexec ghidra.app.util.headless.AnalyzeHeadless <proj> FCProj -process FlexColor.dll -noanalysis -readOnly -scriptPath fcre -postScript deep.py <vas...> out.txt`
  (.java scripts HANG in this Ghidra install — use .py only. deep.py does
  byte-level xref scan on the raw DLL + decompile.)
- Full auto-analysis of FlexColor.dll now COMPLETE in gproj/FCProj (was 19 funcs before!).
- wine relay filtering: HKCU\Software\Wine\Debug\RelayInclude (currently set to
  kernel32 file APIs). WINEDEBUG=+relay + filtered = readable I/O traces.
- winedbg fifo pattern works: mkfifo, `timeout N wine winedbg "C:\FlexColor\FlexColor.exe" < fifo`,
  writer: `set $CanDeferOnBPByAddr = 1` → `break *0x...` → `cont` → (sleep) →
  `stepi`/`info regs` → `kill` `quit`. NOTE: bp hit freezes ALL threads — must
  send `cont` to proceed. Each fifo writer open is single-shot.
- New helpers in drive_c: topwin.exe (top-level windows), menustate.exe (cross-
  process menus DON'T work in wine), combodump.exe (CB_GETLBTEXT works),
  navcombo.exe (dropdownlist combos can't be typed into).

## Repo fixes (uncommitted in flexcolor-tool-upstream)
- threef.py: _TAG_SIZE missing "II" (RATIONAL) — crashed on any file with
  XResolution; _read_value now unpacks RATIONALs.
- test_threef.py: `tmp` fixture → `tmp_path` (4 tests were erroring). 7/7 pass.

## Next moves
1. Why first ctor fails for C621 files: bp 0x70537433 (`cmp [ebx],0`) — check
   if source factory (**(*DAT_70a3beac+4))() returns 0 on first call. If yes,
   find what initializes DAT_70a3beac and pre-warm it.
2. OR find what sets mainwnd+0x4ec after a proper doc open, and replicate post-cmdline.
3. OR build a true Ixpress-layout file for the Import browser (Exp. DNG path).
4. Generator for valid files: fc9/make_inv3f.py (IFD0 preview NST=1 + SubIFDs →
   IFD1 full NST=0) and make_rgb16_fff.py / make_small4.py (flat + C621).
5. The oracle render pipeline WORKS (cmdline). Only the SAVE bridge is missing.

## UPDATE: post-drop listing WORKS; doc-open crashes (deterministic)
- Startup-scan ctor fails (factory race) → C621 files unlisted at launch.
- Dropping the file AFTER full startup (dismiss the "bomblog notification"
  modal first if present!) → rescan ctor SUCCEEDS → Images: 1 → listed!
- Dbl-click open → DETERMINISTIC crash: page fault at 0x7024D4EA
  (`mov eax,[eax+0x30]`, EAX=0) inside FUN_7024d270 (doc frame setup):
  `if ([0x74obj+0x18] == 1.4013e-45)  param[0x67c] = [[0x74obj+0x20]+0x30]`
  — [0x74obj+0x20] (the 0x1e4 CRawCaptureInfo) is NULL at open time.
- Crash logged by FlexColor's own Bugslayer → "bomblog notification" dialog +
  fcbomblog.txt at C:\users\rohan\AppData\Roaming\FlexColor\FCLogs\.
  Confirmed: EXCEPTION_ACCESS_VIOLATION 0107:7024D4EA EAX=0 EBX=72C29950.
- Analysis: ctor creates 0x74 ([+0x4f8]) + 0x1e4 ([0x74obj+0x20]) only after
  FUN_705373f0 success. Browser-scan ctor succeeds; doc-open re-runs ctor
  (or reuses) and the DNG reader fails then → +0x20 stays NULL → crash.
  The doc-open DNG-reader call fails systematically while the scan call passes.
- Debugging aids: winedbg fifo pattern works but bp hits freeze ALL threads —
  must interleave `cont`. Multi-breakpoint runs need careful scheduling.
- NEXT concrete steps:
  a) bp 0x70537433/0x7053748c during the OPEN (not scan) to see which check
     fails; compare the source object ([0x454] factory result) between scan
     and open calls.
  b) Try rgb16b (3000x2000) in the drop-dance — maybe size-dependent.
  c) Try C621 = "Ixpress 528C"/DMR strings — different model paths.
  d) If open succeeds even once: post WM_COMMAND 0x80bf → Save dialog →
     settext + BM_CLICK → oracle TIFF. The whole save flow is proven.


## UPDATE 2 (doc-open crash ROOT CAUSE CHAIN — solved analytically)
Repo committed: defb3f8 (threef RATIONAL fix + test fixtures).

The doc-open crash is NOT the DNG reader checks. Nop'ing ALL FUN_705373f0
fail-jumps → identical crash. Real chain:

1. Dbl-click → doc-open creates a FRESH CRawImageFile → ctor → FUN_7033cfa0
   → source factory = app-singleton (DAT_70a3beac, 0x448 obj, vtable 0x7072c268)
   slot[1] = FUN_7044bc10.
2. FUN_7044bc10: if flag≠0 → FUN_70275140 (reads a NAME global) → CString →
   FUN_704234c0(name,0) = **_waccess(name,0)** — if it fails → factory returns
   NULL. At doc-open time _waccess FAILS (name global stale/empty — possibly
   TLS: the open runs on a worker thread; scan thread sets the name per file).
3. NULL source → FUN_702e2750(0,...) skips parse → empty tag store → C621
   "not found" → [0x4f4]=0 → ctor skips the whole 0x74/0x1e4 creation.
4. Doc frame setup FUN_7024d270: [obj+0x4f8]==0 → FUN_7033d7e0() creates a
   BARE 0x74 (no CRawCaptureInfo at +0x20, dword +0x18 = 1) → the
   `if (fVar3 == 1.4013e-45)` branch derefs [0x74obj+0x20] → NULL →
   page fault 0x7024D4EA. (fVar3==1.4013e-45 ⇔ dword 1 — always true for a
   fresh bare 0x74.)

Patch experiments:
- Nop factory result-check (0x7044bcaa test bl,bl; je) → source created anyway
  → "Error!" MessageBox storms (source's own open fails on the bad name) —
  CONFIRMS the name is bad at doc-open.
- Nop'ing the slot-0x34 init-check + falling into the release block → crash
  writing 0x7072710D (don't nop that jne; if needed use EB+jmp over release).
- DLL backups: FlexColor.dll.orig in DLLS/. Current DLL = .orig (clean).

Next attacks:
a) Verify the name-global theory: dump the name string inside FUN_7044bc10
   during scan vs open (int3-trampoline or winedbg with correct timing).
   If TLS: find the global's address (FUN_70275140 → [ebx+0x210] chain) and
   pre-set it, or find the doc-open's own filename and who should set it.
b) Alternatively patch FUN_7044bc10 to take the name from the doc-open's
   known-good path (e.g. reuse the name the browser used — find that global).
c) Or skip the factory: patch FUN_7033cfa0 to build the source directly from
   the CRawImageFile's own path member (CFileSpec at [obj+0x24 area] — the
   object KNOWS its file!).

## UPDATE 3 (factory name mechanics — patch experiments)
- FUN_7044bc10 (factory) flag path: `cmp byte [esp+0x454],0; je skip` — the
  flag is UNINITIALIZED stack garbage from the caller. bp evidence: at scan
  the flag≠0 (check runs, name filled, _waccess OK); at doc-open flag==0
  (bp at 0x7044bc86 NOT hit!) → source created with UNINITIALIZED CString
  [esp+0x3c] → source broken → NULL → bare 0x74 → crash.
- Forcing the name-fill always (nop cmp+je) → startup crash inside
  FUN_704234c0's CString copy (garbage CString) — the name source itself is
  invalid in some contexts. Backtrace showed the startup call comes from
  FlexColor.exe → 0x700a496b → 0x700b0442 → 0x704496e7 → FUN_704234c0.
- Hardcoding the name (code cave 0x706b2525 = L"C:\4.fff", push imm32 over
  lea+push at 0x7044bcde) → breaks the app's OTHER factory uses (settings/
  profiles) → Error! storm → crash. The factory is shared; can't hardcode.
- FUN_704234c0 = just _waccess(name,0). No sharing issues — the NAME itself
  is the problem.
- CONCLUSION: the factory name must come from the caller's context object
  (FUN_70275140 reads it via esi-obj). The correct fix is to make the
  doc-open's CRawImageFile ctor receive/derive the real path — e.g. patch
  FUN_7033cfa0 to build the source from the CRawImageFile's own CFileSpec
  member instead of the app-factory, OR find where the browser scan sets the
  name context and replicate before the doc-open ctor.
- FlexColor.dll restored to pristine (.orig copy kept).

## UPDATE 4 (final: wrapper experiment + exhaustion of patch angles)
- Built a code-cave wrapper (cave 0x706b2525) replacing FUN_7033cfa0's factory
  call: try real factory → on NULL, build CHandleStreamPC via
  new(0x448)+FUN_704e1270+slot-0x34 check with hardcoded L"C:\4.fff".
  Two assembler offset bugs found+fixed (jne/je rel8s). Wrapper verified by
  disassembly.
- RESULT: app gets FURTHER (different crash: NULL function-pointer call,
  thread 0114 = doc-open worker) but still dies.
- ROOT BLOCKER discovered: FUN_704e1270 (CHandleStreamPC ctor) IGNORES its
  name argument (149-byte prologue never reads [esp+0x14]). The stream's file
  comes from FUN_704e0f00 which reads the SAME app name-context global as the
  factory's _waccess check. So a "fallback source with hardcoded name" is
  impossible — the name ALWAYS comes from the app context, which is
  garbage/empty in the doc-open path (stack-luck at scan time).
- Fast-open timing (dbl-click ≤2s after listing) also crashed — the browser's
  stack context doesn't survive to the open.
- Import-table identification of FUN_70275140's name-read import hit parsing
  issues (delay-bound imports); abandoned as side-quest.
- FlexColor.dll restored pristine; FlexColor.dll.orig kept as backup.

## EXHAUSTED ANGLES (all empirically tested)
1. DNG-reader check nops — crash is upstream. ✗
2. Factory result-check nop — Error storms. ✗
3. Factory init-check nop — falls into release, vtable crash. ✗
4. Name-fill always — startup CString crash. ✗
5. Hardcoded name push at factory — breaks all factory users. ✗
6. Cave wrapper + fallback source — source ignores name; NULL-call crash. ✗
7. Fast-open timing — no effect. ✗

## REMAINING VIABLE PATHS (for next session)
A. IN-PROCESS instrumentation: inject a DLL (FlexColor loads Plugins\*.dll?
   or hook via import-table patch of FlexColor.exe's LoadLibrary) that sets
   the app name-context global to the target file before the doc-open ctor.
   Need: identify the name-context global address (single winedbg session:
   bp FUN_70275140, dump ecx/esi during a WORKING scan — the object pointer
   and its name buffer address ARE the global).
B. Screen-oracle fallback: cmdline open WORKS and renders. Screenshot the
   render at 100% zoom → 8-bit RGB of FlexColor's output → validate the
   Python pipeline's tone/color mapping within tolerance. Not 16-bit-exact
   but a usable pipeline diff.
C. Real Ixpress .3fr sample (the Import browser path is self-contained).

## UPDATE 5 (screen-oracle attempt + session close)
- Screen-oracle plan (cmdline render → screenshot at 1:1) blocked by: the
  bomblog modal interrupts startup → the decode thread dies → the doc loads
  (26.01cm/27MB metadata OK) but the canvas never paints the image (uniform
  gray). Deleting fcbomblog.txt pre-launch + dismissing modals did not restore
  the render. The ONE successful render (first cmdline run) has not been
  reproduced since — the decode is timing/sequence sensitive.
- NEXT: relaunch cleanly (no crash log present, no modals) and capture fast;
  or find the decode-thread trigger (maybe a WM_TIMER or the idle-time paint).
- All state clean: FlexColor.dll pristine, repo committed at defb3f8.

## UPDATE 6 (BREAKTHROUGH: render displayed!)
- The gray-canvas mystery SOLVED: the cmdline image display routes through the
  OVERLAY import path (CxImage decode), which REJECTS .fff ("The overlay file
  extension is not supported") — the modal my dismiss loops kept killing was
  THIS dialog, and the gray canvas = image never loaded. The 26.01cm metadata
  comes from the 3F session parse (which works); only the DISPLAY failed.
- FIX: rename the file to .tif → overlay path accepts it → CxImageTIF decodes
  our uncompressed RGB16 → **the image RENDERS in FlexColor's canvas**.
  Captured: fc9/so_tif.png, so_50.png, so_mag.png, so_zoom.png (10% view zoom,
  moire from downsampling; the gradient structure is clearly visible).
- The first "successful render" earlier was the same path (that run the error
  dialog must have been dismissed before the capture).
- NOTE: this display = CxImage decode + screen draw, NOT the film pipeline
  (no curves/ICC). Still a genuine FlexColor artifact for pipeline validation.
- View zoom stuck at 10%: the zoom edit box doesn't take synthetic keyboard
  input; magnifier button doesn't step. Next: find the view-zoom command ID
  (View menu / WM_COMMAND) or send WM_HSCROLL to the zoom control.
- The app is STILL RUNNING with the image displayed (window 72487).

## UPDATE 7 (display route closed)
- Block-mean analysis of the displayed .tif canvas: FLAT ~110 all channels —
  the "moire pattern" is the transparency CHECKERBOARD, not our gradient.
  The overlay/CxImage decode produces an EMPTY image (silently). The earlier
  "successful render" moire was likely uninitialized memory, not our pixels.
- The cmdline display route is CLOSED for oracle purposes.
- Panel edits are empty placeholders (values custom-drawn); zoom UI cannot be
  driven programmatically; View menu inaccessible cross-process.

## SESSION END STATE
- Repo: defb3f8 committed (threef RATIONAL fix + test repairs). Clean.
- FlexColor.dll pristine (.orig backup in DLLS/).
- App killed. All artifacts in fc9/ (findings, generators, captures, patches).
- The complete reader/open/display RE is in this file. The doc-open crash
  root cause + 8 exhausted patch angles documented (UPDATE 3-4).
- Remaining paths: (A) in-process DLL injection to set the app name-context,
  (B) real Ixpress hardware sample, (C) full emulation of CTaskServerSaveFrom3f
  from the decompiled engine code (the research/ dir has the decompile
  infrastructure for this — gh_batch/gh_negcurve style extraction).

## UPDATE 8 (CORRECTION + working wrapper — reviewer's finding confirmed)
RETRACTION of UPDATE 6's "injection required by construction": FUN_704e1270
DOES use arg2 — 0x704e12e6: mov ecx,[esp+0x1c] (arg2) → FUN_704e0f00(thiscall,
this=arg2, stack=stream-obj) → 0x70011970 builds the stream's CFileSpec from
arg2. The earlier wrapper passed wchar_t* where a CString*/CFileSpec* was
expected → that negative experiment was INVALID.

DECISIVE DUMP (winedbg bp 0x704e0f53 during a working scan): arg2 (edi) =
0x22f0a0 = a stack CFileSpec: [+0]=0x706e3d78 (CFileSpec vtable), [+4..0xc]=0,
[+0x10]="messages.xml" (ANSI). So arg2 is a CFileSpec* whose +0x10 holds the
ANSI path. FUN_70274c70(eax=dest, ecx=ansi_path, stack 0,0) constructs exactly
this layout (vtable 0x706e3d78, path byte-copied to +0x10, +8=word 0, +0xc=dword 0).

WORKING WRAPPER (current FlexColor.dll, cave 0x706b2525, 96 bytes):
  push ebp/mov ebp,esp/sub esp,0x448
  push 0/push 0/lea eax,[ebp-0x448]/mov ecx,"C:\4.fff"/call FUN_70274c70
  push 0x448/call new/add esp,4/test eax/je fail
  mov edx,eax/lea ecx,[ebp-0x448]/push ecx/push edx/call FUN_704e1270
  test eax/je fail / mov esp,ebp/pop ebp/ret ; fail: same + xor eax,eax
  (NO factory call — it crashes on the garbage context CString at doc-open;
   its ret 0x424 contract is also why the old wrapper's esp exploded.)
  Patched call site: FUN_7033cfa0 0x7033d023 → cave. DNG-reader nops kept.
VERIFIED: FUN_704e1270 returns successfully 3× in one run (bp 0x704e12f0,
EAX=source obj each time). Sources ARE constructed now.

REMAINING (next session): the browser still shows 0 images and the app dies
silently AFTER the constructions — downstream of FUN_704e1270 (listing logic
or the DNG-reader path). Next: bp FUN_705373f0 / the listing check to find
which gate fails with the wrapper-built source; also confirm whether the
silent exit is the known flake.
NOTE: rel32 fixups for ABSOLUTE targets need rel = tgt-(W+pos+4); label
targets are code-relative and cancel the base — mixing them caused 2 wasted
runs (assembler now does both correctly).
