# flexcolor — the Hasselblad Flextight negative pipeline, unpacked

A parser + light processing library for the **Hasselblad/Imacon FlexColor**
film-scanning software (the driver behind the Flextight X1/X5, the 343/848/949
sensors and the iXpress backs). The scanner code ships the per-film *recipes*
as plain plist XML, and the per-sensor *calibration* as plist color profiles —
this repo parses both, recovers their structure, and can apply a film
profile's tone curves to a linear scan.

```
python -m flexcolor profiles path/to/FlexColor/curves
python -m flexcolor profile  Kodak_Portra_160_NC.xml
python -m flexcolor lut      LUTTable39MPC.xml
python -m flexcolor icc      Flextight_X5_949.icc --trc redTRC
python -m flexcolor apply    Kodak_Portra_160_NC.xml in.tif -o out.tif
python -m flexcolor fff      scan.fff --bits 8 -o scan.tif
python -m flexcolor fff      scan.fff --x5-out scan-x5-rgb14.tif
python -m flexcolor invert   scan-x5-rgb14.tif --input-space scanner-x5-rgb14 -o alternate.tif
python -m flexcolor invert   linear-negative.tif --input-space linear-rgb -o positive.tif --base-rect X Y W H
python -m flexcolor invert   linear-negative.tif --input-space linear-rgb --film-base R G B --preview-x5-clear-base 10640 7131 5184 -o base-anchored-preview.tif
python -m flexcolor calibrate-x5 paired-measurements.json -o camera-to-x5.json
python -m flexcolor compare  cli.tif flexcolor-reference.tif
```

## Diavert / Inversa

The exact scanner path and the camera path use separate input adapters and meet
at corrected X5 RGB14. All three entry routes call the same exact C519 RGB14
color-tail engine; scanner-specific raw/demosaic and halo-aware USM stay inside
their adapters:

- Scanner FFF: B4C3 mosaics use the recovered raw pipeline; admitted direct
  RGB16 files stream through the same exact LUT tail. `fff --x5-out` exposes
  either path at corrected X5 RGB14 so it can feed `invert` with independently
  selected output color science. Native FlexColor comparisons remain
  zero-tolerance.
- Camera or white-light input: Sony ARW/CFA DNG, genuine three-plane LinearRaw
  DNG, caller-declared linear RGB TIFF, and three narrowband RGB-light RAW
  captures are decoded without white balance, a camera color matrix, gamma, or
  a falsely attached working-space ICC profile. TIFF RGB input requires an
  explicit `--input-space` declaration and is rejected if its photometric or
  color/transfer tags contradict that contract.

A genuine DNG (`DNGVersion` in IFD0) is dispatched by its raw IFD rather than
its filename. CFA raw remains on the camera-native RawPy path. A full-resolution
`PhotometricInterpretation=LinearRaw` IFD is decoded directly with tifffile,
whether it is IFD0 or a SubIFD below an RGB preview. RGB DNG IFDs are previews
(sRGB by default in the DNG specification) and are never admitted as linear
input. For compatibility, an ordinary RGB TIFF carrying a `.dng` suffix but no
`DNGVersion` can still use the caller-declared TIFF path.

The LinearRaw adapter deliberately admits a narrow, auditable subset: exactly
one full-resolution raw IFD; Orientation 1; three RGB-ordered samples with no
extra samples; chunky or separate planes; uncompressed byte-aligned unsigned
8/16/32-bit samples, or 32-bit integer/float Deflate when the DNG 1.4
compatibility tags permit it. It requires explicit three-value `BlackLevel` and
`WhiteLevel` tags and normalizes each plane independently to finite float32
`[0, 1]`. Non-default crop/scale/interleave, linearization tables, black-level
deltas, opcodes, transfer functions, ICC profiles, lossy compression,
lossless-JPEG/JPEG-XL, and packed or unsupported sample encodings fail closed.
`ColorMatrix1` is validated as required DNG provenance but is recorded and not
applied: LinearRaw remains camera-native and only a measured X5 calibration may
perform that downstream transform.

For three flashlight captures, file order does not identify color: the adapter
measures the camera-native response and assigns the red-, green-, and blue-light
frames before registration. The explicit flag documents the intent:

```
python -m flexcolor invert red.arw green.arw blue.arw --rgb-lights \
  --base-rect X Y WIDTH HEIGHT -o positive.tif
```

`--film-base R G B` accepts a separately measured clear-film base.
`--base-rect` instead measures a verified homogeneous clear-film patch in the
aligned input; a boundary or mixed film/no-film region biases color. The two
options are mutually exclusive.
Without an X5 calibration, omitting both fails closed. `--uncalibrated-preview`
explicitly opts into a 99.9th-percentile whole-frame estimate for rough
inspection only. Calibrated runs require one of the measured base options and
never use that whole-frame heuristic.

When measured camera and X5 clear-film bases exist but paired scene samples do
not, `--preview-x5-clear-base R14 G14 B14` offers an explicitly uncalibrated,
base-anchored preview. It requires `--film-base` or `--base-rect`, applies an
identity density mapping, and never falls back to whole-frame estimation. For
the current Superia base scan, the measured example is `10640 7131 5184`;
these values are caller data, not built-in defaults. This can reduce a global
cast for inspection, but calibrated color still requires at least three paired,
rank-3 camera/X5 samples and `--x5-calibration`.

Camera transmission is not already in the Flextight X5 corrected-RGB
coordinate system. `--x5-calibration camera-to-x5.json` supplies a versioned,
measured zero-intercept 3x3 density transform plus the corresponding clear-base
X5 RGB14 codes. Schema version 4 binds the model to a required, caller-supplied
`rig_id`, its source space and adapter, RAW camera model, preprocessing revision
(including RawPy/LibRaw and, for RGB-light registration, OpenCV versions), and
the `demosaic` or `cfa` extraction method. Linear TIFF and LinearRaw DNG
calibration revisions also include the user-declared upstream producer/converter
revision; the latter additionally binds the direct adapter and tifffile version.
A model from another basis is rejected before inversion.
Calibrated inversion requires the same exact ID through `--rig-id`; a missing,
blank, or mismatched value is rejected. Treat the ID as the stable name of the
whole physical camera, optics, and illumination setup, and fit a new calibration
under a new ID when that setup changes. Calibration schemas 1 through 3 are
rejected because they do not carry this binding. Without a calibration file,
the CLI labels the result an
uncalibrated preview and does not claim color accuracy. A linear TIFF/DNG that
already contains corrected X5 RGB14 codes can declare that boundary explicitly
with `--input-space scanner-x5-rgb14`; film-base normalization is then bypassed.
This declaration applies only to the plain RGB TIFF compatibility route, not to
a genuine DNG raw IFD.
Scanner exports produced by `fff --x5-out` use this same contract. These are
14-bit device-space transmission codes, not sRGB or generic scene-linear RGB;
the normal `fff -o` path remains the exact selected-C519 FlexColor output.

`calibrate-x5` fits that model from explicitly paired measurements; it does no
registration or sample matching. Measurement schema version 2 has exact fields
(unknown or missing fields are rejected):

```json
{
  "schema": "flexcolor-camera-to-x5-measurements",
  "version": 2,
  "camera_linear_rgb": [[0.4, 0.7, 0.9], [0.8, 0.35, 0.9], [0.8, 0.7, 0.45]],
  "corrected_x5_rgb14": [[6000, 10000, 8000], [12000, 5000, 8000], [12000, 10000, 4000]],
  "camera_film_base_rgb": [0.8, 0.7, 0.9],
  "x5_clear_base_rgb14": [12000, 10000, 8000],
  "rig_id": "a7cr-copy-stand-flash-v1",
  "source_space": "camera-native",
  "source_adapter": "rawpy-linear",
  "camera_model": "sony ilce-7cr",
  "preprocessing_revision": "rawpy-linear-v1/rawpy-0.27.0/libraw-0.22.1",
  "raw_method": null
}
```

Each row at an index must measure the same negative patch in the camera and
corrected-X5 captures. Both base vectors must be measured clear film. For
`camera-isolated`, `raw_method` is `demosaic` or `cfa`; for `camera-native` it
is `null`. A `linear-rgb` model also uses `null` for `camera_model` and records
`preprocessing_revision` as `linear-tiff-v2/TOKEN`, where `TOKEN` names the
exact upstream decoder/converter revision that produced the pixels. Supply the
same 1-128 character ASCII token through `--linear-preprocessing-revision`;
letters, digits, `.`, `_`, `+`, and `-` are accepted, with alphanumeric first
and last characters. Adapter-only `linear-tiff-v2` calibrations fail closed in
calibrated CLI use. The nonempty `rig_id` is copied unchanged into the
version-4 calibration:

```
python -m flexcolor invert negative.tif --input-space linear-rgb \
  --film-base R G B --x5-calibration camera-to-x5.json \
  --rig-id a7cr-copy-stand-flash-v1 \
  --linear-preprocessing-revision darktable-4.8.1 -o positive.tif
```

For a calibrated LinearRaw DNG, use no `--input-space`; record
`source_space="camera-native"`, `source_adapter="dng-linearraw"`, the DNG
`UniqueCameraModel`, and the emitted
`dng-linearraw-v1/tifffile-VERSION/TOKEN` preprocessing revision in the paired
measurement document. Supply the same `TOKEN` through
`--linear-preprocessing-revision` when inverting. The token is required because
LinearRaw may contain producer-side demosaicing whose algorithm has no standard
DNG revision tag.

Direct RGB16 scanner support admits all 21 genuine files in the available
Superia corpus from scanner `FX04096013`: the base frame, both three-frame
strips, and the individual F01-F06 frames at their available 2000, 4000, and
8000 PPI resolutions. The base frame's original
`ApplyUSM=true` file and its controlled `ApplyUSM=false` differential both
match native output at zero tolerance; every corpus file is admitted only with
its original `ApplyUSM=true` record after its own zero-difference decoded-RGB8
native comparison. A second controlled base-frame record changing only
`LensCorrection` from 7 to 0 is admitted by its complete C519 fingerprint; its
Python/native comparison is also 0/7,807,800 with maximum delta zero. This does
not generalize `LensCorrection` to other records. Four further one-field base
records set `ApplyCNFilter`, `ApplyCC`, `ApplySliders`, or `ApplyCurves` from
true to false; each complete fingerprint is independently admitted at
0/7,807,800, maximum delta zero. `ApplyHistogram=false` selects the shared,
exactly generated plain Gamma-2.0 C519 table; both its USM-on record and the
USM-off cross-pair match native at 0/7,807,800. Every other direct-RGB scanner,
geometry, or settings
combination remains rejected until it has native evidence. `flexcolor compare`
streams contiguous RGB TIFFs, so full-resolution zero-tolerance checks do not
allocate both images in memory. A measured 7739×11801, 8000-PPI Superia frame
renders in 3.83 seconds at 646 MiB peak RSS and compares at
0/273,983,817 components; most of that RSS is the file-backed 523 MiB source
mapping rather than Python heap.

One independently sourced FlexColor 3.9.3 Mac file from scanner `FX02111002`
is also admitted at its exact 4877×4916, 2198-PPI, holder-101 acquisition and
selected-C519 fingerprint. Its recovered legacy path is source RGB14 → three
captured channel LUTs → Saturation 15 → Lightness 8 → USM amount -60. A
full-frame RGB14 boundary comparison has 0/71,925,996 differing components,
and the final Python/native RGB8 pixel SHA-256 is
`c2fcdd746e460c7f384769643bfc9860c9d540131fae7d6a41a678aaf2bd673e`.
The capture is bundled as immutable data; Wine/FlexColor is never a runtime
dependency.

The public 3.9.3 Mac `color_positive.fff` from the same `FX02111002` family is
also admitted at its exact 4233×5269, 1097-PPI, holder-114 acquisition. Its
selected-C519 and ImageDescription fingerprints bind the captured positive
tables and physical 270° rotation. The source contains 65,702 components with
the proven binary-`10` low-bit residue; those are shifted away, while residues
`01` and `11` remain rejected. The exact path is three captured channel LUTs
→ Saturation 6 → USM amount 50/noise limit 3 → a physical 90° CCW output.
Captured tone and gate tables replay all 66,911,031 RGB8 components at zero
difference, maximum delta zero. The final decoded pixel SHA-256 is
`cc191ebccdd77b2a361a6c7d5b71e88a0d6e483354cd9039b09c0b81f26fb717`;
the corrected-X5 export remains in the original 4233×5269 source orientation.

Zero-based C519 history index 9 (`1462_43 #4`) in that public file is admitted
as a separate exact cell. It replaces only the master `Gradations` points with
the identity line and selects captured channel tables with combined SHA-256
`2fa0cb110776a37357fa9ccb0e676733d100dfc38aca2d82afa7d354599ca703`;
Saturation 6, USM amount 50/noise limit 3, and the physical rotation are
unchanged. Python and native differ in 0/66,911,031 components, maximum delta
zero, with final pixel SHA-256
`7bd61dfc59b136dded2dd0155c937f1ca11e625975d7461145aa53a0d6a3b918`.
Admission requires `CurrentIx == 9` in addition to the exact acquisition,
correction, and description fingerprints.

The public FlexColor 3.5.1 Mac `black&white.fff` is admitted as an exact
Mode-5 cell at 3356×5035, 3279 PPI, holder 138. Native boundary captures prove
that source and pre-LUT RGB14 are identical, the three channel tables are
identical, and binary-`10` low pairs are ignored. Production now generates the
Mode-5 tables exactly from the recovered C519 curve composition and validates
their native component and combined hashes; the captures remain oracle
evidence. The exact tail is generated LUT → Lightness 13 → sequential binary64
RGB-to-gray weighting.
That result already equals the post-ICC native Gray14 image: the decoded Python
RGB8 output differs in 0/50,692,380 components, maximum delta zero. Admission
pins the complete non-pixel envelope while permitting the image strip to vary.

Zero-based C519 history index 17 in the same public B&W file is a second exact
cell. It selects `Shadow=[0,0,0,0]`, `ApplyUSM=true`, and `USMAmount=-60`, plus
a distinct generated Mode-5 table whose three identical channels match the
captured combined SHA-256
`f563ef3f9f5ddfe4f6f4d5ed7e937f6b90baf6d6f4830eae355762a6e57dd1ed`.
The constructor-hooked and unhooked native TIFFs are byte-identical, and the
full replay differs in 0/50,692,380 decoded RGB8 components, maximum delta
zero. Admission pins `CurrentIx == 17` and its complete non-pixel envelope.

The same index-17 cell with the surgically isolated
`Gray=[128,127,128,128]` setting is admitted independently. Its generated red
table remains the Shadow-0 table, while green and blue share a second generated
table; capture evidence pins the component hashes and the combined LUT SHA-256
is
`9af941549f6e4eaf8bbce1727e8055ad6982ad064ef4fc9dcb082944038035cb`.
Hooked and unhooked native TIFFs are byte-identical, and all 16,897,460 Gray14
pixels replay at zero difference and maximum delta zero. Admission requires
the exact correction and description fingerprints, `CurrentIx == 17`, and its
independently pinned non-pixel envelope.

The complementary index-17 `Gray=[128,128,127,128]` boundary is independently
exact. Production generates red/green/blue channel tables with hashes
`63177d9e...`, `233eb0f7...`, and `63177d9e...`; their combined SHA-256 is
`43982da6...`. Hooked and unhooked native TIFFs are byte-identical at
`22b888f8...`, and all 16,897,460 Gray14 pixels replay at zero difference and
maximum delta zero. Admission pins correction `5d61cf21...`, the shared
description, `CurrentIx == 17`, and independent envelope `6a0b8856...` while
rejecting cross-pairs with every other index-17 cell.

The isolated index-17 `Highlight=[15040,15104,15040,15040]` setting is another
exact cell. Its generated red table has SHA-256 `de378467...`; green and blue
retain `233eb0f7...`, and the combined LUT SHA-256 is `519f37fb...`. Hooked and
unhooked native TIFFs are byte-identical at `b56009e1...`; all 16,897,460
pre-quantization Gray14 pixels replay at zero difference and maximum delta
zero. Admission pins correction `a97eda40...`, the shared description,
`CurrentIx == 17`, and its independent non-pixel envelope `49ad77e4...`.

The mixed index-17 `Shadow=[0,0,0,9]`, `Gray=[128,128,127,128]`, and
`Highlight=[15040,15104,15040,15040]` cell is independently exact. It exercises
compound Gray/Highlight and Gray/Shadow construction in red and blue while
green remains the predicted identity route. Generated channel hashes are
`89ece370...`, `233eb0f7...`, and `3ee0c5dd...`; the combined LUT is
`b4f1eb8e...`. Hooked and unhooked native TIFFs are byte-identical at
`5e348580...`, and all 16,897,460 Gray14 pixels replay at zero difference.
Admission pins correction `76c2bbc1...`, the shared description,
`CurrentIx == 17`, and non-pixel envelope `c02e8e04...`, rejecting cross-pairs
with every other admitted index-17 cell.

Zero-based C519 history index 18 is a seventh exact cell. Its only rendering
changes from the original selected record are `ApplyUSM=true` and
`USMAmount=-60`; the exact order is LUT → Lightness 13 → RGB USM → binary64
RGB-to-gray. Python and native again differ in 0/50,692,380 components,
maximum delta zero, with final
RGB8 SHA-256
`e1d21f5c5cc352ab9c648b2c6594de3db46c1292c8287f88d0a39d0594f46279`.
The original and index-18 cells exercise every reachable Gray14 input from 16
through 16,383; 0 through 15 are unreachable after the generated LUT and
Lightness-13 stage. Every cell's non-pixel envelope remains pinned, and the
direct-RGB low-bit policy is still checked as pixels stream through the
renderer.

## Why this is interesting

The Flextight scanners have a beloved, distinctive "Flextight look" people
reproduce with Lightroom presets. Those presets *guess*. The software itself
ships the real thing:

- **Per-film** image-setting plists — one per film stock (Kodak Portra 160
  NC/VC, Gold, Ektachrome-profiled, Fuji Superia/NPS/NPH, Ilford, Konica,
  Agfa, Mitsubishi, Polaroid, …). Each carries `FilmType` (1 = color, 2 =
  B&W), `Mode`, and 7 `Gradations` tone curves (piecewise points that encode
  the film's character), plus endpoints, color matrix, ICC profile refs.
- **Per-sensor** `LUTTable*.xml` color profiles — 3×3 color matrices
  (`mf`/`mfd`/`mt` flash/TS variants), white points, clip points, and **four
  18,690-float LUT tables** (the sensor calibration response).
- **The engine** — `FlexColor.dll` (10.5 MB, CxImage-based OLE server) that
  consumes these, with the `.3fr` raw format (SGILog/LogLuv compressed TIFF).

This is the same playbook as the sibling project
[noritsu-tool](https://github.com/rohanpandula/noritsu-tool): recover the
format and the math from the shipped binaries rather than approximate it from
a preset.

## Install

```
python -m pip install .
```

## The recovered format (see docs/FLEXCOLOR_FORMAT.md for the full spec)

Per-film profile (Apple plist XML, `ImageSetting → ImageCorrection`):

| key | meaning |
| --- | --- |
| `FilmType` | 1 = color negative, 2 = B&W |
| `Mode` | 0/2 presets |
| `Gradations` | 7 tone curves; each `Points` list of `(X, Y, DY)` |
| `EndPoints` | black/white clip (list of 2) |
| `ColorCorr` | 36-value color correction |
| `Gamma`, `Contrast`, `Saturation`, `Brightness` | global sliders |
| `ApplyCC/Curves/Histogram` | stage toggles |
| `InputProfile/RGBProfile/CMYKProfile` | embedded ICC refs |

Per-sensor LUTTable profile (`ColorProfile`, Version 2.0):

| key | meaning |
| --- | --- |
| `mf`/`mfd`/`mt` | 3×3 color matrices (flash / flash-daylight / tungsten) |
| `vf`/`vt` | white points |
| `tf`/`tt` | temps |
| `CbS`/`CbE`/`CrS`/`CrE` | hard clip points |
| `LUTTableFlashStd`/`TSStd`/`FlashRepro`/`TSRepro` | 18,690-float calibration LUTs |

## Where the data comes from

From the public **FlexColor 4.8.9.1** installer (`fc4891win.zip`, Hasselblad's
archive CDN). Extraction chain: WinZip SFX → nested installer → embedded MSI +
MSCF cabinet → 231 files (engine DLL + ~100 film plists + LUT tables + ICC +
firmware). See `docs/FLEXCOLOR_JOURNEY.md` for the full account and
`docs/FLEXCOLOR_FORMAT.md` for the byte/spec detail.

The proprietary files (DLLs, film plists, ICCs) are **not** redistributed here;
point the tools at your own FlexColor install.

## Status / honesty

- ✅ Format recovery: per-film plists + LUTTable profiles fully parsed.
- ✅ Curve application: piecewise tone curves reconstructable per film.
- ✅ `.3fr`/`.fff` decode: LogLuv32 (PackBits-style RLE), LogLuv24 (uvcode
  index), and uncompressed 16-bit RGB variants -> XYZ -> linear sRGB, with a
  normalized negative converter for external inversion tools.
- ✅ **Gradation interpolation exact (Day 5)**: `CPointCurve` @0x70268d60 —
  <3 points is a linear integer-DDA fill between adjacent points; >=3 points
  is a single **global Bezier** over the control polygon (knot vector
  `[0]x n + [1]x n`, order n, Cox-de Boor @0x702699e0 degenerating to
  Bernstein), sampled at t=k/255 with DDA fill and a tail ramp to (255,255).
  Control points *pull* the curve (the manual's "gravity points"); only the
  endpoints lie on it. Implemented as `curves.engine_lut`, validated against
  de Casteljau. `DY` is curve-editor tangent data, never read by the LUT.
- ✅ ICC profiles parsed (`flexcolor/icc.py`): per-sensor input profiles
  (RGB->Lab, 17^3 lut16 A2B + 515-pt measured TRCs + colorants), the
  Hasselblad_{..}GCR/Skel family (output-class press profiles — total-ink/
  GCR/black-start, *not* devicelinks), and the wide-gamut Hasselblad RGB
  working space.
- ✅ Photoshop plugin (`Imacon_3f.8bi` v1.3) audited: vendored libtiff SGILog
  decode (same math as our decoder), **no gamma/color transform of its own**,
  raw strip reads, no ICM — the plugin is an independent decode oracle.
- ✅ Device stack mapped: FlexColor.dll -> HasDeviceLink (SCSI CDB) ->
  scsiscan.sys -> SCSI/SBP-2 FireWire, whole 1996-2010 fleet; firmware
  blobs identified (x86 real-mode + Cyrix-config SoC, ARM for newest gen,
  XC3020/4040 and Spartan-II-era FPGA images per scanner generation).
- ✅ **Gamma question closed (Day 5 r2)**: the neg-curve knob is a
  name-keyed runtime parameter `NegVarGamma` (default 0.2, range
  [0.099,10.1], exponent = 1/NegVarGamma) with a `StretchNegGamma` scale
  multiplier (1.01–1.11) and a 16-bit 16384-entry variant (scale
  16383/17700). Its 100.0 lookup seed is not the effective default: missing
  or invalid keys fall back to 0.2. This is a *different* knob from the plist
  `Gamma` 2.0.
- ✅ `scsiscan.sys` mystery settled: the driver never shipped in this
  installer (inner cab = the same 231 files; catalog doesn't cover it) —
  the error text is stale CD-era messaging.
- ✅ SCSI vendor surface mapped: 45 `CModePage*` classes with page codes
  (CCD/Calibration/Focus/Timing/motor/drum/EEPROM + Leica DMR + iXpress
  disk pages) over the SCSISCAN_CMD IOCTL.
- ✅ Native reference path: FlexColor 4.8.9.1 under Wine now renders the same
  synthetic B4C3 fixture repeatably. `flexcolor compare` checks decoded RGB8
  with zero tolerance; B4C3 and its B4C7 dimensions/margins are parsed without
  the scanner-only 14-bit shift, and `fff -o` applies the native active crop.
- ✅ Native RGB tail recovered exactly for the fixture: scanner words are
  shifted `>> 2`, mapped through a selected channel-specific endpoint/gamma
  LUT, then quantized `>> 6`.
- ✅ Exact scanner-FFF RGB8 render for the oracle-proven X5/949 fixtures
  and settings:
  the loader, four-phase pixel correction, Bayer noise/highlight preprocessing,
  `CGradientInterpolateSSE2` passes, `CRawColorCorrection`, and serializer tail
  now run locally in Python.
  `flexcolor compare` reports zero differences against FlexColor 4.8.9 for a
  40×24 gradient under the four FilmCurve 2/4 × Gamma 2.0/2.2 combinations,
  generated FilmCurve 2/Gamma 1.0, 1.8, 2.1, 2.4, and 4.0 cells,
  FilmCurve 2/Gamma 0 (including an omitted Gamma field), and FilmCurve
  0/Gamma 2.2 (including an omitted FilmCurve field)
  (0/2,880 each), a high-entropy mosaic (0/2,880), an adversarial hot-pixel
  threshold sweep (0/2,880), a 42×26 unaligned-filter case (0/3,276), a
  phase-preserving odd 81×49 case (0/11,907), an odd-width 81×50 case
  (0/12,150), active 82×49 and 82×50 correction-tail controls
  (0/12,054 and 0/12,300), a W116 83×51 case (0/12,699), a
  W116 84×49 case (0/12,348), a W118 86×49 case (0/12,642), a
  104×80 tiled chart (0/24,960), and a full-range random 104×80 mosaic
  (0/24,960), a 320×240 scanner gradient (0/230,400), and a genuine
  full-source 640×480 cell (0/921,600), a 1024×1024 color chart
  (0/3,145,728), 1024×1026, 1024×1248, 1024×1250, 1024×2510,
  1026×1024, and 1026×1026 color charts (0/3,151,872, 0/3,833,856,
  0/3,840,000, 0/7,710,720, 0/3,151,872, and 0/3,158,028), and a
  1472×1472 chart (0/6,500,352), plus a five-tile 2048×2510 chart
  (0/15,421,440).
  FlexColor chooses between two exact noise-filter branches using a temporary
  buffer's address. Both branches match native instruction oracles
  independently (0/407,680 words over 38 adversarial planes), but they can
  produce different RGB8 results: a known 80×48 fixture differs in 12/11,520
  components. For address-ambiguous widths the CLI renders both branches and
  emits an image only when their final RGB8 is identical; otherwise it rejects
  the input as pointer-dependent. Wine is only the reference oracle, never a
  runtime dependency. Native's W114–W120 partial unaligned rows stage their
  missing lanes in a W128 scratch row from the contiguous next-row prefix;
  captured W120 filter entry and post-call planes each match all 9,840 words.
  The exact wrapper admits native-TIFF-proven 84×49 and 86×49 only. The
  85×49/50/51 controls retain respectively 2/2/1 one-level RGB8 mismatches,
  while 88×50 has different aligned and unaligned results and only one observed
  allocation selected the matching branch, so those sizes remain rejected.
  Zeroing IFD0 RGB and preview data leaves the reference
  unchanged: B4C3 supplies the pixels, B4C7 supplies geometry, and the selected
  C519 `ImageCorrection` record controls the exact correction and serializer-tail
  LUTs. The exact path admits only twenty-three oracle-proven active sizes, the native
  fixtures' X5/949 FilmCurve/Gamma tuples 0/2.2, 2/0.0, 2/1.0, 2/1.8, 2/2.0,
  2/2.1, 2/2.2, 2/2.4, 2/4.0, 4/2.0, and 4/2.2, and four-pixel margins;
  the four newly generated Gamma cells remain restricted to their native-proven
  plain 40×24 configuration. Omitted Gamma and FilmCurve fields
  are admitted only as the captured FilmCurve 2/Gamma 0 and FilmCurve 0/Gamma 2.2
  cases. On the 40×24 FilmCurve 2/Gamma 2.2 cell, the baseline output controls
  and three one-field differentials (`Convert=True`, `EmbedProfile=False`, or
  `Mode=0`) have zero decoded-RGB8 effect; their cross-combinations and use on
  other cells remain rejected. One 40×24 FilmType 2 / FilmCurve 2 / Gamma 2.2
  cell is exact through its captured grayscale tail table. The shipped Kodak
  Portra 160 NC `Gradations` payload is also exact on the baseline 40×24
  FilmType 1 / FilmCurve 2 / Gamma 2.2 cell through its captured channel tail
  table. On that exact payload, explicit `ApplyCurves=false` suppresses the
  curve and matches the native baseline at 0/2,880. `EndPoints=[25, 25]` and
  the genuine strict-integer `EndPoints=[1, 1]` spelling are each proven
  byte-identical to the field-absent native result on that baseline cell. The
  latter occurs in all 24/24 selected and 59/59 historical records in the
  surveyed scanner-FFF corpus; its two-session, no-retry evidence is in
  `research/evidence/c519_endpoints_one_v1/`. `Saturation=15` is exact on the same
  baseline cell through its recovered post-LUT 14-bit transform and matches
  native at 0/2,880 components. The controlled
  `ColorCorr=[100, 0, ..., 0]` vector is exact through that same recovered
  transform at 0/2,880; paired `ApplyCC=false` suppresses it and is also exact
  against baseline at 0/2,880. Other vectors and cross-combinations remain
  rejected.
  Five exact `Shadow`/`Gray`/`Highlight` cells are admitted through the recovered
  native table generator: the Portra-derived payload, identity, isolated Gray,
  isolated Shadow/Highlight, and a combined Gamma-1.8 differential. Each full
  3×16,384 table and decoded output matches its native capture; the four new
  outputs compare at 0/2,880. On the Portra payload,
  `ApplyHistogram=false` selects the native default Gamma-2.0 tail table and
  matches at 0/2,880 with the captured payload at stored Gamma 2.1 or 2.2, and
  without the payload at stored Gamma 2.2. Other histogram values, cross-pairs,
  partial payloads, and other `ApplyHistogram` spellings remain rejected. On
  the exact Portra stored-histogram cell, paired strict booleans for
  `RemoveCastShadow` and `RemoveCastHighlight` are selected-render metadata:
  missing keys and all four explicit combinations have identical native TIFFs,
  RGB chains, and complete serializer tables. The durable five-cell evidence is
  in `research/evidence/c519_remove_cast_v1/`. Only the explicit pair on that
  exact cell is newly admitted; one-sided keys and the separate automatic
  endpoint-calculation branch remain rejected.
  Explicit integer `Threshold=128`, the value stored by every inspected
  genuine Superia record, is also native-identical to the missing-field result
  on the isolated baseline 40×24 Mode-1 cell. A transparent loader-state hook
  proves the selected record contains 128 while a missing key loads zero; the
  complete RGB chain, serializer table, and decoded output still remain
  byte-identical. Only that exact integer spelling is admitted. Other values,
  types, controls, geometries, and the effective Mode-3 thresholding path
  remain rejected. The durable evidence is in
  `research/evidence/c519_threshold_v1/`.
  The selected `ImageCorrection.streamableVersion=11` spelling and selected
  `ColorModel=0` are exact metadata cells on the same 40×24 baseline. Across
  33 isolated native runs, every tested stream input (missing, 0, 10, 11, 12)
  normalized to selected byte 11, while ColorModel loaded as the requested
  integer. Only genuine strict integer 11 and ColorModel 0 are admitted;
  ColorModel 0 is also proven in Mode 0 and the combined 11/0 Mode-1 pair is
  exact. Alternate stream values and ColorModel 1 remain rejected despite
  zero output differences because their effective branches are not generally
  covered. The durable evidence is in
  `research/evidence/c519_metadata_v1/`.
  A separate eleven-cell, 33/33-cold-session campaign isolates the selected
  `EnhancedShadow`, `SoftProof`, and `VignetteAmount` defaults. Missing fields
  resolve to `false`, `false`, and `100`. `EnhancedShadow=true` is the only
  active differential: it selects a captured 3×16,384 table with SHA-256
  `0ae192e76ece3c95433b4effd15ee593a3f9f98b859b22bd452a562f974c1cdc`
  and produces decoded RGB8 SHA-256
  `ccb60dc0a9bbf6e09127fdc87c010f8fa5c8206687427b4a1afa8beb9e0f81a3`.
  Explicit `EnhancedShadow=false`, either strict Boolean `SoftProof` value in
  Mode 1 or Mode 0, isolated integer `VignetteAmount` 0/100/200 in Mode 1,
  and the combined explicit default triple are exact captured cells. All ten
  public CLI comparisons report 0/2,880 differences and maximum delta zero.
  Only those isolated signatures on the plain 40×24 baseline are admitted;
  wrong types, uncaptured cross-combinations, other controls, and other
  geometries fail closed. The durable evidence is in
  `research/evidence/c519_default_fields_v1/`.
  `DotColor` has the exact 14-value default `[0, 0, 0, 0, 0, 0, 0, 255,
  255, 255, 255, 255, 255, 255]`; spelling that default explicitly is
  native-identical to the missing field. The isolated uniform differential
  `[25, 25, 25, 25, 25, 25, 25, 230, 230, 230, 230, 230, 230, 230]` is exact
  through the recovered high/shadow output-endpoint generator: its complete
  native 3×16,384 table has SHA-256
  `9dcdf2d5b0881d3a649e7c30942091a0c35bb3887ff43808671f70d64660250e`,
  and the CLI matches native at 0/2,880. Only those two isolated vectors on the
  baseline 40×24 cell are admitted; other values, combinations, and either
  vector paired with explicit `ApplyHistogram=false` remain rejected.
  Isolated `AutoShadow` or `AutoHighlight` values 0 and 25 are native-identical
  to the missing-field baseline when the separate scan preference `AutoLevels`
  is off. Only those four exact source spellings on the baseline 40×24 cell are
  admitted; combined auto fields, other values/settings, and `AutoLevels` itself
  remain rejected.
  Explicit `EV=1.0` is native-identical to the missing-field baseline. The
  isolated `EV=1.5` and `EV=2.0` differentials are exact using captured 12-bit
  multipliers 6144 and 8192 with a `[1, 65535]` clamp after noise/AP reduction
  and immediately before CGradient demosaic; the complete C519 serializer LUT
  remains unchanged. The native EV 1.5 chain, corrected X5 boundary, and final
  decoded RGB8 match the frozen pre-native Python prediction at zero tolerance.
  Only these three explicit float values on the plain baseline 40×24 cell are
  admitted; integer spellings, uncaptured float values, other settings,
  combinations, and geometries remain rejected. The EV 1.5 campaign, including
  its frozen pre-native prediction, is archived in
  `research/evidence/c519_ev_1p5_v1/`.
  Isolated integer `ColorTemperature` values 2000, 3200, 4000, 6500, and
  10000 are exact on the same plain 40×24 cell. Native's zero-tint Robertson
  mapper compiles them to Bayer-phase 12-bit `(R,G,B)` multipliers
  `(4096,5219,35956)`, `(4096,4339,9707)`, `(4096,4136,6418)`,
  `(4741,4594,4096)`, and `(6292,6125,4096)` before CGradient. Python matches
  all five final native RGB8 captures at 0/2,880. Other temperatures, types,
  combinations, and geometries remain rejected.
  `Tint` is admitted only for the completed six-cell differential: isolated
  float `0.01` with ColorTemperature absent is an exact no-op; at integer 3200 K,
  missing/float `0.0`, float `0.01`, and float `-0.01` use respective native
  fixed `(R,G,B)` multipliers `(4096,4339,9707)`, `(4096,4532,7691)`, and
  `(4096,4157,13318)`. All 18 hooked sessions were transparent and all six full
  LUT replays matched native at 0/2,880. Tint on other Kelvin values, negative
  zero, alternate types/values, combinations, and geometries remains rejected.
  The combined genuine spelling strict integer `ColorTemperature=0` plus
  positive float `Tint=0.0` is also an exact bypass on the controlled 40×24
  cell. Its source SHA-256 is
  `2616fc7a9d948fcbc0fb2844b28f0e20c2553f0caefe548bd7d8bcb7696f0991`;
  bytes outside C519 retain SHA-256
  `63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
  Native TIFF, RGB chain, decoded RGB16, and RGB8 retain baseline hashes
  `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
  `798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
  `4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
  and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
  Its stage hashes are
  `b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5`,
  `5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`,
  and `5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`
  again for serializer input; every RGB-chain boundary
  compares at 0/2,880 with maximum delta zero. The
  two cold sessions ran without retry and ended with pristine live/prehook
  DLLs. Evidence is in
  `research/evidence/c519_color_temperature_zero_tint_zero_v1/`. All 21 local
  genuine Superia records surveyed use these strict types and values, but this
  does not extend raw admission beyond the proven plain 40×24 cell.
  The isolated `ColorNoiseRadius` spellings integer 0 or 1 with
  `ApplyCNFilter` absent, integer 10 with the gate present as strict Boolean
  false, and the combined strict spelling `ColorNoiseRadius=0` plus
  `ApplyCNFilter=true` are native-identical no-ops on the same plain baseline
  cell. The combined candidate has source SHA-256
  `4bd1a71d46ac911823be3bd2de190412e7c25719c2615248a012b99a89fccc4f`;
  bytes outside C519 retain SHA-256
  `63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
  Its native TIFF, complete RGB chain, decoded RGB16, and decoded RGB8 SHA-256
  values remain the baseline
  `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
  `798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
  `4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
  and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
  The post-demosaic, post-raw-correction, and serializer-input stage SHA-256
  values are respectively
  `b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5`,
  `5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`,
  and `5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`;
  every stage compares at 0/2,880 with maximum delta zero. The campaign used
  exactly two cold sessions without retry, and both the live and prehook DLLs
  ended pristine at SHA-256
  `f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
  Its durable bundle is
  `research/evidence/c519_color_noise_zero_true_v1/`. This exact pair occurs in
  all 24/24 genuine selected records and all 59/59 surveyed historical records,
  but raw-route admission remains limited to the controlled plain 40×24 cell;
  that prevalence does not establish full genuine-raw compatibility. Radii 2
  and 10 with the gate absent are exact through the selected `CGradient` route,
  not the unrelated `CNoiseReduction`/`CRGBNoiseReduction` path. For radius 2,
  native selects object state `(0,2,2)`, calls H1 and H2 once each, and uses
  H2 kernel-table index 6 at `0x706e19a0`, whose 64 bytes have SHA-256
  `a5378d24d39d30febb5f676699be4dd6ddadd053d48f8eddcd8a1f3ec7563388`.
  The source, native TIFF, RGB chain, corrected X5, and decoded RGB8 SHA-256
  values are respectively
  `943f6fff7f78b69c448ad86052adbec9848a9d34c32b30a5c4f194fcf5f1b1b6`,
  `9a338df243314502eae98bf59db2057975eac1d7161ebd36dc1c14deb07e3e0a`,
  `90b42c2bb075aa36d2beed7c4d90d5cc99ebb5a4cfbc72b9a9a4e20387ce1d28`,
  `5e940515791b1b81177afe7ee330c60f4260d9cd04b649b48f0fadf7d7fca583`,
  and `7021699e913f5801b718466e9519fd79a098095f132c83e136eac532488bc67c`.
  Bytes outside C519 retain SHA-256
  `63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
  Its post-demosaic, post-raw-correction, and serializer-input hashes are
  `88b89494efa4256a027c04a3729b42fa7897dad729d2cdaaf245a08a895cf3c5`,
  `5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f`,
  and `5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f`;
  `flexcolor compare` reports 0/2,880 differences. In the complete full-state
  evidence, H1 changes 32,337 bytes and H2 changes another 82,417 bytes. The
  bundle is `research/evidence/c519_color_noise_radius2_v1/`; oracle cleanup
  restored the live DLL to SHA-256
  `f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
  Both active radii expand the 40×24 owner to a 102×86 logical descriptor,
  pad its right and bottom to a 104×88 slot, and crop back to the owner after
  the H1/H2 float32 passes. The radius-10 full-state evidence remains in
  `research/evidence/c519_color_noise_radius_v3/`; Python produces X5 RGB14
  SHA-256 `edf776d357548e71a270d79595ca646f5ce2d919ffa0d8059030913e7e95e2cf`
  and decoded RGB8 SHA-256
  `d75b14f5843a00d2429d69e769e0d26ef4882738a62480885aecbd976d2084e8`,
  also with `flexcolor compare` at 0/2,880 differences. Active admission remains
  restricted to strict integer radius 2 or 10, an absent gate, and the plain
  40×24 FilmType-1/FilmCurve-2/Gamma-2.2 cell. The strict radius-zero/true-gate
  no-op is restricted to that same controlled cell. Other values, types, gate
  spellings, combinations, and geometries remain rejected.
  `Lightness=15` is
  independently exact on the same baseline cell through the recovered native
  16,384-entry point-curve generator and row transform at 0/2,880. Explicit
  `ApplySliders=true` is native-identical to its missing-key default both alone
  and paired with that Lightness cell. The genuine combined spelling
  `ApplySliders=true, GradationSliders=[0,0,0]` and isolated +10 on each of the
  three stored slider axes are also native-identical metadata: all six TIFFs,
  complete RGB chains, and 3×16,384 serializer tables are byte-identical. The
  durable oracle bundle is in
  `research/evidence/c519_gradation_sliders_v1/`. Only those exact vectors on
  the isolated baseline cell are admitted; false and other combinations remain
  rejected. Isolated `Contrast=10/20` and `Brightness=10/20` are also exact on
  the baseline cell through the recovered native analytical curve composition;
  all four complete 3×16,384 final tables and decoded outputs match native.
  The genuine strict-integer pair `Contrast=0, Brightness=0`, found in 24/24
  selected and 59/59 historical records across the 24 surveyed scanner FFFs,
  is a native-identical no-op against the missing-both baseline: TIFF, complete
  RGB chain, decoded RGB16, all three captured stages, and decoded RGB8 compare
  at zero tolerance. Its durable two-session, no-retry evidence is in
  `research/evidence/c519_contrast_zero_brightness_zero_v1/`. Only that exact
  pair on the plain 40×24 FilmType-1/FilmCurve-2/Gamma-2.2 cell is added;
  missing both remains the baseline, while isolated zero, other pairs, values,
  types, combinations, and geometries remain rejected. Selected-C519 USM is
  also exact on the plain baseline 40×24 cell. The coherent six-key bundle admits
  only explicit defaults, disabled amount 250, or enabled amount 250; the first
  two are native-identical to the missing-key baseline, while the active cell
  runs the proven `CSharpenYcc` arithmetic after C519 RGB14 mapping and matches
  native at 0/2,880 components. Partial bundles, other types or values, and
  combinations remain rejected. A separate eleven-cell native campaign proves
  that isolated `ApplyDust=true/false`, `DustLevel=0/50`, the two combinations
  `DustLevel=50` plus either dust gate, and exact default/resolved Hasselblad
  `CMYKProfile` or `GrayProfile` records are RGB-output no-ops on that same
  plain 40×24 cell. Each native TIFF is byte-identical to the missing-field
  baseline; only those exact spellings are admitted, and combinations with
  other controls remain rejected. The same cell additionally admits only the
  strict pair `ApplyDust=true, NoiseFilterBias=0`: two native probe generations
  produced the baseline TIFF, and the read-only v3 cave record proves request
  `+0x94 == 1` selected an alternate arm without entering the CRGB noise VCALL.
  Other bias values, dust combinations, and geometries remain rejected. The
  640×480, 1024×1024, 1024×1026, 1024×1248, 1024×1250,
  1024×2510, 1026×1024, 1026×1026, 1472×1472, and 2048×2510 cells are narrower
  still:
  only FilmType 1, FilmCurve
  2/Gamma 2.2 is admitted, using their captured full-source AP/CGradient
  routes. The 1026-wide tail also preserves native correction callback
  boundaries: nine-row calls in the first 204 owned rows leave two scalar
  pixels per call, while later ten-row calls are entirely SIMD. Arbitrary
  negatives or C519 settings remain unsupported. Unproven sizes,
  gains, orientations, or render settings are rejected instead of using an
  approximate demosaic. A
  native differential sweep of B4C7 margins 0–7 confirmed that only margin 4
  belongs to this recovered path; the others change native geometry or phase.
- The profiles differ meaningfully by film (e.g. Portra 160 NC carries a real
  4-point S-curve; Tri-X, Superia and Gold default to linear) — confirming
  these encode real per-film character, not generic presets.

## Related

- `docs/FLEXCOLOR_FORMAT.md` — the recovered format spec.
- `docs/FLEXCOLOR_JOURNEY.md` — the chronological unpacking account.
- `docs/FLEXCOLOR_BLOG.md` — the written-up story.
- `research/B4C3_LARGE_GEOMETRY.md` — recovered native large-image split schedule.
