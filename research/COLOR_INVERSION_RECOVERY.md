# Color inversion recovery

## Current position, 2026-12-27

The selected settings explain all ten available full-resolution legacy
outputs. The [independent replay](DIRECT_COLOR_RECOVERY.md#independent-legacy-selection-and-full-image-check)
reads each original strip and selected record, sharing the low-level
arithmetic but using a separate full-image traversal. It matches the recorded
native decoded hashes for all 560,594,718 RGB8 component bytes.

The [mosaic checks](SELECTED_PIPELINE.md) cover 86 settings files sharing
a single synthetic image. The public renderer matches 79 and a controlled
offline calculation matches seven. Automatic base and endpoint selection
remains unresolved. On the measured Portra histogram the renderer must keep
the stored per-channel anchors even when both RemoveCast flags are false.

[White balance](C519_SETTINGS_BOUNDARY.md#computed-white-balance-2026-12-27)
and the verified contrast and brightness cases now use calculated values.
[Calibrated correction](CALIBRATION_PROVENANCE.md) matches eight saved
exports by predicting 4892 K from the selected Leica XML. The identity
control gives 5454 K. Only one independent calibrated state survives. A
second state with a different recorded temperature and known profile
would test this hypothesis.

## Earlier checkpoints

September 21 follow-up: the remaining captured direct-RGB color tables and
positive sharpening tables have been replaced by exact constructors; anchored
2–10-point curves are recovered. Gamma 0 was found to access memory outside its
child table and is now rejected. The September 16 checkpoint below remains
historical; see [the current ledger](REVERSE_ENGINEERING_STATUS.md).

Binary-provenance correction: references below to the `f6f22655…c17` DLL as
“pristine” describe the historical compatibility-patched oracle prehook image.
The original installer DLL is `429d3992…2e4`. The historical hashes and region
observations are retained; new constructor evidence distinguishes these images
and compares the executed instruction regions. See
[calibration provenance](CALIBRATION_PROVENANCE.md#binary-provenance).

## Scope and status, 2026-09-16

The priority is recovering FlexColor's negative-to-positive color calculations.
Scanner container, tiling, and camera product work are separate from this
investigation. This checkpoint removes several captured-output dependencies;
it does not claim arbitrary profiles, arbitrary settings, or universal input
color equivalence.

The following constructors now produce every word of their retained native
reference tables. Existing scanner admission guards remain unchanged.

| Constructor | Complete-domain native equality |
| --- | --- |
| FilmCurve 2 raw correction | 65,536 / 65,536 words |
| FilmCurve 4 raw correction (also selected by the admitted FilmCurve 0 cell) | 65,536 / 65,536 words |
| Portra 160 NC master Gradations at Gamma 2.2 | 49,152 / 49,152 words |
| FilmType 2 monochrome tail at Gamma 2.2 | 49,152 / 49,152 words |
| EnhancedShadow=true, FilmType 1, Gamma 2.2 | 49,152 / 49,152 words |

Frozen tables remain in the repository as independent regression references.
These paths no longer decode them to render an image. Runtime SHA-256 checks
reject generated tables if numerical behavior differs from the native capture.

## Recovered order

For the proven default color-negative path, each arrow is a lookup into a
14-bit table, with integer quantization between components:

```text
corrected X5 RGB14
  → outer negative curve
  → standard Gamma component
  → master Gradations (when selected)
  → global negative shaping
  → channel-specific negative shaping
  → one-sided rising-step limiter (+64)
  → selected post-table color controls
  → RGB8 quantization
```

The outer negative curve is `trunc(16383 * (1 - (i / scale)^2)^5)`.
Its default scale is 16383. EnhancedShadow selects 17700, while the output
multiplier remains 16383. In pristine FlexColor.dll, `0x70266578` tests the
selected setting at correction `+0x518`; the two scale constants are doubles
at `0x70735130` (17700) and `0x70733988` (16383). This is supported by static
instruction inspection and all 49,152 words of the previously captured active
EnhancedShadow table. No new Wine session was needed to establish that equality.
The pristine DLL SHA-256 is
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`;
the inspected bytes `[0x702664e0, 0x70266697)` hash to
`5b3df1cd33fa1745a1c954305ffa61d2bdcff104f2aa8f0cb29face4ecae29b4`.

Portra's master points are `(0,0), (100,45), (197,190), (255,255)`.
The existing native four-point builder generates the curve, including its
sampling and integer interpolation rules. Inserting it between Gamma and global
negative shaping matches the complete captured tail. Inserting the same curve
at the four other positions in that chain differs in 35,942–45,244 entries.
This demonstrates why applying a profile curve to the finished positive is not
an equivalent reconstruction.

The proven monochrome tail is the standard Gamma component composed with the
outer negative curve, repeated across three channels. It omits the global and
per-channel color-negative shaping.

## Raw film-curve constructors

`flexcolor/scanner_curves.py` ports the raw constructors recovered in the
original checkout on 2026-09-05. That checkout's uncommitted files were read
without modification. The integration is independently checked against this
branch's existing native tables:

The original `scanner_curves.py` read for the port has SHA-256
`c131646059d585571260906d9ada56f971a1b233f97b5fedb0b282377908839f`.

- FilmCurve 2: `3a240ab6ed68539119cf1712028d21efa7ce81070faef5eb1dda935ff5734b2d`
- FilmCurve 4: `7fcc155dd18bac34dc0ccaa1298282e568cfa14c1aec1f9dd9624bcafe42f8b4`

FilmCurve 2 combines exposure transfer, the native 1,025-entry tone constants,
a preconditioned natural spline, and native scaling/truncation. FilmCurve 4
uses the recovered power/contrast/power construction with parameters
0.76, 4.1, and 48. The small readonly tone constants are algorithm inputs;
they are not a captured 65,536-entry output LUT.

The port includes research constructors for FilmCurve 1/3, but this branch
does not admit those settings through the scanner renderer. They require a
separate integration of their full native input/output evidence.
Both constructors were also checked against the permanent oracle's complete
raw-state captures (65,536 words at offset `0x6f0`):
`c519-filmcurve1-full/capture/raw-correction-state.bin` and
`c519-filmcurve3-raw/capture/raw-correction-state.bin`. Each has zero differing
words; these component checks do not establish new end-to-end scanner cells.

## Verification

Final suite: **764 passed, 94 skipped, 2 subtests passed**. The 94 skips
include 78 legacy direct-RGB checks whose external source/native fixtures are
missing; the previous August run had those files. All 13 committed offline
evidence verifiers pass. The native DLL was restored and its complete SHA-256
verified against the pristine value above.

Run the complete-domain checks and existing image regressions:

```sh
python3 -m pytest -q test_scanner_curve_constructors.py
python3 -m pytest -q test_cli.py -k 'portra or enhanced or gamma or filmtype'
```

The new tests also perturb constructors to ensure a wrong generated table is
rejected, and check that cached Boolean arguments do not admit integer
spellings accidentally.

An unchanged committed baseline source from
`research/evidence/c519_endpoints_one_v1/reference.fff.gz`, rendered with the
generated raw tables, compares against its saved native TIFF at 0/2,880 RGB8
differences. Existing Portra and monochrome image regression hashes remain
independent native output checks. All comparisons in this checkpoint use
previously captured native evidence, not newly run FlexColor sessions.

The raw-stage harness also replays the permanent oracle's baseline-009 chain
with baseline-007 correction state at 0/2,880 correction differences and
0/2,880 post-correction/serializer differences. Its old pre-stage descriptor
dump is missing, so the historical 0/960 repair and 0/4,032 descriptor checks
were not re-established in this session. The bilinear negative control still
differs in 2,809/2,880 components.

## Remaining work before general color inversion is solved

1. Recover profile-specific endpoint/histogram initialization and its interaction
   with automatic base, shadow, gray, and highlight selection.
2. Prove the curve graph for additional film profiles and arbitrary supported
   gradation point counts, including channel curves and combined controls.
3. Replace the remaining captured positive/legacy color tables where their
   constructors have not yet been reconstructed.
4. Characterize Gamma=0's irregular captured output rather than inventing a
   smooth fallback formula.
5. Validate additional input-profile transforms separately from the negative
   shaping equations. Corrected-X5 device codes are not arbitrary linear RGB.

The next native campaign should vary master/channel Gradations and histogram
inputs while capturing the complete curve graph and table outputs. Full-table
equality should precede additional advertised setting combinations.
