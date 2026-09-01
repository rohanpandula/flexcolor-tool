# FlexColor Project Record

> Consolidated working-tree record through 2026-08-28. This document combines the
> committed history, Journey, Blog, format notes, engine and firmware research,
> Wine-oracle sessions, handoffs, and the final exact-render continuation.

## 1. Project in one paragraph

This project began with Hasselblad's public FlexColor 4.8.9.1 Windows
installer and the question: can the proprietary Flextight negative-rendering
pipeline be recovered rather than approximated? The work unpacked the nested
installer, catalogued the film recipes and scanner calibration data, decoded
3F/FFF containers, reconstructed curve, ICC, correction, sharpening, firmware,
and device behavior, and built a Wine-based native oracle. The current
working tree goes further: it ports the scanner B4C3 raw path, native
preprocessing, the multi-pass `CGradientInterpolateSSE2` demosaic, raw color
correction, and the exact serializer tail to pure Python. Wine is used only to
obtain reference evidence; it is not a runtime dependency.

## 2. Final working-tree snapshot and equivalent effort

- First commit: 2026-08-04 02:35 PDT (`38bf5fd`).
- Snapshot date: 2026-08-28.
- Elapsed calendar time: 24 days.
- Commits: 25, across 8 dates with committed activity.
- Committed change volume: approximately 9,046 insertions, 102 deletions, and
  93 file touches.
- Current exact-render implementation: approximately 2,824 lines across
  `scanner_render.py`, `scanner_selector.py`, `scanner_preprocess.py`, and
  `scanner_noise.py`, before tests and research harnesses.
- Documentation and research include the format specification, a chronological
  Journey, a public-facing Blog, engine/firmware/SCSI studies, multi-session
  Wine notes, reproducible scripts, and handoffs.

Calendar time is not ordinary solo engineering time. The work used multiple
parallel LLM agents, long uninterrupted sessions, automated binary analysis,
repeated native experiments, and adversarial review. Agents could continue
while other agents tested or investigated a separate boundary, and they did
not observe a five-day workweek or an eight-hour workday.

### Best solo-SWE estimate

For one competent senior generalist starting from the original installer and
working a normal **five-day, 40-hour week**, the best point estimate is:

> **33 full-time person-weeks: about 165 working days, 1,320 hours, or 7.6
> calendar months. Round this to eight months for planning.**

A defensible planning range is **26–42 weeks** (1,040–1,680 hours, roughly
6–10 months). The lower end assumes strong x86 reverse-engineering, imaging,
and Wine experience. The upper end allows for a normal SWE's learning curve
and for dead ends that the recorded handoffs now make visible.

| Workstream | Estimated solo weeks |
| --- | ---: |
| Installer extraction, artifact inventory, and profile/LUT formats | 2 |
| TIFF, LogLuv, uncompressed 3F/FFF, and scanner-FFF parsers | 3 |
| Curve, ICC, color, negative, sharpen, and vignetting recovery | 6 |
| Device, SCSI, mode-page, x86/ARM firmware, and microcode analysis | 4 |
| Wine stabilization, native reader, FCRP protocol, and task tracing | 6 |
| Exact B4C3 repair, correction, noise, demosaic, color, and RGB8 tail | 8 |
| Integration, oracle corpora, regression tests, adversarial review, and docs | 4 |
| **Total** | **33** |

An experienced binary-reversing/imaging specialist could plausibly compress
this to **18–24 weeks**. An engineer receiving all completed research and only
implementing and validating the Python renderer would need roughly **6–10
weeks**.

### Parallel-agent compression

The observed 24-day project span is 3.4 calendar weeks. Comparing that with
the 33-person-week point estimate gives approximately **9.6× wall-clock
compression** relative to one conventional full-time SWE. This is credible
because research, implementation, native probing, test generation, and review
frequently ran in parallel and outside business hours.

This is deliberately not calculated by multiplying every elapsed hour by the
maximum agent count: agents sometimes duplicated work, waited on the same
dependency, pursued failed hypotheses, or required integration and review.
Estimating each delivered workstream is the more conservative model. The main
cost remains experimental discovery and proof, not line count.

## 3. Provenance and method

### Source material

The starting artifact was Hasselblad's archived `fc4891win.zip`. Its extraction
chain was:

```text
fc4891win.zip
└── SetupFlexColor4891.exe                  WinZip self-extractor
    └── fc/FlexColor_v4891_Installer.exe    packed bootstrapper
        ├── CFB/MSI database
        └── MSCF cabinet at offset 0x18b600
            └── 231 files, roughly 50 MB
```

The extracted set includes the 10.5 MB x86 `FlexColor.dll`, roughly 100 film
profiles, sensor LUT tables, ICC profiles, Photoshop plugins, language and UI
resources, controller firmware, scanner microcode, and FPGA bitstreams. No
proprietary binaries or profiles are redistributed by this repository.

### Research methods

- Static x86 and ARM analysis with Ghidra/PyGhidra, Capstone, PE inspection,
  RTTI walks, vtable reconstruction, string xrefs, and targeted decompilation.
- Firmware identification through instruction-set signatures, vector tables,
  boot code, build stamps, protocol strings, and bitstream headers.
- Dynamic FlexColor execution under a dedicated Wine prefix.
- Binary patch caves and breakpoint probes with exact original-byte assertions.
- Small synthetic FFF fixtures designed to isolate one native behavior at a
  time.
- Frozen intermediate buffers and native TIFFs used as zero-tolerance oracles.
- Differential and adversarial corpora around branch, rounding, threshold,
  phase, edge, alignment, and tiling boundaries.
- Pure-Python implementations accepted only when their decoded output matched
  the native oracle bit for bit for the stated contract.

### Evidence discipline

The project deliberately records false hypotheses and failed routes. Later
findings supersede earlier notes where they conflict. Addresses refer to
`FlexColor.dll` loaded at image base `0x70000000` unless stated otherwise.

## 4. Chronological project history

### Day 1 — installer extraction and the data model

The first pass turned the installer into a usable inventory and Python package.
The important discovery was that much of the "Flextight look" is shipped as
plain data rather than hidden in opaque code.

Film profiles are Apple plist documents under
`ImageSetting.ImageCorrection`. Their fields include:

- `FilmType`, `Mode`, `Gamma`, application toggles, and conversion state.
- Seven `Gradations` curves containing `(X, Y, DY)` control records.
- End points, highlight/shadow values, brightness, contrast, saturation, and
  lightness.
- A 36-value `ColorCorr` record and other color vectors.
- USM amount, radius, limits, and per-channel factors.
- Input, RGB, CMYK, and gray ICC-profile references.

The profiles contain real stock-specific distinctions. Portra 160 NC carries a
four-point S-curve, while multiple Tri-X, Superia, and Gold presets use linear
defaults. These are factory recipes, not generic Lightroom-style presets.

Sensor `LUTTable*.xml` files are `ColorProfile` v2 plists containing:

- Flash, flash-daylight, and tungsten 3×3 matrices (`mf`, `mfd`, `mt`).
- Flash/tungsten white points and temperatures.
- Cb/Cr clip ranges and a division factor.
- Four 18,690-float calibration arrays. The recovered layout is two
  105×89 Cb/Cr grids, indexed from the declared clip ranges.

The initial package added profile, LUT, curve, and render modules, a CLI, tests,
and the first versions of the Format, Journey, and Blog documents.

### Day 2 — engine class map and initial pipeline

RTTI and direct disassembly exposed the major engine classes:

- Curve family: `CCurve`, `CPointCurve`, `CFilmCurve`,
  `CContrastBrightnessCurve`, `CGammaCurve`, `CGammaNegCurve`,
  `CNegativeCurve`, `CAggregateCurve`, and buffered/spline variants.
- Image processing: `CGradientInterpolate`, optimized/SSE2 implementations,
  histogram and gradation classes.
- Capture and calibration: `CCaptureFetcher3fr`, camera calibration, line
  handlers, color-profile cache, and device abstractions.

An initial nine-stage pipeline map emerged:

```text
scanner/3F input
  → raw decode and scan-line validation
  → pixel, line, column, dark-current, and ADC correction
  → lens/chromatic-aberration/vignetting correction
  → raw color correction and white balance
  → per-film gradation curves
  → negative curve and negative gamma
  → ICC color transform
  → sharpening and noise filtering
  → 8/16-bit file or display output
```

Some early class attributions were intentionally marked provisional and were
corrected during Days 3–5.

### Day 3 — targeted gradation and gamma decompilation

Targeted headless Ghidra work established that native tone application uses
large per-channel 16-bit LUTs indexed directly by 16-bit samples. The path
also contains a `>>2` normalization into the scanner's 14-bit domain.

An x87 `_CIpow` loop in `CGammaNegCurve` was recovered. The exact expression
and conversion semantics were refined in the next pass after checking x87
rounding and low-byte behavior.

The function at `0x703cf560` was first interpreted as a minimum-span curve
normalizer. Later decompilation proved it is a region-of-interest rectangle
clamp, and the incorrect use was removed from the gradation implementation.

### Day 4 — interpolation and container corrections

The class boundary was corrected:

- `CGradientInterpolateSSE2` is an image-side gradient/demosaic processor, not
  the control-point-to-LUT builder.
- `CPointCurve` builds the curve LUT.
- For zero, one, or two points, the builder uses integer linear/DDA ramps.
- For three or more points, the builder evaluates a Cox–de Boor basis.
- The knot vector and order were not yet fully closed at this stage.
- `DY` is stored as an editor tangent/handle value but is not read by the LUT
  builders.

The raw-container work was also corrected and broadened:

- The SGILog byte-plane codec is PackBits-style RLE, not TIFF's unrelated
  ThunderScan compression.
- LogLuv32 and LogLuv24 decode were implemented from libtiff-compatible math.
- Uncompressed big- and little-endian 8/16-bit RGB FFF variants were added.
- The negative-gamma builder was corrected to x87 truncation and low-byte wrap
  rather than round-and-clamp behavior.

### Day 5 — the unturned-stones pass

#### CPointCurve closed

The final curve interpretation was proven from the native builder:

- `CPointCurve::vf7` builds the 256-entry curve.
- For `n >= 3`, it creates knots `[0] × n + [1] × n` with order `n`.
- Cox–de Boor on that knot/order combination reduces to Bernstein basis
  functions: one global Bézier over the control polygon.
- It samples `t = k/255`, fills gaps with integer DDA, and ramps the tail to
  `(255,255)`.
- The curve is approximating except at its endpoints, matching the manual's
  description of control points as "gravity points."
- `DY` remains editor-only data.

#### ICC families identified

Fifteen unique ICC profiles were grouped into three families:

- Flextight sensor input profiles: RGB→Lab, measured 515-point TRCs, 3×3
  colorants, and 17³/32³/33³ `lut16` A2B transforms.
- Hasselblad GCR/Skel profiles: output-class press profiles rather than device
  links. Their names encode total ink, GCR, and black-start behavior.
- Hasselblad RGB/Gray and Leica working/input spaces. Hasselblad RGB is a
  wide-gamut D50 gamma-2.2 space; `Flextight_Input` uses plain gamma 1.797.

`flexcolor/icc.py` parses the tags and TRCs. `flexcolor/iccapply.py` implements
the `mft2` pipeline:

```text
input tables → 3×3 matrix → n-linear CLUT interpolation → output tables
```

Both 3→3 scanner profiles and 4→3 CMYK transforms were exercised.

#### Photoshop plugin audited

`Imacon_3f.8bi`/`Imacon_3fX64.8bi` v1.3 embeds a vintage libtiff SGILog codec.
It supplies an independent confirmation of the LogLuv decoder. No hidden
gamma constants, ICM/CMS imports, or separate color transform were found. The
plugin reads strips/scanlines and hands decoded data to the host.

#### Device and transport stack mapped

```text
FlexColor.dll
  → HasDeviceLink64.dll / SCSIScanClient
  → DeviceIoControl / scsiscan interface
  → SCSI or SBP-2 over FireWire
  → scanner controller
```

The installer enumerates the Flextight, Progression, iXpress, H-camera, and
Leica families across decades of hardware. An early belief that a modified
`scsiscan.sys` was hidden in the installer was disproven: the inner cabinet is
the same 231-file set, the catalog does not cover such a driver, and the error
message is stale CD-era text. FlexColor relies on the Windows-provided path.

The SCSI work recovered:

- Standard INQUIRY, MODE SENSE/SELECT, and READ(10) use.
- Vendor CDB fields for controller commands, transfer length, and subcommands.
- SRB status and transfer-direction handling.
- HasDeviceLink's shared-memory, overlapped-I/O, event, and semaphore model.
- SPTI/ASPI compatibility and SBP-2 alternatives.
- Temperature, light, EEPROM, status, reset, and camera-controller command
  categories.
- Forty-five `CModePage*` classes covering mainboard, CCD, calibration, focus,
  timing, motors, capture, status, EEPROM, Leica, and iXpress disk functions.

#### Firmware families mapped

The extracted firmware spans two controller and two FPGA eras.

The older family is 16-bit real-mode x86 on Cyrix/MediaGX/Geode-class
controllers. `osloader.bin`, `oscode.bin`, `fwcode.bin`, `CC325011/12.bin`, and
64 KB `microcod.*` images reveal:

- F8, F8+, and MkII controller revisions.
- SCSI target handling, DMA, dual-bank DRAM, flash, timers, and debug menus.
- TAXI/FIFO links to camera backs.
- Kodak, Philips, and Thomson CCD families.
- Piezo multi-shot positioning, temperature/fan control, and body/lens control.
- Carnival 2000/2020/3020 camera-back protocols.
- Altera Flex 10K/20K/30K and Xilinx XC3020/XC4040-era programming paths.

The newer `OSCodeCC*.bin` family is ARM C++ firmware running eCos, with an ARM
vector table based at `0x02000000`. It includes:

- Kodak KAF-16802 and KAF-22000 sensor support.
- Hasselblad H1/H2, Contax 645, Mamiya, Rollei 6008 AF, and Schneider adapter
  protocols.
- C2 programming for adapter microcontrollers.
- Six-rail voltage monitoring, CCD temperature checks, EEPROM/flash backup,
  and NAND support.
- Separate motherboard, CCD, and Lynx FireWire FPGA programming.
- SBP-2 CSR, asynchronous packet, and DMA engines.
- LCD/menu threads and a full C++ RTTI hierarchy.

The 64 KB runtime-uploaded microcode images identify specific scanners:

| File | Model | Code |
| --- | --- | --- |
| `microcod.dtp` | Flextight Photo | M414 |
| `MICROCOD.3XX` | Flextight Precision II | M333 |
| `Microcod.a3` | Flextight Progression | M532 |

The Photo is a firmware-limited Precision-family machine. Swapping microcode
changes exposed features, demonstrating that firmware gates capabilities over
shared hardware.

#### Virtual/software-only path identified

FlexColor contains a complete file-to-TIFF task chain:

```text
CTaskServerImageFileReader
  → CTaskContextRawCorrection
  → CTaskServerPreprocess
  → CTaskServerSaveFrom3fPC
  → output TIFF
```

`CHWInterfaceVirtual`, virtual device registration, batch support, and the
"Save TIFF picture from 3f file" path show that firmware emulation is not
needed to process an existing 3F file. Hardware is needed to acquire a new
scan, not to run the PC-side rendering engine.

### Day 5, round 2 — gamma reconciliation

The apparent conflict between UI/profile gamma around 2.0/2.2 and a recovered
0.2 default was a category error. `CGammaNegCurve` reads name-keyed runtime
parameters:

- `NegVarGamma`, validated in `[0.099, 10.1]`.
- `StretchNegGamma`, controlling the alternative scale.
- 8-bit scales 255.0/275.5.
- 16-bit scales 16,383/17,700.

These are separate from the film plist's `Gamma` field and scanner/display
gamma configuration.

### Day 6 — static recovery without hardware

#### CNegativeCurve

The native negative curve is a C¹-continuous piecewise quadratic through
`(0,0)`, `(a·64,b·64)`, and `(16383,16383)`, with unit slope at the anchors.
Per-channel defaults were recovered:

- R: `(108.0, 145.1)`
- G: `(141.8, 124.0)`
- B: `(146.7, 90.4)`
- Generic fallback: `(128, 128)`

The implementation preserves the builder's distinct 8/16-bit overflow
quirks and its disabled identity state.

#### CSharpen family

The main USM path is separable FIR, not the initially suspected IIR family.
Recovered components include:

- A sampled Gaussian kernel, scaled by 10,000, truncated to radius four, and
  retaining weights above 1,000.
- A soft-threshold gate LUT driven by `USMDarkLimit`.
- A quadratic tone LUT driven by `USMNoiseLimit` and mode.
- A combine stage using sharp-minus-blur, the two LUTs, per-channel amount,
  and 14-bit clamping.
- `CSharpenYcc`, which adds one shared luma delta to R, G, and B.

Profile mapping was tied to `USMRadius`, `USMAmount`, `USMColFactor`,
`USMDarkLimit`, and `USMNoiseLimit`.

#### Vignetting and raw color correction

`CVignettingAnalysis` uses a measured piecewise-linear radial gain field in
`r²`, with 149-pixel-spaced radial bins, Q16 slopes, and direct or separable
application.

`CRawColorCorrection` uses per-channel gains, a row-major 3×3 float matrix,
and white-balance values. The recovered default matrix is:

```text
[ 1.7559  -0.7549  -0.0015 ]
[-0.4504   1.8143  -0.3644 ]
[ 0.3262  -0.9672   1.6405 ]
```

These stages landed in `flexcolor/engine.py` with regression tests.

### Scanner FFF reader

The committed scanner reader added strict big-endian classic-TIFF support for:

- IFD0 full-resolution RGB16, verified as 14-bit values left-aligned in
  16-bit words.
- IFD1 RGB8 preview and IFD2 reduced RGB16 preview.
- `C519`: length-prefixed XML settings history plus `CurrentIx` selection.
- `B4C7`: acquisition context, PPI, software string, and scanner identifier.
- `C51A`: processed thumbnail.
- `B4C5`: preserved opaque legacy settings.
- Strict rejection of unsupported byte order, compression, channels, sample
  alignment, and strip layouts.

The first implementation exposed summary and recipe helpers through the CLI.
Later working-tree changes add B4C3 raw-mosaic parsing and exact B4C7 geometry.

### TIFF RATIONAL repair

The generic TIFF parser originally omitted the type-size entry for RATIONAL
fields. Any file with X/Y resolution could therefore fail. Commit `defb3f8`
added the missing two-integer representation, unpacked numerator/denominator
pairs, repaired four tests that were not actually running, and restored the
decoder suite to green.

## 5. Wine oracle: the full route and what each session learned

### Initial reader/open-path work

The native reader path was mapped from `CRawImageFile` through TIFF-directory
validation and DNG/3FR handling. A `C621` UniqueCameraModel tag selects the
DNG/3FR branch. Early synthetic files produced several misleading outcomes:

- Files without C621 could list and save, but had zero frames and yielded a
  118×118 nearly-white placeholder TIFF.
- C621 files could reach native parsing but failed at different UI/listing or
  source-factory boundaries.
- Command-line and overlay/display paths appeared promising but were later
  shown to be metadata, checkerboard, empty, or non-film-pipeline routes.

The research retained these failures so placeholder output could never be
mistaken for an oracle again.

### Session 2 — source construction and Wine stability

The first deployed cave was byte-corrupted: argument setup was missing and the
success path damaged state before returning NULL. It was replaced with an
ABI-correct wrapper consuming the caller's by-value `CFileSpec`, constructing a
real source, validating `IsOpen`, and preserving stack cleanup.

A reset guard prevented a live capture object from being replaced by a bare
object whose null child caused the deterministic `0x7024D4EA` crash.

Two environmental failures were separated from app logic:

- VC90 MFC side-by-side binding intermittently failed. Supplying the proper
  runtime in Wine's fallback paths made loading deterministic.
- Stale Wine infrastructure polluted later boots. Exact-prefix process
  cleanup between experiments removed the apparent self-exit nondeterminism.

After those fixes, six consecutive boots remained stable. The wrapper chain
was observed live through parse, C621 lookup, DNG entry, and internal success.
A native conditional branch at `0x7033BC87` still treated the successful
reader return as failure, so the experimental oracle DLL nopped that branch.

### First handoff — three remaining gates

The first committed handoff captured the environment, patch state, debugger
limitations, key addresses, and three blockers:

1. Explain inconsistent startup parse observations.
2. Understand why the browser image count remained zero.
3. Reach a real Save-from-3F path and validate non-placeholder pixels.

It also documented an important operational rule: debugger breakpoint hits
freeze all Wine threads and must be resumed; queued commands and hexadecimal
output caused multiple false readings.

### Session 3 — browser route closed, automation route discovered

Startup parses were MRU validation rather than directory enumeration. The
browser's thumbnail chain was decoded, including the thumbnail flag, list
adder, and count updater. Command-line arguments were not a usable document
open mechanism, the executable's UI was custom rather than normal Win32 menus,
and guessed `WM_COMMAND` routes were closed.

The major discovery was FlexColor's FCRP server and task system:

- `CFCRPServer`, `CFCRPConnection`, and CNDK socket classes.
- `CTaskServerSaveFrom3f`/`PC`, image-reader, preprocess, task-context, export,
  thumbnail, and batch classes.
- `3fJob*` parameters describing source, output, size, PPI, bleed, and format.

This shifted the oracle strategy away from brittle UI automation toward a
scriptable protocol and native task pipeline.

### Session 4 — FCRP protocol recovered

Server autostart was enabled through `UserLinks.ini`, and the listener was
made repeatable. A stale Bugslayer `fcbomblog.txt` notification was found to
block initialization after rare boot crashes; deleting that stale artifact
before a new boot prevented hours of false "server flakiness."

CNDK framing was recovered and live-verified:

```text
int32 message_id
int32 element_count
repeated element_count times:
    uint8 element_type
    payload

element type 10: MFC count-prefixed ANSI string
element type 11: uint32 little-endian length + raw buffer
```

Normal application requests use message IDs 1–4; requests were sent as ID 1
and responses returned as ID 2 with a type-11 event buffer.

The common event header is 19 bytes:

| Offset | Field |
| ---: | --- |
| `+0` | little-endian user ID |
| `+4` | little-endian element count |
| `+8` | data type, normally `0x0B` |
| `+9` | little-endian event size |
| `+13` | version |
| `+14` | event type |
| `+15` | big-endian token |

Live event mapping established Logon, Logoff, camera setup, single/multi-shot,
micro-step, Preview, Ping, Scan3f, and remote-mode traffic. The crucial
correction was that `CEventScan3fRequest` is event type 19 (`0x13`), not 21.
Its payload parses as three big-endian 32-bit fields followed by four
big-endian-length-prefixed strings.

The runtime receive path was proven through:

```text
socket receive
  → CNDK deserialize
  → runtime OnMessage vtable
  → event bridge and parser/factory
  → dispatch entry 18
  → Scan3f dialog slot 23
  → queue and pump
```

A static review initially saw a different vtable whose normal-message slot was
an empty `ret`; dynamic work found the actual runtime vtable and reconciled the
apparent contradiction.

### Session 4b/4c — defer semantics and controller link

The Scan3f handler was reached repeatedly and returned FlexColor error 115.
That value is status `0x73`, meaning defer/retry rather than fatal failure.
Several readiness globals were initially interpreted backwards; nonzero means
busy/reentrant/teardown and causes defer.

The synchronous processor also required a live controller link at
`event+0xF0`. Injecting the runtime controller pointer at the slot-23 boundary
changed the response from 115 to zero and proved the control path.

The decisive limitation was then established: remote Scan3f is a control-plane
acknowledgement. It does not launch the local file-to-TIFF task graph. No amount
of wire-payload tuning can replace the local task producer.

### Session 5 handoff — local task chain isolated

The second committed handoff preserved the complete protocol, runtime vtable,
event and payload layouts, task addresses, environmental rules, and two viable
routes:

1. Invoke/configure the local `CTaskServerSaveFrom3fPC` chain from a safe
   in-process app thread.
2. Capture and drive FlexColor's legitimate local Save-from-3F producer.

The preferred route became a small app-thread cave around the natural task
construction context. Experiments using a foreign/deferred thread crashed,
showing the bridge is COM/MFC thread-affine.

### Session 6 working-tree handoff

The current uncommitted Session 6 handoff records two additional startup
causes and fixes:

- FlexColor spawns the x64 `HasDeviceLinkMFC64.exe`; the x64 VC90 runtime had
  to be supplied as well as the x86 runtime.
- A missing `Language/English/Cross/messages.xml` catalog caused an app modal,
  not a Bugslayer error.

With those supplied, the listener reached a steady boot in roughly five
seconds with no modal. FCRP Logon, Ping, and Scan3f control responses were
again green. The exact boot-thread construction site, task context factory,
scheduler bridge, and native caller scaffold were mapped for the next cave.

The later exact-render work ultimately made this UI/task automation route less
important: once the native intermediate buffers could be captured directly,
the Python implementation could be validated stage by stage without treating
Wine as a deployable component.

## 6. Current working-tree continuation after the latest commit

This section is intentionally separated from the 25-commit ledger. It records
work present in the current checkout but not yet represented by a final commit.

### Diavert/Inversa adapter boundary

The camera and scanner entry points now meet at an explicit corrected-X5 RGB14
boundary before the shared channel-specific C519 tail tables. Sony ARW/DNG,
linear RGB TIFF, and registered three-frame RGB-light captures produce a
`LinearRGB` object with a named signal space; input already containing corrected
X5 RGB14 codes can declare that boundary and bypass camera calibration.

`apply_c519_rgb14_tail()` is now the single executable RGB14 color stage for
camera, B4C3, and direct-RGB scanner adapters. It performs the exact
three-channel table mapping and admitted post-LUT controls. Scanner
raw/demosaic work and halo-aware USM remain in their respective adapters because
they precede or follow that common color stage.

The scanner adapters now expose that boundary rather than only naming it.
For B4C3, `render_x5_rgb14()` reuses the exact geometry/halo/demosaic path and
returns corrected native-endian uint16 codes in `[0,16383]`; its baseline
40×24 SHA-256 is
`7520d94480b0d1c5efdb6554bb91a6a9ed3647c0a8d37314a286adda0e2f1037`.
The pointer-ambiguous path compares corrected RGB14 branches before exposing
data. For genuine direct-RGB FFF, `iter_x5_rgb14()` streams the validated IFD0
codes before the captured direct LUT and USM; the Superia base boundary hash is
`5869552c0e793e1654657c4f4692fb2eab749094b25b82d4eb5f5b47fbdb842c`
and is invariant across 17-, 64-, and 257-row blocks. `fff --x5-out` writes
either adapter to an unshifted RGB14 TIFF accepted by
`invert --input-space scanner-x5-rgb14`. On the baseline B4C3 cell, applying
the selected Gamma-2.2 tail through that shared engine reproduces the exact
scanner RGB8 output. These codes are X5 device-space transmission values, not
sRGB or a standard scene-linear space.

The genuine Superia base record also has a controlled whole-record admission
for `LensCorrection=0`, changed from the original value 7. Its deterministic
source SHA-256 is
`cb1ded71a447dcb52e8f7736e4e89df688306c462556288c68a008e3b42b5ba4`
and selected-correction fingerprint is
`f5aed345dc43c22def0f33c09a0fdbe4a665aa3bb993c8a921b11d9da5c251a4`.
Python and native output differ in 0/7,807,800 RGB8 components, maximum delta
zero. The admission is limited to that complete 1859x1400, 2000-PPI, holder-59
record fingerprint; it does not infer general `LensCorrection` behavior.

The same base record now has four additional exact one-field policy variants:
`ApplyCNFilter=false`, `ApplyCC=false`, `ApplySliders=false`, and
`ApplyCurves=false`. Each is admitted only by its complete correction
fingerprint and matches its preserved native output in 0/7,807,800 RGB8
components, maximum delta zero. `ApplyHistogram=false` selects the exact plain
Gamma-2.0 table now generated by the shared inversion engine. Its USM-on and
USM-off records both compare at 0/7,807,800, maximum delta zero; their complete
fingerprints remain the admission boundary.

A public-CLI profile of the smallest genuine 8000-PPI Superia frame
(`7739×11801`, 91,327,939 pixels) completed in 3.834 seconds at 646.1 MiB peak
RSS. Its output compared with the native reference at 0/273,983,817 decoded
RGB8 components and pixel SHA-256
`953656ecd9b49c3c70868b8b665a03ab16ce5fea6cac988d8284b8dd4439d03c`.
The renderer emits 64-row blocks and Python-managed allocations peaked at only
70.8 MiB. The dominant resident set is the 522.6 MiB read-only source pixel
strip as sequential access makes the file-backed `np.memmap` pages resident;
it is evictable mapping state, not a second full-image heap copy.

The public 3.9.3 Mac positive direct cell is now exact too. Its 4233x5269
source admits only the native-proven zero/`10` low-pair values, exposes
source-oriented corrected-X5 hash
`6dac3fc71f4a97e860bf617a6b81cbf621a0b138231dfb3b02e670fd28340854`,
then applies captured positive channel LUTs, Saturation 6, and the captured
amount-50/noise-3 USM tone and gate. The source-oriented stream is invariant at
17, 64, and 257 rows; physical 90-degree CCW output matches the 5269x4233
native image in 0/66,911,031 components with maximum delta zero. The final
pixel SHA-256 is
`cc191ebccdd77b2a361a6c7d5b71e88a0d6e483354cd9039b09c0b81f26fb717`.

The same public file's zero-based history index 9 is independently exact. Its
identity master-gradation record selects a second captured 3x16,384 LUT family
with SHA-256
`2fa0cb110776a37357fa9ccb0e676733d100dfc38aca2d82afa7d354599ca703`.
Source shift, those LUTs, and Saturation 6 reproduce the captured pre-USM frame
at 0/66,911,031 components and SHA-256
`9a10b85b1aac5be8da39463cbd1073aa09a64c542c24a68d2909eaa453a6bf2c`.
Reusing the proven amount-50/noise-3 USM and physical rotation then matches the
native image at 0/66,911,031, maximum delta zero; its final pixel SHA-256 is
`7bd61dfc59b136dded2dd0155c937f1ca11e625975d7461145aa53a0d6a3b918`.
The verification manifest SHA-256 is
`e699671e7d92c86906efb46b541583188ae600872e1461c2dc17bf9e3ed693cf`.
The admission guard requires the exact correction and description fingerprints
and `CurrentIx == 9`; neighboring history records are not inferred equivalent.

The public 3.5.1 Mac Mode-5 B&W file is now admitted too. Isolated oracle
sessions prove `word >> 2` normalization,
zero sensitivity to binary-`10` low pairs, no source-to-pre-LUT correction,
and one identical constructor LUT in all three channels. Production now
regenerates that table exactly from the recovered C519 curve composition and
validates the native component and combined hashes; the capture remains oracle
evidence. The existing native Lightness generator extended to value 13,
followed by the disassembled
sequential binary64 luma conversion, reproduces the final native Gray14 SHA
`16456c1ca92839355abb10c2a8d4a1a395139726d667a4414adf599965093afb`.
The Gray-to-Gray ICC call is identity for all 16,325 exercised codes. Python
and native compare at 0/50,692,380 decoded RGB8 components, maximum delta zero.
The history-index-18 capture completes every reachable Gray14 code from 16
through 16,383; 0 through 15 are unreachable after the generated LUT and
Lightness-13 stage. Admission now pins the complete non-pixel envelope (SHA-256
`c8198fdd...`) while permitting alternate pixel strips under the same exact
layout, acquisition, correction, description, and low-pair contract.

History index 17 is a third exact B&W source/index cell. Its Shadow-0
correction fingerprint is `713bad6f...`, its pinned non-pixel envelope is
`dce0d8d5...`, and its Mode-5 constructor table is distinct from both the
generic histogram candidate and the index-18 Shadow-960 table. The three
channels are identical, so production generates all three and verifies their
component and expanded SHA-256 (`f563ef3f...`). The constructor-hooked and
unhooked native TIFFs are byte-identical at SHA-256 `351883c0...`. The full
Shadow-0 replay matches 0/16,897,460 Gray14 pixels and 0/50,692,380 decoded
RGB8 components, maximum delta zero. Its final Gray14 and RGB8 hashes are
`b7b1191b...` and `79953936...`; admission also requires `CurrentIx == 17`.

The same public index-17 source with only its selected `Gray[1]` value changed
to `Gray=[128,127,128,128]` is now a fourth independently admitted B&W cell.
Its source, correction, description, and non-pixel-envelope SHA-256 values are
`9e975200...`, `2d844ffc...`, `84f05e16...`, and `b8fac0fc...`. The captured
red LUT retains channel hash `233eb0f7...`; green and blue share `63177d9e...`,
and the combined 3x16,384-word hash is `9af94154...`. Production regenerates
the three tables and validates every component and combined hash; the capture
remains oracle evidence. Hooked and unhooked native TIFFs are
byte-identical at `6989793d...`; their canonical words hash is `85eaa125...`.
The complete production replay matches 0/16,897,460 Gray14 pixels, maximum
delta zero, with Gray14 SHA-256 `0bc35ec4...` and native low pairs all zero.
Admission pins the exact correction and description fingerprints,
`CurrentIx == 17`, and the independent non-pixel envelope while retaining the
proven pixel-strip and low-bit policy.

The complementary `Gray=[128,128,127,128]` source is a fifth independently
admitted index-17 B&W cell. Production generates channel hashes
`63177d9e...`, `233eb0f7...`, and `63177d9e...` and verifies combined LUT hash
`43982da6...`. Hooked and unhooked native TIFFs are byte-identical at
`22b888f8...`; production matches all 16,897,460 pre-quantization Gray14
pixels at maximum delta zero. Exact correction `5d61cf21...`, description,
`CurrentIx == 17`, and envelope `6a0b8856...` guards reject all other
index-17 cross-pairs while retaining the proven pixel-strip policy.

The isolated index-17 `Highlight=[15040,15104,15040,15040]` source is a sixth
independently admitted B&W cell. Its correction and envelope hashes are
`a97eda40...` and `49ad77e4...`. Production regenerates the captured red table
(`de378467...`) while green and blue retain `233eb0f7...`; the combined LUT is
`519f37fb...`. Hooked and unhooked native TIFFs are byte-identical at
`b56009e1...`, and the production pre-quantization result matches all
16,897,460 native Gray14 pixels at maximum delta zero. Its words, Gray14,
Gray8, and repeated RGB8 hashes are `e4076a13...`, `e314a6c1...`, `88502fc0...`,
and `b2758fb6...`; native low pairs are all zero. Exact correction,
description, `CurrentIx == 17`, and non-pixel-envelope guards reject baseline
and Gray-127 cross-pairs while allowing a different pixel strip.

The mixed-anchor source is a seventh independently admitted B&W cell. It
combines `Shadow=[0,0,0,9]`, `Gray=[128,128,127,128]`, and
`Highlight=[15040,15104,15040,15040]` in the same index-17 record, so red
composes the Gray common-output shift with Highlight and blue composes it with
Shadow; green is the identity-route control. Its source, correction, and
non-pixel-envelope hashes are `5ab0a70e...`, `76c2bbc1...`, and `c02e8e04...`.
Production generates channel hashes `89ece370...`, `233eb0f7...`, and
`3ee0c5dd...`, with combined LUT hash `b4f1eb8e...`. The constructor-hooked and
unhooked native TIFFs are byte-identical at `5e348580...`. Production matches
all 16,897,460 pre-quantization Gray14 pixels at maximum delta zero; the native
words and Gray14 hashes are `3a9fe3b4...` and `42746199...`, and all native low
pairs are zero. Exact correction, description, `CurrentIx == 17`, and envelope
guards reject every cross-pair with the other admitted index-17 cells while
retaining the proven alternate-pixel-strip policy.

The same file's C519 history index 18 is independently admitted as an exact
source/index cell. It changes only `ApplyUSM` and amount -60, using the already
proven RGB USM arithmetic before the RGB-to-gray transform. Its pre-USM,
post-USM, and final Gray14 SHA-256 values are `a43150fe...`, `5e31615f...`, and
`f77435d7...`; the full decoded comparison is 0/50,692,380 with maximum delta
zero. Its independently pinned non-pixel envelope has SHA-256 `089b3e7e...`.

The RawPy contract disables camera/automatic white balance, the camera color
matrix, nonlinear gamma, auto-brightening, and orientation changes. It scales
the black-subtracted camera values by their measured sensor range. On the local
Sony ILCE-7CR evidence, output/source medians at native color sites are within
0.04 percent and mean absolute error is at most 7.7e-6; disabling RawPy's scale
step instead leaves only about 22.7 percent of the correct response. RGB-light
files are assigned by their measured camera-native dominant channel rather than
filename order, registered, and normalized with an explicit clear-film patch or
three measured film-base values.

Camera transmission is converted to corrected X5 density through a fitted
zero-intercept 3x3 model. Calibration schema version 4 fails closed across a
required physical `rig_id`, source space/adapter, RAW camera model, adapter
revision, RawPy/LibRaw versions, OpenCV registration version, and RGB-light
extraction method. The caller must supply the same rig ID at inversion time;
schemas 1 through 3 are rejected because they cannot provide the complete
binding. Whole-frame percentile base estimation now also requires explicit
uncalibrated-preview opt-in. The remaining color-accuracy dependency is a
same-negative camera/X5 measurement plus clear film base for that physical
camera/lighting rig. Without that evidence the CLI labels its result an
uncalibrated preview and makes no color-accuracy claim.

The genuine Superia base file now provides a measured scanner-side anchor, not
a color transform. In the documented `x=300,y=100,w=1200,h=400` clear-base
region, its corrected-X5 RGB14 median is `[10640,7131,5184]`; a 6×4 block grid
varies by only `[126,87.5,79]` codes peak to peak. The DSC00448/449/450 Sony
triplet is independently identified as red, green, and blue illumination. Its
provisional heterogeneous edge-region median is
`[0.03042331,0.05246175,0.09146267]`; the per-channel 5th-to-95th percentile
spans are 23.0, 24.5, and 42.0 percent. An exhaustive registered-image search
then evaluated 202,741,773 placements across 15 rectangle sizes. The flattest
same-size interior alternative (`x=64,y=1383,w=95,h=128`) has 10.1, 8.9, and
10.2 percent spans but is low-transmission scene sky, while the high-signal
candidates are visibly textured foliage or tiny frame-edge/background regions.
No defensible clear-film patch exists in the three frames. The Superia scenes
and every available Sony scene are unrelated. Even a valid clear-base pair maps
to zero optical density on both sides and therefore has design rank zero; it
cannot identify any of the nine 3×3 coefficients. A new homogeneous
camera-side clear-film capture and at least three linearly independent
co-registered density samples from the same negative and rig remain unavoidable
external measurement dependencies.

### B4C3 and native preprocessing

- B4C3 is the rendering source. Zeroing IFD0 RGB and preview data leaves native
  output unchanged.
- B4C7 supplies the active crop and orientation. The recovered exact path uses
  four-pixel margins.
- Native edge/halo repair and the AP highlight filter have been ported.
- On the base oracle, active repaired mosaic comparison is 0/960 and the full
  rebuilt 72×56 descriptor comparison is 0/4,032.
- Bilinear demosaic is retained only as a negative control: 2,809/2,880 RGB16
  components differ from native.

### Pixel correction

The four Bayer phases and native acceptance tests were ported into one shared
correction engine. Native comparison reached 0/20,000 isolated probes and
zero differences across randomized planes. An important edge case came from
native floating-point unordered comparison: a NaN score is accepted where a
straight Python ordered comparison rejected it. The production predicate was
changed to mirror the native unordered behavior.

Full descriptor comparisons include:

- 112×80 descriptor: 0/8,960.
- Threshold-focused 72×56 descriptor: 0/4,032.

### Native noise reduction

Both native branches were recovered:

- Aligned SSE2 path for proven aligned descriptor widths.
- Unaligned path with its central SIMD region, scalar right strip, distinct
  thresholds, diagonal rounding, 64-sample wrap behavior, and stateful
  southeast-corner value.

The W74 boundary was initially set to x44 because the clean fixture still
matched. Adversarial jitter/ramp/Bayer planes exposed the mistake. Native
disassembly showed one 32-pixel SIMD block spanning x16–47, so the exclusive
scalar boundary is x48. Independent validation then reached 0/154,512 uint16
components over 36 W74 planes. W112 also matches its native filter corpus at
zero differences.

Native selects the unaligned branch when `(width & 7) != 0` or the source
pointer's low nibble is nonzero. Descriptor width 74 is therefore always
unaligned. Widths 72, 112, 128, and 136 are pointer-ambiguous; both Python
branches match their native routines independently at 0/407,680 words over 38
adversarial planes. The CLI renders both branches for those widths and emits an
image only when their final RGB8 agrees. A known active 80×48 fixture
(descriptor width 112) differs between branches in 12/11,520 RGB8 components,
so the CLI rejects it rather than guessing the temporary allocation alignment.

An independent odd-geometry oracle adds one bounded rule without extrapolating
it to arbitrary crops. The 89×57 B4C3 source (active 81×49) has SHA-256
`be6ea1790919ad4db6f03b093c1084722f1e514aa47e330b1f767507e6a47127`.
A header-only live filter capture produced two 492-byte pre/post records and
proved that native processes a 114×82 descriptor (18,696 bytes), rather than
the unrounded 113×81 plane; the artifact SHA-256 is
`e38b43cba1513a3b353337c62dff328898fe8d423052204589734c372b84fe8c`.
The exact replay rounds the active extent to 82×50, uses the empirically pinned
W114 unaligned boundary x96, renders that even Bayer-phase domain, and crops the
top-left result back to 81×49. Its corrected descriptor SHA-256 is
`968d03ff6c34fba694f654340d3594bc66e96cb9c4edb02f4415d8aaf1766457`.
Against native TIFF
`59fb1cbf52aac92149834888178074096c9d097d140f9cc1f91a471edb0b5bef`,
the decoded output is exact at 0/11,907 components, SHA-256
`c8f44d19449acd2e1c1713b7d75717f4f684eaaef884168d09e78b7420b2f0f1`.
Whole-descriptor, overlapping-tail, and short-tail gradient layouts converge
for this fixture, so it does not independently identify native gradient tiling.

The adjacent active-82 controls pin the next boundary. Native assembles the
tile demosaic outputs, crops to the true active extent, and calls
`CRawColorCorrection` once over that row-major RGB buffer. The active 82×49
source, SHA-256
`1f5f33390359b724ebd5c7299c1e90598bcf372ebbfd99b676cad11331036a1a`,
contains 4,018 pixels: native sends 4,016 through the four-lane SSE2 loop and
the final two through scalar helper `0x704FCFB0`. Its native TIFF is
`8918f26afc2db69ce62d602c1d3c2dacccaf0912146bdf249a88c16ee140c575`,
and decoded RGB8 is now exact at 0/12,054 components, SHA-256
`88b9395c9af73a1f898fd0710278ddabdcc06f453ca59b005ad607a48d4fbdf1`.
The 82×50 control has 4,100 pixels, hence no scalar remainder; source
`05d538c448ca1864482d0bca7b93992d546c76317abd86d9d1afbb96f1ed4f94`
and native TIFF
`0f270b8f92ece3d3857edce20a2335b0ddbbf2a87124d416e95966d3166a3f4a`
agree at 0/12,300 components, decoded SHA-256
`bcafa5f3ca4f88cf44428fd390f1f87a62bb3e46fdf5a51ef8f21bece7959f9d`.

The scalar helper runs with x87 control word `0x027f`, so its significand is
53-bit binary64 rather than 80-bit precision. Its instruction order, distinct
saturation expression, four-tap interpolation, truncate-toward-zero `_ftol2`,
and LUT0 lookup are ported exactly. Captured pre-LUT indices and LUT outputs
both compare at 0/24,603 components over nine edge cases and 8,192 seeded
random pixels. The tiled Python path now mirrors the native boundary: assemble
raw demosaic RGB16, crop active pixels, correct the full buffer including its
scalar remainder, then run C519 once. The existing full-source paths remain on
their independently proven descriptor schedules.

### Native gradient demosaic and tail

The large multi-pass `CGradientInterpolateSSE2` engine is implemented in
`scanner_render.py` and `scanner_selector.py`, including prefilters,
horizontal/vertical feature passes, compact direction selection, fill,
diagonal chroma reconstruction, and final interpolation.

The post-demosaic boundary was captured as one linked 17,280-byte record:

1. 5,760 bytes immediately after demosaic.
2. 5,760 bytes at the outer function's completion.
3. 5,760 bytes at serializer entry.

Buffers 2 and 3 are identical at 0/2,880 differences; buffer 1 differs in all
2,880 words. This pins raw color correction between demosaic and the final
serializer boundary.

The serializer tail is exact:

```text
scanner RGB16 word >> 2
  → recovered 16,384-entry gamma mapping
  → >> 6 quantization to RGB8
```

`verify_native_tail.py` matches all 16,384 LUT inputs and the complete base
image at zero RGB8 differences.

### C519 setting attribution

The selected C519 values are render inputs, not validation-only metadata.
Linked native captures isolate two independently selected LUT families:

- `FilmCurve` selects the 65,536-entry correction LUT used after demosaic.
  Given the rounded and clamped correction index `I`, the native stage is
  `corrected[c] = film_curve_lut[I[c]]`.
- `Gamma` selects three channel-specific 16,384-entry tail LUTs. The exact
  serializer result is
  `RGB8[c] = gamma_lut[c][corrected[c] >> 2] >> 6`.

Changing only `FilmCurve` changes the post-correction buffer while leaving the
tail LUT unchanged. Changing only `Gamma` leaves that buffer unchanged while
switching the tail LUT. Accordingly, the native FilmCurve 4/Gamma 2.0 and
FilmCurve 2/Gamma 2.2 images differ in 622/2,880 decoded RGB8 components.

The Python renderer now generates the exact three-channel native tail tables
for the oracle-proven FilmCurve 2 Gamma values 1.0, 1.8, 2.0, 2.1, 2.2, 2.4,
and 4.0. Full 3×16,384-entry table hashes and decoded output hashes match the
native captures. FilmCurve 2/Gamma 0.0 remains a separately captured exceptional
path. Exact captured correction tables cover all four FilmCurve 2/4 and Gamma
2.0/2.2 combinations. FilmCurve 0/Gamma 2.2 (including omitted FilmCurve) is
separately proven and shares Curve 4's correction table byte-for-byte. An
omitted Gamma is proven equivalent to 0.0 only with FilmCurve 2. Arbitrary
Gamma values and other C519 combinations remain unsupported and fail closed.

### Selected default-field campaign

An eleven-cell campaign isolates selected `EnhancedShadow`, `SoftProof`, and
`VignetteAmount` on the plain 40×24 FilmType-1/FilmCurve-2/Gamma-2.2 cell.
Each cell ran in three serialized cold sessions: an unmodified reference, a
transparent selected-state plus three-stage RGB-chain capture, and a complete
3×16,384 serializer-LUT capture. All 33 sessions completed without retries;
every hooked TIFF was byte-identical to its per-cell reference, and every
captured-table replay matched at 0/2,880 components.

The 15-byte selected-state capture pins the missing-key defaults as
`EnhancedShadow=false`, `SoftProof=false`, and `VignetteAmount=100`.
`EnhancedShadow=true` is the only active differential. It leaves the common
RGB chain unchanged at SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
then selects a captured serializer table with SHA-256
`0ae192e76ece3c95433b4effd15ee593a3f9f98b859b22bd452a562f974c1cdc`.
Its native TIFF, RGB16, and decoded RGB8 hashes are respectively
`bd719a22801446c492aa071c2fd1455085fecf241581d26c4345823cd40f2724`,
`a843a53e6e7be408e7d30d2944a5c551deca301875ca96a1617aefc5097020d6`,
and `ccb60dc0a9bbf6e09127fdc87c010f8fa5c8206687427b4a1afa8beb9e0f81a3`.
Against the default cell it changes 48,062/49,152 LUT values,
1,828/2,880 RGB16 components, and 803/2,880 RGB8 components; the maximum
RGB8 delta is 17.

Explicit `EnhancedShadow=false` is inert in Mode 1. Either strict Boolean
`SoftProof` value is inert in both Mode 1 and the isolated Mode-0 control.
Isolated integer `VignetteAmount` 0, 100, or 200 is inert only under this
cell's disabled lens-correction branch; that result does not generalize to an
active vignetting path. The Mode-1 default native TIFF, RGB16, decoded RGB8,
and LUT hashes are respectively
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
`4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
`200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`,
and `9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`.
Both Mode-0 SoftProof controls share decoded RGB8 and LUT hashes with that
baseline and have native TIFF SHA-256
`e6ad1f12a7dba954c0fd6a9d4460df88746bc03abf0092aac4d18f1db39330c1`.

The renderer admits exactly eight new Mode-1 signatures—isolated
`EnhancedShadow` false/true, isolated `SoftProof` false/true, isolated
`VignetteAmount` 0/100/200, and the combined explicit
false/false/100 defaults—and the two isolated Mode-0 SoftProof signatures.
All ten public `flexcolor compare` runs report 0/2,880 differences and maximum
delta zero. Wrong plist types, other values, uncaptured cross-combinations,
other optional controls, and other geometries remain rejected. The offline
bundle is `research/evidence/c519_default_fields_v1/`; its retained final
verification JSON has SHA-256
`7cdedc843b13f66244581269be696c568fc997798110a96f1a4d6a30305d742e`.

### Current native-oracle comparisons

The following zero-tolerance comparisons have been observed in the current
workspace:

| Active size / corpus | Differing RGB8 components | Maximum delta |
| --- | ---: | ---: |
| 40×24 base, FilmCurve 4 / Gamma 2.0 | 0/2,880 | 0 |
| 40×24 base, FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 ColorTemperature 0 / Tint +0.0 bypass | 0/2,880 | 0 |
| 40×24 ColorNoiseRadius 0 / ApplyCNFilter true no-op | 0/2,880 | 0 |
| 40×24 active ColorNoiseRadius 2 / missing ApplyCNFilter | 0/2,880 | 0 |
| 40×24 active ColorNoiseRadius 10 / missing ApplyCNFilter | 0/2,880 | 0 |
| 40×24 base, FilmCurve 4 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 base, FilmCurve 2 / Gamma 2.0 | 0/2,880 | 0 |
| 40×24 base, FilmCurve 2 / Gamma 1.0 | 0/2,880 | 0 |
| 40×24 base, FilmCurve 2 / Gamma 1.8 | 0/2,880 | 0 |
| 40×24 base, FilmCurve 2 / Gamma 2.1 | 0/2,880 | 0 |
| 40×24 base, FilmCurve 2 / Gamma 2.4 | 0/2,880 | 0 |
| 40×24 base, FilmCurve 2 / Gamma 4.0 | 0/2,880 | 0 |
| 40×24 base, FilmCurve 2 / Gamma 0.0 or omitted | 0/2,880 | 0 |
| 40×24 base, FilmCurve 0 / Gamma 2.2 or omitted | 0/2,880 | 0 |
| 40×24 FilmType 2 / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 Portra 160 NC Gradations / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 EndPoints [25,25] differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 genuine EndPoints [1,1] differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 Saturation 15 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 ColorCorr red-100 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 Shadow/Gray/Highlight differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 stored histogram + four RemoveCast boolean pairs | 0/11,520 | 0 |
| 40×24 explicit integer Threshold 128 / Mode 1 | 0/2,880 | 0 |
| 40×24 selected default fields, eight Mode-1 signatures | 0/2,880 each | 0 |
| 40×24 SoftProof false/true / Mode 0 | 0/2,880 each | 0 |
| 40×24 identity histogram differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 isolated Gray histogram differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 isolated Shadow/Highlight differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 combined histogram differential / FilmCurve 2 / Gamma 1.8 | 0/2,880 | 0 |
| 40×24 explicit DotColor default / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 DotColor 25/230 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 explicit EV 1.0 / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 EV 1.5 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 EV 2.0 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 Lightness 15 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 ApplySliders true differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 ApplySliders true + Lightness 15 / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 ApplySliders true + GradationSliders [0,0,0] | 0/2,880 | 0 |
| 40×24 ApplySliders true + GradationSliders axis 0/1/2 +10 | 0/8,640 | 0 |
| 40×24 Contrast 10 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 Contrast 20 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 Brightness 10 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 Brightness 20 differential / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 strict Contrast 0 / Brightness 0 neutral pair | 0/2,880 | 0 |
| 40×24 explicit USM defaults / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 disabled USM amount 250 / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 active USM amount 250 / FilmCurve 2 / Gamma 2.2 | 0/2,880 | 0 |
| 40×24 Mode 0 versus Mode 1 decoded RGB8 | 0/2,880 | 0 |
| 40×24 Convert and EmbedProfile boolean differentials | 0/2,880 | 0 |
| 40×24 high-entropy mosaic | 0/2,880 | 0 |
| 40×24 hot-pixel threshold sweep | 0/2,880 | 0 |
| 42×26 unaligned-filter fixture | 0/3,276 | 0 |
| 81×49 phase-preserving odd geometry | 0/11,907 | 0 |
| 81×50 odd-width geometry | 0/12,150 | 0 |
| 82×49 two-pixel scalar correction tail | 0/12,054 | 0 |
| 82×50 no-remainder correction control | 0/12,300 | 0 |
| 83×51 W116 geometry | 0/12,699 | 0 |
| 84×49 W116 partial-width geometry | 0/12,348 | 0 |
| 86×49 W118 partial-width geometry | 0/12,642 | 0 |
| 104×80 tiled chart | 0/24,960 | 0 |
| 104×80 full-range random mosaic | 0/24,960 | 0 |
| 320×240 edge-clamped RGB gradient (one descriptor pass) | 0/230,400 | 0 |
| 640×480 full-source phase chart, FilmCurve 2 / Gamma 2.2 | 0/921,600 | 0 |
| 1024×1024 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/3,145,728 | 0 |
| 1024×1026 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/3,151,872 | 0 |
| 1024×1248 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/3,833,856 | 0 |
| 1024×1250 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/3,840,000 | 0 |
| 1024×2510 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/7,710,720 | 0 |
| 1026×1024 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/3,151,872 | 0 |
| 1026×1026 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/3,158,028 | 0 |
| 1472×1472 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/6,500,352 | 0 |
| 2048×2510 full-source color chart, FilmCurve 2 / Gamma 2.2 | 0/15,421,440 | 0 |

The strict combined spelling `ColorTemperature=0, Tint=+0.0` is a native
bypass against the missing-both baseline. Its source and outside-C519 SHA-256
values are
`2616fc7a9d948fcbc0fb2844b28f0e20c2553f0caefe548bd7d8bcb7696f0991`
and `63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The native TIFF, RGB chain, decoded RGB16, and RGB8 retain baseline hashes
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
`4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
Post-demosaic, post-raw-correction, and serializer-input hashes are
`b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5`,
`5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`,
and `5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`
again; each compares at 0/2,880 with maximum delta zero.
The campaign used two cold sessions without retry,
restored both DLL copies to pristine SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`,
and is archived in
`research/evidence/c519_color_temperature_zero_tint_zero_v1/`. The strict pair
appears in all selected and historical records of the 21-file local Superia
survey; production still admits only the controlled plain 40×24 raw cell.

The strict combined spelling `ColorNoiseRadius=0, ApplyCNFilter=true` is a
native-identical no-op against the missing-both baseline. Its controlled source
SHA-256 is
`4bd1a71d46ac911823be3bd2de190412e7c25719c2615248a012b99a89fccc4f`,
with outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The native TIFF, RGB chain, decoded RGB16, and decoded RGB8 retain baseline
SHA-256 values
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
`4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
The three RGB-chain stages retain SHA-256 values
`b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5`,
`5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`,
and `5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`;
each reference/candidate comparison is 0/2,880 with maximum delta zero. Exactly
two cold sessions ran without retry, and both live and prehook DLL hashes ended
pristine at
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
The durable bundle is
`research/evidence/c519_color_noise_zero_true_v1/`.

The pair appears in all 24/24 genuine selected records and all 59/59 surveyed
historical records. Production nevertheless admits it on only the controlled
plain 40×24 FilmType-1/FilmCurve-2/Gamma-2.2 raw cell; the survey does not
establish full-resolution genuine raw compatibility.

The two active ColorNoiseRadius cells use selected `CGradient` object states
`(0,2,2)` and `(0,10,10)` and exact one-pass H1/H2 dispatch. Both use the
captured 102×86 logical descriptor, right/bottom padded to 104×88 and cropped
back to the 40×24 owner.

For radius 2, source, native TIFF, RGB chain, corrected X5 RGB14, and decoded
RGB8 SHA-256 values are
`943f6fff7f78b69c448ad86052adbec9848a9d34c32b30a5c4f194fcf5f1b1b6`,
`9a338df243314502eae98bf59db2057975eac1d7161ebd36dc1c14deb07e3e0a`,
`90b42c2bb075aa36d2beed7c4d90d5cc99ebb5a4cfbc72b9a9a4e20387ce1d28`,
`5e940515791b1b81177afe7ee330c60f4260d9cd04b649b48f0fadf7d7fca583`,
and `7021699e913f5801b718466e9519fd79a098095f132c83e136eac532488bc67c`.
Its post-demosaic, post-raw-correction, and serializer-input hashes are
`88b89494efa4256a027c04a3729b42fa7897dad729d2cdaaf245a08a895cf3c5`,
`5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f`,
and `5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f`.
Kernel-table index 6 at `0x706e19a0` has SHA-256
`a5378d24d39d30febb5f676699be4dd6ddadd053d48f8eddcd8a1f3ec7563388`.
The durable full-state bundle is
`research/evidence/c519_color_noise_radius2_v1/`; H1 and H2 change 32,337 and
82,417 captured bytes respectively, and the independent replay matches all
relevant 88×512 plane blocks. The bytes outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The public comparison is 0/2,880 with maximum delta zero, and the live DLL was
restored to pristine SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.

The radius-10 durable full-state bundle remains
`research/evidence/c519_color_noise_radius_v3/`; its H1-pre, H1-mid, and H2-post
uncompressed SHA-256 values are
`e31355b76935df48a4b6bca963898c447389405838eb037c3303e50cf2197bc3`,
`ea08e9ca7f09987dfcc56684c3685c63e45c17ce9c33f8c16f807d2da0aa76dc`,
and `9618de8ede2eb72c601b6acc91bec295a127b4987f55a16f147cb26752dd077d`.
Production X5 RGB14 and decoded RGB8 SHA-256 values are
`edf776d357548e71a270d79595ca646f5ce2d919ffa0d8059030913e7e95e2cf`
and `d75b14f5843a00d2429d69e769e0d26ef4882738a62480885aecbd976d2084e8`.
Admission remains limited to strict integer radius 2 or 10 with an absent gate
on the plain 40×24 FilmType-1/FilmCurve-2/Gamma-2.2 baseline-control cell; no
other radius, type, gate spelling, combination, or geometry is inferred.

The controlled partial-width geometry matrix distinguishes forced-unaligned
descriptor widths, odd/even active extents, all four global-correction
remainders, and the pointer-selected W120 cell. Every row below has an
unchanged native decoded-RGB8 reference; a zero on the observed 88×50 branch
does not by itself make that allocation-dependent size admissible.

| Active | Source FFF SHA-256 | Native TIFF SHA-256 | Decoded RGB8 SHA-256 | Exact branch result and disposition |
|---|---|---|---|---|
| 84×49 | `b95049d5256c1df586f9f12a6cc587a5c8d9bb4192fe1162aa33208c48cdf7e2` | `a26eb16002f7973f6f2888089c7c77dff4877e3fe7633aa055183fef100d7f62` | `2c2bda36ec8ffe7dd87f4f620a03313362e741db1379dcc46c95b2ce4ae4195d` | W116 forced unaligned, 0/12,348; admitted |
| 85×49 | `d186c0a5d4a1d0c2e113ad75bc98d40dcf3b788c01030ffc35437d76592c013e` | `60174470e1be3c9b54d4b32e4e34e79ff5de1de10119a4b5fe513df4fc7194c1` | `1b8ea661fd0eee63c99521eab45ba7f3d7c2c71db2285ef07357ed17f56d5e74` | W118 forced unaligned, 2 components differ by 1; rejected |
| 85×50 | `14c36bb21eefbec5df358da38cf023fc321c4a50191e4d22595f13d3fdb5d4b1` | `bbef99a520956452b6d099b03931cd1156e0524a841a5021b602f96b46082c5f` | `2f2e73fc4b8b3d70ba86f69cf2208e2b9ef161bd5c29211507bf30f0d48939c8` | W118 forced unaligned, 2 components differ by 1; rejected |
| 85×51 | `170f76071069c17be1beb0e85b30c07a6c826b137d341d03671bf92e796e9fd7` | `e97698df8f8059bd230e2bdeffac4f27367a0426accae0e2ee933206b115f0e8` | `c4144fcd2e8cb0c65e7a0d2378e8dc1e4a7495439ea581eb29b95ffb99f83a0c` | W118 forced unaligned, 1 component differs by 1; rejected |
| 86×49 | `efabd983475aba88d76e272fed5865cbcf8ec13ceb405c60369a1eac5b96c9b1` | `65ed7590f68c1aa3668dfec5c6a49f75e8c1c4a042f5f1161e0e560354cb2847` | `f968223f169ba66813fb38979f261d32f25c24f10c9d4cce10f6e688b7dd30a2` | W118 forced unaligned, 0/12,642; admitted |
| 88×50 | `8360ac49a00f9a65fd05ddd544be01f75991337b12426affe1bf6db1222a35dc` | `c4e1c8fda9776d79b8f6a4e330454d1ef7721b3859be1760d2fde3f442c4a017` | `fb66aaea794f734ac37dd8ca1b0dfc277c327bab796aa1e14252251784c07826` | W120 unaligned 0/13,200; aligned differs in 14 components, maximum 8; rejected as pointer-dependent |

Native's W114/W116/W118/W120 unaligned path stages each partial row as W128:
the missing words continue from the next source row's prefix, and the last
row's padding is outside the live output region. The W120 live filter-capture
artifact has SHA-256
`cb1f71fa6ba6c626aa890ce750f7cb15fa5c2e6535d424d9560e832252338013`.
Its FLRE source and FLPO post-call planes each match all 9,840 Python words;
their respective SHA-256 values are
`9a77f509de0b6b4b4c9135a8128980ac85f913e21c85d185582281d530f1e9ab`
and
`d0d33953496a536be4c79fb373e7752f9c1eb803e41ba85a747cd194f9c068b1`.
Applying that exact wrapper preserves every earlier decoded hash but does not
remove the three 85-wide mismatches: they remain at green `(41,83)` and
`(43,83)` for heights 49/50, with only `(41,83)` remaining at height 51.
For 88×50, the captured source pointer's low nibble was 8 and selected the
matching unaligned branch; the aligned result differs, so a single allocation
cannot prove a stable output. Both families therefore remain fail-closed.

The 320×240 endpoint admits the observed 352-wide descriptor cell only. After
the two noise branches converge after AP filtering, the recovered pipeline runs
once over its complete 352×272 descriptor; all other admitted sizes retain the
existing tiled route. A direct native replay of the 352-wide unaligned primitive
remains pending, so this is not a width formula.

The 640×480 endpoint comes from a native-valid 648×488 B4C3 source, SHA-256
`33139932c2521f54e704e227e3fd7e3d89379114aa1162fea905049555e8de59`.
The reference TIFF is
`f2599517cb52bb5cd8c01af30014ff28dc8f9acac88ce0c5c00c52b0e1e7a157`;
its decoded RGB8 is
`abbc39097fbf600a0f041d5a49513f68a8e077c2d7e2707a55f79bdae14fb39f`.
The repaired reference harness preserves native TIFF strip sizing while making
the two formerly fixed RGB staging allocations source-sized. Native processes
two 672×292 descriptors whose active spans are rows 0–259 and 220–479. Their
40-row overlap supplies the required halos. Both captured AP calls match the
Python AP replay at 0/196,224 words, and the surviving native demosaic strip
matches final rows 220–479 at 0/499,200 RGB8 components.

For this cell, the captured CGradient input is the AP output directly. The
production renderer therefore AP-filters the complete descriptor and uses two
352-wide Python CGradient passes with identical 16-pixel halos. The conservative
40×24 tiler first matched at 0/921,600 in about 95 seconds; the two-pass form
retains the same zero comparison in about 35 seconds. This does not claim the
separate 672-wide aligned noise-filter routine: its captured output still
differs from the current Python noise primitive, so other 672-wide paths and
all other 640×480 C519 pairs remain rejected.

The admitted 640×480 cell now uses the same bounded-memory owner-band streamer
as the larger synthetic proofs. Its two requests are exactly rows 0–259 and
220–479; choosing the contiguous 240/240 output owners within their identical
40-row overlap preserves both the full-path corrected-X5 hash
`0a917b84a786d6ae8cf2a1fbf4d4222fb8f23089f987de70d621a5f62686ec6c`
and the native RGB8 hash above. Five additional zero, full, checkerboard,
high-entropy, and sparse-impulse mosaics also produce identical full and
streamed X5/RGB8 arrays. This changes memory routing only, not input admission.

The shipped Kodak Portra 160 NC `Gradations` payload is independently
pixel-effective on the 40×24 FilmType 1 / FilmCurve 2 / Gamma 2.2 cell. It
changes 618/2,880 native RGB8 components (maximum delta 26) by selecting a
different channel tail table, while the correction and demosaic stages remain
unchanged. Replaying only the captured table matches native at 0/2,880. The
CLI admits that exact payload only with baseline output controls and absent
`ApplyCurves`; other curve payloads, combinations, and geometries fail closed.

The controlled `EndPoints=[25, 25]` differential is byte-identical to the
field-absent baseline on that same cell: native TIFF, decoded RGB8, and all
three serializer-tail tables retain their baseline hashes. S1 demosaic, S2
correction, and S3 serializer-input buffers each compare at 0/2,880, and the
canonical replay-semantic correction state is identical, including both
65,536-entry correction LUTs and the color grid. The CLI admits only that
exact one-field value on the baseline cell.

The genuine strict-integer `EndPoints=[1, 1]` one-field differential is also
byte-identical to the missing-field baseline. Its source SHA-256 is
`6737586ef56cfbe5d330795cefabad8fae0a0043398e2ece96a3fb28682143ad`,
and its outside-C519 SHA-256 remains
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The native TIFF, decoded RGB16/RGB8, and all three 2,880-component RGB-chain
stages exactly match the reference. The two cold sessions ran without retry.
This spelling appears in 24/24 selected and 59/59 historical records across
the surveyed 24-file genuine corpus; its offline-verifiable evidence is in
`research/evidence/c519_endpoints_one_v1/`. Other endpoint values, types,
cross-combinations, and geometries fail closed.

The controlled `Saturation=15` differential is pixel-effective after the
three channel tail LUTs. Native compiles the zero `ColorCorr` vector and
saturation scalar into three six-term signed coefficient rows, then applies
an in-place 14-bit transform at `0x702D4B50`. For each channel value `c` and
pixel maximum `M`, that captured cell reduces exactly to
`max(0, trunc((115*c - 15*M) / 100))`. A new post-call hook at `0x702F4356`
captured all 24 rows: its 2,880 words, the native TIFF shifted right by two,
and the formula replay are identical. The CLI comparison is 0/2,880 with
maximum delta zero. Only this one-field 40×24 FilmType-1, FilmCurve-2,
Gamma-2.2 baseline-control cell is admitted; other values and combinations
remain rejected.

The controlled `ColorCorr=[100, 0, ..., 0]` differential uses the same native
post-LUT routine with `Saturation=0`. Native compiles the 36 words to a matrix
whose green and blue rows each subtract the six-basis red-highlight term and
whose red row is zero. The 24-row boundary capture, native TIFF shifted right
by two, and integer replay are identical at 0/2,880 words; the CLI also
compares at 0/2,880 decoded RGB8 components. Only this exact one-field vector
on the 40×24 FilmType-1, FilmCurve-2, Gamma-2.2 baseline-control cell is
admitted; other vectors and combinations, including simultaneous Saturation,
remain rejected.

The controlled Portra-derived `Shadow`/`Gray`/`Highlight` differential leaves
the complete S1/S2/S3 chain byte-identical to the selected baseline and selects
a distinct three-channel serializer table. The exact native table generator is
now recovered and reproduces five captured full-table hashes: Portra, identity,
isolated Gray, isolated Shadow/Highlight, and a combined Gamma-1.8 differential.
Applying each 98,304-byte table to the unchanged serializer-entry buffer matches
native, and all decoded CLI outputs compare at 0/2,880. Admission remains
restricted to those exact native-proven payload/settings pairs; other values,
partial payloads, and cross-combinations fail closed.

The paired `RemoveCastShadow` and `RemoveCastHighlight` booleans are also fully
classified for that exact stored-histogram replay cell. Missing keys and all
four explicit boolean combinations produce the same native RGB16 TIFF, each
RGB-chain stage, complete 3×16,384 serializer table, decoded RGB8, and captured
tail replay. The shared TIFF, chain, table, and RGB8 hashes are respectively
`2f5f7f26...`, `798cad33...`, `0f566421...`, and `f152e902...`; every comparison
is zero-difference. The compact offline-verifiable campaign is preserved in
`research/evidence/c519_remove_cast_v1/`. Static analysis shows these booleans
do affect the separate automatic endpoint-calculation path, so admission is
limited to the paired strict-boolean spellings on this one stored-histogram
cell; the automatic branch remains unclassified.

`Threshold` is an unsigned 16-bit selected-record field at `cfg+0x11F0`.
Although constructor/reset state is 128, the selected loader is unguarded and
a missing key loads zero. A transparent four-cell state hook confirms missing
and explicit 0, 128, and 65535 as `0, 0, 128, 65535`; all four nevertheless
produce byte-identical Mode-1 native TIFFs, RGB chains, complete serializer
tables, and decoded RGB8. Because static control flow shows the field becoming
effective in the separate Mode-3 thresholding route, the renderer admits only
strict integer 128 on the isolated 40×24 FilmType-1/FilmCurve-2/Gamma-2.2
Mode-1 cell. The compact campaign is preserved in
`research/evidence/c519_threshold_v1/`; other values, types, combinations,
geometries, and Mode 3 remain fail-closed.

An eleven-cell selected-metadata campaign now classifies selected
`ImageCorrection.streamableVersion` and `ColorModel`. Thirty-three final native runs
(reference, transparent state/three-stage chain, and complete serializer LUT
for each cell) all completed on their first accepted attempt. Missing and
stream inputs 0/10/11/12 all normalize to selected byte 11; ColorModel loads
the requested 0/1. Every native pixel, RGB-chain stage, 49,152-entry LUT, and
captured-table replay comparison is zero-difference. Production admits only
genuine strict integer streamableVersion 11 in Mode 1 and strict integer
ColorModel 0 in the captured Mode-0/Mode-1 cells, including their combined
Mode-1 pair. ColorModel 1 and alternate stream spellings remain fail-closed.
The compact campaign is preserved in
`research/evidence/c519_metadata_v1/`.

`DotColor` is a 14-integer field stored as high/shadow output-endpoint bytes.
Its effective missing-key default is
`[0, 0, 0, 0, 0, 0, 0, 255, 255, 255, 255, 255, 255, 255]`. An
explicit-default source
(`f8a3937b50b3c3a94af323459b8d6d760d165f173e4a24edf979762f8a1d9e6d`)
retains the baseline native table, TIFF, and decoded RGB8 SHA-256 values
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`,
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
The controlled uniform 25/230 source
(`859f44ef4832b72670f867befdbf0ea16eea14728c1fbc05abc37c6d52e7061d`)
selects a table with SHA-256
`9dcdf2d5b0881d3a649e7c30942091a0c35bb3887ff43808671f70d64660250e`;
native TIFF and decoded RGB8 SHA-256 values are respectively
`82a21048678762e5e31906eb518a3b4b76abc1fc7c601911a3fa8b7ee19820c4`
and `e5241758e2e65d5b482611e1e95196ad30be329fbe4e97a5367032608f044a49`.
It differs from baseline in 2,877/2,880 components with maximum delta 25, and
the Python generator matches all 98,304 native table bytes before the CLI
matches native at 0/2,880. Both sources retain outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Admission is limited to either exact isolated vector on the baseline 40×24
FilmType-1, FilmCurve-2, Gamma-2.2 cell; other vectors, combinations, and the
same vectors under the `ApplyHistogram=false` gate state fail closed.

Four controlled auto-level spellings are also classified. Adding only
`AutoShadow=0`, `AutoShadow=25`, `AutoHighlight=0`, or `AutoHighlight=25` to the
selected baseline record leaves both the 98,304-byte serializer table (SHA-256
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`)
and native TIFF (SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`)
byte-identical to the missing-field baseline. Static control flow explains the
result: the parsed values are consumed only when the separate scan-preference
state `AutoLevels` is true, while the reference render context has it false.
The CLI admits only one of those fields at a time on the proven 40×24 baseline
cell. Other values, pairs, combinations, and `AutoLevels` itself fail closed.

The isolated exposure differential is recovered at the live pre-demosaic
boundary rather than in the C519 serializer tables. The explicit `EV=1.0`
source SHA-256 is
`a0f2db7eb80a95eb92e657685d12fd0c9a6938cda542cc46c8aecf84e3ee6c4a`;
it is native-identical to the missing-field baseline. The `EV=1.5` and
`EV=2.0` source SHA-256 values are
`d07b8e805b7f53beea1b735cbe3605b5b7032282b5196c97141552a06712cb15`
and
`af4d0e3c5b42463c49748728eae7a7d15b6716e93b75e02261685ea014ca3fd0`.
All three were made from baseline source
`5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`
by adding only `EV` to selected C519 record 1, and all four sources retain
outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.

The raw-load buffer, post-noise/AP descriptor, and complete 3×16,384 C519
LUT are unchanged across the captured cells. Native applies EV 1.5 and 2.0 to
the reduced, AP-filtered descriptor immediately before CGradient demosaic with
12-bit multipliers 6144 and 8192. Pure Python reproduces the accepted EV-2
demosaic and correction-stage captures at 0/2,880 words, with
SHA-256 values
`337de3c840836cbe51b73fffd02b29bca656f89dbee0760602b6cbc2d6ae9b82`
and
`1f4b4beff9f59c9dcd9e25f4eaf7b3fbd218227a0be521791ce7a005ac329619`.
The corrected X5 RGB14 SHA-256 is
`04b7ce9963d957ed07667f4d1a6f13c3882aeedb20e0da5f6525fbe1feb07b66`;
the native TIFF and decoded RGB8 SHA-256 values are
`ccfa48363aad1a7a6597501f37a8269a7029bf4a1c7c80ebd37139288b109647`
and
`f349ef2a2f26aa1362b535f98cd9c6abd5f1184ba54403344286cb302a919f8f`.
For EV 1.5, the frozen pre-native Python chain SHA-256
`0ee2ee685ed7cb8bf83ca00dc2e9d87c14a51fa870ba0148c5131be5ca369402`
matches native at 0/8,640 words; corrected X5 and RGB8 SHA-256 values are
`c1fe2a340cf63b7dc2fc7c5be0c23532c192d5e1fbdcf95d6b4c2058010b6897`
and `b82b59e7c7f1a8848ac0580f1e4259f27788ab39b9795de67da46e733c00c876`.
The CLI matches each full decoded native output at 0/2,880. Admission is
limited to exact Python floats 1.0, 1.5, and 2.0 as isolated fields on the
plain 40×24 FilmType-1, FilmCurve-2, Gamma-2.2 baseline-control cell. Integer
spellings, uncaptured float values, cross-combinations, and other geometries
fail closed.

Five isolated integer `ColorTemperature` cells are exact: 2000, 3200, 4000,
6500, and 10000 K. Static recovery of `CColorTempConversion` shows its
zero-tint 31-record Robertson table, reciprocal-megakelvin interpolation,
CIE-1960 `uv` conversion, inverse-profile matrix, and reciprocal response
normalization. The selected X5/949 conversion matrices are identity. Live
demosaic-boundary captures at 2000, 3200, and 4000 K supply binary64 gains;
all three agree bitwise with the recovered mapper and the later consumer.
FlexColor truncates the gains at shift 12 to `(R,G,B)` multipliers
`(4096,5219,35956)`, `(4096,4339,9707)`, `(4096,4136,6418)`,
`(4741,4594,4096)`, and `(6292,6125,4096)`. It applies each as the Bayer-phase
matrix `[[R,G],[G,B]]` with unsigned multiply, right shift, and `[1,65535]`
clamp immediately before CGradient.

The five Python outputs match their native reference TIFFs at 0/2,880 decoded
RGB8 components. Their RGB8 SHA-256 values, in ascending-temperature order,
are `b2a4fcfa70b6c385120bbd09c4b61ea9101a3431352d330397fc77f16da4555b`,
`2335f4220d2443834df0129bdf3ab3255bc8b25c00aee081fdc2c2fab0181403`,
`56a737fc6097622b274310e256bac94b638682ff288b5652d47f3f3c89d67ee2`,
`ec6c9b06661e5ac1821409b127ab0c111626a2f8376e4ea1a4aa7784da1d604a`,
and `62fe453778b35317d610c6f8d759ceca14c7100d3efdac6740ce0ce9a2265d07`.
Admission remains limited to those isolated 40×24 baseline-control cells;
other Kelvin values and cross-combinations fail closed.

The controlled `Lightness=15` differential is a later in-place row stage at
`0x702F4364 -> 0x702D4720`. The native C519 loader stores explicit
`ApplySliders=true` and the missing-key default as the same byte value at
`cfg+0x1218`. FlexColor builds a 16,384-entry four-point
clamped cubic curve with points `(0,0)`, `(2,39)`, `(50,50)`, and `(255,255)`,
iterative binary64 sampling, per-control-term truncation, and integer DDA fill.
Its table SHA-256 is
`c55ef08aa7272eb53852674ffc738194b9c1414283ab49458b2badcca83adf09`.
This full-table hash comes from the instruction-level reconstruction; the
native row capture directly exercises 431 distinct table indices.
For each RGB14 pixel, the native color-manager provider computes
`s=(333*R+333*G+333*B)//1000`; the stage adds `lut[s]-s` to each channel and
clamps only above 16383. The 24-row native boundary capture and Python replay
match at 0/2,880 words, and `flexcolor compare` matches the native TIFF at
0/2,880 decoded RGB8 components. The TIFF's full RGB16 strip is also the
captured post-stage RGB14 shifted left two bits at 0/2,880 words. Only the
exact one-field baseline cell is admitted. Explicit `ApplySliders=true` alone
is native-identical to the baseline TIFF, and paired with `Lightness=15` it is
native-identical to the field-only Lightness TIFF at 0/2,880 components. The
paired row capture has identical non-pointer config, pre-stage, and post-stage
bytes. Explicit false, other Lightness values, and other combinations fail
closed.

`GradationSliders` is a fixed three-signed-byte serialized UI state with a
missing-key default of `[0,0,0]`; the selected loader stores it at
`cfg+0x530..0x532`. All 21 genuine Superia records and all 38 inspected public
history records pair the neutral vector with `ApplySliders=true`. A controlled
six-cell native campaign covered the missing baseline, explicit slider gate,
the genuine combined neutral spelling, and +10 on each stored axis. Every
reference/hooked TIFF has SHA-256 `b58cf806...`, every complete three-stage RGB
chain has SHA-256 `798cad33...`, and every 3×16,384 serializer table has SHA-256
`9f590679...`; all per-stage and final differences are zero. Static control-flow
analysis agrees: these bytes preserve editor state while the actual color
effect is materialized in `ColorCorr`. The deduplicated, standard-library
verifiable evidence is in `research/evidence/c519_gradation_sliders_v1/`.
Admission remains limited to the four captured vectors, strict
`ApplySliders=true`, and the isolated 40×24 FilmType-1/FilmCurve-2/Gamma-2.2
cell.

Scanner C519 binds signed-byte `Contrast` and `Brightness` to a dedicated
`CContrastCurve`, rather than the similarly named affine curve used elsewhere.
Its piecewise binary64 builder runs inside the per-channel curve aggregate,
after the Gamma/point/negative curves and before the final high/shadow wrapper.
For the baseline cell, composing that recovered curve with the captured
FilmType-1, Gamma-2.2 table and applying the native one-sided slope limiter
matches four independently captured 3×16,384 final tables at 0/196,608 words.
The admitted isolated values are Contrast 10/20 and Brightness 10/20; their
four CLI outputs each match native at 0/2,880. Other values, explicit slider
policy combinations, and combinations with any other C519 payload fail closed.

The genuine strict-integer `Contrast=0, Brightness=0` pair is also admitted on
that controlled cell as an exact no-op against the missing-both baseline. The
reference and candidate source SHA-256 values are
`5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`
and `27e7ce16115e8f6b66f9996baa3641df5b683529cc8a0c4e1d7b0416ea04f1fe`;
outside-C519 SHA-256 remains
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Reference and candidate share native TIFF, RGB-chain, decoded RGB16, and RGB8
SHA-256 values
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
`4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
All three stages compare at 0/2,880, and the two cold sessions completed without
retry. This spelling occurs in 24/24 selected and 59/59 historical records
across the 24 surveyed scanner FFFs. Evidence is archived in
`research/evidence/c519_contrast_zero_brightness_zero_v1/`. Missing both remains
the baseline; isolated zero, other pairs, and other geometries remain rejected.

Selected-C519 USM is now independently exact on the plain 40×24
FilmType-1, FilmCurve-2, Gamma-2.2 cell. All six keys absent, all six explicit
defaults, and `ApplyUSM=false` with amount 250 produce the same native output.
With `ApplyUSM=true` and amount 250, the shared `CSharpenYcc` primitive runs
after the C519 RGB14 tables and before RGB8 quantization. The Python pre-USM
and sharpened RGB14 hashes are respectively
`fc0a5813c184aa4a1e7b46d13b0b8bb2f095d94236d3c6e3a003c1b7f3104ece`
and
`b7632500023f284e4f213142a1dca5b49c8b0b426f1ff7c89ef35bca0d5932cb`;
the latter matches all 2,880 native words. The six-key bundle is atomic and
strictly typed. Other values, partial bundles, controls, and geometries fail
closed.

The same plain cell now admits the isolated strict spelling
`ApplyDust=true, NoiseFilterBias=0`. A two-session memory-only probe preserved
one unhooked reference and one hooked 6,316-byte TIFF; both have SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`.
The read-only external cave capture recorded flags `0x04` with one request
gate hit, no bias-accessor hit, and no CRGB noise VCALL. Request `+0x94` was
`1` and signed request `+0xB0` was `0`, proving this exact spelling takes the
alternate arm without active noise reduction. The durable offline-verifiable
bundle is `research/evidence/c519_noise_filter_bias_zero_v3/`. Other bias
values, dust combinations, active noise routes, and geometries remain
fail-closed.

The 1024×1024 endpoint comes from a native-valid 1032×1032 B4C3 source,
SHA-256
`343873d404bda0bb1c0706975198fa1758eeb4106bc08b05d326cfbbc3ec92ed`.
With the selected C519 record passed to the native save path, FlexColor emits
a 16-bit TIFF whose SHA-256 is
`115c70559699735336c595a9658b558d0286303ddc76bbcf38b507a41b17cb1e`.
Every native sample is exactly the captured Gamma 2.2 tail-LUT word shifted
left by two; its decoded RGB8 SHA-256 is
`68c2161ca55a23ac1fac27490a1e20929073ec251b2ed1b0a7d383c58d1abe27`.
All 12 overlaps among the native three-horizontal-by-five-vertical CGradient
windows agree exactly. The Python renderer therefore retains the complete
vertical halo and uses three horizontal passes, reducing runtime while
`flexcolor compare` remains at 0/3,145,728 differences. Other 1024×1024 C519
pairs remain rejected.

This is a synthetic geometry/path proof, not a genuine scanner-family sample.
Two attempted arbitrary-content 1024×1024 stress sources (fully random and a
smooth full-range phase pattern) made FlexColor fail before its render worker
started, so they produced no native oracle and add no exactness evidence. A
second native-valid or genuine source remains required to broaden that corpus.

The 1026×1024 endpoint extends the same native-valid chart by two active
columns. Its B4C3 mosaic has SHA-256
`872c5b2c6c0e78183fd23493a4c7bab5118ab6a8ac4cf3e6b0d781dcabcf8a42`;
the complete FFF and native TIFF have SHA-256
`71d6fcc2794381842d177a7093ced884000ffb13c9063b8a9570c1af0398d75c` and
`8a8aaebdaae137665963bc308ecfed5cf1390adf33b6fb89ca26ded45fb2b0e6`.
The decoded native RGB8 hash is
`15e92ed573e9359bfe96d88b52bfa6b2cb99f02111b19a0c278d237291c209d2`.

Native renders the 1058-wide descriptor in horizontal windows starting at
0, 480, and 960. The final window produces 66 live columns. In the first
204 owned rows, correction callbacks contain nine rows, so every 66×9 call
ends with two scalar pixels; later ten-row calls are divisible by four and
remain SIMD. Replaying those call boundaries fixes the sole former difference,
red at `(1024, 62)`, from 18 to native 17. The complete Python RGB8 output now
matches the native TIFF at 0/3,151,872 components. This is another synthetic
geometry proof and remains restricted to the proven full-source C519 cell.

The square 1026×1026 variant independently exercises a 205-row first owner
instead of 204. Its mosaic, FFF, native TIFF, and decoded RGB8 SHA-256 values
are respectively
`1b75fae5328aec7be12404875767fa4b2687bd65ad2ffd37fad59aa5e82f1ea9`,
`bc200736d8f23d3d53403067a96625e631124f61dd1057de9bcaadbd9e14aaaf`,
`09ef4593b6614c53a9e68e61e93de35bc493937d1d78cf85c38b7988c01bafd9`,
and `0e8bb830a5e1b6ecd9b3ebedcbb9c8b058b06815261af84594084c0985b57d44`.
The scheduled pure-Python output matches all 3,158,028 native RGB8 components.

The 1024×1026 vertical variant keeps a correction-aligned 64-column tail and
therefore matches with either whole-frame or native-scheduled correction. Its
mosaic, FFF, native TIFF, and decoded RGB8 SHA-256 values are respectively
`9c4b1a062eef3777b2aad6ec101147372a8f8de1b5c156dfbd2e8f33ae3986a4`,
`6a1bb0a92164152760289acf35a7ac1f5aeadcb6e1a31b05f4f5c1fdd4c32acd`,
`21a34750d9c90814a77e10d749a8f1868f7f9d9bc8171da65acb37383c96fb3c`,
and `6d8ebfceca0d263c337801e0623619d473988fb81652781b427c84ffcf6c7b64`.
The result is exact at 0/3,151,872 components.

The 1472×1472 chart proves a fourth horizontal tile: three 512-pixel inputs
own 480 output columns apiece, then a 64-pixel input owns the final 32.
Its mosaic, FFF, native TIFF, and decoded RGB8 SHA-256 values are respectively
`a34448f3cfd4367fec94e1c90d6f605f5f9f53edbbf70c76205122ea459c911a`,
`3e73dac266c04cc9dcf652153970bb5b34f76e0365c6530b8a802c51b091d794`,
`118dce7534bfa0757b1a1e73a5430bfb81cdd84e12a66eb1926277c682bacbe7`,
and `1181a4f1e4d25857428e4865547e26f6f5617b55b6e1780b03bfbd03aa9b9de7`.
Both whole-frame and six-band scheduled correction match native at
0/6,500,352 components.

The 1024×1248 and 1024×1250 charts pin the native vertical worker-count
transition. Their source SHA-256 values are respectively
`f899c821e5e9cd39fff05967a68d5747e32f4e401fc6f28545df2f0d1f083d19`
and `641b6f31e51b77b3579a4cf5ae2205636f004d2d6a463f6473d80247e09e32cc`;
the native TIFFs are
`7aaf7f11e6bd38dcc3e89ff1f5024d426b28965f64f3e955c5bcc5fed6fd193b`
and `afa5f18b72da2351ecfcca44167f330ec680ebf2e6e502f73a3997b60d6c9f6a`.
Height 1248 uses five owner bands of 249/249/249/249/252 rows, while height
1250 crosses to six bands of 208/208/208/208/208/210 rows. Python matches
native at 0/3,833,856 and 0/3,840,000 RGB8 components.

The 1024×2510 campaign proves the next scheduling boundary. Native caps the
candidate `floor(height / 250) + 1` count at eight workers, giving seven
313-row owners and a 319-row final owner. Each request keeps the 20-row halo,
but its processing origin is aligned down to four rows rather than merely to
the Bayer pair. All eight captured pre-repair descriptors, post-demosaic
requests, and corrected-X5 requests match Python exactly. The stitched X5
RGB14 and decoded RGB8 hashes are respectively
`8b98d170311811fc4f7c3bed9cc1219c6dd868016e6ab01db529ecb411c1d4ad`
and `54e2552b4d839cdf05df9b0f6a7c5a6ee76a83b90ae5fa799f92b51151fe5915`;
the final comparison is 0/7,710,720 components. Production applies the
eight-worker cap and four-row origin only after the full geometry has matched
the allowlist; neighboring heights remain rejected.

The 2048×2510 campaign proves the same eight vertical owners across five
horizontal demosaic tiles. The fifth request is 160 pixels wide and owns the
final 128 columns. Native and Python match in every captured pre-repair
descriptor (0/6,368,960 samples), raw-RGB request (0/17,141,760 components),
corrected-X5 request (0/17,141,760), stitched X5 owner (0/15,421,440), seam,
tail, and final RGB8 component (0/15,421,440). The source, native TIFF,
stitched-X5, and RGB8 hashes are `b13917ac68597db6737ae1afb67937d66234f92433fe3e6938d1bb57c241801f`,
`e0206ae8366e4aebf396aaa978f223c047b721d01b7ac2fa52373e3b47c9efc4`,
`cb1e832e6d1dc2edc68cb7836bc3732f43823dda9e1a8f1b9379f9131caa0a7c`,
and `277f0feff50464159c9abdb323d0b1b7cf8299d6ab47fa3824bd285a197ea629`.

The same frozen 2048×2510 cell is also the practical-size performance gate.
On the development host, its first 313-row owner band originally took 31.489
seconds and peaked at 122.9 MiB RSS: 28.658 seconds were spent in the five
gradient selectors. Preserving the native operation order while batching each
selector row reduced a representative 366×512 selector from 5.7–8.2 seconds
to a 0.132-second median, and the complete owner band to 3.663 seconds. Peak
RSS for that band fell to 99.6 MiB. The score windows now remain zero-copy,
descriptor correction no longer creates full Python integer lists, and halo
rows are copied with bounded NumPy indexing. All frozen selector, descriptor,
stitched-X5, seam, and RGB8 hashes remained unchanged. These are observations
from one machine, not throughput guarantees.

The raw-stage harness separately reports:

- Exact repair versus native pre-stage: 0/960.
- Rebuilt descriptor versus native pre-stage: 0/4,032.
- Post-correction versus serializer: 0/2,880.
- `CRawColorCorrection` replay versus native: 0/2,880.
- Bilinear negative control versus native: 2,809/2,880 differences.

The full Python suite reports 832 passed, 16 skipped, and 2 subtests passed.
The accepted input contract remains deliberately narrow and fail-closed.

### External adversarial review

The current implementation was reviewed with OpenCode using exactly
`openrouter/z-ai/glm-5.3-flash`. The review identified:

- Alignment-dependent noise dispatch as the highest-risk exactness boundary.
- Missing committed end-to-end threshold/random regressions.
- A malformed direction-count guard missing from one gradient stage.
- Invalid-crop fallback behavior in the raw IFD0 export path.
- Lower-risk provenance, compare-mode, and generated-DLL hygiene items.

The direction guard, invalid-crop behavior, regression hashes, IFD0-zeroing
proof, DLL ignore rule, and alignment-dispatch boundary were addressed.
A final focused OpenCode review was attempted but interrupted before returning
a result. No final clean peer-review verdict is claimed.

## 7. Corrections and retractions ledger

These corrections are part of the result, not embarrassing footnotes:

| Earlier interpretation | Final/current finding |
| --- | --- |
| SGILog RLE called Thunder/ThunderScan | It is PackBits-style byte-plane RLE; ThunderScan is a different TIFF codec. |
| `CGradientInterpolate` builds point curves | `CPointCurve` builds LUTs; `CGradientInterpolateSSE2` is the image demosaic engine. |
| Three-plus-point curve was a generic B-spline | Native knots/order reduce it to one global Bézier. |
| `0x703cf560` enforces curve-point spacing | It clamps/intersects a region of interest and was removed from curve generation. |
| Neg-gamma should round and clamp | Native x87 behavior truncates and the 8-bit builder preserves low-byte wrap. |
| Film `Gamma=2.0/2.2` conflicts with `NegVarGamma=0.2` | They are separate parameter families. |
| A modified `scsiscan.sys` was hidden in the installer | It never shipped in this web installer; the message is stale. |
| Overlay/cmdline canvas was a real rendered oracle | It was empty/checkerboard or a non-film-pipeline path. |
| Startup browser parsed directory contents | Observed opens were MRU validation; the browser did not enumerate the folder. |
| FCRP normal messages ended at an empty static vtable slot | Dynamic execution used a different runtime vtable and reached the event bridge. |
| Readiness globals needed to be set | Nonzero means busy/reentrant and causes defer. |
| FCRP Scan3f would run SaveFrom3f | It is control-plane acknowledgement only; local tasks produce TIFFs. |
| Clean W74 output proved the x44 split | Adversarial planes proved native SIMD continues through x47; split is x48. |
| Wine "out of memory" or a generated file proved CLI correctness | Only decoded RGB8 zero-difference comparison is accepted as proof. |
| A final OpenCode/GLM review returned `NO_ACTIONABLE_FINDINGS` | The follow-up was interrupted before a result; no final clean verdict is claimed. |

## 8. Code and artifact map

### Public-facing documentation

- [`README.md`](../README.md) — install, CLI, capabilities, and honest status.
- [`FLEXCOLOR_FORMAT.md`](FLEXCOLOR_FORMAT.md) — recovered file, profile, ICC,
  plugin, device, and firmware formats.
- [`FLEXCOLOR_JOURNEY.md`](FLEXCOLOR_JOURNEY.md) — chronological Days 1–6
  narrative and corrections.
- [`FLEXCOLOR_BLOG.md`](FLEXCOLOR_BLOG.md) — short public story of the project
  and why exact proof matters.
- This file — consolidated history, evidence, effort, handoffs, and present
  status.

### Committed engine and hardware research

- [`ENGINE_PIPELINE.md`](../research/ENGINE_PIPELINE.md) — class hierarchy and
  nine-stage pipeline map.
- [`FIRMWARE_X86.md`](../research/FIRMWARE_X86.md) — real-mode controllers,
  scanner mechanics, SCSI, FPGA, camera-back, and debug surfaces.
- [`FIRMWARE_ARM.md`](../research/FIRMWARE_ARM.md) — eCos ARM controllers,
  sensors, adapters, FireWire, storage, power, and boot threads.
- [`SCSI_CDB.md`](../research/SCSI_CDB.md) — host transport, CDB fields,
  commands, SRBs, mode pages, and SBP-2.
- [`MICROCOD_AND_VIRTUAL_SCANNER.md`](../research/MICROCOD_AND_VIRTUAL_SCANNER.md)
  — runtime firmware identities and the hardware-free task path.

### Committed Wine-oracle record

- [`SESSION_FINDINGS_fc9.md`](../research/SESSION_FINDINGS_fc9.md) — native
  reader/open path, crash chain, failed approaches, and wrapper correction.
- [`WINE_ORACLE_session2.md`](../research/WINE_ORACLE_session2.md) — cumulative
  Sessions 2–4 record, including FCRP framing and live dispatch.
- [`HANDOFF_flexcolor_oracle.md`](../research/HANDOFF_flexcolor_oracle.md) —
  first reproducible environment/patch/blocker handoff.
- [`HANDOFF_flexcolor_oracle_session5.md`](../research/HANDOFF_flexcolor_oracle_session5.md)
  — full protocol and local-task handoff.
- [`daybreak_findings.md`](../research/daybreak_findings.md) — independent
  static FCRP/event analysis and the corrected Scan3f wire layout.

### Current working-tree research

- `research/HANDOFF_flexcolor_oracle_s6.md` — Session 6 startup and task-cave
  continuation.
- `research/prototype_native_raw_stage.py` — B4C3, repair, descriptor, and
  correction boundary verifier.
- `research/prototype_pixel_correction*.py` — Bayer-phase native correction
  reconstruction.
- `research/prototype_gradient_stage.py` — recovered gradient-stage work.
- `research/emulate_pixel_correction.py` — instruction-oracle replay helpers.
- `research/verify_native_tail.py` — exhaustive RGB8 tail validation.
- `research/b119*` through `research/b129*` — progressively narrowed Wine
  bootstrap, staged-probe, manager, and native-callsite experiments.

### Python implementation

- `flexcolor/profiles.py` — film plist parsing.
- `flexcolor/lut.py` — sensor LUT-table parsing.
- `flexcolor/curves.py` — native point-curve/Bezier LUT construction.
- `flexcolor/render.py` — early recovered film-render stages.
- `flexcolor/threef.py` — TIFF/3F/FFF LogLuv and uncompressed RGB decode.
- `flexcolor/icc.py` and `flexcolor/iccapply.py` — ICC inspection and `mft2`
  application.
- `flexcolor/engine.py` — negative curve, sharpen, vignetting, and raw color
  stages.
- `flexcolor/scanner_fff.py` — scanner TIFF/private-tag reader.
- `flexcolor/scanner_preprocess.py` — exact Bayer correction stages.
- `flexcolor/scanner_noise.py` — exact supported native noise branches.
- `flexcolor/scanner_selector.py` — native gradient direction selector.
- `flexcolor/scanner_render.py` — exact supported B4C3-to-RGB8 renderer.
- `flexcolor/cli.py` — inspection, decode, render, export, and zero-tolerance
  compare commands.

### Dynamic and static helpers

The committed `research/re_dis.py`, `re_fcrp.py`, and `re_vft2.py` scripts
automate disassembly, FCRP inspection, and vtable reconstruction. The b-series
scripts preserve server, batch, protocol, reply-map, and deep-trace
experiments. `catch_exit.py`, `chain_probe.py`, `mission.py`, `trials.py`, and
`wine_oracle_repatch_wrapper.py` preserve the boot, wrapper, save, and failure
investigations. `prototype_green_lowflag.py` is the latest committed native
pixel-correction port.

## 9. Commit ledger

| Commit | Date | Recorded milestone |
| --- | --- | --- |
| `38bf5fd` | 2026-08-04 | Initial film profiles, sensor LUTs, engine math, package, CLI, Format, Journey, and Blog. |
| `52c477f` | 2026-08-04 | Day-2 engine class, gradation, neg-gamma, LUT, and 3FR notes. |
| `a6573be` | 2026-08-04 | LogLuv32/24 decoder, TIFF reader, converter, CLI, and tests. |
| `a88b441` | 2026-08-04 | Targeted gradation disassembly and then-current min-span interpretation. |
| `74b8636` | 2026-08-04 | x87 `CGammaNegCurve` LUT builder recovery. |
| `04e745a` | 2026-08-04 | Interpolation/gamma corrections and uncompressed FFF variants. |
| `cd2bae1` | 2026-08-16 | ICC/plugin/device/firmware sweep; global-Bezier curve closed; ROI correction. |
| `321b239` | 2026-08-16 | `scsiscan.sys` question closed, gamma parameters separated, mode pages mapped. |
| `0e89376` | 2026-08-16 | x86/ARM firmware, SCSI, ICC `mft2`, and engine pipeline studies. |
| `2611c1b` | 2026-08-16 | Runtime microcode identities and virtual/software-only scanner path. |
| `9eeb0ca` | 2026-08-17 | Strict scanner FFF reader, private tags, CLI, and 23 tests. |
| `0abd4ee` | 2026-08-21 | Negative curve, USM, vignetting, raw color correction, and tests. |
| `defb3f8` | 2026-08-24 | TIFF RATIONAL parsing and previously inert test repair. |
| `32e61c7` | 2026-08-25 | Wine Session 2: corrupted cave fixed, source ABI recovered, VC90 issue found. |
| `78a431e` | 2026-08-25 | Apparent self-exit reduced to runtime loading and stale Wine infrastructure. |
| `f16e531` | 2026-08-25 | Wrapper chain live-validated; DNG success/failure branch and browser caller mapped. |
| `96a3fa7` | 2026-08-25 | First full Wine-oracle handoff. |
| `a0cf514` | 2026-08-25 | MRU/listing behavior, thumbnail chain, and document-open loader mapped. |
| `ffd383e` | 2026-08-25 | FCRP server and SaveFrom3f task system discovered. |
| `c515d01` | 2026-08-26 | CNDK/FCRP protocol, live wire types, and runtime dispatch recovered. |
| `fe8cb81` | 2026-08-26 | Scan3f handler reached; error 115 decoded as defer/retry. |
| `bb6175e` | 2026-08-26 | Controller link injected; synchronous processing returned zero. |
| `0fe2edd` | 2026-08-26 | Remote Scan3f proven control-only; local task routes isolated. |
| `9ad5755` | 2026-08-26 | Session 5 self-contained protocol/task handoff. |
| `7d7e843` | 2026-08-28 | Green low-flag pixel-correction phase ported. |

## 10. Test and proof progression

- Initial profile/render tests were self-contained and shipped without vendor
  data.
- LogLuv32, LogLuv24, RLE, and TIFF round-trips received synthetic tests.
- ICC `mft2` parsing/application reached 11/11 tests against available real
  FlexColor profiles.
- The committed scanner FFF reader introduced 23 targeted tests and reported
  a 39-test full suite at that milestone.
- The RATIONAL repair restored four tests that had been silently misconfigured.
- Current exact-render tests include frozen RGB hashes, IFD0 independence,
  malformed direction masks/counts, randomized correction checks, threshold
  fixtures, multiple geometries, and tile stitching.
- The present working tree reports 832 passed, 16 skipped, and 2 subtests passed,
  plus the separate
  raw-stage and native-TIFF comparisons listed
  above.

## 11. What is and is not claimed

Claimed for the explicitly accepted and oracle-proven scanner path:

- Pure-Python execution from B4C3 scanner samples to decoded RGB8.
- No Wine, FlexColor DLL, or scanner hardware required at runtime.
- Zero-tolerance matching for the listed native fixtures and stage oracles.
- Fail-closed behavior for unsupported settings and geometries rather than
  approximate demosaicing.

Not claimed:

- Universal support for every FFF variant, scanner model, crop, orientation,
  gain, film setting, or allocation-dependent native branch.
- Creation of new physical scans without scanner hardware.
- That an arbitrary unsupported negative can be labeled exact because it
  happens to look plausible.

## 12. Attribution

The project is directed and curated by Rohan Pandula. A large portion of the
research, implementation, testing, experiments, and prose was produced with
LLM assistance. The repository preserves the evidence needed to inspect and
reproduce those conclusions. The human-effort estimate describes approximate
equivalent engineering effort; it is not a claim about literal hours spent by
one person.

## 13. Final gate results

- All admitted native-TIFF comparisons in the table above report zero
  differing RGB8 components and maximum delta zero; the pointer-dependent
  80×48 case is rejected.
- The raw-stage harness reports 0/960 repair, 0/4,032 descriptor rebuild,
  0/2,880 post-correction/serializer, and 0/2,880 raw-color-correction
  differences. The bilinear negative control remains 2,809/2,880 different.
- The recovered gamma tail matches all 16,384 inputs and 0/2,880 fixture
  components.
- `py_compile`, the 832-pass test suite, and `git diff --check` pass.
- The live oracle DLL was restored and verifies as SHA-256
  `f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
