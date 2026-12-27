# Raw calibration provenance

## XML to rendered pixels, 2026-12-27

**Both saved correction states request Leica.** In these B4C3 test files
the camera reader defaults to ID 7. The Leica flash matrix and white point
predict **4892 K**, the sensor matrix, all three copies of the correction
matrix and eight retained exports. The neutral response for an unavailable
profile predicts **5454 K** and reproduces the separate FilmCurve 3 export.
The public renderer keeps its existing behavior. General profile selection
for new negatives remains open.

The [verifier](verify_calibration_provenance.py) computes the temperature
before reading the saved states or output images. It executes only Python.
With the paths from [the handoff](../HANDOFF.md), reproduce the full
[report](calibration_matrix_evidence.json) as follows.

```sh
python3 -m research.verify_calibration_provenance "$FC_ORACLE_ROOT" \
  --installer "$FLEXCOLOR_RE/FlexColor.dll" --profiles "$FLEXCOLOR_RE" \
  > /tmp/flexcolor-profile-review.json
cmp /tmp/flexcolor-profile-review.json research/calibration_matrix_evidence.json
```

Omit the optional flags to check the retained exports without the separate
installer files. The installer check reads numeric data, verifies 16 shared
temperature regions and 23 shared profile regions, and records a reader
check that differs. The profile comparison matches the seven LUTTable XML
filenames and predicts unit-gain temperatures.

### How the requested profile is chosen

1. On this reader path the presence of ColorMatrix1 (`C621`) selects mode
   1 at `0x7033BBC6`. This skips the ordinary B4C7 acquisition reader at
   `0x7033D8A5`. The DNG setup at `0x70536B80` initializes a record starting
   four bytes into the reader. Its field at `+0xc8` defaults to 7 at
   `0x70536ADC`. No sensor dimensions or C519 profile string enter this
   assignment.
2. The parser at `0x70537753..0x705377AC` can replace that field with tag
   `0x11` two child directories deep. Directory traversal uses ExifIFD
   (`8769`) or MakerNote (`927C`) at `0x702E490F..0x702E4984`. These tags
   are absent from all nine replay inputs. The verifier rejects those
   branches, SubIFDs and AsShotNeutral. No nested override was observed.
3. The camera constructor copies the field to `+0x30` at `0x7031DA26`.
   Accessors at `0x703428D0` and `0x70342920` return that word and a second
   word at `+0x1e0` for the initialized camera. No assignment to the second
   word was identified in this constructor. The correction object stores
   them at `+0x554` and `+0x558`, or `0x594` and `0x598` in each snapshot.
   Both primary words are 7. The secondary words differ and neither is 4.
   Their physical meaning and how to predict them remain unresolved.
4. `requested_profile(primary, secondary)` in
   [calibration_matrix.py](calibration_matrix.py) implements the lookup at
   `0x7052C560`, `0x7052C5B0` and `0x7052C740`. Take the low byte of
   the primary word and replace 6 with 4. Add `0x400` only if the **entire**
   secondary word equals 4. The filename table at `0x7052A68F` compares
   this key at `0x7052A7F6`. The verifier checks all seven key constants,
   name references and strings in both images.

| Primary low byte | Secondary other than 4 | Secondary exactly 4 |
| --- | --- | --- |
| 4 or 6 | LUTTableIxpress.xml | LUTTable22MPC.xml |
| 7 | LUTTableLeica.xml | No entry |
| 8 | LUTTable31MP.xml | LUTTable31MPC.xml |
| 9 | LUTTable39MP.xml | LUTTable39MPC.xml |

The local installer files spell the Leica suffix with a lowercase `l`.
Unlisted keys return `None` in the research helper. The helper makes no
assumption about native file handling for those keys. Only key 7 has a
verified calibration here.

**Reader compatibility matters.** All nine manifests record the prehook
hash after restoration. The installer checks the DNG parser result at
`0x7033BC87..0x7033BC8C` before constructing a camera. The prehook continues
even on failure. The report preserves both hashes for those six bytes.
These replays cannot establish that the pristine installer would accept
the synthetic inputs.

### What happens if the XML cannot be loaded

A failed load at `0x7052AAF9` leads to unit white points, identity sensor
matrices and 5000/3000 K anchors at `0x7052B5E4`. The first grid contains
each integer coordinate pair with Cb from −13 to 54 varying fastest and
Cr from −19 to 35. The divisor is 20. All **7,480 binary64 values** and
the five bounds match the saved neutral state exactly. The generated
response reproduces **2,880 of 2,880** FilmCurve 3 RGB8 components with
either noise branch. Forcing the calibrated Leica response changes 1,085.
The saved state establishes which response was used. The earlier file
removal control below independently links the response to availability.

### Predicting a default temperature

All nine replay inputs have unit acquisition gains and an identity C621 matrix.
None specifies an EV, Tint, ColorTemperature or AsShotNeutral. The candidate
uses the selected XML alone. The loader at `0x7052AAFF..0x7052ACFE` assigns
`tf`, `tt`, `vf`, `vt`, `mf`, `mfd`, and `mt` to offsets `+4`, `+8`, `+0xc`,
`+0x24`, `+0x3c`, `+0x84`, and `+0xcc`. The converter setup at
`0x705973E0` selects case zero through `0x7052C560` and `0x7052BE70`.
It reads `mf` and `vf` at `0x7052C082..0x7052C133`. Separate branches
exist for other choices.

Decode both the flash matrix `mf` and the
three-element white point `vf` as `1 + value / 2`. Multiply the matrix by
the column vector before any temperature interpolation. This gives XYZ of
`(1.11954408, 1.0307715425, 1.10245006)`. The native converter scales the
columns by the white point, inverts the result at `0x7052C240`, and inverts
it again at `0x70597443`. The direct product at unit gains cancels those
inversions algebraically. The two calculations may differ in the last bits
near a whole-Kelvin threshold.

For `D = X + 15Y + 3Z`, set `u = 4X/D` and `v = 6Y/D`. The three
Robertson rows at file offsets `0x6e0fb0..0x6e100f` bracket the measured
temperatures. The seven-profile comparison extends that range through
file offset `0x6e11ef`. Each row gives a reciprocal temperature, point and slope.
Interpolate reciprocal temperature where the signed distance
`((v - v0) - slope × (u - u0)) / sqrt(1 + slope²)` crosses zero. Divide
one million by the interpolated value. The calibrated estimate lies between
200 and 225 reciprocal megakelvin. The identity control lies between 175
and 200. The model rejects values requiring rows below 175. At the last
row, a positive remaining distance gives a reciprocal temperature of 600,
following the stop condition at `0x705971CD`.

| Assumption | Calculated K | Recorded K |
| --- | ---: | ---: |
| Decoded flash matrix and white point | 4892.218500 | 4892 |
| Identity response and neutral white | 5454.027643 | 5454 |
| Flash matrix, ignore the white point | 5000.520914 | 4892 |
| Decode white as `1 + value` | 4748.057109 | 4892 |
| Substitute the tungsten matrix | 5058.434126 | 4892 |
| Apply the interpolated matrix first | 4900.488070 | 4892 |

A separate calculation using 70-digit decimal arithmetic agreed at the
precision shown for both measured states. Only the integers were observed.
Both truncation and rounding to nearest give the recorded values. The
conversion at `0x7059722F` calls the truncating helper at `0x7061C3C0`.
The default caller at `0x7024086E..0x70240893` passes zero for the optional
UI conversion. This resolves the rule independently of the two samples.

### Predictions for the other profiles

Each row below assumes the named XML and equal acquisition gains. The last
column changes only the flash matrix. Each fractional result was also checked
using an independent decimal calculation. The six rows above Leica are
**untested against native exports**. All six fall below their tungsten
anchor, so their sensor matrices require extrapolation. The 39MP calculation
uses the last reciprocal-temperature row.

| XML profile | Default K | Integer K | K using `mfd` |
| --- | ---: | ---: | ---: |
| 22MPC | 2568.982729 | 2568 | 2627.648697 |
| 31MP | 1762.627513 | 1762 | 1868.530054 |
| 31MPC | 1815.993723 | 1815 | 1927.513757 |
| 39MP | 1666.666667 | 1666 | 1680.453049 |
| 39MPC | 1791.480992 | 1791 | 1858.878594 |
| Ixpress | 2403.914970 | 2403 | 2394.682337 |
| Leica | 4892.218500 | 4892 | 4892.218500 |

A useful independent control would be a retained 22MPC capture with verified
unit gains. Its predicted temperature distinguishes truncation from rounding
to nearest and separates the two flash matrix choices.

### Calculation and independent checks

1. The calibrated state stores 4892 in a double at `0x1f0` and an integer at
   `0x6ec`. The identity control stores 5454 at both offsets. Neither number
   is a user-supplied C519 temperature on these sources.
2. Decode each nine-value XML matrix in row order as `1 + value/2`. With
   `F` from `mf` and `T` from `mt`, the slope is `(F - T)/(tf - tt)`. Evaluate
   `(F - slope * tf) + slope * min(kelvin, 8000)` in binary64. The input
   routine at `0x7052C250` reads `mf` and `mt`. The interpolation at
   `0x7052A8F0..0x7052A967` caps the input at 8000 K and allows temperatures
   below `tt`. Here `tf=5000` and
   `tt=2900`. All nine values match the sensor matrix at `0x644`. The usual
   weighted difference `F + (T-F) * (108/2100)` changes low bits in
   five entries. The two possible intercept anchors happen to agree.
3. Compute `RGB_to_YCbCr × (XYZ_to_RGB × sensor_matrix)` with each dot
   product accumulated from left to right. All nine doubles match at each
   of `0x90`, `0xd8`, and `0x5a4`. Multiplying the other pair first changes
   four doubles, even though the float32 result is the same. These offsets
   are repeated copies in one capture. The coefficients in
   [calibration_matrix.py](calibration_matrix.py) match numeric data in both
   the installer and the historical prehook copy. The XYZ matrix is stored
   at file offset `0x6dec40`, and the luma/chroma coefficients are individual
   doubles listed in the verifier. No target pixels enter the calculation.
4. Substituting identity for the sensor matrix reproduces the independent
   FilmCurve 3 fallback state, including all three copies. This checks the
   fixed transforms without supplying a second calibrated temperature.
5. Generate the grid and bounds from the XML and run the existing SIMD
   correction. The verifier compares the result with the saved corrected
   stage and serializer input. It separately reconstructs each full image
   from the source mosaic, using the declared curve and Gamma.

| Retained output | Attempts | Differences at 4892 K | At 4891 K | At 4893 K | Fallback |
| --- | ---: | ---: | ---: | ---: | ---: |
| 40×24 RGB8, Gamma 2.2 | 4 | 0 / 2,880 | 5 | 3 | 1,136 |
| 40×24 RGB8, Gamma 2.0 | 1 | 0 / 2,880 | 1 | 2 | 1,020 |
| 40×24 RGB16, Gamma 2.2 | 2 | 0 / 2,880 | 92 | 95 | 1,813 |
| 40×32 RGB16, Gamma 2.0, aligned | 1 | 0 / 3,840 | 0 | 0 | 3,773 |

Eight recorded exports give four distinct decoded images. Both noise paths
match on the first three rows. The 40×32 unaligned control differs in 886
words, and its aligned result cannot distinguish a 1 K shift. RGB16 uses
its original TIFF words, including the two low bits. These are retained
outputs under explicit conditions. No fresh native runs were performed.

### Which installed grids can explain the state?

All seven profiles share the five recorded grid bounds. Of the 28 tables,
only the two Leica Flash variants match every one of the 18,690 binary64
words. The 24 tables from the other profiles differ in 18,679 to 18,687
words each. Both Leica tungsten tables stop at 18,689 words. Comparing the
common prefix gives 18,688 differences for each. No value was padded or
removed. Each XML hash, length and count is in the report.

The Leica data alone cannot distinguish `mf` from `mfd`, or FlashStd from
FlashRepro. Static inspection resolves the matrix choice for the default
path. Grid selection and the calibrated scalar remainder remain unverified.

## Earlier captured-state replay, 2026-09-21

The historical B4C3 mosaic fixture follows FlexColor's DNG/camera reader. Its
frozen correction matrix and identity grid reproduce the native fallback when
`LUTTableleica.xml` is unavailable. The C519 input-profile string
`Flextight X5 & 949` does not establish a fully calibrated scanner path.
Genuine direct-RGB scanner FFFs use a different adapter and are unaffected.

This distinction was established in the original checkout's September 5
`research/DNG_FIXTURE_IDENTITY.md` investigation, including an otherwise
unchanged native run with only the Leica XML temporarily unavailable. This
branch independently rechecked the retained native correction on September 21.

The shared SIMD correction now accepts an explicit research-only
`(matrix, bounds, grid)` calibration. With baseline007's captured calibration
and baseline009's native demosaic input, all **2,880 correction words match**.
The fallback on the same input differs in **2,763 words**. The generated
FilmCurve-2 raw table independently matches all 65,536 captured words.

```sh
python3 -m research.verify_calibration_provenance /path/to/flexcolor-oracle
```

The verifier pins both external artifact hashes and checks a negative control.
No proprietary calibration XML/grid is bundled as a runtime requirement.
Public FFF rendering still selects the frozen fallback; the calibrated scalar
remainder and automatic metadata-to-profile selection are not yet admitted.

The retained original `LUTTableleica.xml` has SHA-256
`8d74b1a3e1f638c5b9eba6ca4510eaaec2b56ce9313e417e86475f51118ef48f`.
Its five `CbS`, `CbE`, `CrS`, `CrE`, `DivFactor` fields exactly equal the
captured bounds `(-20, 84, -32, 56, 32)`. Every one of the 18,690 parsed
`LUTTableFlashStd` values exactly equals the captured 89 × 105 × 2 grid,
in order. `LUTTableFlashRepro` happens to have the same values; this single
state does not distinguish the two Flash table names. The captured 3 × 3
matrix does not directly equal any of the XML `mf`, `mfd`, or `mt` matrices;
the XML `vf` and `vt` white points are three-element inputs, not a direct
matrix. The December calculation above explains the observed matrix. The
verifier checks the full grid and bounds on each run. The lookup described
above now explains the requested filename in both retained states.

The retained export census in [RETAINED_CAPTURE_INVENTORY.md](RETAINED_CAPTURE_INVENTORY.md)
also replays two complete original-source pipelines with that captured
calibration supplied explicitly. Both native uint8 TIFF exports match all
2,880 RGB8 components: Gamma 2.2 and Gamma 2.0. Their public fallback
renders differ in 1,136 and 1,020 components respectively. Both known
noise reducers happen to agree on these inputs, so the noise selector remains
unresolved. The 40 × 32 calibrated RGB16 geometry comparison is recorded
separately in [curve_geometry_inventory.json](curve_geometry_inventory.json).

## Metadata boundary

Native `0x70538508` reads AsShotNeutral (`C628`) into processing gains.
ExifIFD (`8769`) and MakerNote (`927C`) are traversed through child directories
and can select camera-family/calibration data. SubIFDs (`014A`) can select a
different raw source directory. The Python exact renderer does not model these
paths and now rejects their presence before either RGB8 or intermediate export.
`test_scanner_metadata_boundary.py` checks real serialized differentials on a
committed native-proven source through both rendering entry points.

The required C621 tag is ColorMatrix1, not UniqueCameraModel. Earlier notes
that used the latter name are historical errors. Its presence selects a native
reader branch; the current evidence does not establish arbitrary matrix-value
semantics.

The exact renderer now pins the retained 72-byte C621 payload to the observed
big-endian SRATIONAL identity: diagonal `1/1`, all other entries `0/1`.
All 20 committed compressed FFF sources, including the FilmCurve-1/3 and
250x130/482x26 historical fixtures, contain those same bytes (SHA-256
`ad111f2e803e40a278c26c28579830651d388dcc088beea9d2af25279ccef1f7`).
The read-only audit is recorded in [`c621_fixture_identity.json`](c621_fixture_identity.json).
A serialized coefficient mutation is rejected at both RGB8 and X5 boundaries;
equivalent rational encodings are not assumed proven.

## Binary provenance

The original installer `FlexColor.dll` SHA-256 is
`429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4`.
The oracle's restored prehook baseline SHA-256 is
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
The latter includes compatibility patches; it should be called the prehook
baseline, not the pristine installer. Per-function emulators must verify the
instruction regions used against the installer before treating them as native
algorithm evidence.
