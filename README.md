# Diavert / Inversa

Diavert / Inversa is a Python reconstruction of the Hasselblad/Imacon
FlexColor negative pipeline. The implementation has no proprietary runtime
component; its installed command is named `flexcolor` and its Python
distribution is named `flexcolor-tool`.

The project has two co-equal goals:

1. Reproduce FlexColor 4.8.9 scanner-FFF output exactly for explicitly proven
   scanner, geometry, and settings cells.
2. Feed calibrated camera RAW, linear TIFF/DNG, or white-light captures into
   the same recovered inversion and color engine.

Those goals are at different maturity levels. The admitted scanner cells are
bit-for-bit exact at the decoded RGB8 pixel boundary. Camera and generic linear
inputs have strict adapters and a measured calibration format, but the current
Sony A7CR and Fujifilm GFX examples are uncalibrated previews—not accurate
reproductions of FlexColor color. Unsupported scanner combinations fail
closed; there is no approximate demosaic fallback.

FlexColor or Wine is never a runtime dependency. They are used only by
maintainers as a reference oracle when admitting a new exact cell.

## Status at a glance

| Area | Current state |
| --- | --- |
| Scanner FFF parsing | Broader than exact rendering; metadata and supported source planes can be inspected or exported. |
| B4C3 mosaic rendering | Exact for admitted cells drawn from 23 enumerated geometry candidates under strict X5/949 input-profile, C519, and branch-convergence guards. |
| Direct-RGB FFF rendering | Exact for 39 fingerprinted configurations from the available modern and legacy corpora. |
| Corrected-X5 boundary | Both scanner adapters can export corrected X5 RGB14 codes for alternate color processing. |
| C519 inversion/color tail | Exact for the admitted setting tuples and controlled differential cells described below. |
| Camera/linear inputs | ARW/CFA DNG/3FR/RAW, LinearRaw DNG, declared linear TIFF, and three-file RGB-light adapters are implemented. |
| Camera-to-X5 color | Versioned, provenance-bound calibration is implemented; no measured A7CR or GFX production calibration is bundled yet. |
| Runtime dependencies | Python 3.10+, NumPy, Pillow, tifffile, RawPy, and OpenCV. No proprietary runtime files. |
| Latest verification | 832 passed, 16 skipped, 2 subtests passed; 13 offline evidence verifiers passed. |

## What “exact” means

The acceptance boundary is decoded RGB8 pixels:

```text
Python output ──decode as RGB8──┐
                               ├── every component equal → admitted
FlexColor output ─decode RGB8──┘
```

`flexcolor compare` uses zero tolerance, reports the differing component count
and maximum delta, and exits nonzero on any difference:

```bash
flexcolor compare python.tif flexcolor-reference.tif
```

Exact does not mean that TIFF container bytes, tag ordering, compression, or
metadata are identical. It also does not mean that nearby sizes, settings, or
scanner families are supported. Each advertised cell has native evidence; all
uncaptured renderer-relevant C519 types and values, cross-combinations, and
active geometries remain rejected.

## Pipeline architecture

The adapters meet at a device-space boundary rather than pretending every
input is already sRGB:

```text
Scanner mosaic FFF
  B4C3 samples + B4C7 geometry
  → loader repair / preprocessing / gradient demosaic
  → CRawColorCorrection
                                  ┐
Scanner direct-RGB FFF            │
  fingerprinted RGB16 source      ├→ corrected X5 RGB14
  → admitted source mapping       │  → selected C519 tail
                                  │  → RGB8 output
Camera or generic linear input    │
  strict input adapter            │
  → film-base normalization       │
  → measured density calibration ┘
```

For mosaic FFFs, B4C3 is the raw sample plane, B4C7 supplies crop/acquisition
geometry, and the selected C519 record supplies processing settings. IFD0 RGB
and preview images are not render inputs. Direct-RGB FFFs have no B4C3 plane;
their IFD0 RGB16 data is the source.

The shared C519 tail being exact does not make an uncalibrated camera input
exact. A camera must be related to corrected-X5 space with paired measurements
from the same negative and a measured clear-film base.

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

## Exact scanner-FFF workflow

Inspect a file without rendering it:

```bash
flexcolor fff scan.fff
```

Render an admitted cell and compare it with a native reference:

```bash
flexcolor fff scan.fff -o python.tif
flexcolor compare python.tif flexcolor-reference.tif
```

Export the corrected-X5 boundary and run the recovered tail separately:

```bash
flexcolor fff scan.fff --x5-out scan-x5-rgb14.tif
flexcolor invert scan-x5-rgb14.tif \
  --input-space scanner-x5-rgb14 \
  --gamma 2.2 \
  -o alternate.tif
```

`--x5-out` contains uint16 storage holding 14-bit X5 device codes, not generic
linear RGB or sRGB. It bypasses the film-base and camera-calibration stages and
must not be combined with `--film-base`, `--base-rect`, `--x5-calibration`, or
`--preview-x5-clear-base`.

Two diagnostic exports are also available:

```bash
flexcolor fff scan.fff --mosaic-out active-b4c3.tif
flexcolor fff scan.fff --bits 16 -o active-ifd0-source.tif
```

`--mosaic-out` writes the active B4C3 sample plane. `--bits 16` writes the raw
active IFD0 source; it is not a 16-bit rendered positive.

## Camera and generic-linear workflows

### Linear RGB TIFF

A TIFF must explicitly declare its meaning. It must be a one-page, orientation
1 RGB image with no contradictory ICC, transfer, raw-mapping, or color tags.
Unsigned 16-bit samples are normalized by 65535; float samples must already be
finite and in `[0, 1]`.

```bash
flexcolor invert negative-linear.tif \
  --input-space linear-rgb \
  --base-rect X Y WIDTH HEIGHT \
  -o preview.tif
```

Without `--x5-calibration`, this is an explicitly uncalibrated FlexColor-tail
preview. It is useful for judging exposure, registration, and film-base
selection, but not for judging final color.

### One camera RAW or DNG

```bash
flexcolor invert negative.ARW \
  --base-rect X Y WIDTH HEIGHT \
  -o preview.tif
```

Single-file suffix dispatch currently accepts `.arw`, `.dng`, `.3fr`, and
`.raw`; ARW, 3FR, and RAW use RawPy. A genuine DNG is dispatched by its raw IFD,
not merely its extension:

- CFA DNG uses the camera-native RawPy path.
- Exactly one supported full-resolution three-plane LinearRaw IFD is decoded
  directly with tifffile.
- Preview-only DNGs are rejected.
- An ordinary RGB TIFF renamed `.dng`, with no `DNGVersion`, may use the
  caller-declared TIFF route.

The LinearRaw adapter intentionally accepts a narrow auditable subset:
orientation 1, three RGB samples, explicit three-value black and white levels,
and supported byte-aligned unsigned or float encodings. Non-default crop/scale
semantics, linearization tables, delta black levels, opcodes, transfer
functions, ICC profiles, lossy compression, and unsupported packed encodings
fail closed.

A single `.raf` is not yet in the RawPy suffix allowlist. RAF files do work in
the three-file RGB-light route because that route validates the captures rather
than relying on a single-file suffix gate.

### Three RGB-light captures

Use this for three otherwise identical RAW photographs illuminated separately
with red, green, and blue light:

```bash
flexcolor invert light-1.ARW light-2.ARW light-3.ARW \
  --rgb-lights \
  --axis-order auto \
  --raw-method demosaic \
  --base-rect X Y WIDTH HEIGHT \
  -o preview.tif
```

File order does not identify the colors. In `auto` mode the adapter measures
the camera-native response, requires one uniquely dominant axis per frame, then
assigns R/G/B before OpenCV registration and common cropping. All three files
must agree on camera model, revision, dimensions, CFA, black levels, and white
levels.

`--raw-method demosaic` is the default; `cfa` is also available. The method is
part of calibration provenance, so a model fitted for one cannot be used with
the other. Sony A7CR ARW and Fujifilm GFX100 II RAF triplets have been decoded
through this adapter. Their current renders remain uncalibrated previews.

### Film-base choices

Camera and generic-linear inputs require one of:

- `--film-base R G B`: a separately measured clear-film transmission vector.
- `--base-rect X Y WIDTH HEIGHT`: the per-channel median of a homogeneous
  clear-film patch in adapter-output coordinates.
- `--uncalibrated-preview`: explicit permission to estimate the base from a
  whole-frame percentile for rough inspection.

The first two are the valid inputs for calibrated work. The whole-frame
heuristic is never used with an X5 calibration. A rectangle crossing a film
edge or containing picture content will bias color and is a common cause of a
green cast.

If camera and X5 clear-film bases have been measured but paired scene samples
have not, `--preview-x5-clear-base R14 G14 B14` provides a base-anchored,
identity-density preview. It still does not claim calibrated color.

### Calibrating a camera or linear source to X5

`calibrate-x5` fits a zero-intercept 3×3 transform in optical-density space.
It requires at least three paired, rank-3 samples. Each row at a given index
must describe the same negative patch measured by the camera/linear source and
the corrected-X5 scanner path; both base vectors must be measured clear film.

The values below illustrate the schema. Replace every `X` in the preprocessing
revision with the exact adapter-reported RawPy/LibRaw version; a literal
placeholder will be rejected when the model is applied.

```json
{
  "schema": "flexcolor-camera-to-x5-measurements",
  "version": 2,
  "camera_linear_rgb": [
    [0.40, 0.70, 0.90],
    [0.80, 0.35, 0.90],
    [0.80, 0.70, 0.45]
  ],
  "corrected_x5_rgb14": [
    [6000, 10000, 8000],
    [12000, 5000, 8000],
    [12000, 10000, 4000]
  ],
  "camera_film_base_rgb": [0.80, 0.70, 0.90],
  "x5_clear_base_rgb14": [12000, 10000, 8000],
  "rig_id": "a7cr-copy-stand-v1",
  "source_space": "camera-native",
  "source_adapter": "rawpy-linear",
  "camera_model": "sony ilce-7cr",
  "preprocessing_revision": "rawpy-linear-v1/rawpy-X/libraw-X",
  "raw_method": null
}
```

After recording the real preprocessing revision, create the version-4
calibration and apply it:

```bash
flexcolor calibrate-x5 paired-measurements.json -o camera-to-x5.json

flexcolor invert negative.ARW \
  --film-base R G B \
  --x5-calibration camera-to-x5.json \
  --rig-id a7cr-copy-stand-v1 \
  -o calibrated.tif
```

The generated model is bound to its physical `rig_id`, source space, adapter,
camera model, RAW extraction method, and decoder/library revisions. A mismatch
is rejected before inversion. Calibrated linear TIFF and LinearRaw DNG inputs
also require `--linear-preprocessing-revision TOKEN` so the upstream producer
or demosaic revision is part of that binding.

The CLI currently fits and validates supplied measurements; it does not yet
locate corresponding patches or generate the measurement document from two
images. That measurement/extraction step must presently be done with the
library adapters or external tooling.

Camera output is uint8 RGB selected by the output suffix and has no attached
ICC profile. `--rotate 90`, `180`, or `270` uses counterclockwise rotation.

## Exact scanner support contract

### B4C3 mosaic cells

The active-size geometry candidate allowlist is:

```text
40×24      42×26      80×48      81×49      81×50
82×49      82×50      83×51      84×49      86×49
96×80      104×80     320×240    640×480
1024×1024  1024×1026  1024×1248  1024×1250  1024×2510
1026×1024  1026×1026  1472×1472  2048×2510
```

Admission additionally requires the recovered native IFD/tag shapes, B4C7
four-pixel margins, orientation 0, gains `(1, 1, 1)`, the Flextight X5/949
input profile, sRGB output profile, and strictly typed selected-C519 values.
Large/full-source cells are narrower still: FilmType 1, FilmCurve 2, Gamma 2.2,
and baseline controls only.

Ten large sizes use bounded-memory band streaming: 640×480, 1024×1024,
1024×1026, 1024×1248, 1024×1250, 1024×2510, 1026×1024, 1026×1026,
1472×1472, and 2048×2510. Native halos, phase, callback boundaries, and state
are preserved across bands.

The size list is not blanket pixel acceptance. Where native noise-filter
addressing is ambiguous, production code evaluates both recovered branches and
admits the file only if their final X5/RGB8 output agrees. A known 80×48 fixture
correctly exercises this rejection guard.

### C519 settings

The admitted FilmCurve/Gamma tuples are:

```text
(0, 2.2)
(2, 0.0)  (2, 1.0)  (2, 1.8)  (2, 2.0)  (2, 2.1)
(2, 2.2)  (2, 2.4)  (2, 4.0)
(4, 2.0)  (4, 2.2)
```

Most non-baseline settings are isolated controlled differentials on the plain
40×24 FilmType-1, FilmCurve-2/Gamma-2.2 cell. Proven fields include:

| Category | Proven examples |
| --- | --- |
| Curves/histogram | Portra Gradations, ApplyCurves, Shadow/Gray/Highlight payloads, ApplyHistogram, RemoveCast pairs |
| Color/tone | Saturation, Lightness, one ColorCorr vector, ApplyCC, Contrast/Brightness, EndPoints, DotColor |
| Raw/pre-demosaic | EV, ColorTemperature, selected Tint cells, active and no-op ColorNoiseRadius spellings |
| Sharpening | Three coherent selected-C519 USM bundles |
| Metadata/default gates | Threshold, streamableVersion, ColorModel, ApplySliders/GradationSliders, dust/profile/noise spellings, captured EnhancedShadow/SoftProof/Vignette defaults |

These isolated proofs are not transitive. For example, proving one temperature
and one contrast does not admit their combination. The authoritative boundary
and evidence links live in
[`research/C519_SETTINGS_BOUNDARY.md`](research/C519_SETTINGS_BOUNDARY.md).

### Direct-RGB cells

There are 39 fingerprinted exact configurations:

- 29 modern Superia configurations from scanner `FX04096013`: 21 genuine
  files/geometries at available 2000, 4000, and 8000 PPI resolutions, plus
  eight controlled base-frame setting differentials.
- One FlexColor 3.9.3 Mac negative from `FX02111002` at 4877×4916.
- Two 3.9.3 color-positive cells at 4233×5269: the selected C519 record and
  history index 9.
- Seven 3.5.1 black-and-white selected/history/boundary cells at 3356×5035.

Admission pins the source layout, scanner/software identity, dimensions,
resolution, holder, complete C519 fingerprint, and—for legacy cells—the exact
history, description, rotation, or non-pixel envelope required by the captured
record. It does not generalize a scanner family from one file.

Normal direct sources require zero in the low two bits. Captured positive and
black-and-white records admit only the proven `00`/`10` residue policy; `01`
and `11` remain rejected.

## Verification and evidence

The most recent clean checkpoint (2026-08-31) produced:

```text
832 passed, 16 skipped, 2 subtests passed
```

The skips are optional external/genuine-fixture cases. Pytest is a development
dependency rather than a runtime dependency; install it and run the suite with:

```bash
python3 -m pip install pytest
python3 -m pytest -q
```

Thirteen committed evidence bundles can be verified offline with the installed
project dependencies and no FlexColor installation:

```bash
for verifier in research/evidence/*/verify.py; do
  python3 "$verifier"
done
```

They preserve native sources or deltas, captured stages and tables, hashes,
session provenance, and cleanup integrity for the corresponding C519
differentials.

Selected zero-tolerance results include:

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

## Other CLI commands

These commands are useful for inspection and research but have different
accuracy contracts from `fff`:

| Command | Purpose | Accuracy label |
| --- | --- | --- |
| `profiles DIR [--expand]` | Summarize FlexColor film-profile plists. | Parser/inspection tool. |
| `profile PROFILE` | Summarize one film profile. | Parser/inspection tool. |
| `lut LUT_XML` | Summarize a sensor LUTTable profile. | Parser/inspection tool. |
| `icc ICC [--trc TAG]` | Inspect a shipped ICC profile or one TRC. | Parser/inspection tool. |
| `apply PROFILE IMAGE -o OUT` | Apply an RGB8 profile gradation curve. | Curve-only, not a full FlexColor render. |
| `render PROFILE IMAGE -o OUT [--lut LUT]` | Run the early high-level reconstruction. | Experimental/representative, not exact. |
| `decode IMAGE -o OUT ...` | Decode supported SGILog/SGILog24/uncompressed data and normalize it. | Conversion/research utility, not the exact scanner renderer. |
| `fff FFF ...` | Inspect/export or render scanner FFF data. | Exact only when strict admission succeeds. |
| `compare ACTUAL REFERENCE` | Compare decoded RGB8 pixels. | Zero-tolerance acceptance gate. |
| `calibrate-x5 JSON -o JSON` | Fit a provenance-bound camera/linear-to-X5 model. | Exact math over caller-supplied measurements. |
| `invert INPUT... -o OUT` | Run camera/linear/X5 inversion through the shared tail. | Exact from X5 onward; upstream camera color requires measured calibration. |

Do not treat `decode` output as a canonical handoff into `invert`; use a strict
input adapter or `fff --x5-out` for that boundary.

## What remains

The project is not yet a universal FFF decoder or a finished universal camera
inversion product. The main remaining work is:

1. Admit genuine full-resolution mosaic FFFs and additional scanner families
   only after zero-difference native comparison.
2. Derive broader geometry, tiling, pointer, noise-branch, and halo/state rules
   from native evidence instead of deleting allowlist guards.
3. Classify the remaining effective C519 fields and prove useful setting
   combinations, including interactions rather than isolated differentials.
4. Collect a same-negative, rank-3 paired patch set and clear-film measurements
   for the Sony A7CR and Fujifilm GFX rigs, then validate their calibrated
   corrected-X5 output.
5. Add user-facing paired-patch/provenance extraction tooling; today the CLI
   consumes a prepared measurement document but does not create it.
6. Generalize single-file camera suffix handling where the adapter itself can
   make the decision safely, including RAF.

Approximate demosaicing, speculative guard removal, and visually pleasing but
unmeasured camera color are not completion criteria.

## Repository guide

- [`flexcolor/scanner_fff.py`](flexcolor/scanner_fff.py): FFF container parsing.
- [`flexcolor/scanner_render.py`](flexcolor/scanner_render.py): mosaic admission,
  exact raw pipeline, and selected-C519 tail.
- [`flexcolor/scanner_direct.py`](flexcolor/scanner_direct.py): fingerprinted
  direct-RGB admission and streaming render paths.
- [`flexcolor/scanner_mosaic_stream.py`](flexcolor/scanner_mosaic_stream.py):
  bounded-memory mosaic band scheduling.
- [`flexcolor/input_adapters.py`](flexcolor/input_adapters.py): RAW, DNG, TIFF,
  and RGB-light adapters.
- [`flexcolor/inversion.py`](flexcolor/inversion.py): film-base normalization,
  X5 calibration, and shared inversion/color engine.
- [`research/C519_SETTINGS_BOUNDARY.md`](research/C519_SETTINGS_BOUNDARY.md):
  exact selected-C519 support ledger.
- [`research/evidence`](research/evidence): immutable offline evidence bundles.
- [`docs/FLEXCOLOR_FORMAT.md`](docs/FLEXCOLOR_FORMAT.md): recovered container,
  profile, LUT, and ICC format notes.
- [`docs/FLEXCOLOR_JOURNEY.md`](docs/FLEXCOLOR_JOURNEY.md): chronological research
  record.

Code allowlists, tests, and evidence bundles are the support source of truth.
`docs/GSD_UNIVERSAL_FLEXCOLOR_SPEC.md` is an older aspirational planning
document; its geometry counts and milestone status are not authoritative.

## Data and licensing

The implementation is MIT licensed. It was researched against the public
FlexColor 4.8.9.1 Windows installer and independently sourced FFF files. The
proprietary FlexColor DLLs, profiles, and ICC files are not runtime dependencies
and are not redistributed as a required installation payload. Point the
inspection commands at assets from your own FlexColor installation where
needed.

The project is independent research and is not affiliated with or endorsed by
Hasselblad or Imacon.
