# Raw calibration provenance

## XML to rendered pixels, 2026-12-27

With the Leica profile selected, its flash matrix and white point predict
**4892 K**. This predicts the stored sensor matrix, all three copies of the
correction matrix and all eight retained exports. The identity control
independently gives 5454 K. These data support a hypothesis for one
calibrated state. They cannot establish profile selection for new negatives.
The public renderer keeps the observed missing-profile behavior.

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
installer files. The installer check reads numeric data in two known versions.
The profile comparison reads the seven local LUTTable XML files.

### Predicting a default temperature

All eight sources have unit acquisition gains and an identity C621 matrix.
None specifies an EV, Tint, ColorTemperature or AsShotNeutral. The candidate
uses the selected XML alone. Decode both the flash matrix `mf` and the
three-element white point `vf` as `1 + value / 2`. Multiply the matrix by
the column vector before any temperature interpolation. This gives XYZ of
`(1.11954408, 1.0307715425, 1.10245006)`.

For `D = X + 15Y + 3Z`, set `u = 4X/D` and `v = 6Y/D`. The three
Robertson rows at file offsets `0x6e0fb0..0x6e100f` bracket the measured
temperatures. Each gives a reciprocal temperature, point and slope.
Interpolate reciprocal temperature where the signed distance
`((v - v0) - slope × (u - u0)) / sqrt(1 + slope²)` crosses zero. Divide
one million by the interpolated value. The calibrated estimate lies between
200 and 225 reciprocal megakelvin. The identity control lies between 175
and 200. The verifier refuses to extrapolate.

| Assumption | Calculated K | Recorded K |
| --- | ---: | ---: |
| Decoded flash matrix and white point | 4892.218500 | 4892 |
| Identity response and neutral white | 5454.027643 | 5454 |
| Flash matrix, ignore the white point | 5000.520914 | 4892 |
| Decode white as `1 + value` | 4748.057109 | 4892 |
| Substitute the tungsten matrix | 5058.434126 | 4892 |
| Apply the interpolated matrix first | 4900.488070 | 4892 |

A separate calculation using 70-digit decimal arithmetic agreed at the
precision shown for both measured states. The fractional values are model
predictions. Only the integers were observed. Both truncation and rounding
to nearest give the recorded values. The experiment rejects fractions of
one half or greater. An observation in that interval would distinguish the
two integer rules.

### Calculation and independent checks

1. The calibrated state stores 4892 in a double at `0x1f0` and an integer at
   `0x6ec`. The identity control stores 5454 at both offsets. Neither number
   is a user-supplied C519 temperature on these sources.
2. Decode each nine-value XML matrix in row order as `1 + value/2`. With
   `F` from `mf` and `T` from `mt`, the slope is `(F - T)/(tf - tt)`. Evaluate
   `(F - slope * tf) + slope * kelvin` in binary64. Here `tf=5000` and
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

The data do not distinguish `mf` from `mfd`, or FlashStd from FlashRepro.
A second independently retained calibrated state with a different recorded
temperature would test interpolation. A profile with distinct Flash variants
is needed to test selection. A neutral identity control alone cannot establish
these rules. The calibrated scalar remainder is still unverified.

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
verifier checks the full grid and bounds on each run. The rule for selecting
the profile is still unknown.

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
