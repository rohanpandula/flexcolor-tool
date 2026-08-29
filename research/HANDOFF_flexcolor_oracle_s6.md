# HANDOFF — FlexColor Wine Oracle — Session 6 (2026-08-26)

You are continuing a reverse-engineering project. Read this fully, then the repo
docs below. Everything material is written down — do not re-derive.

## MISSION (unchanged)
Make FlexColor 4.8.9.1 (Hasselblad, under wine on this macOS host) render
`C:\users\rohan\Pictures\Scratchpad\small4.fff` through its REAL pipeline and
write a TIFF to disk = "oracle" for validating the Python reimplementation in
the repo (`python3 -m flexcolor decode`). Success = output file with real
pixels (not 118×118 0xFFFC white).

## REPO + ENV
- Repo: `/Users/rohan/Downloads/flexcolor-tool-upstream` → push to remote `gitea`
  (https://git.roflix.club/roflix/flexcolor-tool.git). Docs in `research/`;
  ground truth order: `HANDOFF_flexcolor_oracle_session5.md`,
  `WINE_ORACLE_session2.md` (Sessions 2–4 incl addenda), this handoff.
- Scratch/scripts: `/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9/`
- Wine prefix: `/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix`
- App: `<prefix>/drive_c/FlexColor/FlexColor.exe`, DLLs in `DLLS/`
- wine-11.0 (`/opt/homebrew/bin/wine`), Aqua session present; if prefix must
  outlive session, tar it out of macOS temp first.

## SESSION 6 RESULTS (all verified live this session)

### 1. BOOT FULLY FIXED — root cause chain solved
Two stacked boot blockers found and fixed:
a) **x64 VC90 runtime missing**: FlexColor spawns x64 `Misc\HasDeviceLinkMFC64.exe`
   at init; without mfc90u/MSVCR90(x64) it died c0000135 and ABORTED app init
   (clean exit 1). FIX (done): extracted x64 VC90 DLLs from the original
   installer cab `/Users/rohan/Downloads/hasselblad_fc4891/fc4891win/payload/x64/vc_red.cab`
   into `drive_c/windows/system32/{mfc90u,msvcr90,msvcp90}.dll` AND into the
   fabricated winsxs dirs `windows/winsxs/amd64_microsoft.vc90.crt_…_9.0.30729.*`
   AND `Misc\`. Extracted files remain at `/tmp/vc64x/`.
b) **Missing localization catalog** (the "error prefixes 6 not found in message
   file" modal you had to click): NOT Bugslayer — it's FlexColor's own message
   catalog loader. It wants `C:\FlexColor\Language\English\Cross\messages.xml`
   (dir existed empty). Prefixes(6)="Initial setup". FIX (done): copied
   `/Users/rohan/Downloads/hasselblad_fc4891/RE/messages.xml_3` (sha256
   a5066dc6…) to that path. Codex static map if ever needed again:
   request fn 0x70316590 (push 6; push 0x11) → lookup 0x702FF4C0 → missing-decision
   0x702FF57A → format string 0x7071CD28 ("Error!\n\nPrefixes(%u) not found in
   message file!") → notify vt-call 0x702FF5E2→0x70449CB0 → MessageBoxW via IAT
   0x706B3C34. Skip-patches (NOT needed now, keep as reference):
   `0x70316589: 74 0D→EB 0D` (single), `0x702FF57A: 75 68→EB 68` (all warnings).
   Also fixed our auto-clicker bug for reference: correct dismiss is
   `PostMessage(hwndDlg, WM_COMMAND=0x0111, IDOK=1, 0)` (I previously posted
   0x0110 by mistake); SC_CLOSE param is 0xF060 not 2.
Net effect: boot now reaches TCP-listener in **~5 s flat**, zero modals,
sessions live >90 s. Old docs' "winedbg instability" symptoms were largely THIS
modal blocking debugged boots (debug runs still wedge before DLL load when bp
set early under current patches — prefer plain boots + cave hooks).

### 2. FCRP CONTROL PLANE GREEN END-TO-END (again, cleaner than ever)
Plain-boot wire battery (`fc9/b118_clean_oracle.py`): Logon OK (first ack may
time out once — send Ping anyway), Ping OK, Scan3f ×3 → eScan3fResponse with
m_lErrorCode=eErrorOK and FlexColorErrorCode=0 observed repeatedly WITHOUT any
controller-link injection. Still ACK-only: no CTask::Run, no MADED log line,
no files. This is consistent with daybreak2 Q4 (no static edge remote→task).

### 3. ROUTE DECIDED (with codex peer review, ~55% top-ranked)
Remote Scan3f cannot drive the local pipeline. The pipeline object is
`CTaskServerSaveFrom3fPC` (vt 0x707086DC) built ONLY inside
`0x70438AA0(serverMgr=EBX)` during boot-init chain
`0x700EE900 → …dword xref 0x700EE90E → fn 0x704385F0 → call site 0x70438608`.
At 0x70438601–0x70438616 EBX=serverMgr is guaranteed live.
Scheduler bridge: `0x7024F360(ctx /*ecx*/, serverMgr /*[esp+4]*/, char* path /*[esp+8]*/)`
— internally calls factory `0x70395A30` (constructs CTaskContextSaveFrom3f at
caller-provided ESI buffer, writes vtable 0x7071FB20, returns ctx in EAX),
then resolves task graph ([mgr+0x15BC] must be nonzero; task at [mgr+0x1A0C])
and schedules. Proven calling scaffold to clone:
`0x703A02CD–0x703A031A` in the thumbnail-save producer (`this=[ebx+0x78]`,
src spec built by `0x70011820(std::string@esp+0xf4)`, dst via `0x7033EAD0`,
format word from `[ebx+0xE02]`). Reference full-native caller `0x7024F440`
(consumes one by-value 0x424 CFileSpec at `[esp+0x898-ish]`; tail at
0x7024F56C–0x7024F5AE shows: push 1; lea ecx,[esp+0x478]; mov byte[esp+4c],1;
lea esi,[esp+0x2c]; word[ctx+0x464]=formatword; CALL 0x702754a0 (filename
extract) → then mov edx,this; push eax(path char*); push edx(mgr);
mov ecx,edi(ctx); call 0x7024F360).

### 4. WHAT ALREADY FAILED — do not repeat
- **Deferred-thread cave (fc9/b116 + b117 builders)**: spawned our own thread
  via _beginthreadex IAT 0x706B3890 that slept then called the bridge — APP
  CRASHED when it fired (~T+100s / first-logon variants). The bridge/task chain
  is thread-affine (COM/MFC contexts). Lesson: run scheduling calls ONLY on an
  app thread, ideally at/near the natural construction context with EBX live.
  Both builders are kept (--restore works; LIVE dll currently PRISTINE prehook).
- Remote-wire-only experiments (Scan3f payloads, types 15/7 probes, repeated
  frames): control-plane only, no conversion. CLOSED.
- Batch Scan UI route: closed statically (message-map Add=0xE102→0x70156FE0,
  Scan=407→0x70157730 hardware-acquisition path; no edge to SaveFrom3f;
  dialog queue hwnd never set anywhere).
- .bpr preset files: serialize scan setup only; no job ingestion.

## EXACT NEXT STEP (mapped, one experiment)
In-cave, ON THE BOOT THREAD, immediately after natural construction at the
stolen-bytes hook of `call 0x70438aa0` @0x70438608:
steal 0x7043860D..0x70438615 (9B: `lea ecx,[ebp+0x18]; call [0x706b48b8];
mov eax,ebx`), replace with jmp→cave; cave does: stolen body verbatim;
force `call 0x70438AA0`(idempotent guard [mgr+0x15BC]); alloc 0x600 via
IAT-called `0x704A48DE`; ctx=`0x70395A30(esi=alloc)`; then emulate F440's
tail exactly: build dst CFileSpec bytes for
`C:\users\rohan\Pictures\Scratchpad\ox_oracle.tif` (use CFileSpec ctor pattern
from scaffold or minimal memcpy layout: vtable 0x706E3D78 + ANSI path @+0x10)
and src for small4.fff; `push 1; lea ecx,[stackslot]; byte[esp+4c]... ` NO —
simplest safe form proven by native caller: replicate 0x7024F5A6..5AE only:
`mov edx,ebx; push <path_cstr>; push edx; mov ecx,ctx; call 0x7024F360`
(bridge builds its own std::string from char* via MSVCP90 IAT 0x706B34DC —
verify first in disasm 0x7024F391..0x7024F3A6!). Then jump back to 0x70438616.
Builder template exists (fc9/b116_build_hook.py, fix offsets, ONE hook only);
cave pocket 0x706D0A90 (0x100 zero bytes). Keep Sleep-thread approach OUT.
Fallback probe if T+5s listener dies at boot: move the extra calls AFTER
natural init completes by arming a flag cell set from OnMessage 0x703E79F0
first-contact (but still execute from the boot thread via a WM_APP posted to
the app's main window — NEVER a foreign thread).
Success signal: file appears in Scratchpad AND/OR `MADED ACTIVE` line in
FCRPServerLog.txt (task-run trace string).

## VALIDATION AFTER OUTPUT
Diff ox_oracle.tif vs `python3 -m flexcolor decode small4.fff` output
(repo harnesses; py produces 40×24 RGB16 for this synthetic). Then append to
research/WINE_ORACLE_session2.md, copy new scripts fc9/b10*-b11*+builders to
research/, commit, `git push gitea main`.

## INFRA RULES (violating these cost hours — ALL still apply)
1. FULL-KILL between boots incl winedevice (`for pat in FlexColor.exe winedbg
   wineserver services.exe plugplay rpcss explorer.exe HasDeviceLink
   winedevice; pkill -9 -f $pat`) + sleep ≥6; delete fcbomblog.txt each boot.
2. Never run two wine things concurrently; background procs DIE when a tool
   call times out — use self-contained driver scripts with start_new_session.
3. Verify patch state before booting: predicate 0x7017C760==31 C0 C3,
   dng-nop 0x7033BC87==90×6, hooksite 0x7043860D==8d4d18ff15b8486b70 when
   pristine (builders assert all this automatically).
4. DllMain-era caution: v1 cave proved SLEEP/delayed exec in DllProcessAttach-
   era code wedges init; v4 thread fires crash — hence boot-thread-only plan.
5. macOS `sample <pid> 2 -file out` gives thread stacks of stuck wines (Rosetta
   x86); pgrep/pkill patterns above are reliable. screencapture still blocked.
6. helper exes in drive_c: enumwin/topwin (list windows), msgtool post/send,
   msgtool2 show, clickwnd, enableall/postall. All take hex hwnd without 0x.

## KEY ADDRESSES QUICK TABLE (base 0x70000000, fileoff=VA−0x70000000−0xC00)
task ctor 0x70438AA0 · ctor-call site 0x70438608 · owner fn 0x704385F0 ·
boot-mgr xref 0x700EE90E · bridge 0x7024F360 · native single-spec entry 0x7024F440 ·
context factory 0x70395A30 (writes vt 0x7071FB20, ret EAX) · alloc helper 0x704A48DE ·
task Run 0x70394B20 · LaunchTask vtable-slot 0x70138050 · CTask::Run gate [task+0x14] ·
OnMessage 0x703E79F0 · slot23 0x704EAD00 · parser global 0x70A3CAAC ·
SaveFrom3fPC vt 0x707086DC · TaskManagerPC secondary-vt ref 0x70708718 ·
state handlers vt[11]=0x70398940, vt[14]=0x70398A90 (recv 0x424-byte spec by
value at msg+0x10) · config-embedder 0x70397B60 · std::string ctor IAT 0x706B34DC ·
_beginthreadex IAT 0x706B3890 · Sleep IAT 0x706B31F4 · CreateFileW relay note:
registry RelayInclude uses kernelbase.CreateFileW here.

You have everything. One cave hook on the boot thread separates you from the
TIFF; after that it's diff-docs-commit-push.
