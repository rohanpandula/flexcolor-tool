# Raw calibration provenance, 2026-09-21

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
matrix. Its derivation remains open. The verifier checks the full grid and
bounds on each run; this establishes those stored values, not the rule that
selected or transformed the profile.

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
