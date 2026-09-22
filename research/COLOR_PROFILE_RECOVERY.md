# Point curves and historical FilmCurve 1/3 recovery

## Recovered CPointCurve constructor

`flexcolor.scanner_curves.point_curve_lut` now constructs anchored native
14-bit point curves with 2–10 control points. Each coordinate is an integer
byte; X coordinates strictly increase from 0 to 255 and Y endpoints are
0 and 255. Nonmonotonic interior Y coordinates are supported. This is a
component constructor, not admission of arbitrary C519 settings or profiles.

Native `0x70268FC0` selects the point count as the Cox–de Boor order: three
points form a quadratic, four form a cubic, and ten form degree nine. The
knots contain `count` zeroes followed by `count` ones. The parameter advances
by repeatedly adding binary64 `1/16383`. Each X/Y accumulator truncates after
adding one weighted, 64-scaled control coordinate. Advancing sample positions
are filled using signed integer division toward zero, followed by a final
segment to `(16383, 16383)`. If every X equals Y, native takes a separate
piecewise-linear identity path. This distinction matters: evaluating the
spline for identity control points needlessly introduces truncation error.

`research/curve_point_oracle.py` executes the original x86 builder, its basis
evaluator at `0x702699E0`, and its point evaluator at `0x702698C0` in Unicorn,
with native x87 control word `0x027F`. Allocation and deallocation are replaced
inside the emulator; no DLL or Wine state on disk is modified. The required
original DLL SHA-256 is
`429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4`.

The retained `curve_point_native_evidence.json` records 12 complete native
tables: all point counts from 2 through 10, two relevant legacy three-point
curves, Portra, Lightness, sharp/nonmonotonic interiors, and the identity
branch. All 196,608 generated words match. The existing four-point helper in
`inversion.py` delegates to this constructor, retaining its existing input
validation. No manager selection or automatic histogram policy is inferred
from these component comparisons.

The same evidence now covers `highshadow_curve_lut`: native `0x70267720`
evaluated all 16,384 possible inputs for 14 parameter sets (229,376 exact
words). The cases include all nine low/high extrapolation-mode combinations,
full-domain and one-code input spans, a constant output span, and a child
table with nondefault endpoints. Out-of-range inputs bypass the child.
Modes 0, 1, and 2 respectively use a constant endpoint, linear extrapolation,
and the domain extreme; the upper linear denominator is `16384-highlight`.
Interior input and output scales are stored as float32, with integer
truncation both before and after evaluating the child.

The builder, knot initializer, point evaluator, basis evaluator, integer
conversion, high/shadow initializer/evaluator, and child-table getter regions
are byte-identical between the original installer DLL and the `f6f22655…`
compatibility-patched oracle DLL. The evidence stores separate hashes for
all eight regions. This identifies unchanged arithmetic without describing
the compatibility-patched DLL as pristine.

Run the independent instruction comparison with:

```sh
python3 -m research.curve_point_oracle /path/to/FlexColor.dll
```

## Historical FilmCurve 1 and 3

The formulas already present in `raw_lut` produce the complete native
65,536-word LUTs for FilmCurve 1 and 3. The historical full application exports
also survive in the original oracle checkout. They are now retained in
`research/curve_13_native` with exact input FFFs, native TIFFs, raw LUTs, capture
manifests, restoration controls, and source/output hashes. The successful final
exports used these captures:

| Curve | Capture | Decoded RGB8 SHA-256 |
| --- | --- | --- |
| 1 | `c519-filmcurve1-rgb8` | `a3989e0ed5428b384af9bf3511eec1113de4d7afc3f60a72bdf78050daa2697f` |
| 3 | `c519-filmcurve3-raw` | `85f6c702a293f2c1dccf65b14f0d5c6d7d80bbb9a84de68770c133b1f8f39835` |

FilmCurve 1's raw LUT comes from the complete raw-state dump retained after
an earlier failed export, `c519-filmcurve1-full`; its later RGB8 capture above
completed successfully. The component capture is not represented as a
successful full export.

Both exact historical sources use SHORT image dimensions and a 284-byte B4C7
record. The production validator admits this shape only for their plain
48×32 source / 40×24 active, FilmType 1, Gamma 2.2, Mode 1 setting. Extra
correction fields, modern LONG/282 containers, and other geometries remain
rejected. The CLI independently reproduced all 2,880 native RGB8 components
for each historical input with zero differences.

These are **synthetic missing-Leica-calibration fallback captures**. The C519
`Flextight X5 & 949` string does not make the underlying raw calibration a
calibrated X5 acquisition. Their capture controls disabled the Leica XML and
verified restoration afterward. No calibrated scanner, other input profile,
or arbitrary DNG/Exif metadata support is claimed.

Unproven modern-container candidates are kept outside the repository at
`/Users/rohan/Projects/scanners/flexcolor-oracle/campaign-candidates/` for a
future separately authorized native run. Native Wine execution on this host was unavailable
because x86-64 execution reported `Bad CPU type`; pixel-identical reconstructed
inputs alone were not used to expand their container support.

## Historical 250×130 and 482×26 geometries

`research/curve_geometry_native` retains exact source, native output, capture
manifest, and restoration controls for two additional high-range fixtures and
their low-variance counterexamples. Complete public CLI output agrees with
97,500/97,500 native components for 250×130 and 37,596/37,596 for 482×26.
Admission requires the historical SHORT/284 container and the exact plain
FilmCurve-2/Gamma-2.2/FilmType-1/Mode-1 settings. The raw-calibration scope is
the same missing-Leica fallback described above.

For their 282- and 514-word descriptors, noise sampling extends 32 words into
the following physical source row while retaining the true output width and
right-strip limits. Central stops are respectively 272 and 496. Existing
partial-vector behavior for other widths is unchanged. Demosaic owners use
480 active columns; the 482-column case therefore has a 480-column owner and
a two-column owner.

Both low-variance fixtures are deliberately rejected before output because
native noise depends on an allocation-dependent scratch word at descriptor
`(207,21)`. Matching one recorded heap value is insufficient to admit those
pixels. Tests compare the new row-continuation vector path with the scalar
reference and verify both native equality and public CLI failure behavior.

## Still unresolved

- Profile-specific automatic shadow/base/gray/highlight initialization and
  the full manager's state-dependent compensation.
- Which master/channel point curves and operations compose for profiles
  beyond the individually captured graph cases.
- Arbitrary combined settings, non-anchored endpoints, and their live
  application selection; the recovered constructor itself does not prove
  those paths.

Portable regressions, including the retained complete native LUT comparisons:

```sh
python3 -m pytest -q test_curve_recovery.py test_scanner_curve_constructors.py
```
