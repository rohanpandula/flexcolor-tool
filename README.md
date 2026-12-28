# flexcolor-tool

Inspect Hasselblad/Imacon FlexColor 3F files, reproduce supported scanner
renders, and preview negatives in Python. The project also documents how
FlexColor reads film, chooses black and white points, and applies color profiles.

**Which input do you have?**

| Input | Start here | What you get |
| --- | --- | --- |
| A scanner 3F (`.fff`) with saved settings | [Inspect or render a scan](#quick-start) | File and history information. For supported configurations, every decoded RGB8 component matches the FlexColor reference. |
| A negative you want to invert | [Preview a new negative](#preview-a-new-negative) | Fresh levels and an optional positive preview. |
| Three exposures under red, green and blue light | [Sony and Fuji captures](#three-light-camera-captures) | An estimated scanner input from A7CR ARW or GFX100 II RAF files. |
| A color-negative 3F or an estimated scanner input | [Replay Scan 3F Auto](#replay-scan-3f-auto) | Compare metering choices, trace brightness and optionally save a tagged sRGB copy. |

**Camera previews are experimental.** We can check how FlexColor processes
a given set of pixels. Whether a physical Flextight X5 would have recorded
those same pixels remains open. The [spectral tests](research/RAW_SPECTRAL_CHECK.md)
explain what the camera measurements and shared slide profile can tell us.

## Installation

From the repository root, use Python 3.10 or later.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --no-user -e .
flexcolor --help
```

Use [pyproject.toml](pyproject.toml) for dependencies. The older
`requirements.txt` is incomplete. You can also run the CLI as
`python3 -m flexcolor`. Run the `research` modules from this checkout.
The installed package includes only `flexcolor`.

The supported scanner renderer runs without FlexColor, Wine or a connected
scanner. The optional Scan 3F and display experiments use your own preset
and profiles as described below.

## Quick start

Start with the read-only inspection. If the file is supported, render it
and compare the result with a reference TIFF saved by FlexColor.

```sh
flexcolor fff scan.fff
flexcolor fff scan.fff -o python.tif
flexcolor compare python.tif flexcolor-reference.tif
```

The default render uses 8 bits per channel. If the geometry or saved settings
fall outside the [verified configurations](#exact-scanner-support-contract),
the renderer reports the unsupported combination and stops. The comparison
checks the decoded RGB values and exits nonzero on any difference.

To inspect intermediate data, choose the export that fits your file.

```sh
flexcolor fff scan.fff --mosaic-out active-b4c3.tif
flexcolor fff scan.fff --x5-out corrected-x5-rgb14.tif
flexcolor fff scan.fff --bits 16 -o active-ifd0-source.tif
```

- `--mosaic-out` writes the active B4C3 mono sample plane as uint16.
- `--x5-out` writes the adapter's RGB14 values before the saved C519
  corrections. The X5 name is historical. The mosaic path uses the
  documented fallback calibration.
- `fff --bits 16` exports the raw active IFD0 source. For a 16-bit
  positive preview, see [the sRGB output option](#replay-scan-3f-auto).

## Preview a new negative

Run `auto-negative` without `-o` to see the measurements. Add a new output
filename for a positive preview. The command measures fresh levels, leaves
the source intact and refuses to overwrite an existing output.

```sh
flexcolor auto-negative scan.fff
flexcolor auto-negative scan.fff -o positive.png
flexcolor auto-negative negative.ARW -o camera.tif
flexcolor auto-negative frame.fff --tone-profile earlier.fff -o transfer.tif
flexcolor auto-negative frame.ARW --neutral-rect 1200 900 20 20 -o neutral.tif
flexcolor auto-negative linear.tif --input-space linear-rgb -o linear-preview.png
flexcolor auto-negative scan.fff --monochrome -o gray.tif
flexcolor detect-film scan.fff
```

The default measures 3×3 areas. Try `--method histogram` for an alternative
that clips small tails. `--use-fff-preview --method capture` simulates an
earlier scanner decision. The read-only `detect-film` diagnostic estimates
color negative versus positive. Use `--monochrome` for black-and-white film.
If you know the film stock, select its setup with `--tone-profile stock.xml`.

For a single supported camera RAW or linear TIFF, the tool estimates clear
film, checks for a bright rim and balances midtones. This is an uncalibrated
approximation. Check its metering area and use `--crop X Y WIDTH HEIGHT` if
needed. Read the [input rules and limits](research/AUTO_LEVELS.md).

### Camera calibration options

For Sony ILCE-7CR color negatives, the [independent profile estimate](research/UNPAIRED_SONY.md)
uses a camera DCP, the Flextight X5 & 949 ICC and a clear film edge.
This estimate works without paired negatives. Use
`flexcolor auto-negative frame.ARW --unpaired-x5 camera.dcp scanner.icc` to inspect
the measurements before writing a preview. This cannot certify scanner color.

For a known film and copy light, the [independent station workflow](research/INDEPENDENT_STATION.md)
uses optical density, optional empty-holder correction and a separate X5
chart fit. The included model assumes UltraMax 400, generic Sony response
and the Skier preset. Measure a new empty white holder with
`python3 -m flexcolor.gate empty.ARW` before locking exposure. To inspect
an estimate without a gate, run `flexcolor auto-negative frame.ARW
--density-x5 research/ultramax_station.json scanner.icc`.

Use [calibrate-patches](research/PAIRED_PATCHES.md) to measure camera and
scanner captures of the same negative and check a separate pair. For a new
frame from that rig, supply the calibration and a clear film rectangle.

```sh
flexcolor auto-negative frame.ARW --x5-calibration rig.json --rig-id bench-A --base-rect X Y W H
```

Replace `X Y W H` with the rectangle's pixel coordinates and dimensions.
The camera preview remains experimental even with a measured mapping.

## Three-light camera captures

Use three RAW exposures of **the same negative in the same position**, one
under each color of light. The tool infers their order. Choose the stock
that matches your film. These examples assume Kodak UltraMax 400 on the Sony
and Kodak Pro Image 100 on the Fuji.

```sh
python3 -m research.rgb_preview red.ARW green.ARW blue.ARW \
  --film ultramax --film-meter --kli-8023 --codes-out sony-raw.tif
python3 -m research.rgb_preview red.RAF green.RAF blue.RAF \
  --film pro-image --film-meter --kli-8023 --codes-out fuji-raw.tif
```

`--film-meter` looks for clear film and reports when it falls back to an
estimate. `--kli-8023` selects a candidate scanner response. The resulting
TIFF contains values from 0 to 16,383 before inversion. Viewing it as a
normal 16-bit photograph will make it look very dark. Pass it to the next
step for a positive.

For a quick preview without scanner profiles, replace `--codes-out sony-raw.tif`
with `-o preview.png`. See [the three-light workflow](research/RGB_RESPONSE.md)
for capture requirements and [camera exposure](research/RAW_AUTO.md) for
the separate workflow using recorded light timings or other frames from
the same roll.

## Replay Scan 3F Auto

Start with a scanner color negative or one of the estimated TIFFs above.
Set `FLEXCOLOR_RE` to the folder containing your original
`Negative_RGB_standard.xml`. The first two Python commands print
measurements without saving an image.

```sh
export FLEXCOLOR_RE="/path/to/your/FlexColor/profiles"
python3 -m research.fresh_open scan.fff --scan-crop
python3 -m research.fresh_open sony-raw.tif --scan-crop
python3 -m research.fresh_open sony-raw.tif --scan-crop --srgb --out preview.png
python3 -m research.fresh_open fuji-raw.tif --scan-crop --srgb --full-size --out positive.tif
```

- `scan_auto_on` reports fresh black and white points for the original
  metering area. With `--scan-crop`, the output uses the automatically
  detected area reported in `scan_auto_crop`. Both keep the whole image.
- For a 3F, `open_saved` shows the saved tone settings for comparison. Use
  `--record N` to select a zero-based history row. The output always uses
  fresh levels and the standard preset.
- `--srgb` adds the preset's saturation and converts from Flextight Input
  to sRGB without sharpening. It requires `Flextight_Input.icc` beside the
  XML, Little CMS 2, and the [specific macOS sRGB profile](research/display_rgb.py).
  PNG stores 8 bits per channel and TIFF stores 16. Both embed sRGB. Omit
  this option for an untagged 8-bit tone preview.
- `--full-size` uses the full input raster. The default uses the reduced
  preview. Choose a new filename for each output. An existing file is left
  untouched.

### Where the midtones change

FlexColor uses the [orange mask](research/ORANGE_MASK.md) as a clue to
film type and borders. The final Auto step sets separate black and white
points for each channel. The standard preset supplies the midtone controls.
The `srgb.stages` report follows the same pixels through four steps.

| Example | Inversion and Auto | Standard negative tone | Saturation | sRGB |
| --- | ---: | ---: | ---: | ---: |
| Sony 81, daylight | 126.6 | 63.9 | 62.5 | 77.5 |
| Sony 43, backlit interior | 50.8 | 15.7 | 15.2 | 15.4 |
| Fuji 18, outdoors | 153.7 | 89.4 | 87.7 | 105.8 |

These are median brightness values on a 0–255 scale from the
[display study](research/DISPLAY_CHECK.md). The examples use
the original capture records or a same-roll reference, so the simpler
film-edge commands above can give different values.

On 86 prepared camera inputs, the [Scan 3F replay](research/FRESH_OPEN.md)
matched the original Windows 4.8.9.1 calculations for all 86 metering
rectangles and 688 black and white point values. Adding saturation and
sRGB raised the median on 70 inputs. On 79 inputs, more pixels fell below
8 out of 255. A brighter middle can come with darker shadows.

These checks cover the software decisions and one choice of display space.
An independent X5 scan of a [measured target](research/HCT_4062.md) could
test the scanner response. Matched negatives held out of calibration would
test the complete workflow for a particular camera, light and film stock.

## Status at a glance

| Area | Current state |
| --- | --- |
| FlexColor formats | Film-profile plists, sensor LUT tables, ICC profiles, and relevant FFF/3F structures are parsed and documented. |
| B4C3 mosaic rendering | Exact for admitted synthetic cells drawn from 25 geometry candidates, using the recovered missing-Leica-calibration fallback and strict metadata/noise guards. |
| Direct-RGB FFF rendering | Exact for 39 fingerprinted configurations from the available modern and legacy corpora. |
| RGB14 data | Both adapters export their values before C519 processing. Each source has its own calibration limits. |
| C519 processing | Selected settings and combinations have exact reference comparisons in the [settings ledger](research/C519_SETTINGS_BOUNDARY.md). |
| Fresh Auto | The [metering checks](research/FRESH_OPEN.md) cover prepared scanner previews and estimated camera data. |
| Camera and display previews | Experimental. See the [Sony and Fuji results](research/DISPLAY_CHECK.md) and [camera response estimates](research/SPECTRAL_EVIDENCE.md). |
| Test run | [Verification and evidence](#verification-and-evidence) lists the test environment, optional files and results. |

The [selected pipeline checks](research/SELECTED_PIPELINE.md) cover a
separate set of 86 settings files built on one synthetic mosaic, with 25
distinct decoded RGB8 results. The public renderer matches 79 files. An
offline calculation matches the seven files the CLI rejects. Ten full-size
legacy scans also match their saved RGB8 hashes. The [balance checks](research/BALANCE.md)
trace an edited Kodak image back to its preset Gray and saved edits.

## Why this exists

FlexColor was the operating and processing environment for Flextight scanners,
including the X1/X5 and earlier Imacon generations. Its distinctive output is
not just a preset: the software combines scanner-specific loading, defect and
noise processing, demosaicing, color correction, film settings, tone tables,
sharpening, and serialization.

The original software is proprietary and tied to obsolete operating systems
and hardware interfaces. This project recovers its formats and observable math
so existing scans can be understood, independently decoded, and—where native
evidence is complete—rendered exactly without running FlexColor.

Research has used the engine distributed in the public FlexColor 4.8.9.1
Windows package. In this README, “FlexColor 4.8.9” refers to that reference
engine.

## What has been reverse-engineered

### File and profile formats

- FFF/3F TIFF-derived containers, private FlexColor tags, raw and preview IFDs,
  selected settings, acquisition records, and history records.
- Per-film image-setting plists, including film type, gradation points,
  endpoints, histogram controls, color correction, slider values, stage gates,
  and profile references.
- Per-sensor `LUTTable*.xml` profiles, including 3×3 matrices, white points,
  clip points, and the four captured calibration-table families.
- FlexColor ICC profile structure, TRCs, colorants, and LUT-based input/output
  profile data.
- SGILog/LogLuv32, SGILog24, and relevant uncompressed source encodings used by
  FFF/3F data.

### Scanner engine behavior

- B4C3 sample-plane extraction and B4C7 active geometry.
- Native loader repair and four-phase pixel correction.
- Bayer noise/highlight preprocessing, including aligned and unaligned filter
  behavior and guarded pointer-dependent branches.
- The multi-pass `CGradientInterpolateSSE2` demosaic.
- `CRawColorCorrection` and the corrected-X5 RGB14 boundary.
- Selected-C519 curve, histogram, color, tone, noise, USM, and serializer
  behavior.
- Direct-RGB source mapping for fingerprinted modern and legacy FFF families.
- Native-equivalent large-image tiling, halos, phase, callback boundaries, and
  bounded-memory streaming for proven geometries.

The repository also contains chronological research into FlexColor's device
stack, scanner firmware, SCSI command surface, Photoshop plug-in, and related
engine internals. Those investigations support preservation and format
understanding; they are not all runtime features.

## What “exact” means

The B4C3 corpus is synthetic and enters FlexColor's DNG/camera reader. Its
frozen raw correction matches the native fallback when `LUTTableleica.xml` is
missing. It is not proof of a calibrated Flextight raw pipeline. Genuine
direct-RGB scanner files have a separate, evidence-backed processing path.
See [calibration provenance](research/CALIBRATION_PROVENANCE.md).

The acceptance boundary is decoded RGB8 pixels:

```text
Python output ──decode as RGB8──┐
                               ├── every component equal → admitted
FlexColor output ─decode RGB8──┘
```

`flexcolor compare` uses zero tolerance. It reports the number of differing
components and the maximum delta, then exits nonzero if any component differs:

```bash
flexcolor compare python.tif flexcolor-reference.tif
```

Exact output does not require byte-identical TIFF containers, tag ordering,
compression, or metadata. It also does not generalize to a nearby dimension,
scanner, history record, or settings combination. Each advertised render cell
is backed by native evidence.

## Scanner pipeline architecture

Both exact FFF adapters expose RGB14 before selected-C519 processing. The
historical `corrected-X5` API name describes this handoff; calibration remains
specific to the source path:

```text
Mosaic scanner FFF
  B4C3 samples + B4C7 geometry
  → loader repair / preprocessing / gradient demosaic
  → CRawColorCorrection
                                  ┐
                                  ├→ corrected X5 RGB14
Direct-RGB scanner FFF            │  → selected C519 processing
  fingerprinted RGB16 source      │  → RGB8 serialization
  → admitted source mapping      ┘
```

For mosaic FFFs, B4C3 is the raw sample plane, B4C7 supplies crop/acquisition
geometry, and the selected C519 record supplies processing settings. IFD0 RGB
and preview images are not render inputs. Direct-RGB FFFs have no B4C3 plane;
their IFD0 RGB16 data is the source.

## Exact scanner support contract

### B4C3 mosaic geometry

The active-size geometry candidate allowlist is:

```text
40×24      42×26      80×48      81×49      81×50
82×49      82×50      83×51      84×49      86×49
96×80      104×80     250×130    320×240    482×26     640×480
1024×1024  1024×1026  1024×1248  1024×1250  1024×2510
1026×1024  1026×1026  1472×1472  2048×2510
```

Admission also requires the recovered native IFD/tag shapes, B4C7 four-pixel
margins, orientation 0, gains `(1, 1, 1)`, the Flextight X5/949 input profile,
sRGB output profile, the exact identity C621 ColorMatrix1 payload, and strictly
typed renderer-relevant C519 values. The synthetic mosaic records have no
selected `ImageDescription`. The exact renderer rejects any added one. An
omitted `CurrentIx` selects record zero. A Boolean index is invalid.
AsShotNeutral, ExifIFD, MakerNote, and SubIFDs are rejected because their native
calibration/source-selection effects have not been integrated.

The list is not blanket pixel acceptance. When native noise-filter addressing
is ambiguous, the renderer evaluates both recovered branches and admits the
file only if their corrected-X5 and final RGB8 outputs converge. The known
80×48 fixture deliberately rejects because its branches differ.
The unaligned filter also requires identical output for every possible value
of a native scratch word read beyond its allocation. Low-noise inputs that
depend on that word are rejected.

The historical 250×130 and 482×26 cells require SHORT dimensions, B4C7 count
284, and plain FilmCurve 2/Gamma 2.2 settings. Their high-range fixtures match
every native output component; the retained low-noise fixtures are rejected.

Large/full-source cells are narrower still: FilmType 1, FilmCurve 2, Gamma 2.2,
and baseline controls only. Ten sizes use bounded-memory band streaming:
640×480, 1024×1024, 1024×1026, 1024×1248, 1024×1250, 1024×2510, 1026×1024,
1026×1026, 1472×1472, and 2048×2510. Native halos, phase, callback boundaries,
and state are preserved across bands.

### Selected C519 settings

The admitted FilmCurve/Gamma tuples are:

```text
(0, 2.2)
(1, 2.2)
(2, 1.0)  (2, 1.8)  (2, 2.0)  (2, 2.1)
(2, 2.2)  (2, 2.4)  (2, 4.0)
(3, 2.2)
(4, 2.0)  (4, 2.2)
```

The historical 40×24 plain fixture container (SHORT dimensions and B4C7 count
284) admits only these captured `(FilmCurve, Gamma, Mode)` tuples:
`(1, 2.2, 1)`, `(3, 2.2, 1)`, `(2, 1.8, 1)`, `(2, 2.4, 1)`, and `(2, 2.2, 0)`.
All require the exact eight-field baseline correction dictionary. These five
native captures explicitly disabled Leica calibration; the same source can
produce different native pixels under other external calibration state.
FilmCurve 1/3 remain rejected for modern LONG/282 containers.

Gamma 0 and omitted Gamma are now rejected. Native code reads beyond a child
lookup table for these settings, so a captured output table represents one
memory state rather than an exact general recipe.

Most non-baseline settings are isolated controlled differentials on the plain
40×24 FilmType-1, FilmCurve-2/Gamma-2.2 cell:

| Category | Proven examples |
| --- | --- |
| Curves/histogram | Portra Gradations, ApplyCurves, Shadow/Gray/Highlight payloads, ApplyHistogram, RemoveCast pairs |
| Color/tone | Saturation, Lightness, one ColorCorr vector, ApplyCC, Contrast/Brightness, EndPoints, DotColor |
| Raw/pre-demosaic | EV, ColorTemperature, selected Tint cells, active and no-op ColorNoiseRadius spellings |
| Sharpening | Three coherent selected-C519 USM bundles |
| Metadata/default gates | Threshold, streamableVersion, ColorModel, ApplySliders/GradationSliders, dust/profile/noise spellings, captured EnhancedShadow/SoftProof/Vignette defaults |

These proofs are not transitive. Proving one temperature and one contrast does
not admit their combination. Missing fields, strict integer versus float
spellings, selected versus historical C519 records, and paired gate values can
all be observable parts of a cell.

The admitted exposure, temperature and Tint pairs now use computed gains
with independent checks against the recorded multipliers. The four isolated
contrast and brightness curves use integer arithmetic. See the
[settings ledger](research/C519_SETTINGS_BOUNDARY.md) for the calculations
and the [selection evidence](research/SELECTED_PIPELINE.md) for counterexamples.

### Direct-RGB FFF cells

There are 39 fingerprinted exact configurations:

- 29 modern Superia configurations from scanner `FX04096013`: 21 genuine
  files/geometries at available 2000, 4000, and 8000 PPI resolutions, plus
  eight controlled base-frame setting differentials.
- One FlexColor 3.9.3 Mac negative from `FX02111002` at 4877×4916.
- Two 3.9.3 color-positive cells at 4233×5269: the selected C519 record and
  history index 9.
- Seven 3.5.1 black-and-white selected/history/boundary cells at 3356×5035.

Admission pins the source layout, scanner/software identity, dimensions,
resolution, holder and complete selected ImageCorrection fingerprint.
The ten legacy cells also require the recorded history index and full image
description, including rotation and mirroring. B&W cells pin the non-pixel
envelope. Both exact adapters require IFD0 Orientation to be absent or a
single SHORT with value 1. The modern Superia configurations have no
equivalent full ImageDescription check. Recheck those records against the
originals before relying on a changed crop, rotation or history selection.

Normal direct sources require zero in the low two bits. Captured positive and
black-and-white records admit only the proven `00`/`10` residue policy; `01`
and `11` remain rejected.

### Parsing versus rendering

The parser can describe more FFF/3F files than the renderer can reproduce
exactly. `flexcolor fff FILE` without `-o` is therefore useful even when a
render is rejected. Format recognition, raw-plane export, and exact-render
admission are separate capabilities.

## CLI reference and accuracy labels

| Command | Purpose | Accuracy contract |
| --- | --- | --- |
| `profiles DIR [--expand]` | Summarize film-profile plists. | Parser/inspection tool. |
| `profile PROFILE` | Summarize one film profile. | Parser/inspection tool. |
| `lut LUT_XML` | Summarize a sensor LUTTable profile. | Parser/inspection tool. |
| `icc ICC [--trc TAG]` | Inspect an ICC profile or one TRC. | Parser/inspection tool. |
| `apply PROFILE IMAGE -o OUT` | Apply an RGB8 profile gradation curve. | Curve-only; not a full FlexColor render. |
| `render PROFILE IMAGE -o OUT [--lut LUT]` | Run the early high-level reconstruction. | Experimental/representative; not exact. |
| `detect-film FFF` | Estimate color negative or positive from a scanner preview. | Diagnostic. Film stock is unknown. |
| `auto-negative IMAGE [-o OUT]` | Measure fresh levels and optionally save a preview. | Experimental. |
| `invert IMAGE ...` | Invert linear transmission or supported camera captures. | Experimental. |
| `calibrate-patches PAIRS.json [-o RIG.json]` | Fit paired measurements. | Use a second manifest with `--check RIG.json` to check unseen data. |
| `calibrate-x5 ...` | Fit a camera density calibration. | Specific to the measured setup. |
| `decode IMAGE -o OUT ...` | Decode supported SGILog/SGILog24/uncompressed data and normalize it. | Conversion/research utility; not the exact scanner renderer. |
| `fff FFF ...` | Inspect, export, or render scanner FFF data. | Exact only when strict admission succeeds. |
| `compare ACTUAL REFERENCE` | Compare decoded RGB8 pixels. | Zero-tolerance acceptance gate. |

`decode` is not a canonical handoff into the exact renderer. Use `fff` and its
explicit intermediate exports for scanner-pipeline research.

`invert` and `calibrate-x5` remain experimental compatibility commands in the
current CLI, together with camera/linear input adapters. They are not part of
the evidence-backed scanner-FFF support contract. Only the C519 tail from an
already-corrected X5 boundary is native-proven; camera/linear results require a
provenance-matched measured calibration, and runs without one are explicitly
uncalibrated previews.

## Verification and evidence

From the repository root, activate the project environment and install the
test dependencies. This includes `pytest-xdist` for parallel runs and SciPy
and `pefile` for the research tests.

```sh
python3 -m pip install --no-user -e '.[test]'
```

| When to run | Command | Cases selected |
| --- | --- | ---: |
| During development | `python3 -m pytest -q` | 1,244 |
| To run just the slow tests | `python3 -m pytest -q -m slow` | 109 |
| Before merging or checking a scanner change | `python3 -m pytest -q --full -rs` | 1,353 |

The default run spreads the same 1,244 cases across up to eight local
workers. Use `python3 -m pytest -q -n 2` to limit CPU use or `-n 0` to
run serially. Without `pytest-xdist`, pytest runs the same cases serially.
Focused runs, debugging, collection and the full suite stay serial by
default. For parallel coverage, use `pytest-cov` with an explicit worker
count so the report includes work done in each process.

The default keeps small image comparisons. The slow group includes
full-size renders, camera captures, optical chart fits and reference
replays. A serial run lists excluded cases as **deselected**. A **skipped**
case was selected but could not run, usually because a file or package
was missing.

Naming a file or test, using `-k` or `-m`, or rerunning failures with `--lf`
includes matching slow cases. For a quick run of just the CLI file, use
`python3 -m pytest -q test_cli.py -m "not slow"`.

The scanner settings tests reuse a reference 3F file and group invalid values
and combinations by control. To isolate the temperature check, run
`python3 -m pytest -q test_cli.py -k "c519_control and ColorTemperature"`.
Separate render tests compare output pixels against native references.

Some tests also use `unicorn` for offline arithmetic checks or
`colour-science` for spectral comparisons. The `-rs` option lists the
packages and external reference files behind each skip.

The December 28, 2026 full run on Python 3.14.11 reported **1,301 passed,
52 skipped and 2 subtests passed**. It included the local scanner, preset,
camera and profile fixtures available for that run. The display tests cover
the stored 3F previews, an interrupted write, a new-name retry, rotation and
embedded profiles. A checkout without the external fixtures will skip more
tests.

The earlier December 27 checkpoint ran on Python 3.14.11 and 3.15.3, with
focused checks on 3.10 through 3.13. The table lists the external inputs
missing from the December 28 run.

| Missing fixture | Skipped tests |
| --- | ---: |
| Original modern Superia 3Fs | 38 |
| Native TIFF references for legacy comparisons | 9 |
| Camera RAW and DNG fixtures | 2 |
| External spectral data and reference charts | 3 |

The original Superia scans were available for the September 23 verification.
The December graph audit explicitly used four saved Superia settings records.
That checks the selected tables only. Full-image tests still require the photos.
The exact historical TIFF hashes and camera filenames are in the
[verification record](research/REVERSE_ENGINEERING_STATUS.md#verification-record).

To include the restored public-source cases, set `FC_PUBLIC_SAMPLES` to their
external directory and run the full suite. The photographs are not committed.
Use this command to rebuild the seven controlled-source variants.

```bash
python3 -m research.restore_public_variants /path/to/public-samples /path/to/public-variants
```

Set `FC_DIRECT_FIXTURES=/path/to/public-variants` alongside `FC_PUBLIC_SAMPLES`
to enable their tests. Set `FC_SUPERIA_DIR` to the folder of original modern
FFFs, `FC_ORACLE_ROOT` to the retained capture root, and `FLEXCOLOR_RE` and
`FLEXCOLOR_ICC_DIR` to the installed profile directories when available.
The [restoration report](research/public_variant_restoration.json) records
the complete source hashes.

Verify the 13 included evidence bundles and two pipeline checks offline.
These commands use the installed project dependencies and require no
FlexColor installation.

```bash
for verifier in research/evidence/*/verify.py; do
  python3 "$verifier" || exit 1
done
python3 -m research.verify_selected_pipeline
python3 -m research.verify_c519_sources
```

The bundles preserve native sources or deltas, captured stages and tables,
hashes, session provenance, and cleanup integrity for their C519
differentials.

The December CLI compared seven complete RGB8 TIFFs against retained
native files, with 0/149,496 differing components and maximum delta zero.
Two low-variance cases rejected because the native output depends on unknown
scratch memory. The [ten legacy checks](research/DIRECT_COLOR_RECOVERY.md#independent-legacy-selection-and-full-image-check)
matched saved native hashes across 560,594,718 RGB8 component bytes. Their
original native TIFF containers were unavailable.

Selected results from the full record, including earlier native comparisons,
appear below.

| Boundary | Result |
| --- | --- |
| Raw repair harness | 0 / 960 differences |
| Raw descriptor stage | 0 / 4,032 differences |
| Post-correction stage | 0 / 2,880 differences |
| CRaw color correction | 0 / 2,880 differences |
| Largest mosaic cell, 2048×2510 | 0 / 15,421,440 RGB components |
| Modern 7739×11801 direct frame | 0 / 273,983,817 RGB components |
| Legacy 4877×4916 negative | 0 / 71,925,996 RGB components |
| Legacy 4233×5269 positive cells | 0 / 66,911,031 RGB components each |
| Legacy 3356×5035 B&W cells | 0 / 50,692,380 RGB components each |

An intentionally wrong bilinear demosaic differs in 2,809 of 2,880 components,
providing a negative control against accidental approximate success. Separate
aligned/unaligned noise tests match 407,680 native words across 38 adversarial
planes.

The measured 7739×11801 direct frame renders in 3.83 seconds with 646 MiB peak
RSS and compares by streaming. Most of that memory is its 523 MiB file-backed
source mapping rather than Python heap.

## Current limitations and next work

The [scanner recovery ledger](research/REVERSE_ENGINEERING_STATUS.md) records
the verified results and unresolved work. A machine-readable
snapshot of candidate geometries, curves, and all direct-RGB configurations is
available with `python3 -m research.support_boundary`; these lists are not a
Cartesian product and do not replace the runtime validators.

All four formerly captured direct-RGB color-table families and both positive
USM tables now regenerate exactly. The native 2–10-point curve constructor is
also recovered; proving a component does not admit arbitrary profile graphs
or settings combinations. Details: [direct color](research/DIRECT_COLOR_RECOVERY.md)
and [point/film curves](research/COLOR_PROFILE_RECOVERY.md).

For camera negatives the main uncertainty is the physical X5 input.
The [fresh Auto study](research/FRESH_OPEN.md) separates the final levels
from saved history. The [display study](research/DISPLAY_CHECK.md) checks
how the output profile affects those same pixels. Live prescans, the X5
lamp and sensor response, and native color-managed exports remain open.

For mosaic files, a [single-state Leica calculation](research/CALIBRATION_PROVENANCE.md)
predicts 4892 K from the selected XML profile and reproduces eight retained
exports. A second independent state at a different temperature is needed to
test that rule. The public renderer continues to use the verified
missing-profile fallback for the admitted mosaic fixtures.

The remaining work includes the following.

1. Admit additional genuine full-resolution B4C3 files and scanner families
   only after zero-difference native comparison.
2. Derive broader geometry, tiling, pointer, noise-branch, and halo/state rules
   from native evidence instead of deleting guards speculatively.
3. Prove the interactions among effective C519 fields, starting with
   automatic histogram and base selection on asymmetric inputs.
4. Generalize direct-RGB support beyond complete fingerprints only where the
   controlling native rules have been demonstrated.
5. Extend bounded-memory processing to additional proven full-size paths while
   preserving native halos, callback splits, and state.
6. Keep a machine-readable support boundary synchronized with tests and durable
   evidence as the enumerated matrix grows.

Approximate demosaicing, visually similar output, and successful parsing alone
are not completion criteria.

## Repository guide

- [`flexcolor/scanner_fff.py`](flexcolor/scanner_fff.py): FFF container parsing.
- [`flexcolor/scanner_render.py`](flexcolor/scanner_render.py): mosaic admission,
  exact raw pipeline, and selected-C519 processing.
- [`flexcolor/scanner_white_balance.py`](flexcolor/scanner_white_balance.py)
  computes gains for the verified temperature and Tint cases.
- [`flexcolor/scanner_direct.py`](flexcolor/scanner_direct.py): fingerprinted
  direct-RGB admission and streaming render paths.
- [`flexcolor/scanner_preprocess.py`](flexcolor/scanner_preprocess.py),
  [`flexcolor/scanner_noise.py`](flexcolor/scanner_noise.py), and
  [`flexcolor/scanner_color_noise.py`](flexcolor/scanner_color_noise.py):
  recovered raw preprocessing stages.
- [`flexcolor/scanner_mosaic_stream.py`](flexcolor/scanner_mosaic_stream.py):
  bounded-memory mosaic band scheduling.
- [`flexcolor/profiles.py`](flexcolor/profiles.py),
  [`flexcolor/lut.py`](flexcolor/lut.py), and
  [`flexcolor/icc.py`](flexcolor/icc.py): shipped asset parsers.
- [`research/C519_SETTINGS_BOUNDARY.md`](research/C519_SETTINGS_BOUNDARY.md):
  exact selected-C519 support ledger.
- [`research/evidence`](research/evidence): immutable offline evidence bundles.
- [`docs/FLEXCOLOR_FORMAT.md`](docs/FLEXCOLOR_FORMAT.md): recovered container,
  profile, LUT, and ICC format notes.
- [`docs/FLEXCOLOR_JOURNEY.md`](docs/FLEXCOLOR_JOURNEY.md): chronological research
  record.
- [`docs/FLEXCOLOR_BLOG.md`](docs/FLEXCOLOR_BLOG.md): narrative overview.

Code allowlists, tests, and evidence bundles are the support source of truth.
`docs/GSD_UNIVERSAL_FLEXCOLOR_SPEC.md` is an older aspirational planning
document; its geometry counts and milestone status are not authoritative.

## Data and licensing

The implementation is [MIT licensed](LICENSE). Research used the public
FlexColor 4.8.9.1 Windows installer and independently sourced FFF files.
The core scanner renderer runs without proprietary files. Supply your own
FlexColor XML and ICC profiles for the optional experiments that use them.
The original scanner photographs and camera RAW sets remain outside the
repository.

This is independent research and is not affiliated with or endorsed by
Hasselblad or Imacon.
