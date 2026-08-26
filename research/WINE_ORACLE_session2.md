# WINE ORACLE — session 2 continuation notes (ox-alpha, 2026-08-25)

Continuation of fc9/SESSION_FINDINGS.md UPDATE 8. Scratch dir: fc9/ (temp — copy
anything you need). Wine prefix: fcre/wineprefix. Repo: defb3f8, clean.

## What happened this session

1. **Concurrent-agent collision**: a Codex CLI session (`codex --dangerously-
   bypass...` on ttys008, worktree flexcolor-tool-public/hagfish) was working the
   SAME prefix concurrently. User authorized killing it; its process tree was
   killed (~10:25). Its artifacts remain in fc9/ and are ADOPTED here.

2. **UPDATE 8's deployed cave was byte-corrupted** (root cause of "sources ARE
   constructed now" confusion):
   - `mov edx,eax` + `lea ecx,[ebp-0x448]` arg-setup bytes were missing/garbled.
   - Success path fell into `add [eax],al` (heap corruption) then `xor eax,eax`
     → wrapper ALWAYS returned NULL despite internal constructions succeeding.
   - Codex's repatch_wrapper.py replaces it with an ABI-correct version:
     consumes the caller's BY-VALUE 0x424-byte CFileSpec at [ebp+8] (works for
     any file, no hardcoded path), validates via source->vtable[0x34](),
     `ret 0x424`. Plus a RESET GUARD shim (cave 0x706b2580 hooked over call
     0x7033C634→FUN_7033D7E0): refuses to replace a live capture object
     ([obj+0x4f4]==1 && [obj+0x4f8]!=0 && [[obj+0x4f8]+0x20]!=0 → return al=1)
     — neutralizes the 0x7024D4EA bare-0x74 doc-open crash chain. ABI verified:
     FUN_7033D7E0 ends in single `ret 4`; result unused at that call site.

3. **FUN_704e1270 ground truth** (disasm): arg1=obj gets fields written
   ([+4,+5,+0x10w,+0x14,+0x420,+0x424,+0x428]), FUN_704e09c0 called, then
   `mov ecx,[esp+0x1c]`(=&spec); push esi; call FUN_704e0f00(this=ecx=&spec? no —
   thiscall ecx=&spec, stack=esi); `mov eax,esi`; SEH teardown; **ret 8**
   (stdcall, returns obj=arg1). 5 prologue pushes ⇒ [esp+0x18]=arg1, [esp+0x1c]=arg2.

4. **mfc90u.dll load failure invalidated every boot between ~10:24–11:15**
   (including my first "pristine vs wrapped" A/B — both were headless EXE-only).
   Chain: FlexColor.dll's embedded manifest requests Microsoft.VC90.MFC
   9.0.21022.8; winsxs has the assembly FOLDER but wine's manifest glob failed;
   without assembly binding, mfc90u resolution falls to plain search path which
   NEVER includes DLLS\ (probed: appdir, system32, syswow64, system, windows…).
   Why good boots worked: actctx policy redirect (21022.8→30729.1) binds the
   assembly and loads mfc90u straight from winsxs. My DLL-overrides experiment
   (mfc90u=native) made it WORSE (bypasses assembly binding). Current state:
   fabricated `winsxs/manifests/x86_microsoft.vc90.mfc_..._9.0.21022.8....manifest`
   (copy of 30729 one with version sed'd) AND emptied FlexColor.dll's RT_MANIFEST
   resource (res id #2, 850 bytes → empty <assembly/>, same length). Boots now
   load the DLL reliably-ish. NOTE: repatch_wrapper.py rebuilds from .orig, i.e.
   RESTORES the original manifest — if load failures return, re-empty the
   manifest (see fc9/strip_manifest.py-style code in transcript) or keep the
   fabricated winsxs manifest in place.

5. **Silent-exit root cause partially identified**: relay trace of a dying run:
   app's own thread does InterlockedDecrement(0x424000)→hits 0 → CRT/MFC teardown
   → `NtTerminateProcess(self, 0)` (line 1731251 in fc_relaydie.log) → THEN
   services.exe tears down (prefix shutdown fallout; svcctl RPC stop + mscoree
   probe + ExitProcess are all AFTERMATH, not cause). The self-exit is
   INTERMITTENT even with DLL loaded (died at ~35s/80s/~65s; survived other runs
   incl. 120s+). Not yet attributed — suspect a startup component losing a race
   (RPC service layer? Bugslayer?). winedbg/+exception presence seems to shift
   timing (heisenbug).

6. **Scan-path reframe**: browser listing does NOT run CRawImageFile ctor→parse
   per candidate. Instrumented boots show ctor parse path (FUN_7033cfa0 entry bp)
   NOT hit during startup scan while Images:0; mksource-ret hits were THE
   FACTORY's own calls (FUN_704e1270 has exactly ONE direct caller: 0x7044bce4 =
   inside factory FUN_7044bc10!). FUN_7033cfa0 is a generic helper with ~50
   callers. Listing gate is elsewhere (thumbnail extraction?), doc-open/drop
   rescan DOES drive the ctor+parse path (previous session's drop-dance evidence).

## Current instrumented state
- DLL: wrapper + reset guard installed (repatch_wrapper.py, assert-verified).
- Boot: `cd drive_c/FlexColor && wine FlexColor.exe [C:\4.fff]`.
- Drivers: fc9/run_dbg.py (bps+autocont), run_drop.py (auto WM_DROPFILES via
  drive_c/dropfile.exe onto Thumbnails hwnd), run_probe2.py (post-parse probes).
- Key bps: 0x7033CFA0 parse-entry · 0x7033D023 patched factory call-site ·
  0x704E12F0 mksource near-ret · 0x705373F0 dng-entry · 0x705374EE/511 fail ·
  0x70537548 ok · 0x7033BC87 ctor-failsite · 0x7033BB5A post-parse ·
  0x7033BBC6 C621 lookup · 0x7033BB4C ctor→parse call.
- Ctor flow decoded: ctor 0x7033B8A0 → (path via 0x7033BB19) copies spec esi→
  stack, edi=1, call FUN_7033CFA0(obj,1) → afterwards reads tag store [ebp+
  0x458]; NULL store ⇒ C621 lookup skipped entirely (0x7033BBC2 cmp/je).
  Parse stores source→[esi+0x454], store→[esi+0x458].

## GAP CLOSED (same session, later): the "self-exit"
- NOT app logic and NOT patch-related: pristine died 3/3 in the first A/B
  (trials.py), wrapped died 2/3 with the DLL often not even loaded.
- Two stacked environmental causes:
  1. **Flaky mfc90u resolution** — SxS assembly binding is unreliable
     run-to-run; when it fails, the plain search path never sees DLLS\.
     FIX (deterministic): copied mfc90u/mfc90/mfcm90*/msvcr90/msvcp90/msvcm90
     into drive_c/windows/syswow64\ — the always-probed fallback. Since then:
     dll_load_fail = 0 across all boots.
  2. **Stale wine infrastructure** — leftover services.exe/winedevice/plugplay/
     explorer from prior boots corrupt subsequent sessions (zombie pileups of
     10+ winedevice.exe were found). FIX: full-kill between boots (see
     full_kill() in fc9 scripts: FlexColor, HasDeviceLink, winedevice,
     services.exe, plugplay, rpcss, explorer.exe, wineserver).
- With both fixes: **6/6 boots stable ≥95s**, final re-check alive at 75s with
  UI. The relay-traced NtTerminateProcess(self,0) deaths were real but are
  fully explained by broken loads + infra collisions; no app-level quit logic
  needs patching.
- winedbg limitations discovered: no symbol breakpoints (`break user32.X` ⇒
  syntax error), no `x` examine command; only `break *ADDR`, `info regs`,
  `print *(int*)ADDR`, `bt`. Commands sent while running are queued until a
  stop occurs. Attach-by-macOS-pid fails (error 87) — launch-under-debug only.

## Still open (next session)
a) Listing gate: boot-time parse cycles DO run sometimes (4× parse-entry →
   wrapper-callsite → cave mksource in dbgD2.log) yet Images stays 0 and
   dng-entry never fires; other boots run ZERO parses. Per-parse file identity
   unconfirmed (winedbg memory reads are dword-at-a-time via print; script
   ready in transcript). Startup behavior is nondeterministic across boots.
b) WM_DROPFILES via drive_c/dropfile.exe posts OK but triggers NO ctor path —
   instrument or target hwnd wrong; previous session's successful drop-dance
   may have used a different mechanism.
c) Once listing works: doc-open (reset guard should hold) → Save 0x80bf flow.

## Next steps
a) Attribute & neutralize the intermittent self-exit (bp 0x408532 caller region;
   find what object hits refcount 0; consider patching the ExitProcess branch).
b) Once a boot stays alive: drop-dance small4.fff onto Thumbnails (visible!),
   watch parse-entry/mksource/dng-entry sequence → confirm wrapper-built source
   parses REAL file → Images count > 0.
c) Then doc-open + reset-guard should prevent 0x7024D4EA → attempt Save flow
   WM_COMMAND 0x80bf (dialog automation proven in previous session).
d) Ghidra FCProj.gpr marker file was lost (temp cleanup) — .rep contents exist
   but headless needs fresh import+analysis (~15 min) if decompilation needed.

## ADDENDUM (same day, "close the gap" round 2)
- **Wrapper validated end-to-end**: instrumented chain (chain_probe.py) shows
  callsite -> post-parse -> c621-lookup -> c621-FOUND(0x7033BBD5) ->
  dng-entry(0x705373F0) -> internal OK label(0x70537548). Cave-built sources
  parse the REAL candidate file (relay: FlexColor opens
  Scratchpad\small4.fff 2x during boot).
- **New gate found**: FUN_705373f0 returns AL=0 despite passing its main
  validation (0x70537548 is a mid-function label, NOT the exit). Ctor takes
  `je 0x7033BE7E` at 0x7033BC87 => capture object never built => no listing.
  FIX APPLIED: repatch_wrapper.py now also nops that je (6 bytes @0x7033BC87).
- vtable semantics confirmed statically: source obj [0]=vt 0x7072710C;
  vt[0x34]=IsOpen() (`cmp [ecx+0x440],-1; setne al`), vt[0x30]=closer.
  Codex's cave validation was semantically correct.
- winedbg wins discovered: `print *(int*)$esp` works and prints HEX
  (`0x701a5490`); decimal-only regexes silently miss it. Attach-by-pid fails
  (error 87) - only launch-under-debug works.
- Live ctor caller during scan: ret 0x701A5490 => call site 0x701A548B inside
  big UI-update function starting 0x701A5090 (browser panel class).
- REMAINING for oracle: (1) boot-to-boot nondeterminism - some boots run zero
  scan parses; find the trigger (folder rescan condition / race with init);
  (2) even with ctor-fail nopped, Images stays 0 - inspect post-ctor checks in
  the 0x701A548B caller (thumbnail extraction? second validation?); (3) then
  browser-open -> Save flow (0x80bf known; menu bar introspection still broken:
  GetMenu cross-process returns stale HMENU, menustate shows count=-1).
- Mission attempt artifacts: fc9/mission.py (cmdline-open -> 0x80bf -> dialog
  drive) works mechanically but Save cmd is inert until frames exist.

## SESSION 3 ADDENDUM (opencode continuation)
### B1 SOLVED
- Boot parses are deterministic (4/boot); "nondeterminism" was instrumentation timing.
- small4.fff boot opens = MRU validation/parse (Recent File List File1), NOT folder scan.
- Browser never enumerates folders (no FindFirstFileW wildcard on Scratchpad, ever).
- settext into Thumbnails path-edit id=1012 (+EN_CHANGE) triggers re-parse of current file;
  RETURN adds nothing structural. Images stays 0 regardless => B2 is upstream of parse.
### LISTING CHAIN DECODED (browser route)
- Scan fn 0x701A5090; ctor callsite 0x701A548B; post-ctor gates:
  GATE1 0x7033C5C0 = lazy capture-getter (returns [obj+0x4F8]; ctor always creates it
  after our dng-je nop) -> passes.
  thumb build new(0xCC)->0x705364C0(vt 0x7071CA44) -> init 0x70536340:
    requires [app+0xBED]==0, 0x7031E290([capclone+0x20]) i.e. [sub+0x48]==2,
    then [thumb+0x29]=AL of 0x70544E10(stats).
  add-to-list only if [thumb+0x29]!=0 -> call 0x701A4FB0(1,ebx); else funnel
    0x701A552E NOTADDED (observed once per boot, deterministic).
- FORCE_THUMB=1 env in repatch_wrapper.py flips fail-store c6462900->01 @0x705363C3;
  did NOT yield Images>0 => browser add path gated deeper (likely needs active scan
  session/device; minilab model: thumbnails come from scans, not folders).
- Images count updater fn 0x704513D0 renders [[browser+0xEC8]+0x20]; whole updater
  no-ops when [browser+0xEC8]==NULL.
### DOC-OPEN ROUTE (new main line)
- cmdline argv IGNORED as document: single CreateFileW by shell/icon probe
  (ret=7af979b1 kernelbase, NO ReadFile even when filtered), zero mksource.
  Doc frame id=0xff00 exists always (default empty MDI child).
- Doc-open loader fn @0x70247F40: caches CRawImageFile at [doc+0xC] via 0x7039B940;
  gate FUN_7033E700(img): ensure-parsed(store==NULL -> parse(obj,1)), requires
  store non-null AND byte[store+0x62]!=0 AND tag C621 present (B4C1/C51A shortcuts);
  then parse-helper 0x7033CFA0(obj,flag) -- NOTE alt ABI (obj,flag) vs byval-spec!
- .fff/.3fr assoc = fc3ffile, icon-only, NO shell\open command/DDE.
- Shell-open broadcast key kShellOpenBroadcastMsgIDSectionKey=49244 in UserLinks.ini;
  ShellHandlers dir EMPTY (handler side absent); strings have NO code xrefs (table-driven).
- File>Open UI: menus are owner-drawn (no Win32 menu; GetMenu broken cross-process),
  posted WM_COMMAND 0xE101 ineffective; posted Ctrl+O accel sequence does not fire.
### INFRA NOTES
- mingw-w64 (i686-w64-mingw32-gcc) builds helpers; winegcc unavailable.
- New helper shellmsg.exe (atom/copydata/plain posting).
- RelayInclude value syntax: semicolon-separated module.function list works;
  commas silently disable filtering! Set ONCE outside runs; 'wine reg' hangs
  intermittently on fresh wineserver (avoid per-run reg writes; full_kill AFTER reg ops loses flush).
- Orphaned wine procs survive timed-out python drivers -> poison later boots
  ("DIED" cluster). After any timeout: kill ALL wine procs incl stray pythons.
- winedbg under current patches: single-stop mystery persists (upstream bps skipped,
  only late bp fires); Thumbnails window often absent under debugger. Prefer relay+outcome probes.
- FORCE_THUMB left crashes risk; base state = wrapper+guard+dng-nop ONLY (reverted).
### NEXT
1. Locate CDocTemplate/OpenDocumentFile for fc3ffile docs (MFC90u) and force-call it
   with our path via a patch cave triggered by a posted benign message.
2. Alternatively find what UI action maps to doc-open (owner-drawn menu table walk:
   find WM_COMMAND handler dispatch of CWinApp::OnFileOpen in exe/dll) and post that ID
   to the RIGHT window (maybe MDI frame vs app window differs).
3. If doc opens: Save via 0x80bf should light up (gates need frames).

## SESSION 3 FINAL (late findings — the automation surface)
### FCRP SERVER (best lead for scripted oracle)
- 'FlexColor Server Consol' (#32770) = real TCP server UI: '&Start Server'(id=1000),
  Port Edit(id=1008, empty by default), Users ListBox(1003)+count, Disconnect buttons,
  Auto start checkbox, log file FCRPServerLog.txt.
- Classes: CFCRPServer<CMFCSocketServer>, CFCRPConnection, CFCRPServerDlg,
  CNDKClientSocket/CNDKServerSocket (NDK socket lib!), CMFCSocketServer.
- TASK SYSTEM built on it: CTaskServerSaveFrom3f / CTaskServerSaveFrom3fPC /
  CTaskContextSaveFrom3f / CExportJob / CSaveThumbnails / CSaveBatchComboBox /
  CTaskManagerPC::LaunchTask + "1.CTask::Run: MADED ACTIVE pTask:%x taskID:%u name:%s".
- 3f* job-parameter keys seen in .rdata: 3fJobName 3fJobFolder 3fFileName 3fFormatWidth
  3fFormatHeight 3fOutputPPI 3fDPIResize 3fBleed 3fMaxSize 3fUseFormat 3fUseJobFolder
  3fSaveFinal 3fScan40 3fBleed -> the SaveFrom3f batch job spec.
=> NEXT SESSION PLAN (highest value):
   1. Static RE of CFCRPConnection::OnReceive/dispatch (vtable from RTMS '.?AV...' refs)
      to recover the wire protocol (NDK framing).
   2. Start Server needs port set first (Port edit was EMPTY): settext id=1008 e.g. 8100
      then click 1000; verify listener via lsof (filter wine pids only).
   3. Speak enough FCRP to enqueue CTaskServerSaveFrom3f for our synthetic .fff and
      collect rendered output. This bypasses ALL UI gates (browser/doc/save dialogs).
### Batch Scan window (secondary)
- hwnd title 'Batch Scan'; Add=0xE102(57602) [BM_CLICK did not open file dialog when
  children hidden], Scan=0x197(407), queue ListBox=1043, preset combo=1038,
  Load/Save/New=1040/1041/1042, Remove=57606 Update=57607 Preview=1044.
- Most children vis=0 until properly shown; msgtool2 show left them hidden — may need
  ShowWindow(SW_SHOW) on dialog AND page activation or preset loaded first.
### Misc
- exe has EMPTY resource tree (no menus/accels/dialogs at all) => fully custom UI;
  stop guessing WM_COMMAND IDs for File>Open.
- fc3ffile assoc has no shell\open verb; ShellHandlers dir empty; DebugDlg.dll is a
  debug-about helper (also contains UserLinks key strings but is NOT the broadcaster).
- New scripts: b20/b21 (enter-key test), b22-b28 (cmdline-open disproofs + LE tiff
  converter o5.3fr), b29 (posted accel), b30 (console dump), b31/b32 (batch scan),
  b33 (server start attempt). Helper: shellmsg.exe (+shellmsg.c, mingw-built).

## SESSION 4 (2026-08-25 night → 08-26): FCRP PROTOCOL CRACKED END-TO-END (transport→dispatch)
Massive session. The FCRP server is now fully scriptable at the transport level;
Logon/Ping/CameraSetup/etc. round-trip with real responses. Scan3f reaches the
app's event pipeline; final consumer delivery is the last wall.

### BRING-UP (solved for good)
- Server autostart: edit `C:\users\rohan\AppData\Roaming\FlexColor\UserLinks.ini`
  `[ServerStartup]` → `AutoStart=1` (+ `PortNo=6000`, optional `Log=1`,
  `ShowDetailed=1`). Boots straight to a listening server on :6000 — NO console
  UI needed (the Port Edit id=1008 rejects WM_SETTEXT *and* WM_CHAR; its EN_CHANGE
  handler reverts text; don't fight it).
- **fcbomblog.txt trap**: if
  `<prefix>/drive_c/users/rohan/AppData/Roaming/FlexColor/FCLogs/fcbomblog.txt`
  exists, every boot shows a modal "FlexColor bomblog notification" that BLOCKS
  init forever (no listener). DELETE IT before every boot. This caused ~2h of
  phantom "boot flakiness".
- Real boot race exists too: rare AV `mov ecx,[ecx+0xF0]` @0x7017C77B (ready-
  check called with garbage `this`) — Bugslayer catches it → writes bomblog →
  modal. With the file deleted each boot, retries succeed.
- ⚠️ DO NOT patch 0x7017C760 to `mov al,1;ret`: that fn gates the EVENT PUMP
  (`jne skip` at 0x70177eb8/ed8); forcing TRUE silently disables all event
  processing. (Cost: another hour.)
- ⚠️ wine reg add needs `/f` or it loops on "already exists?"; RelayInclude must
  use `kernelbase.CreateFileW` (not kernel32) on this wine.

### WIRE PROTOCOL (all verified live)
Transport framing = MFC CNDKMessage over TCP:
```
[i32 msgid][i32 count] then count elements:
  element := [u8 type] payload
    type 10 = MFC count-prefixed ANSI string ([u8 len][bytes])
    type 11 = buffer ([i32 len][bytes])          ← the one FCRP uses
    other  = raw 8 bytes (land at elemData+4/+8)
```
Server-side receive chain (bp-verified): accept → recv(5,MSG_PEEK) availability
check (fn 0x703e6860) → CNDKMessage::Serialize-load (0x703e3b80, load-end bp
0x703e3d46 fires) → queue → per-msg dispatch 0x703e5b90(mgr, item, &msg):
  - msgid -4/-3/-2 = NDK specials (-4 disconnect, -3 join/setuid via GetTickCount
    arithmetic, -2 misc) — NOT needed for FCRP!
  - else mgr->vt[3]. mgr runtime vtable = **0x707245b4** (NOT 0x7072459c whose
    slot[3]=empty ret — static analysis trap!). slot[3]=**0x703e7d50** = real
    OnMessage(userId, msg):
    * accepts ONLY msgid ∈ {1,2,3,4}; everything else SILENTLY ignored
      (ids ≤0 → error path 0x703e5c00: replies empty frame id=-5 + disconnect).
    * takes FIRST element, requires type==11(buffer):
        id 1/2 → buffer passed verbatim to processor
        id 3/4 → 13-byte envelope built from msg fields + buffer appended @+0xD
    * calls 0x703e79f0 → 0x703e77e0 → parser virtual → ParseHeader/factory/
      dispatch (see below). Use **msgid=1** for requests.
- Error replies: empty CNDK frame with id=-5 (0xFFFFFFFB), then disconnect.
- Responses come back as NDK frames msgid=**2**, count=1, type-11 buffer =
  response event bytes (header layout below; eventType@+14 distinguishes).

EVENT BUFFER (CEventHeader, ParseHeader 0x703d8d60 / BuildBuffer 0x703d8c50),
min size 0x13=19:
```
+0  u32 userId       +4  u32 numElems    +8  u8  dataType (use 0x0B)
+9  u32 eventSize    +13 u8 version(1)   +14 u8 eventType   ← THE command
+15 u32 token (BE)
then per-event payload
```
⚠️ pack carefully: our first attempts used `"<iBiBbb"` (dataType as i32!) → 16-byte
truncated header → "could'nt parse it!" in log. Correct: `struct.pack("<IIBIBB",...)`
(15 B) + `struct.pack(">I",tok)` = 19.

WIRE-TYPE MAP (empirically confirmed by responses; odd=request, even=response):
```
1 LogonReq→resp2   3 Logoff→4    5 SingleShot→6    7 GetCameraSetup→8
9 PutCameraSetup→10              11 MultiShot→12   13 MicroStep→14
15 Preview→16     17 Ping→18     19 **Scan3fRequest→20 eScan3fResponse**
24 Remote3FRMode echo           23/25 FlexColorLogon/Logoff
```
(the enum-string order in .rdata lists Progress before Scan3f but the LIVE
mapping is as above; wire 21 = something silent, do not use.)

WORKING EXCHANGE (python):
```python
hdr=lambda uid,n,dt,esize,ver,et,tok=0: struct.pack("<IIBIBB",uid,n,dt,esize,ver,et)+struct.pack(">I",tok)
ndk=lambda mid,buf: struct.pack("<ii",mid,1)+b"\x0b"+struct.pack("<I",len(buf))+buf
s.sendall(ndk(1,hdr(1,0,0x0B,6,1,1)))            # LogonRequest  -> LogonResponse OK
s.sendall(ndk(1,hdr(1,0,0x0B,6,1,17)))           # PingRequest   -> PingResponse OK
```
LogonResponse payload: [clientType u8?][u8 len]["FCRPFlexColor"] etc.; HEADINFO of
every parsed event lands in FCRPServerLog.txt (ShowDetailed=1) incl. field dumps
(ePutCameraSetupRequest prints Aperture/ShutterSpeed/ISO/ImageName/ImagePath/
DateTime — strings are BE-counted).

### SCAN3F STATUS
Scan3fRequest (wire 19) payload after 19-byte header (per daybreak static +
observed dumps): 3×BE u32 + 4×BE-counted strings (semantic names unknown;
guesses: jobname/src-path/out-dir/format). With readiness flags flipped (below),
the full app chain executes live (all bps verified in ONE run):
```
processor 0x703e79f0 → BRIDGE 0x703d2220 → factory/dispatch[18] 0x703d2680
  (RTTI-checked vs .?AVCEventScan3fRequest@@) → dlg slot23 0x704ead00
  → queues into dlg+0x6E8 list + PostMessage signal 0x703d33c0
  AND pump-push 0x7017cf90(event,userId,1)  [REPEATEDLY — retry loop]
```
BLOCKER: after pumppush, nothing consumes: no CTask::Run, no eScan3fResponse,
no files. slot23 gate `[ecx+0x668]!=0` was already satisfied (nonzero ptr).
Readiness globals 0x7099bd4d(b)/0x7099ac06(b)/0x7099b4a0(dword) gate receipt
itself: with them ZERO the clean DLL drops scan3f BEFORE the received-message
logger; set ANY to nonzero at runtime and the whole chain above lights up
(wine: `set *(int*)0x7099bd4d = 1`). They likely mean "FlexColor session/busy"
and are what the always-TRUE patch faked (which ALSO killed the pump via
0x70177eb8 jne — hence revert).
NEXT (ordered): (a) dump args at repeated PUMPPUSH stops — same event ptr
re-pushed = consumer-reject/retry loop; find reject branch near 0x70177e90/0x70177e...
pump threadproc registered at [obj+0x150]=0x70177e90 & [eax+0x30] (0x70176b70);
(b) check whether dlg+0x6E8 queue's PostMessage target fields (q+0x28 msg /
q+0x2c hwnd) are registered at runtime — defaults 0/-1 make the signal a no-op;
find intended window (Tasks window? 'Socket Notification Sink' Afx window seen
in enumwin!); (c) consider driving CTaskManagerPC::LaunchTask directly via cave
with a hand-built job spec once consumer understood.

### TOOLING NOTES
- winedbg: `print *(int*)0xADDR` works; output glued to prompt ("Wine-dbg>0x...")
  so capture by diffing lines, regex `0x[0-9a-f]+` (NOT {6,} — misses 0x1);
  `(unsigned int*)` cast unsupported; no `echo`; commands don't echo — diff-based
  capture only. Snapshot BEFORE sending cmd.
- python struct gotcha that cost an hour: "<iBiBbb" makes dataType 4 bytes.
- Scripts this session: fc9/b34–b83 series (bring-up, sweeps, bp drivers),
  re_fcrp.py/re_vft*.py/re_dis.py (static toolkit: RTTI→vtable→ILT resolve→
  disasm+xrefs), daybreak_findings.md (codex static report — note its
  "no bridge" conclusion predates discovery of runtime vtable 0x707245b4).
- DLL state: repatch_wrapper.py stack + NOTHING else. The experimental gate
  patch at 0x7017C760 was REVERTED (rebuild with repatch_wrapper.py to reproduce).

## SESSION 4 ADDENDUM B (night): Scan3f handler REACHED — response decoded
Breakthrough stack (each live-bp-verified):
```
wire19 frame → OnMessage 0x703e7d50 → processor 0x703e79f0 → BRIDGE 0x703d2220
→ factory 0x703d94d0 (ParseHeader→selector table 0x703d9b58[idx=eventType-1])
→ CEventScan3fRequest constructed → dispatch[18] 0x703d2680 (RTTI-checked)
→ dlg slot23 0x704ead00 → queues + pumppush 0x7017cf90
→ **54× eScan3fResponse logged, eErrorOK, FlexColorErrorCode=115**
```
KEY CORRECTIONS (daybreak2 report = research/daybreak2_findings.md):
- Repeated pumppush ≠ failure-enqueue: status 0x73 (=115 dec) means DEFER/retry;
  callback 0x70177E90 re-queues on 0x73 and returns 0 (don't free).
- Readiness globals 0x7099bd4d/0x7099ac06/0x7099b4a0 are RE-ENTRANCY/TEARDOWN/
  UI-BUSY guards: nonzero ⇒ DEFER (I had them backwards; flipping them ON causes
  the defer loop; they're zero normally).
- Real gate inside sync processor 0x70179590 AND predicate 0x7017c760:
  `[controller+0xF0]` (controller = *(dlg+0x6DC)) must be a live skinned-button
  control (CXPStyleButtonST vtable 0x70726D54); its method at vt+0x4B4 via thunk
  0x704a4b42 decides runnable. EnableWindow() on all 93 process windows did NOT
  satisfy it (owner-drawn control, no real hwnd state).
- Current DLL experiment: predicate 0x7017C760 patched to `xor eax,eax; ret`
  (always-runnable → forces SYNCHRONOUS processing branch in cf90). With it,
  wire19 frames produce eScan3fResponse(eErrorOK, FCerr=115=0x73) every time.
- Wire-type map correction vs enum names (selector table ground truth):
  1 Logon, 2 LogoffReq?, 4 GetCameraSetupReq, 6 PutCameraSetupReq,
  16 PingReq(?), 19 **Scan3fRequest**, 22 also constructs Scan3fRequest per
  selector scan (ambiguous), 18 ProgressRequest. Empirical responders seen:
  odd 3..17 + 24-echo. Trust LIVE results per command.

### NEXT (single missing link)
event+0xF0 must be linked to the remoteController before the sync handler will
actually execute the save (115=defer/inaccessible otherwise). The controller ptr
IS available at factory time (selectors pass edi=arg into ctors). Find where
ctors store it (should land at event+0xF0) — if they store at a different
offset, either our buffer layout shifts fields, or OnMessage must pass mgr not
conn. Then FlexColorErrorCode should become 0 and the task pipeline executes.
Alternative brute force: runtime-write *(event+0xF0)=*(dlg+0x6DC) via bp at
slot23 before cont (one winedbg session, trivial).

## SESSION 4 FINAL ADDENDUM C: controller-link injection works mechanically
Runtime injection via winedbg at SLOT23 stop (bp 0x704ead00):
```
args: [esp+4]=event (vtable 0x70725578 = CEventScan3fRequest ✓),
      [esp+8]=mgr-ish (vt 0x7072459c), [esp+C]=1 (userId)
parser = *(0x70a3caac); dlg = parser-0x74; controller = *(dlg+0x6DC)
inject: set *(int*)(event+0xF0) = controller      ← VERIFIED write-back OK
cont → sync processor runs with linked controller
```
Observed after inject: responses continue; FCerr sequence showed 115→0,0,0
(zeros = non-defer!) but still no TIFF/files and response frames not always
captured on socket. Remaining unknowns (next session, ~1-2h):
1. Verify +0xF0 is the SEMANTIC field (vs some other link): trace 0x70179590
   with injected event — which branch executes after `ebx=[edi+0xF0]; test`?
   Follow to the Scan3f-specific work & see what it needs for real execution
   (does it spawn CTaskContextSaveFrom3f? read src path from our strings?).
2. Scan3fRequest payload semantics: confirm string/dword meaning by varying
   one field at a time and watching handler behavior/logs.
3. If remote path stays a pure ACK protocol: pivot to invoking the configured
   task chain directly (CTaskServerImageFileReader → Preprocess → SaveFrom3fPC)
   via patch cave fed with our file path — all pipeline stages exist as software
   tasks (see MICROCOD_AND_VIRTUAL_SCANNER.md).
ENVIRONMENT DELTAS TO REMEMBER:
- DLL predicate patch ACTIVE: 0x7017C760 = `xor eax,eax; ret` (always-runnable;
  forces synchronous event processing). Without it scan3f defers forever in
  this environment (skinned button has no real hwnd). Logon/Ping/etc unaffected.
- UserLinks.ini deltas: AutoStart=1, Log=1, ShowDetailed=1,
  AddAllVirtualDeviceTypes Action=1.
- New helper exes in drive_c: enableall.exe, postall.exe (window enum tools);
  getstyle.exe has argv[2] bug (should be argv[1]) — fix if reused.
- b-series scripts b34..b103 in fc9/ document every experiment; key ones copied
  to research/. daybreak_findings.md + daybreak2_findings.md = static reports
  (daybreak2 Q1-Q4 architecture map is GOLD; its "no TCP recipe" conclusion is
  correct for STOCK binary — our predicate patch changes that equation).

## SESSION 4 CLOSE-OUT (morning)
With controller-link injected (b104), Scan3f processing completes with
eErrorOK / FlexColorErrorCode=0 consistently — the REMOTE protocol is now fully
functional end-to-end at the control-plane level. However no conversion runs:
the remote Scan3f request is an ACK/control message only; the actual 3F→TIFF
conversion is performed by the LOCAL task pipeline
(CTaskServerImageFileReader → Preprocess → CTaskServerSaveFrom3fPC) which is a
separate producer (daybreak2 Q4 confirmed: no static edge from remote handlers
to the task).

FINAL STATE OF THE ORACLE ROUTE — two remaining options, both concrete:
1. TASK-CHAIN CAVE (recommended): patch-cave into the pipeline where
   CTaskServerSaveFrom3fPC gets configured (chain 0x70438AA0/0x70397B60/
   0x703960D0 during boot init) and feed our src path + out dir; or hook
   CTaskServerImageFileReader::ReadDirectory to enumerate our Scratchpad.
   All stages are software tasks (see MICROCOD_AND_VIRTUAL_SCANNER.md).
2. Capture a legit local SaveFrom3F: drive FlexColor's own UI File>Save-TIFF-
   from-3F once manually (menus exist on real UI builds?) OR find the menu
   command handler for "Save TIFF picture from 3f file" string and post that
   WM_COMMAND to the main frame — the handler will configure+schedule the same
   task chain with a real file dialog path; automate dialog via helpers.
All infra (boot recipe, protocol stack, bp/injection drivers, decoders) is done
and scripted. Nothing else blocks.
