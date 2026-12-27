# flexcolor-tool

`flexcolor-tool` is a reverse-engineering, preservation, and compatibility
project for Hasselblad/Imacon FlexColor film-scanning software. It parses
FlexColor profiles and FFF/3F data, documents the recovered formats and engine,
and reimplements the scanner pipeline in Python.

The exact-rendering objective is deliberately strict: for every advertised
scanner cell, decoded RGB8 output must match FlexColor 4.8.9 component for
component. Unsupported geometries, settings, and native branches fail closed;
the renderer never substitutes an approximate demosaic and calls it exact.

This repository is only the FlexColor reverse-engineering project.
Diavert/Inversa and universal camera-negative inversion are separate work. A
few generic-input and calibration prototypes currently remain in the CLI, but
they are not part of this repository's advertised scope or exactness claims.

FlexColor and Wine are reference oracles for maintainers, never runtime
dependencies. The reconstructed FlexColor logic is Python; its declared image
and numerical libraries may themselves contain native extensions.

[Experimental Sony A7CR and Skier estimates](research/SPECTRAL_EVIDENCE.md)
include the spectral evidence, two opt-in previews and a check against
archived Superia film. The exact scanner renderer remains separate.

## Status at a glance

| Area | Current state |
| --- | --- |
| FlexColor formats | Film-profile plists, sensor LUT tables, ICC profiles, and relevant FFF/3F structures are parsed and documented. |
| B4C3 mosaic rendering | Exact for admitted synthetic cells drawn from 25 geometry candidates, using the recovered missing-Leica-calibration fallback and strict metadata/noise guards. |
| Direct-RGB FFF rendering | Exact for 39 fingerprinted configurations from the available modern and legacy corpora. |
| RGB14 boundary | Both adapters export their pre-C519 RGB14 codes; historical “X5” naming does not establish a shared calibrated color space. |
| C519 processing | Recovered tail and selected raw-stage controls are exact for the enumerated setting cells described below. |
| Failure behavior | Parseable does not mean exactly renderable; unproven render combinations are rejected. |
| Runtime | Python 3.10+, NumPy, Pillow, tifffile, RawPy, and OpenCV; no proprietary runtime files. |
| Exactness checkpoint | December 27, 2026. 980 passed, 52 skipped, 2 subtests passed. All 13 offline evidence verifiers passed. |
| Automatic preview | Experimental. Three new static and offline reports reproduced. See [Auto Levels](research/AUTO_LEVELS.md). |

**How far does the inversion work?** The [selected pipeline checks](research/SELECTED_PIPELINE.md)
cover 86 settings files built on one synthetic mosaic, with 25 distinct
decoded RGB8 results. The public renderer matches 79 files. A separate
offline calculation matches the seven files the CLI rejects.
Ten full-resolution legacy scans also match their saved decoded RGB8 hashes.
The [Auto Levels research](research/AUTO_LEVELS.md) separates color film
detection, the operator’s chosen film setup and image-dependent endpoints.
The [balance checks](research/BALANCE.md) reproduce the edited Kodak image
from its preset Gray and the remaining saved edits. Exact automatic choices
on new material remain open.

## Preview a new negative

Run `auto-negative` without `-o` to see the measurements. Add a new output
filename for a positive preview. Saved levels are ignored. This experimental
command never changes the source and never overwrites an existing output.

```sh
flexcolor auto-negative scan.fff -o positive.png
flexcolor auto-negative negative.ARW -o camera.tif
flexcolor auto-negative frame.fff --tone-profile earlier.fff -o transfer.tif
flexcolor auto-negative frame.ARW --neutral-rect 1200 900 20 20 -o neutral.tif
flexcolor auto-negative linear.tif --input-space linear-rgb -o preview.png
flexcolor auto-negative scan.fff --monochrome -o gray.tif
flexcolor detect-film scan.fff
```

The default measures 3×3 areas. Try `--method histogram` for an alternative
that clips small tails. `--use-fff-preview --method capture` simulates an
earlier scanner decision. The read-only `detect-film` diagnostic estimates
color negative versus positive. Always specify black and white yourself.
Use `--tone-profile stock.xml` for a known stock. The tool does not identify
a stock by sight.

For a single supported camera RAW or linear TIFF, the tool estimates clear
film, checks for a bright rim and balances midtones. This is an uncalibrated
approximation. Check its metering area and use `--crop X Y WIDTH HEIGHT` if
needed. Read the [input rules and limits](research/AUTO_LEVELS.md).

For Sony ILCE-7CR color negatives, the [independent profile estimate](research/UNPAIRED_SONY.md)
uses a camera DCP, the Flextight X5 & 949 ICC and a clear film edge.
No paired negative scans are needed. Use
`auto-negative frame.ARW --unpaired-x5 camera.dcp scanner.icc` to inspect
the measurements before writing a preview. This cannot certify scanner color.

For a known film and copy light, the [independent station workflow](research/INDEPENDENT_STATION.md)
uses optical density, optional empty-holder correction and a separate X5
chart fit. The included model assumes UltraMax 400, generic Sony response
and the Skier preset. Measure a new empty white holder with
`python3 -m flexcolor.gate empty.ARW` before locking exposure. To inspect
an estimate without a gate, run `flexcolor auto-negative frame.ARW
--density-x5 research/ultramax_station.json scanner.icc`.

Use [calibrate-patches](research/PAIRED_PATCHES.md) to measure camera and
scanner captures of the same negative and check a separate pair. Then use
`auto-negative --x5-calibration rig.json --rig-id bench-A --base-rect X Y W H`
with a new input from that rig. A measured camera mapping still produces
an experimental preview. Exact `fff` replay remains separate.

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

## Installation

From a checkout:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
flexcolor --help
```

The dependency declaration in `pyproject.toml` is authoritative. The older
`requirements.txt` is incomplete and should not be used for installation.
Every command can also be run as `python3 -m flexcolor ...`.

No FlexColor DLL, Wine prefix, scanner driver, or physical scanner is required
for the supported runtime paths.

## Quick start

Inspect an FFF without rendering it:

```bash
flexcolor fff scan.fff
```

Render an admitted cell and compare it with a decoded native reference:

```bash
flexcolor fff scan.fff -o python.tif
flexcolor compare python.tif flexcolor-reference.tif
```

The default `--bits 8` path is the exact renderer. If the file is not an
advertised cell, the command reports the unsupported boundary instead of
guessing.

Export intermediate scanner boundaries:

```bash
flexcolor fff scan.fff --mosaic-out active-b4c3.tif
flexcolor fff scan.fff --x5-out corrected-x5-rgb14.tif
flexcolor fff scan.fff --bits 16 -o active-ifd0-source.tif
```

- `--mosaic-out` writes the active B4C3 mono sample plane as uint16.
- `--x5-out` writes uint16 storage containing the adapter's pre-C519 RGB14 codes.
  It is not generic linear RGB or sRGB; the mosaic path uses the documented
  fallback calibration.
- `--bits 16` writes the raw active IFD0 source, not a 16-bit rendered positive.

The corrected-X5 export is a diagnostic boundary for stage-by-stage comparison
and independent color-tail research.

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
| `calibrate-patches PAIRS.json [-o RIG.json]` | Fit paired measurements. Use a second manifest with `--check RIG.json` to check unseen data. |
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

On December 27 the suite reported **980 passed, 52 skipped, 2 subtests passed** on each of
Python 3.14.11 and 3.15.3 with the three public legacy scans, seven restored
variants, retained oracle data and installed ICC profiles. The focused
checks also passed on Python 3.10 through 3.13. All 52 skips require
missing originals.

| Missing fixture | Skipped tests |
| --- | ---: |
| 21 modern Superia FFFs, including the base frame for controlled variants | 38 |
| Native TIFF references for legacy comparisons | 9 |
| Optional camera inputs | 5 |

The original Superia scans were available for the September 23 verification.
The December graph audit explicitly used four saved Superia settings records.
That checks the selected tables only. Full-image tests still require the photos.
The exact historical TIFF hashes and camera filenames are in the
[verification record](research/REVERSE_ENGINEERING_STATUS.md#verification-record).

```bash
python3 -m pip install pytest
python3 -m pytest -q -rs
```

To include the restored public-source cases, set `FC_PUBLIC_SAMPLES` to their
external directory before running pytest. The photographs are not committed.
Rebuild the seven controlled-source variants with:

```bash
python3 -m research.restore_public_variants /path/to/public-samples /path/to/public-variants
```

Set `FC_DIRECT_FIXTURES=/path/to/public-variants` alongside `FC_PUBLIC_SAMPLES`
to enable their tests. Set `FC_SUPERIA_DIR` to the folder of original modern
FFFs, `FC_ORACLE_ROOT` to the retained capture root, and `FLEXCOLOR_RE` and
`FLEXCOLOR_ICC_DIR` to the installed profile directories when available.
The [restoration report](research/public_variant_restoration.json) records
the complete source hashes.

Thirteen committed evidence bundles can be verified offline with the installed
project dependencies and no FlexColor installation:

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

The [current recovery ledger](research/REVERSE_ENGINEERING_STATUS.md) records
the verified results and unresolved work. A machine-readable
snapshot of candidate geometries, curves, and all direct-RGB configurations is
available with `python3 -m research.support_boundary`; these lists are not a
Cartesian product and do not replace the runtime validators.

All four formerly captured direct-RGB color-table families and both positive
USM tables now regenerate exactly. The native 2–10-point curve constructor is
also recovered; proving a component does not admit arbitrary profile graphs
or settings combinations. Details: [direct color](research/DIRECT_COLOR_RECOVERY.md)
and [point/film curves](research/COLOR_PROFILE_RECOVERY.md).

The current priority is selecting effective settings and calibration on
new negatives. A [single-state Leica calculation](research/CALIBRATION_PROVENANCE.md)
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

The implementation is MIT licensed. Research used the public FlexColor 4.8.9.1
Windows installer and independently sourced FFF files. Proprietary FlexColor
DLLs, profiles, and ICC files are not runtime dependencies and are not
redistributed as a required installation payload. Point the inspection commands
at assets from your own FlexColor installation where needed.

This is independent research and is not affiliated with or endorsed by
Hasselblad or Imacon.
