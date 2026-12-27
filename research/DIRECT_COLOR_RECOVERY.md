# Direct scanner color constructors, 2026-09-21

The four remaining direct-RGB color table families now regenerate from recovered
curves and the selected source settings. `scanner_direct.py` no longer decodes
captured tables at runtime. All existing acquisition, geometry, metadata and
settings fingerprints remain enforced. Frozen table payloads remain independent
regression evidence.

| Constructor | Entries compared | Differences | Native SHA-256 |
|---|---:|---:|---|
| Modern negative, Histogram on, Gamma 2.0 | 49,152 | 0 | `24bc416c50a954398bc41db178ea8f61e67e38a8e2d39d97857098eb44a71599` |
| Legacy negative | 49,152 | 0 | `f0e501cfbd89cf96816070a1042152948f5d96db4202190d0df8030ac37791ca` |
| Positive, selected master | 49,152 | 0 | `3b8eb3547107bd438261c69a6d524c75adf9ff65fdd52e508d0ebbba1ffa3b33` |
| Positive, linear master | 49,152 | 0 | `2fa0cb110776a37357fa9ccb0e676733d100dfc38aca2d82afa7d354599ca703` |
| Positive USM tone | 16,384 | 0 | `0bfd64fc07111dc583462da3b5a32be0532a892cd6f3055af12d0e33c507d513` |
| Positive USM noise gate | 16,384 | 0 | `ce0a37f660c1bb6ed8740765595f9eb1575179ee2a9b54372f1d8138db49fee7` |

Run `python3 -m research.direct_color_recovery`; optional `--binary` audits
the original DLL instruction regions. The retained machine-readable result is
[`direct_color_recovery_evidence.json`](direct_color_recovery_evidence.json).
The optional `--samples PATH` additionally rebuilds four selected public-source
graphs directly from their actual metadata, including the monochrome case.
All four complete tables equal the prior native fingerprints. The research
function `selected_curve_graph` composes generalized point curves and selected
channel endpoints while keeping its unresolved initialization boundary explicit.

## Recovered graph

The negative path is:

```
outer negative → CHighShadow wrapper(
  Gamma → master Gradations → global negative → channel negative
  → channel curve difference → Gray channel/mean correction
) → one-sided +64 rising-step limiter
```

The wrapper normalizes its input before invoking the child aggregate. Below
Shadow and at or above Highlight it returns the endpoint extrapolation without
invoking that aggregate. This distinction is visible in the positive master
curve: its sampled table maps zero to one, while values strictly below Shadow
must remain zero. Applying the master to an already clipped normalization
without the wrapper branch differs in 4,544 entries.

The modern source has Gamma 2.0, identity Gradations and Gray values, and
channel endpoints `(0,15680)` for all three channels. Its Histogram-off cell
continues to use the separately proven plain negative constructor.

The legacy source has Gamma 2.200000047683716, master points
`(0,0),(91,69),(187,189),(255,255)`, channel endpoints
`(256,14400),(2368,15488),(4288,15616)` and Gray values `(133,143,124)`.
The mean Gray output is 133. Global and channel negative shaping use the
already recovered native constants. Gradations 5 and 6 have the three-point
polygons `(0,0),(123,126),(255,255)` and `(0,0),(116,145),(255,255)`.
For these two channels the aggregate performs `clamp14(2*y - curve[y])`
before Gray correction. Treating these curves as ordinary composition gives
7,481 and 6,332 differing channel entries, respectively. Native aggregate
operations 1 and 2 at `0x70268210` explain this addition/subtraction behavior.

Positive film omits outer inversion and negative shaping. Its channel
endpoints are `(1472,15104),(1472,14400),(1600,13824)`. The selected master
points are `(0,0),(50,124),(206,189),(255,255)`; history index 9 selects the
linear master. These explain both complete captured positive table sets.

## Positive USM

`0x7036D590` uses the same piecewise quadratic tone construction previously
recovered for the negative amount-250 cell. The positive amount-50 cell
requires three additional details: the tone anchor is clamped to `[1000,10000]`,
the completed quadratic is stored to float32 before scaling/truncation, and
the table is not reversed. The invalid left branch returns -100. Replaying the
actual native constructor in Unicorn also exposed one incorrect sentinel in
the previous amount-250 implementation: index 16,383 must be -100, not 250.
The corrected native table hashes to
`3dc0fb8288fa368d20d12476fda206af6963356a0ce6efc3e6ae6fcb1faf90b4`.
The historical `54ce96e1...` hash describes the old implementation. This
correction cannot alter admitted images: the luma weights sum to 999, so the
largest possible lookup index is 16,366. Both positive-amount constructors now
share the recovered float32 store and invalid-left-branch semantics.

`0x7036D9A0` constructs the noise gate. NoiseLimit 3 gives threshold 192 and
the default transition width `max(192>>2,128)=128`. Therefore its complete
table is `clip((index-64)*255//128,0,255)`.

[`direct_usm_oracle.py`](direct_usm_oracle.py) executes the original constructor
and native SSE conversion helper instructions. Four tone cases and seven gate
threshold cases compare all **180,224 entries** exactly. This independently
confirms the positive capture and the corrected negative sentinel. See
[`direct_usm_native_evidence.json`](direct_usm_native_evidence.json). No new
public USM amount or threshold is admitted from this component experiment.

These instruction regions are bound to installer DLL SHA-256
`429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4`.
All six regions in the JSON evidence are byte-identical in the preserved
oracle prehook DLL (`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`).

## Gamma 0 is memory dependent

Gamma 0 selects exponent `1/(1-(2-Gamma)*0.8)=-1.6666666666666665`.
The native Gamma builder (`0x70266830`) does **not** saturate to RGB14.
It uses signed x87 `FISTP` then stores the low 16 bits. Fourteen nonfinite or
overflowing conversions produce integer-indefinite low words of zero; the
remaining wrapped values reach 65,533. Of the 16,384 component words, 14,146
are outside the valid 14-bit table domain.

After composing with outer negative inversion, **12,089 of 16,384 inputs**
address the next buffered child beyond its 16,384-word allocation.
`0x702661F0` performs that word lookup without a bounds check. The safe 4,295
inputs match all 12,885 corresponding captured RGB words when the final
rising-step limiter uses the preceding captured value. This conditions on
the earlier output and does not recover unsafe memory contents.

The independent [`probe_gamma_zero_memory.py`](probe_gamma_zero_memory.py)
executes the native aggregate and getter instructions in Unicorn. A memory
hook observes exactly 12,089 reads beyond the child allocation. Changing the
adjacent-memory fill from zero to 16,383 changes exactly those 12,089 outputs;
the 4,295 safe inputs stay unchanged. See
[`evidence/gamma_zero_memory.json`](evidence/gamma_zero_memory.json).
The frozen Gamma-0 table is historical research evidence, not a portable exact
constructor. Gamma 0 and missing-Gamma cells must fail exact-render admission.

## Source restoration and verification

The original public positive, negative and monochrome sources were restored
from the author's sample package; their complete hashes equal the historical
fixture hashes. The photographs remain outside the repository. Tests accept
their location through `FC_PUBLIC_SAMPLES`, retaining the old `/private/tmp`
location as the default.

The full direct suite with restored sources passed **104 tests**, with **62
skips** for missing historical controlled sources/native TIFFs. This includes
rotated-image checks for both positive master variants against their saved
native decoded-pixel hashes. Runtime generated-table fingerprints and tests
that prohibit capture decoding prevent regression to lookup replay.

The later source-restoration follow-up rebuilt seven controlled variants with
their exact pre-existing complete-file hashes. It enabled **53 previously
skipped tests**, all passing in 4.34 seconds; nine native-TIFF comparisons
remain unavailable. `restore_public_variants.py` records the source-only
recipe, and `public_variant_restoration.json` retains all hashes and test
outcomes. Tests locate these external variants through `FC_DIRECT_FIXTURES`.
Five added complete-image tests passed in 4.45 seconds against the existing
native decoded-RGB8 hashes for the controlled monochrome variants, checking
50,692,380 bytes per image. No expected hashes or native outputs were replaced.

This recovers these direct-color constructors. Automatic histogram/profile
initialization, arbitrary settings combinations and additional acquisitions
still require their own evidence before public admission changes. In
particular, the research graph's default Gray output is the truncating mean
from the direct native constructor. Application initialization may replace
those values or apply color-manager compensation; callers must provide
observed effective values for those cells. Its general Gamma and curve inputs
are a research model, not blanket native-equality claims.

The mosaic histogram builder now uses that same truncating Gray mean. The
targeted `(128, 127, 128)` regression requires 127 instead of rounded 128;
none of the existing admitted histogram cells changes its table fingerprint.
This follows the already recovered `0x702D4840` initializer and the retained
direct monochrome Gray-127 graph; it does not admit a new mosaic settings cell.

The final scope remains bounded: this work removes capture decoding from the
proven direct color/USM constructors and repairs the two numerical boundaries
above. Automatic histogram/manager initialization, arbitrary graph combinations,
and new acquisitions remain unproven. They require separate effective-state
and whole-image captures before any admission expansion.

## Offline graph composition audit

`direct_graph_audit.py` now compares the shared research graph against **33
settings cases with 25 distinct captured table SHA-256 values**. Repeated
histories and disabled-gate aliases are counted once in the distinct total:
1,228,800 distinct 16-bit words, or 1,622,016 words across all cases. This
includes all seven byte-identical restored source variants, the original
positive/negative/B&W sources, and the modern source and its proven gates.
The portable effective-field cases cover seven Gamma values, all five saved
histogram tables, Portra Gradations, FilmType 2, EnhancedShadow, and uniform
DotColor 25/230. Every full-table hash agrees with its existing native
reference; **there are no unexplained retained-table mismatches** in this set.
Gamma 0 is deliberately excluded because of the separately proved heap dependence.

Three research-only policy details now follow the retained differential
evidence in `C519_SETTINGS_BOUNDARY.md`: disabled Curves suppresses the
stored Portra master; disabled Histogram resets Gamma to 2.0 as well as
histogram endpoints/Gray; and uniform DotColor supplies the wrapper's output
endpoints. Histogram-off with nonidentity curves, nonuniform DotColor, and
Histogram-off/DotColor combinations remain rejected by this research helper.
No production admission or renderer was changed.

Seven negative controls distinguish the actual graph from plausible incorrect
rules. Keeping Gamma 2.2 after disabling Histogram differs in 44,382 entries;
keeping the disabled Portra master differs in 43,245; omitting DotColor differs
in 49,147; omitting EnhancedShadow differs in 48,062. Rounding the controlled
Gray mean upward differs in 37,509 entries, replacing the common Gray output
with per-channel identity differs in 26,056, and dropping the mixed channel
endpoints differs in 23,088.

The four retained typed captures for Gamma 1.8, 2.0, 2.2, and 2.4 were parsed
as data without loading a proprietary binary. All twelve captured Gray
curves have `(GrayIn, GrayOut) = (128,128)` and complete identity LUTs; all
twelve wrappers are neutral. Thus these captures show **no nonneutral manager
compensation**. The two version-4 artifacts also retain final tables: the
research graph matches all 98,304 words directly. Version-2 artifacts provide
component/state checks only, and are not counted as final-table comparisons.

The remaining manager problem is a missing-evidence boundary, not a residual
error observed in these tables. These sources provide their selected
effective anchors, and the typed captures exercise neutral manager state.
They cannot establish how arbitrary profiles derive or replace those values
during automatic initialization.

The report [`direct_graph_composition_evidence.json`](direct_graph_composition_evidence.json)
retains input metadata, immutable native fingerprints, source/capture hashes,
distinct-table counts, and all negative controls. It contains no photographs.
The **47 portable tests** replay these metadata snapshots without external
photos, TIFFs, DLLs, Wine, or an emulator:

```sh
python3 -m pytest -q test_direct_graph_recovery.py
python3 -m research.direct_graph_audit --samples /path/to/public-samples \
  --variants /path/to/public-variants --modern /path/to/Superia-base.fff \
  --oracle /path/to/flexcolor-oracle --output direct-graph-audit.json
```

When the Superia original is unavailable, explicitly replace
`--modern /path/to/Superia-base.fff` with `--saved-modern`. This keeps the
19 effective-field cases, rechecks the ten original or restored legacy
sources, and replays four saved sets of graph fields. Those four rows carry
`saved_source_sha256` and `saved_correction_sha256` for provenance. They do
not verify a photograph, its complete current settings, or an export. Passing
a missing file to `--modern` still fails. The full modern photo tests accept
`FC_SUPERIA_DIR` for the folder holding the 21 originals.

On December 27 the mixed audit matched all 33 previous tables, all seven
wrong-rule counts and all four typed graph records. Only ten source files
were available for this recheck.

## Independent legacy selection and full-image check

On December 27, [the full-image regression](../test_legacy_selected_pipeline.py)
read each original or restored IFD0 strip with tifffile and NumPy. All ten
headers describe one big-endian, uncompressed, interleaved, three-sample
RGB16 strip without a B4C3 tag. The monochrome payload begins at byte
200269, an odd offset. Read the offset from the directory.

The regression verifies each file against its recorded SHA-256 and uses
the selected C519 record to build the table and select Saturation, Lightness,
USM amount and gate, Mode 5 gray conversion and rotation. It shares the
arithmetic primitives with the renderer. It does not read the per-cell presets,
invoke the public adapter or use its streaming loop. It completes a separate
color pass in 113-row strips, then computes spatial output in 89-row strips
and applies rotation to the whole raster.

All ten results matched the saved decoded native hashes over **560,594,718
RGB8 component bytes**. Both positives also matched their separate
source-oriented hashes before a 270-degree clockwise rotation. A separate
run of the public CLI reopened each written TIFF and matched the same ten
output hashes. This checks two processing paths against one set of references.
The original native TIFF bytes for those comparisons were unavailable.

```sh
FC_PUBLIC_SAMPLES=/path/to/public-samples FC_DIRECT_FIXTURES=/path/to/public-variants \
  python3 -m pytest -q -rs test_legacy_selected_pipeline.py
```
