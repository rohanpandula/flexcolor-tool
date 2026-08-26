# HANDOFF — Finish the FlexColor Wine Oracle (3F → saved TIFF pixels) — Session 5

Read this fully. Everything needed is here; do not re-derive. Repo:
`/Users/rohan/Downloads/flexcolor-tool-upstream` → remote `gitea`
(= https://git.roflix.club/roflix/flexcolor-tool.git). Research docs:
`research/WINE_ORACLE_session2.md` (Sessions 2-4 incl. addenda A/B/C/close-out),
`research/HANDOFF_flexcolor_oracle.md` (older, still valid for env basics),
`research/daybreak_findings.md` + `research/daybreak2_findings.md` (two codex
static reports — daybreak2 Q1-Q4 is the architecture map, gold),
`research/MICROCOD_AND_VIRTUAL_SCANNER.md` (task pipeline & virtual devices).

## MISSION (unchanged)
Make FlexColor 4.8.9.1 (wine on this Mac) render our synthetic 3F file
(`small4.fff`) through its real pipeline and write a TIFF to disk = "oracle" for
validating the Python reimplementation in this repo (`flexcolor/`, CLI `python3
-m flexcolor decode` works, produced `py_decode.tif` 40x24). Success = rendered
output file with REAL pixels (not 118x118 0xFFFC white).

## ENVIRONMENT (all absolute)
- Wine prefix: `/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix`
- App: `<prefix>/drive_c/FlexColor/FlexColor.exe`, DLLs in `DLLS/`
- Scratch: `/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fc9/`
  (b34..b104 scripts = every experiment; re_fcrp/re_vft2/re_dis = static toolkit)
- Test file: `C:\users\rohan\Pictures\Scratchpad\small4.fff` (also C:\4.fff)
- Server: TCP port **6000**, AutoStart via UserLinks.ini (below)

## INFRA RULES (violating costs hours — ALL still apply)
1. FULL-KILL between boots: `pkill -9 -f "FlexColor.exe|winedbg|wineserver|services.exe|plugplay|rpcss|explorer.exe|HasDeviceLink"` + sleep ≥6. After ANY script timeout: kill ALL wine + stray pythons.
2. DELETE `<prefix>/drive_c/users/rohan/AppData/Roaming/FlexColor/FCLogs/fcbomblog.txt`
   BEFORE EVERY BOOT — otherwise the Bugslayer modal 'FlexColor bomblog
   notification' blocks init forever (this cost 2h last time; boot race AV
   @0x7017C77B is rare, caught by Bugslayer, and its leftover file is the trap).
3. Success marker: `AnimateWindow` fixme in app log AND `lsof -nP -iTCP:6000`
   shows LISTEN. Under relay (+relay) boot looks slow — poll lsof instead.
4. Registry: RelayInclude (kernelbase.CreateFileW etc.) set once, wine reg add
   needs `/f`; never reg-write during runs; never full_kill right after reg ops.
5. DLL patch state (DLLS/FlexColor.dll — CURRENT as of session-4 close):
   - repatch stack (repatch via
     `/Users/rohan/Downloads/flexcolor-tool-upstream/research/wine_oracle_repatch_wrapper.py`,
     rebuilds from .orig: wrapper cave @0x706B2525 hooked at 0x7033D023 +
     reset guard @0x706B2580 at 0x7033C634 + nop'd dng je @0x7033BC87)
   - PLUS predicate patch @0x7017C760 = `31 C0 C3` (xor eax,eax; ret) =
     "always runnable". This FORCES the synchronous event-processing branch;
     without it Scan3f defers forever in this env (see Protocol below).
     VERIFY before boot: bytes at 0x7017C760 fileoff(VA-0x70000000-0xC00) == 31 C0 C3.
6. winedbg: launch-under-debug only (`wine winedbg "C:\FlexColor\FlexColor.exe"`,
   stdin=fifo opened O_RDWR by driver FIRST). `break *ADDR`, `print *(int*)ADDR`,
   `set *(int*)ADDR = VAL` all work. Output glued to prompt ("Wine-dbg>0x...").
   CAPTURE RULE: snapshot file lines BEFORE sending cmd; diff after; regex
   `0x[0-9a-f]+` (NOT {6,} — misses 0x1). Commands don't echo; `(unsigned int*)`
   casts unsupported. No bp delete — use offset-tailer + cont (see b95 pattern).
7. Helpers in drive_c (mingw): enumwin, enumchild, msgtool/msgtool2 (show/settext/
   send/post), gettext, **enableall.exe** (EnableWindow on all process windows),
   **postall.exe [msghex]** (PostMessage to all Afx/#32770 + children).
   getstyle.exe has argv[2] bug (use argv[1]) if reused. Window handles change
   between boots — always re-enumerate.
8. UserLinks.ini (`.../AppData/Roaming/FlexColor/UserLinks.ini`) deltas:
   `[ServerStartup] AutoStart=1 PortNo=6000 Log=1 ShowDetailed=1`,
   `[AddAllVirtualDeviceTypes] Action=1`. FCRP settings live HERE, not
   FCRPServer.ini. The console's Port Edit rejects WM_SETTEXT/WM_CHAR — don't
   fight it.

## PROTOCOL (verified live — transport COMPLETE)
Client→server = CNDKMessage frames: `[i32 msgid][i32 count]` then count
elements; element = `[u8 type][payload]`; type 11 = `[i32 len][bytes]` (THE one
FCRP uses; type 10 = MFC count-prefixed string). Use **msgid=1** for requests;
replies come back msgid=2 with one type-11 buffer = response event bytes.
msgid must be 1..4 (else silently dropped); ≤0 → server replies empty id=-5 +
disconnect.
Event buffer (min 19B): `+0 u32 userId, +4 u32 numElems, +8 u8 dataType(0x0B),
+9 u32 eventSize(=full buffer len), +13 u8 version(1), +14 u8 eventType,
+15 u32 token BE`. Then per-event payload.
Packing gotcha (cost an hour): `struct.pack("<IIBIBB",...)` = 15B header +
`struct.pack(">I",tok)` = 19. NEVER "<iBiBbb".

Wire-type map (EMPIRICAL; trust this over enum-name order):
1=LogonReq (needs payload: u8 flag + BE-counted name; eventSize=0x16+len(name)),
3/5/7/9/11/13/15 = Logoff/SingleShot/GetCameraSetup/PutCameraSetup/MultiShot/
MicroStep/Preview requests (respond), 17=Ping, **19=Scan3fRequest** (selector
table 0x703d9b58[idx=eventType-1]; ctor 0x703DFD00; vtable 0x70725578),
24=Remote3FRMode-ish echo. Scan3fRequest payload after header: 3×BE u32 +
4×BE-counted strings (guesses: jobname/src-path/out-dir/format).

WORKING PYTHON EXCHANGE (b71-style):
```python
hdr=lambda uid,n,dt,esize,ver,et,tok=0: struct.pack("<IIBIBB",uid,n,dt,esize,ver,et)+struct.pack(">I",tok)
ndk=lambda mid,buf: struct.pack("<ii",mid,1)+b"\x0b"+struct.pack("<I",len(buf))+buf
name=b"oxclient"
logon = ndk(1, hdr(1,1,0x0B,0x16+len(name),1,1)+bytes([1])+struct.pack(">H",len(name))+name)
# -> LogonResponse eErrorOK, nick FCRPFlexColor, mode Virtual
ping  = ndk(1, hdr(1,0,0x0B,19,1,17))  # -> PingResponse
```

## ARCHITECTURE DECODED (session 4; see daybreak2 for full VA map)
Receive chain: accept → 5-byte MSG_PEEK avail check (0x703E6860) →
CNDKMessage::Serialize-load (0x703E3B80) → dispatch 0x703E5B90 → mgr vt[3].
Mgr RUNTIME vtable = **0x707245B4** (NOT 0x7072459C whose slot3 is an empty
`ret` — classic static trap), slot3 = 0x703E7D50 = OnMessage(userId,msg):
extracts first type-11 element → processor 0x703E79F0 → bridge callback
0x703D2220 → parse+fabric 0x703D94D0 (ParseHeader 0x703D8D60) → dispatch table
0x703D2850[eventType-1] (RTTI-checked) → dlg parser slots (CFCRPServerDlg
implements CEventParser; global parser ptr at **0x70A3CAAC** = dlg+0x74).
Scan3f → dispatch[18]=0x703D2680 → dlg slot23=0x704EAD00 → queues (dlg+0x6E8)
+ pumppush 0x7017CF90.

DEFER SEMANTICS (the wall, now solved): 0x7017CF90's predicate 0x7017C760
returns nonzero = DEFER → async requeue loop (status 0x73 = 115 decimal).
It checks re-entrancy/teardown/busy globals (0x7099BD4D, 0x7099AC06,
0x7099B4A0 — normally ZERO; nonzero = defer) then a skinned CXPStyleButtonST
(no real hwnd in this env → would defer forever). OUR PATCH (always al=0)
forces the SYNC branch → 0x70179590 processes immediately. For full success
(no defer), the event's `+0xF0` must point at the remote controller:
`controller = *(dlg + 0x6DC)`; inject via winedbg at slot23 stop:
`set *(int*)(event+0xF0) = controller` (event = [esp+4] at slot23 entry,
vtable 0x70725578). With injection: eScan3fResponse eErrorOK /
FlexColorErrorCode=0 (control plane 100% functional).

## CURRENT BLOCKER (the last wall — TWO concrete routes, pick one)
Remote Scan3f = CONTROL-PLANE ACK ONLY. It never feeds
CTaskServerSaveFrom3fPC (daybreak2 Q4: no static edge; we confirmed live:
responses ok, no task run, no files). The real 3F→TIFF conversion runs in the
LOCAL task pipeline: CTaskServerImageFileReader → CTaskContextRawCorrection →
CTaskServerPreprocess → CTaskServerSaveFrom3fPC (vt 0x707086DC; task instance
stored at [serverMgr+0x1A0C]; configured during boot init 0x700EE900 via
0x70438340/0x70438AA0/0x70397B60/0x703960D0; CTask::Run = 0x70394B20).

ROUTE A — TASK-CHAIN CAVE (recommended; ~1-2h):
Hook one of: (a) 0x70438AA0's job-config chain during boot with our
src-path/out-dir/format, then schedule via CTaskManagerPC::LaunchTask virtual
(vt[20] = 0x70138050) or directly call task Run; (b) easier: find
CTaskServerImageFileReader::ReadDirectory (scans a folder for 3F files — that's
the batch entry) and point its folder at Scratchpad, then trigger the queue
pump (see daybreak2's controller WM 0x22EA machinery 0x701799D0/0x70176B80).
All stages are pure software tasks — NO scanner needed
(MICROCOD_AND_VIRTUAL_SCANNER.md §"Save from 3F Workflow").

ROUTE B — CAPTURE LEGIT LOCAL SAVE (~1-2h): string "Save TIFF picture from 3f
file" exists in .rdata (search it). Find its xref → menu/command handler → that
handler configures+launches the SAME task chain with a file dialog. Post its
WM_COMMAND to the main frame, then drive the standard Save dialog with helpers
(msgtool settext + BM_CLICK), same as mission.py's dialog flow.

## DELIVERABLES
1. oracle TIFF with real pixels; diff vs `python3 -m flexcolor decode` output.
2. Append to research/WINE_ORACLE_session2.md; copy new scripts to research/;
   commit; `git push gitea main`.
3. If prefix must outlive temp: tar it out of macOS temp first.

## KEY ADDRESSES (base 0x70000000; fileoff = VA − 0x70000000 − 0xC00)
- OnMessage 0x703E7D50 · processor 0x703E79F0 · bridge 0x703D2220 ·
  parse+fabric 0x703D94D0 · ParseHeader 0x703D8D60 · dispatch 0x703D2850 ·
  dispatch[18] 0x703D2680 · slot23 0x704EAD00 · queue-append 0x704E73D0 ·
  signal 0x703D33C0 · pumppush 0x7017CF90 · sync-proc 0x70179590 ·
  predicate 0x7017C760 (PATCHED xor eax,eax;ret) · global parser 0x70A3CAAC ·
  Scan3fReq ctor 0x703DFD00 · Scan3fReq vt 0x70725578 · Scan3fResp builder
  0x704E7E70 · SaveFrom3fPC vt 0x707086DC · task ctor chain 0x70438AA0 ·
  CTask::Run 0x70394B20 · task-scheduler caller 0x7024E455 · controller WM
  drain 0x701799D0/0x70176B80 · defer status 0x73(115).

You have everything. The wall is one task-pipeline drive away — both routes are
mapped, nothing left to reverse.