# Retained native export census

The retained `flexcolor-oracle/evidence` corpus contains 10 complete native
RGB8 exports, representing seven distinct decoded RGB8 outputs. Five exports
now match the public renderer on their original source bytes. Four other
exports share a calibrated output that differs from the public fallback, and
one historical Gamma 2.0 / Mode 0 input remains outside public admission.
Supplying the already captured external calibration explicitly reproduces both
unique calibrated RGB8 outputs exactly. This is separate research evidence;
it does not establish automatic calibration selection.

The reproducible census is `retained_capture_inventory.py`, with full hashes,
settings, native success provenance, rejected fields and comparison results in
`retained_capture_inventory.json`:

```sh
python3 -m research.retained_capture_inventory \
  /Users/rohan/Projects/scanners/flexcolor-oracle \
  --output research/retained_capture_inventory.json
```

This command reads retained FFF, TIFF, JSON and raw data and runs the existing
Python renderer. It neither executes nor inspects proprietary instructions,
changes source files, loosens public guards, or treats shifted native uint16
pixels as a native uint8 export. The separate geometry inventory covers its own
five captures.

## Complete inventory

Thirty JSON manifests comprise 28 native export attempts and two component
experiments. The evidence directory contains 29 FFFs and 28 TIFFs.

| Classification | Attempts | Result |
| --- | ---: | --- |
| Complete native RGB8, public exact | 5 | Zero differing components in each 24 × 40 × 3 output |
| Complete native RGB8, public mismatch | 4 | Same source and native pixel family; 1,136 / 2,880 components differ in each |
| Complete native RGB8, public rejected | 1 | Historical SHORT dimensions / B4C7 BYTE 284, Gamma 2.0, Mode 0 |
| Complete native RGB16 | 2 | `baseline-006`, `baseline-007-no-legacy`; kept separate from RGB8 |
| Declared success, wrong output geometry | 2 | `baseline-004`, `baseline-005`; retained 1 × 1 output instead of 24 × 40 |
| Failed or incomplete native attempt | 14 | Eight empty TIFFs, one truncated FilmCurve 1 TIFF, five absent exports |

The two component manifests are `gamma-components-001` and `gamma-fpcw-001`.
Five unclaimed TIFFs are named `python.tif` or `python-cli.tif`; none is counted
as native evidence. `rgb-type-guard-check.fff` has no paired native export.
The orphan `baseline-010-no-leica-xml/control.json` records return code 2 and
has no export manifest. All of these remain listed in the machine-readable
inventory. A declared success is insufficient: the census also checks retained
source and TIFF hashes, file size, phase return codes, TIFF strip bounds,
pixel type, photometric interpretation and expected output dimensions.

## Three newly usable historical cells

The already admitted FilmCurve 1 and 3 captures were joined by three saved
FilmCurve 2 captures with explicit disabled-Leica controls. Exact original
source bytes, native TIFFs, capture manifests and control records are retained
as deterministic gzip files under `historical_gamma_native/`. The manifest
pins decompressed and compressed hashes; the bundle contains synthetic inputs.

| Capture | Gamma | Mode | Native RGB8 SHA-256 |
| --- | ---: | ---: | --- |
| `c519-gamma18-full/capture` | 1.8 | 1 | `d9a7678c6af75647986dfeded2861da428783a98adf8b0997b37becfd134b4a7` |
| `c519-gamma24-full/capture` | 2.4 | 1 | `6115c82f04025e3a20c200f62039a23ad5d6c60d0c99843d6ca3b651e658e147` |
| `baseline-011-no-leica-xml/capture` | 2.2 | 0 | `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c` |

All three have SHORT 48 × 32 dimensions, B4C7 BYTE 284, active 40 × 24
geometry, unit gains, FilmType 1, FilmCurve 2 and the baseline selected settings.
The controls record `LUTTableleica.xml` explicitly disabled for capture and
restored unchanged, with unchanged profiles and successful return codes. The
Mode 0 manifest does not record `FC_RGB8_EXPORT`; its actual TIFF is uint8 RGB,
and this observation is retained without inventing an environment value.

Independent integration added only these exact historical setting tuples.
Eleven focused tests cover original-source CLI equality, bundle/control hashes
and rejection boundaries. Original bytes outside the C519 allocation are
identical to the existing historical FilmCurve 1 input; SHA-256 is
`c43764c2532dfb51beecece360a9279371727159a08d59c7c6cd49380e0caa49`.
Arbitrary SHORT/B4C7 combinations and modern-container FilmCurve 1/3 remain
rejected.

## Same source, different external state

Source SHA-256
`76be5e0c79e2cfca03a10888b44b4772dd9bb24a282ff0f449ce1b631c584d24`
produced two native RGB8 results:

* `baseline-008-mode0`, `baseline-009-rgb-pair`, `c519-graph-001` and
  `c519-graph-002` share pixel SHA-256
  `2fd87b2c6b7bc7875b42b66be85a54e60c3d2ef709de0ac0ecac3ca6160cf08c`.
  Each differs from the public fallback in 1,136 of 2,880 components, maximum
  difference 255. These mismatches remain actual census results.
* `baseline-011-no-leica-xml/capture`, with its explicit disabled-Leica control,
  has pixel SHA-256 `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`
  and matches the public fallback exactly.

The first four manifests do not establish their complete external selection
state. Their source profile name alone cannot do so. The replay below instead
supplies a specific recorded calibration explicitly and checks its result.

## Explicit captured-calibration replay

The census includes a pinned whole-source Python experiment for the unique
Gamma 2.2 result above and the Gamma 2.0 native export in `c519-graph-003`.
It reconstructs the descriptor from the original FFF mosaic, tries both known
noise reducers, applies AP filtering and demosaic, then supplies the captured
matrix, bounds and grid to `_correct_x5_949_simd` before the RGB8 tail. The
expected arrays are read from actual native uint8 TIFFs.

| Native export | Explicit calibration differences | Fallback negative control |
| --- | ---: | ---: |
| `baseline-008-mode0`, Gamma 2.2 | 0 / 2,880 | 1,136 / 2,880 |
| `c519-graph-003`, Gamma 2.0 | 0 / 2,880 | 1,020 / 2,880 |

Both known noise branches give those results. Both also match all 2,880
retained demosaic words and all 2,880 captured corrected words. This pair of
inputs does not distinguish the noise selector. The fallback corrected stage
has 2,763 differing words and maximum difference 58,104, making the supplied
calibration a meaningful negative-control distinction.

The input state is `baseline-007-no-legacy/raw-correction-state.bin`, SHA-256
`8e0f36c93d84338bc56555a0d8d7f525353a346d6b887b23df982ab3bf665e6d`.
The stage witness is `baseline-009-rgb-pair/rgb-chain.bin`, SHA-256
`428bd2ac8849f7e9283433ae76908ce2a0d6398cc214f1b3a4c0d41162a4ebda`.
The Gamma 2.0 native RGB8 SHA-256 is
`250b45c20842234d3c7ec3407c9784488ea6a4ae039e67c2c969dc3fe7f27bd2`.

The retained Leica XML (SHA-256 `8d74b1a3e1f638c5b9eba6ca4510eaaec2b56ce9313e417e86475f51118ef48f`)
supplies the captured bounds and all 18,690 grid doubles exactly. The
`research.verify_calibration_provenance` command pins both artifact hashes and
checks every value. Its `LUTTableFlashStd` and `LUTTableFlashRepro` values are
identical here, so the capture does not distinguish those names. The captured
matrix differs from XML `mf`, `mfd` and `mt`. The
[December follow-up](CALIBRATION_PROVENANCE.md) reconstructs the observed
matrix and predicts 4892 K from the explicitly selected profile. The two
Leica Flash tables are the only complete matches among 28 installed grids.
Selection on a new input remains unproven.

There is no unexplained full-output residual among the complete RGB8 exports
once these explicitly supplied calibration states are distinguished. That
closes this corpus comparison, not general state initialization: selection and
loading of external calibration, broader settings, and noise branch choice
still require separate evidence. The public renderer continues to use its
established fallback behavior and rejects the historical Gamma 2.0 / Mode 0
cell. No calibrated public admission was added.
