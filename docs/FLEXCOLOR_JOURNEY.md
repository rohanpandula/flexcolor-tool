# FlexColor 4.8.9.1 — unpacking the Flextight software

The running story, chronological. The sibling
[noritsu-tool](https://github.com/rohanpandula/noritsu-tool) log is
`../docs/JOURNEY.md` there; this is the second vendor in the same line of work:
same questions, different machine.

## Day 1 — "here's the software"

The ask was simple: someone pointed at
`https://cdn.hasselblad.com/archive/2017/10/fc4891win.zip` — the FlexColor
4.8.9.1 Windows installer from Hasselblad's archive CDN — and said "do
everything you can to extract the fun stuff."

FlexColor is the driver software for the Hasselblad/Imacon **Flextight** film
scanners (X1/X5, and the 343/848/949 sensors). These are the famous high-end
drumless scanners with a cherished look. If the Noritsu question was "what does
the LS-600's RD5X engine do to a negative?", the Flextight question is the same
for this machine.

## The installer kept being another installer

`fc4891win.zip` was a 32 MB zip with one file: `SetupFlexColor4891.exe`. That
turned out to be a **WinZip self-extractor** — `unzip` read it directly in one
step (83 embedded files, one EOCD). The payload was a bootstrap: a 23.7 MB
`fc/FlexColor_v4891_Installer.exe` plus VC++ redistributables.

The nested installer wasn't a zip. Signature scan found an **MSI database**
(CFB) and an **MSCF cabinet**. `msiextract` choked on the sliced MSI, so 7-Zip
Plus raw CAB extraction won: the `MSCF` header at `0x18b600` with
`cbCabinet=22090807` sliced out and `7zz x` unpacked **231 files, ~50 MB**.

## The fun stuff

Inside the cabinet:

- **`FlexColor.dll`** (10.5 MB) — the engine.
- **~100 per-film profiles** — Apple plist XML, one per film stock. Portra
  160 NC and VC, Portra 400 NC/VC, Gold, Royal Gold, Tri-X, Plus-X, T-Max,
  XP2, Superia family, NPS/NPH, Ilford Delta/FP4/HP5/PanF, Konica, Agfa,
  Mitsubishi, Polaroid… each a full `ImageSetting` dict.
- **Per-sensor LUTTable color profiles** — `LUTTable39MPC.xml` and friends:
  3×3 color matrices, white points, clip points, and four 18,690-float
  calibration LUTs.
- **ICC profiles** — Flextight / Hasselblad / Leica DMR.
- **Firmware + CCD calibration** — `ccd.BIT`, `main.BIT`, `MICROCOD.3XX`,
  `pgacode*.bin`, `fwcode.bin`.

## What the formats turned out to be

The film profiles are plain plists (`ImageSetting → ImageCorrection`). The
signature fields: `FilmType` (1 color / 2 B&W), `Mode`, `Gradations` (7 tone
curves, each a `Points` list of `(X, Y, DY)` on 0..255), `EndPoints`, a
36-value `ColorCorr`, ICC-profile refs, USM + gradation settings.

The LUTTable profiles are `ColorProfile` v2 plists: `mf`/`mfd`/`mt` 3×3 color
matrices, white points, clip points, and four 18,690-float LUTs per sensor.

And the profiles differ *meaningfully*: Portra 160 NC ships a real 4-point
S-curve; Tri-X, Superia and Gold default to linear. So these encode the actual
per-film character, not generic placeholders.

This gave a working tool: parse a film profile, apply its gradation curves to
a linear scan. The full engine math (how the matrices + LUTs are consumed,
the `.3fr` decode) is the next step, but the format — the part presets guess
at — is recovered and in the repo.

## Where this goes

Same trajectory as noritsu-tool: format recovered → engine decompiled → a
faithful renderer + calibration against real machine outputs. And — as with
Noritsu — a single real **negative → Flextight-output pair** would let us
calibrate the whole thing end-to-end and finally pin down the "Flextight look"
computably.

---

## Day 2 — the engine's math (the overnight pass)

With the formats mapped, the next overnight target was the engine itself:
recover *how* those profiles and LUTs are consumed, not just what they mean.
`FlexColor.dll` is a 10.5 MB, 32-bit, **stripped** C++/MFC app (CxImage-based) —
only 5 named exports survive (`RunFlexcolorDLL`, `OLEInitialise…`, `SetVMBaseAddress`,
`SetCmdLineArg`). Everything else is nameless, so the pass leaned on RTTI and
direct disassembly (Kuna), with a subagent doing the exhaustive mapping.

What came out — the hard-won bits:

**(1) RTTI class map.** Locating the `.?AV...@@` type descriptors gave the class
skeleton: `CCurvePoint`, `CCurve`, `CContrastBrightnessCurve`, `CGammaCurve`,
`CGammaNegCurve`, `CAggregateCurve`, `CContrastCurve`, `CBufferedCurve`,
`CGradientInterpolate(+Optimized/SSE2)`, `CHistogram`, `CFilmCurve`,
`CGradation`, `CCaptureFetcher3fr`, `CCameraCalibration`, `CCalibrateLineHandler`,
`CDeviceColorProfileCache`, plus the whole dialog family.

**(2) Gradation math.** The `Gradations` points are stored 16-bit and the engine
normalises them (`>>2`, i.e. the 0..255 profile domain becomes a 0..1023
internal space), enforces a **minimum 16-unit span** between points
(`0x703cf560`), and builds **256-float per-channel LUTs** (class vtable
`0x7071a7b4`, ctor `0x702af270`, 0x404-byte objects). The channel apply is a
per-channel 16-bit `out = table[in]` for R/G/B (`0x702f4270`). CGradientInterpolate
is the point→LUT interpolator; SSE2/Optimized are the runtime-picked variants.

**(3) Neg-gamma.** `CGammaNegCurve` implements the color-negative inversion:
`pos = (1 − ((x − EndPoints[0]) / (EndPoints[1] − EndPoints[0]))) ** (1/Gamma)`,
with `Gamma` = the profile's `<Gamma>` (default 2.0).

**(4) Aggregate composition.** `CAggregateCurve` composes the stages:
`final(x) = ContrastBrightness( GammaNeg( Gradation(x) ) )` — the exact stage
order to replicate.

**(5) LUT-table math.** The 18,690-float LUTs are **2 × 105 × 89 grids** (Cb ×
Cr, counts from `CbE−CbS+1`, `CrE−CrS+1` — e.g. `LUTTable39MPC`: Cb −20..84,
Cr −32..56). Indexing: `norm = raw/DivFactor(32)`, `idx = crix*105 + cbix`.
The `mf/mfd/mt` 3×3 matrices apply as matrix × RGB, with `vf/vt` white-point
scales.

**(6) `.3fr` decode.** The raw format is a TIFF-family container with an
embedded **libtiff SGILog/LogLuv** codec (`LogLuvDecode32`, `SGILogEncode`),
Thunder-style RLE (run `b−0x7e`, bitpos cycling 0x18→0x10→0x08), and
LogLuv32 → XYZ. So a `.3fr` reader is a bounded, well-specified project on its
own.

That pass became `flexcolor/render.py` — a working pipeline implementing the
recovered stages (gradation LUT → contrast/brightness → neg-gamma → optional
LUT table + color matrix), a CLI (`profiles|profile|lut|apply|render`), and
`test_render.py`, all verified against the real Portra profile. The repo was
committed and published: `github.com/rohanpandula/flexcolor-tool`.

Remaining, honestly: the *exact* per-point interpolation formula (DY semantics)
and the neg-gamma shape are reconstructed from class composition + defaults,
not line-for-line assembly — confidence high, not absolute. And the visual
truth still needs the one thing no amount of static RE can fake: a real
**Flextight neg→output pair** to calibrate against.

---

## Day 3 — decompiling the gradation path (x86, headless Ghidra)
Follow-up to Day 2's structural findings. The engine `FlexColor.dll` (x86,
ImageBase `0x70000000`, stripped) was decompiled via Ghidra `analyzeHeadless`
with `-noanalysis` + targeted post-scripts on known VAs.
Confirmed from disassembly:
- **Per-channel 16-bit LUT apply is real** — `0x702f4270`:
  `dst[i]   = LUT_R[px_i]`, `dst[i+1] = LUT_G[...]`, `dst[i+2] = LUT_B[...]`,
  stepping by 3 over the R/G/B interleave. The tables are indexed by the
  16-bit pixel value (65536-entry, 16-bit out), not 256-float as previously
  assumed — the exact tone/contrast stage is a big per-channel LUT.
- **`>>2` domain normalization** — the gradation path shifts 16-bit samples
  right by 2 (`0x702d3cf0`), confirming the "0..255 -> 0..1023" internal space.
- **min-span 16 expansion recovered exactly** — `0x703cf560`: for adjacent
  points with `gap < 16`, both endpoints are pushed apart by
  `(16 + 1 - gap) / 2` around the midpoint, then clamped to the curve bounds.
  Implemented verbatim as `render.normalize_segment`.
- **Gradation process entry** `0x702d3cf0` and the class vtable map at
  `0x7071a7b4` recovered (accessors + iterator + buffer-init); the adjacent
  out-size/downsample helpers `0x702ed190`/`0x702ecfb0` are a box-average
  path (3-channel ushort sum + divide), not the curve interpolator.
- **The neg-gamma LUT builder recovered** — `CGammaNegCurve` method @`0x70266310`
  builds a 256-entry 8-bit LUT with an x87 `_CIpow` loop (`0x7061c4a2`):
  `lut[i] = round( gamma ** ((i/scale)**2 - 1) * 255 )`, where the exponent
  `gamma` is validated to `[0.099, 10.1]` (fallback `0.2` = 1/Gamma) and
  `scale` is `255.0` (or `275.5` in the alternative branch). So the curve is
  **power-law via the CRT `pow`**, not a spline. Implemented as
  `render.gamma_neg_table`. (The exact base/exponent orientation was pinned
  from the `DE E1 FSUBRP` byte sequence and the MSVC `_CIpow` ST(0)^ST(1)
  ABI.)
Still open, honestly:
- The **exact (X,Y,DY) -> LUT interpolation** lives in the SSE2-optimized
  `CGradientInterpolate` class, reached through dense indirect/vtable calls
  and partly through image-scaling helpers, and its RTTI strings appear
  multiple times (debug + typeinfo), making the type-descriptor -> vftable
  walk ambiguous. Recovering it line-for-line needs either deeper static
  tracing or — decisively — a real `neg -> Flextight output` pair to fit
  against.
- The **neg-gamma signature** (`CGammaNegCurve`) likewise benefits from a real
  sample; the composition `ContrastBrightness( GammaNeg( Gradation(x) ) )`
  from Day 2 is well-supported by `0x702d3cf0`'s structure.

---

## Day 4 — autonomous research pass (multi-agent)

Two parallel research agents (one binary-RE, one web) to settle the open
interpolation question. Summary of what landed:

**Binary RE (Karpathy-style fresh-context agent):**
- The earlier `CGradientInterpolate` vftable was *correct after all*; the
  "spurious" check missed `C7 06` (`mov [esi], vptr`) ctor sites. But the real
  finding: **CGradientInterpolate is the image-side LUT-apply processor**, not
  the point->LUT interpolator. The concrete SSE2 subclass is
  `CGradientInterpolateSSE2` (vftable `0x7071a774`); Optimized is abstract.
- The **control-point -> LUT interpolation lives in `CPointCurve`** (vftable
  `0x707198b0`): vf7 `0x70268d60` builds the 256-byte LUT, vf8 `0x70268fc0`
  the 16384-entry 16-bit LUT. Formula:
  - **<= 2 points: linear per segment (certain):**
    `LUT[x] = y0 + (x-x0)*(y1-y0)/(x1-x0)` (integer ramp in the binary).
  - **>= 3 points: recursive de Boor B-spline basis (medium confidence)** —
    knot-interval base case (degree-0) + decrementing order + `(x-t)/span`
    weights; interpolating-vs-approximating not fully closed.
- Control-point records: 20 bytes at `this+0x24` (X=byte+0, Y=byte+1,
  **DY=double at +4**). **DY is never read by any LUT builder** — it is a
  slope/tangent parameter used outside the tone-LUT math (curve editor
  rendering). Honest open item.
- `CGradation` vftable is `0x7071d840` (not `0x7071a7b4`, which is
  CHistogram); its 65536-entry per-channel tables are built by
  `0x703245e0` (evaluate curve at x=i/65536 via a power/rational `0x70324920`,
  then piecewise-linear map -> 16-bit). Also: `0x702d3cf0` belongs to
  `CImageConverterOffscreen`, and `0x703cf560` is likely a **region-bounds
  min-size clamp** rather than a control-point span (attribution of
  `render.normalize_segment` now in doubt).
- **Neg-gamma confirmed with two corrections**: the expression is
  `(byte) trunc_toward_zero( 255.0 * (1/gamma)^(1-(i/scale)^2) )`
  (= `gamma^((i/scale)^2-1)`), with FPU RC=round-to-zero and **low-byte wrap**
  (values > 255 wrap mod 256, not clamp). `render.gamma_neg_table` updated
  accordingly. Constants read: scale 255.0 (default) / 275.5 (alt), gamma
  default 0.2, validation [0.099, 10.1].

**Web research:**
- **3F/FFF format**: Hasselblad manual confirms 3F = extended TIFF (raw 16-bit
  + settings history + preview + IPTC). No open-source decoder for the SGILog
  variant exists — ours is the only one. A second real-world variant exists:
  **uncompressed 16-bit RGB, big-endian, compression 1** (firenzemc/imaconfilm)
  — `threef.py` now decodes this too (LE/BE, 8/16-bit).
- **LogLuv32 decode fully confirmed** against libtiff `tif_luv.c` + Greg Ward's
  page. Only label fix: the RLE is **PackBits-style plane-split**, not
  ThunderScan (`COMPRESSION_THUNDERSCAN=32809` is a different codec) — relabeled.
- **Pipeline**: FlexColor manual describes gradation points as *gravity points*
  that pull the curve (consistent with B-spline approximation, not
  through-points). Gamma default documented 2.0 (4.0 manual) / 2.2 (4.5
  addendum) — **discrepancy vs our fallback 0.2 (=1/Gamma)**; reconciling
  needs a real profile/sample. ColorPerfect documents that setting UI Gamma to
  1.0 does *not* linearize (a hidden compensation curve survives) and that 3F
  leaves the plugin gamma-encoded 2.2/1.8 — independently confirming the
  hidden power curve exists.

Open after this pass: exact B-spline basis orientation (interpolate vs
approximate) for >= 3 points; DY's real consumer; the gamma-parameter
reconciliation (0.2 vs 2.0/2.2); and end-to-end validation against a real
3F/FFF file + its FlexColor positive.

---

---

## Day 5 — the unturned-stones pass (everything except real samples)

A deliberate sweep of everything the first four days catalogued but never
opened: the 15 ICC profiles, the Photoshop plugin, the device/transport
layer, the firmware blobs, and the two attribution doubts left in Day 4.
Tooling: Ghidra 12 headless (JDK 21), capstone, pefile.

**ICC profiles — parsed, and one hypothesis corrected.** New module
`flexcolor/icc.py` (+ `python -m flexcolor icc <file>`). The
`Hasselblad_250GCR_40K90`-style files we'd guessed were devicelinks are
**output-class CMYK→Lab press profiles** (name = total-ink % / GCR % /
black-start %; "Skel" = skeleton black curve). The real "Flextight look"
lives in the per-sensor input profiles: RGB→Lab, 17³ lut16 A2B tables,
515-point measured TRC S-curves and 3×3 colorants. `Flextight_Input` alone
is a plain γ1.797 — the family confirms 1.8-era encoding for the generic
path. `Hasselblad_RGB` is a wide-gamut D50 γ2.2 working space (red primary
wider than Adobe RGB).

**Photoshop plugin — the oracle was vanilla all along.** `Imacon_3f(.8bi)`
v1.3 (Hasselblad 2010) embeds a 3.6/3.7-era **libtiff with the SGILog
codec** — the same `tif_luv.c` math `threef.py` mirrors. Decompiled
`PluginMain` (standard PICA selector dispatch) and scanned both binaries:
**no gamma constants, no ICM imports, no RGBA-interface strings**. The
plugin decodes strips and hands raw data to Photoshop untouched — the
"hidden compensation curve" ColorPerfect reported is not in the plugin.

**Device stack — mapped end to end.** INFs + `HasDeviceLink64.dll` (RTTI:
`SCSIScanClient/Server`, `SCSICommandSend` via DeviceIoControl) + FlexColor
strings give the full chain to the Windows in-box `scsiscan.sys` and out to
SCSI/SBP-2 FireWire — the whole 1996–2010 fleet, iXpress backs included.
Two catches: FlexColor insists on **its own modified scsiscan.sys** (not
among the 231 files — it's inside the unexplored inner installer), and
`DebugDlg.dll` hides a developer property sheet (Calib/Color/ID/**LCAC**)
behind a "DebugCommandoKey" position combo.

**Firmware — every blob identified.** x86 real-mode OS + loader (Cyrix
0x22/0x23 config ports ⇒ MediaGX/Geode-class SoC) for the middle
generations, **ARM firmware** (`OSCodeCC*.bin`) for the newest, and two
FPGA dynasties: XC3020/XC4040 ("Stamp"/"ZuluFpga" headers, 1990s) and
Spartan-II-era bitstreams (`0FF0` preamble + `aa995566` sync) with
per-function images (ccd/main/bank/link, `p3*` = Flextight III).
`Chinese_*.bin` turned out to be "AuxFont" UI glyphs.

**The Day-4 doubts — both settled by decompilation.**

- `0x703cf560` is a **region-of-interest rect clamp** (min 16-unit width/
  height, then intersect with a bounding rect) — nothing to do with control
  points. `render.normalize_segment` re-documented as such and removed from
  the gradation path (it was mis-applied there).
- The ≥3-point curve question is closed: `CPointCurve::vf7` (@0x70268d60)
  builds a knot vector `[0]×n + [1]×n` (@0x70269860) with order n, then
  evaluates a **textbook Cox–de Boor recursion** (@0x702699e0) at
  t = k/255 (divisor constant at 0x707336f8 = 255.0). Knots `[0…0,1…1]`
  with order n is the **Bernstein/degenerate case: a single global Bézier
  over all control points** — approximating (the manual's "gravity
  points"), endpoints interpolated, sampled at 255 t-steps with integer-DDA
  linear fill between samples and a tail ramp to (255,255). The ≤2-point
  path is the same DDA directly between adjacent points — confirmed at
  instruction level. `DY` is the curve-editor tangent (handle) data, never
  read by the LUT builders. Implemented as `curves.bezier_lut` /
  `curves.engine_lut` (validated against de Casteljau in `test_day5.py`).

**Still open after Day 5:** end-to-end validation against a real 3F/FFF
sample pair (deliberately deferred), the gamma-parameter reconciliation
(0.2 vs 2.0/2.2 — the ICC family's 1.797/2.2 mix adds context but doesn't
settle it), the modified `scsiscan.sys` inside the inner installer, and
deeper disassembly of the ARM/x86 scanner firmware (each its own project).

---

## Day 5, round 2 — scsiscan.sys settled, gamma closed, mode-page map

**The missing scsiscan.sys — settled: it never shipped.** The inner
`FlexColor_v4891_Installer.exe` (23.7 MB PE bootstrapper) carries an MSCF
cabinet at 0x18b600 (22,090,807 bytes) whose 231 files are *byte-identical in
roster* to the already-extracted set — no `.sys` anywhere, and no "scsiscan"
string in the whole bootstrapper. The driver catalog (`hasselblad_x86.cat`)
doesn't cover a scsiscan.sys either. Conclusion: FlexColor 4.8.9.1's web
installer relies on the Windows in-box scsiscan.sys; the "install the
scsiscan.sys that comes with the FlexColor installer" error text is stale
CD-era messaging. Loose end closed as a non-issue.

**Gamma reconciliation — closed (category error).** Decompling the
CGammaNegCurve builder pair settles it: @0x70266310 (256-entry) and
@0x702664e0 (16384-entry 16-bit variant — new find) read their knob from a
**name-keyed parameter store**: `NegVarGamma` (default 0.2, validated
[0.099, 10.1]) with the exponent formed as 1/NegVarGamma, plus a
`StretchNegGamma` parameter (default 1.0, validated (1.01, 1.11)) that
multiplies the scale. Constants from .rdata:

| constant | value |
| --- | --- |
| 8-bit scale | 255.0 (alt 275.5 when a this+0x1c→0x518 flag is set) |
| 16-bit scale | 16383.0 (alt 17700.0) |
| 16-bit default NegVarGamma | **100.0** (effective base 1/100) |

The film plist's `Gamma = 2.0` is a *different parameter* (display/scanner
gamma — cf. `NoScannerGamma`, `SetGrayProfileGamma` strings). The manual's
UI 2.0/2.2 and the neg-curve 0.2 were never in conflict; they are separate
knobs. `render.gamma_neg_table_16` added.

**SCSI mode-page map (stone C).** `CScannerSCSI`'s ctor reveals the vendor
config surface — 45 `CModePage*` classes with their page codes assigned in
the constructor: Mainboard 0x19, Conf 0x2F, ExtConf 0x0F, Drum 0x5B,
MotorConv 0x17, ScannerStatus 0x0C, Registry 0x06, MotorTable 0x04, plus
CCD, Calibration, Focus, Timing, Capture/Capture2, DataSelection,
EEPROM/BackEEPROM, ShortStatus/Status/Status2, LiveVideo, DebugFeatures —
and the non-scanner families: Leica DMR (Body/Capture/Display/EEPROM/ID)
and iXpress backs (Card, CardFAT, FAT, Disk, LogicalDisk, Memory/Memory2 —
the back presents as a disk on the SCSI bus). Base class `CModePage`
stores the page code and allocates page+8 buffers (MODE SENSE/SELECT
shaped). The `SCSISCAN_CMD` IOCTL payload structure (SrbFlags, CdbLength,
SenseLength, TransferLength) is confirmed by the debug dump string. The
exact per-opcode CDB table (which commands move scan data) remains open —
the entry points to chase are the CModePage vtable read/write methods and
`SCSIScanClient::SCSICommandSend` in HasDeviceLink64.dll.

---

## Day 6 — the no-hardware pass: negative curve, sharpening, vignetting recovered

With no scanner and no neg→output pair available, this pass closed every
remaining stage that pure static RE can close. Tooling shift that made it
work: Ghidra 12's headless Jython is gone, but **PyGhidra** (pip) drives the
decompiler from Python against the already-imported project — targeted
`CreateFunctionCmd` + `DecompInterface` per VA, no full auto-analysis.

**(1) CNegativeCurve — the real negative inversion curve, closed.**
Vftable `0x707198fc`; builders `0x70266ac0` (16384-entry 16-bit) and
`0x70266ca0` (256-entry 8-bit). Not a gamma at all — a **piecewise quadratic
through (0,0), (a·64, b·64), (16383,16383) with unit slope at all three
anchors** (C¹ continuous):

- left of a: `v(x) = ((a−b)/a²)x² + (1 − 2(a−b)/a)x`
- right of a: `t = x − a·64`, `v(t) = ((max−b−hi)/hi²)t² + t + b`, `hi = max − a·64`

`a`,`b` are floats at this+0x20/0x24 (8-bit-domain units). The pipeline ctor
(@0x702d5adb, found by vtable-xref) writes **per-channel defaults:
R(108.0,145.1) G(141.8,124.0) B(146.7,90.4)**, generic fallback (128,128).
Overflow quirks preserved: 16-bit builder clamps right-segment overflow to
0x4000 and zeroes left-segment; 8-bit builder zeroes both. Disabled state =
identity ramp. Implemented as `engine.negative_curve_lut` /
`engine.apply_negative_curve`.

**(2) CSharpen family — the USM stack, closed.**
- Kernel (`BuildKernel`): truncated sampled Gaussian, `w[i] =
  round(exp(-(i/σ)²)·10000)` for i∈[−4,4], keep >1000, min 3 taps, radius ≤4.
  Constants: scale 10000.0 @0x70733680.
- Gate LUT_B (@0x7036d9a0): soft threshold, T = profile USMDarkLimit<<6,
  knee r = max(T>>2, 128); ramp 0→255 across [T−r, T].
- Tone LUT_A (@0x7036d590): quadratic through (0,0),(P,Q),(16383,16383),
  slope 3 at P; P = USMNoiseLimit<<6 clamp 16383,
  Q = clamp(1638400/(mode+100), [1000,10000]); overflow entries take the raw
  mode value (yes, really); optional table inversion flag.
- Combine (gate eval @0x7036da80): `f = LUT_B[|sharp−blur|] · LUT_A[sharp] /
  25500.0` (divisor @0x70734620), then
  `out_c = clamp14(in_c + amount_c · f · (in_c − blur_c))`.
- Configure mapping to film profiles confirmed: sigma = USMRadius·0.05
  (clamp 1.0), amount_c = USMAmount·USMColFactor_c/100², threshold =
  USMDarkLimit<<6 (Gold_100's 10 → 640 matches the hardcoded default).
- CSharpenYcc (@0x7036fa30 decompiled): luma-only variant — one shared delta
  added identically to R,G,B (hue-preserving). The "IIR" suspicion is dead:
  the whole family is separable FIR.

Implemented as `engine.sharpen_kernel / gate_lut / tone_lut / unsharp_mask`
(with `luma_only=True` selecting the Ycc behaviour).

**(3) CVignettingAnalysis — model identified.** Piecewise-linear radial gain
field in **r²**, bin edges at multiples of **149 px** squared (breakpoint
tables @0x706D4138/@0x706D4190, 16 live bins, dead zone r≤149 px gets base
gain), per-bin {u16 base, i32 Q16 slope}, applied directly or as separable
gx(x)·gy(y)/8192 (@0x704f8630). Per-zone gains are *measured* calibration
data (`Analyze` @0x704fa0f0 fits them from flat fields and dumps a log with
`0x200000/gain[i]` per zone). Implemented as `engine.vignette_gain_map` with
the recovered bin geometry.

**(4) CRawColorCorrection — layout closed.** Version-gated record (v6):
per-channel f32 gains (+0x0C), row-major 3×3 f32 matrix (+0x18), WB doubles
(+0x48/+0x50), stored per light-source channel with 36-byte stride in the
consumer (+0x14). Hardcoded default matrix recovered from .rdata:
[[1.7559,−0.7549,−0.0015],[−0.4504,1.8143,−0.3644],[0.3262,−0.9672,1.6405]].
Implemented as `engine.raw_color_correct`.

Also this session: repo synced with flexcolor-tool-public (Day-5 arc);
Ghidra headless workflow replaced with PyGhidra scripting
(`pdecomp.py`); sharpen/vignette/raw-color disassembly passes delegated to
parallel agents and cross-checked against decompilation.

**Still open (genuinely needs hardware or samples now):** end-to-end
calibration vs a real Flextight output; the CSharpenYcc external color-coef
provider wiring ([+0xF4] object); C2DIIRFilter coefficients (separate
family, unused by the main USM path); exact per-opcode SCSI CDB scan-data
table; firmware deep-dives. Everything recoverable from the binary alone is
now recovered and encoded.
