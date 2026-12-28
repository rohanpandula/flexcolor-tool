# Reverse-engineering completion ledger

Campaign started 2026-09-21. **The reconstruction remains incomplete.** This
ledger separates recovered algorithms, native evidence, public admission
and remaining work.

## Automatic choices

[Auto Levels](AUTO_LEVELS.md) documents two crop measurements, the distinct
scanner capture calculation, a two-class film detector and the negative Gray
manager bypass. Three color files agreed on class under one input hypothesis.
The 39 historical records lack explicit Auto labels. No new exact render cell
was admitted. Camera and transmission estimates are experimental previews.

## Verified advances in this campaign

| Area | Result | Evidence |
| --- | --- | --- |
| Direct color | All four formerly captured modern/legacy/positive LUT families now generated; 196,608 words equal | `DIRECT_COLOR_RECOVERY.md`, `direct_color_recovery_evidence.json` |
| Selected graph composition | 33 settings cases match 25 distinct three-channel native table hashes: 1,228,800 entries across distinct tables; seven negative controls distinguish incorrect rules | `direct_graph_composition_evidence.json`, `test_direct_graph_recovery.py`; overlaps earlier constructor rows rather than adding independent domains |
| Retained typed graphs | Four captures have neutral Gray 128→128 and identity Gray LUTs; two complete final tails match all 98,304 words | Same graph report; no nonneutral manager compensation is established |
| Direct sharpening | Four tone and seven noise-gate cases equal all 180,224 native words; amount-250 endpoint corrected from 250 to -100 | `DIRECT_COLOR_RECOVERY.md`, `direct_usm_native_evidence.json`; changed endpoint is above the largest admitted luma index |
| Profile point curves | Native anchored 2–10-point builder recovered; 196,608 words equal across 12 cases | `COLOR_PROFILE_RECOVERY.md`, `curve_point_native_evidence.json` |
| Shadow/highlight wrapper | Native input/output scaling, endpoint bypass, and all nine extrapolation-mode pairs recovered; 229,376 words equal across 14 cases | Same curve evidence; component proof does not admit arbitrary selected graphs |
| FilmCurve 1/3 | Retained historical source containers render at 0/2,880 RGB8 differences each; raw tables equal in full | `curve_13_native/` and `test_curve_recovery.py` |
| Historical Gamma/Mode cells | Original-source CLI reproduces Gamma 1.8/2.4 Mode 1 and Gamma 2.2 Mode 0 at 0/2,880 RGB8 differences each | `historical_gamma_native/`, `test_historical_fallback_cells.py`; exact SHORT/284 plain cells and explicitly disabled Leica calibration only |
| Historical geometry | 250×130 and 482×26 exports equal all 97,500 and 37,596 RGB8 components; low-variance counterexamples reject scratch dependence | `curve_geometry_native/`, `test_curve_geometry_recovery.py`; strict captured SHORT/284 source containers only |
| Calibration | Explicit captured state replays 2,880 correction words and both retained full RGB8 exports (0/2,880 differences each); fallback differs by 1,136 and 1,020 RGB8 components | `CALIBRATION_PROVENANCE.md`, `verify_calibration_provenance.py`; no automatic state selection |
| Leica XML grid | Retained XML bounds and all 18,690 FlashStd grid doubles equal the captured state exactly | `CALIBRATION_PROVENANCE.md`, `verify_calibration_provenance.py` and the December single-state result below |
| Calibrated RGB16 fixture | Preserved 40×32 export matches all 3,840 words with explicit captured calibration, aligned noise, and existing LUT/packing rules; unaligned control differs in 886 words | `curve_geometry_inventory.json`, `curve_rgb16_native/`; no automatic calibration/pointer selection or public RGB16 admission |
| Scoped geometry corpus | Five saved source/native-TIFF pairs exhausted: two exact admitted RGB8 exports, two scratch rejections, one research-only RGB16 proof | `curve_geometry_inventory.py`; no additional RGB8 geometry admitted |
| Retained capture corpus | 28 native-export manifests classified: five exact public RGB8, four public fallback mismatches, one rejected calibrated Gamma 2.0/Mode 0, two separate RGB16, two wrong-geometry, and 14 failed/incomplete | `RETAINED_CAPTURE_INVENTORY.md`, `retained_capture_inventory.json`; no unreviewed successful full export in this scope |
| Raw metadata | Unmodeled native calibration/source selectors rejected at both output boundaries | `test_scanner_metadata_boundary.py` |
| Scratch memory | All-uint16 invariance guard prevents native heap-dependent noise output being called exact | `ORACLE_CAMPAIGN.md`, `evidence/noise_scratch_invariance_v1/` |
| Gamma 0 | Native unchecked child lookup confirmed by instruction emulation; support revoked | `probe_gamma_zero_memory.py`, `evidence/gamma_zero_memory.json` |
| Corpus | Three original public legacy scans and seven controlled-source variants restored with exactly matching historical SHA-256s | `public_sample_sources.json`, `public_variant_restoration.json`; files kept outside repository |
| Support inventory | Runtime-derived candidate geometry/curve/direct-cell JSON | `python3 -m research.support_boundary` |
| Format documentation | Replaced the unsupported universal LogLuv claim with tag-selected codec and pinned scanner RGB16/B4C3 scope | `docs/FLEXCOLOR_FORMAT.md` §6; generic LogLuv remains validated only by synthetic fixtures |

## Calibration follow-up, 2026-12-27

[The matrix reconstruction](CALIBRATION_PROVENANCE.md) predicts 4892 K
from the explicitly selected Leica XML and 5454 K for the identity control.
It reproduces all nine intermediate and final doubles. Of 28 installed
lookup tables only the two identical Leica Flash grids match. From
the original FFFs, the XML-derived correction matches five saved RGB8 and
three RGB16 exports, four distinct outputs in total. This includes both 40×24
RGB16 containers. The 40×32 unaligned control still differs in 886 words.
A single calibrated state cannot establish how the temperature or profile is
chosen. No public calibration or new output format was admitted.

## Selected inversion and source checks, 2026-12-27

The [selected pipeline report](SELECTED_PIPELINE.md) tracks 86 distinct
FFF digests across two offline checks, including radius 10. They vary
settings on the same 40×24 active mosaic, giving 25 distinct RGB8 outputs.
On 79 inputs the public RGB8 path matches the recorded output. The other
seven remain rejected. A separate experiment matched those seven from the
original mosaics through all three stages and the final native rasters. Each
has an admitted control with a single changed setting and a verified file
digest. The report identifies stored TIFFs, raw raster bytes and hash-only
comparisons separately.

The 33 earlier graph cases and all seven negative controls reproduced.
Ten legacy FFFs were byte-verified. Four Superia graph cases used saved
fields because the original sources were unavailable. The four typed graphs
remain neutral at the Gray manager. The stored Portra endpoints must survive
both RemoveCast flags being false. Broadcasting both extrema changed 535
of 2,880 native RGB16 components. The missing observation is the automatic
calculation with no stored endpoints.

The production path computes the isolated EV and white-balance multipliers
and checks them against independent recorded values. All 65,536 codes at
all four Bayer phases passed for each of eight active combinations. The
four isolated contrast and brightness curves match 196,608 final table
entries in total. A scalar recurrence verifies the shared vectorized slope
limit. See [the settings ledger](C519_SETTINGS_BOUNDARY.md).

Both the public CLI and an independent TIFF read with a two-pass
[settings-driven calculation](../test_legacy_selected_pipeline.py) matched
the ten legacy decoded native hashes, 560,594,718 RGB8 component bytes per
pass. Both positives matched their source-oriented and rotated hashes. No
new direct-RGB family, arbitrary profile, geometry or output mode was admitted.
Both output boundaries now reject unsupported IFD0 Orientation and Boolean
selectors. Selected mosaic descriptions are unverified. Legacy direct
records pin the full description and exact history index. The 29 Superia
configurations still rely on their ImageCorrection and acquisition
fingerprints. No full modern description or history check was inferred
from the missing originals.

## Remaining work and completion conditions

| Area | What is still missing | Evidence needed to close it |
| --- | --- | --- |
| Automatic histogram/base selection | Identify the prescan raster, preprocessing, initial setup and any separate base calculation. Verify measured endpoints and sharing on labeled Auto examples | Native selected-settings graph and full tables while varying one control, then interacting controls |
| General profile graph | Automatic selection of effective fields beyond the verified stored settings, arbitrary profiles and combined controls | Additional selected-state and end-to-end evidence, including nonneutral manager state |
| Input profiles/calibration | Verify interpolation on a second distinct calibrated state, automatic metadata-to-profile and temperature resolution, calibrated scalar path, and other scanner ICC transforms | Captured state and source/output pairs for each actual calibration branch |
| Raw controls | General EV and temperature/tint gains, color-noise radii, dust and other active processing | Native constructor sweeps plus adversarial input planes and whole-image controls |
| Geometry | Arbitrary dimensions, tiling/callback boundaries, phase, halos and native address effects | Component proofs and zero-difference full native exports; retain memory-invariance guards |
| Direct-RGB admission | Arbitrary acquisition/layout/settings beyond 39 complete fingerprints | Demonstrated controlling native rules and new complete exports; do not drop identity/history/envelope guards to claim progress |
| Formats | All TIFF/private-tag encodings, history variants, embedded metadata and alternate camera sources | Real source corpus and native parser/selection traces; current parsing is a documented subset |
| Output | General rendered RGB16 beyond the retained 40×24 and 40×32 checks, CMYK/gray/ICC conversion, orientation and serialization semantics | Native output-domain comparisons; existing `--bits 16` exports source data, not a rendered positive |
| Hardware/device stack | Complete scanner commands, mode pages, acquisition/calibration workflows and firmware behavior | SCSI transaction traces or deterministic firmware emulation with known hardware state; names and strings alone are not implementations |
| Evidence retention | Restore/rebuild remaining lost native TIFF/stage artifacts and historical source variants | Hash-verified original fixtures or fresh native captures; skipped tests are not passing coverage |

Gamma 0 and the exposed scratch word are native memory-dependent behavior,
not smooth image-processing formulas waiting to be guessed. Full reconstruction
would require the surrounding native memory state. Exact standalone rendering
therefore rejects affected cases unless independence is proved.

## Native environment and operational constraints

The permanent evidence root is `/Users/rohan/Projects/scanners/flexcolor-oracle`.
The original checkout at `/Users/rohan/Projects/scanners/flexcolor-tool` contains
earlier uncommitted user research and is being read without modification.
The macOS Wine executable cannot run on the current host without Intel
translation. A separate named x86 Linux VM reached Wine prefix initialization,
but no native FlexColor application or fresh whole-application capture was
launched there. Two oracle-agent turns were stopped by platform safety
screening: native-environment work and a later read-only boundary audit. The
screened tasks were not resumed; the boundary audit produced no report.
The capture wrapper restores DLL and input state even on failure.

The pristine installer DLL is `429d3992…2e4`; the historical oracle prehook
baseline is `f6f22655…c17` and includes compatibility patches. New standalone
constructor emulation uses original instructions and records binary/region
hashes. Runtime Python does not depend on those proprietary DLLs.

## Verification record

### December 27

At `ec74fe2692020bd0e8d63c0f8acedfd2526b63e3` the suite reported
**980 passed, 52 skipped, 2 subtests passed** on each of Python 3.14.11 and 3.15.3 with the
environment in [the handoff](../HANDOFF.md). Those runs took
432.89 and 433.43 seconds respectively. On Python 3.14.11, the earlier
commit `9ab0d6f` with the same inputs produced 910 passed, 52 skipped and
two passing subtests. The December skips comprise 38 Superia tests, nine
missing native TIFF comparisons and five camera-input tests. A read-only
search found no matching originals in the available locations. Identically
named camera files with different hashes were excluded.

| Python | NumPy | Pillow | tifffile | Verification |
| --- | --- | --- | --- | --- |
| 3.10.19 and 3.11.18 | 1.26.4 | 11.3.0 | 2024.9.20 | Focused |
| 3.12.12 | 2.5.5 | 13.0.0 | 2026.12.12 | Focused |
| 3.13.18 | 2.2.6 | 11.3.0 | 2025.6.11 | Focused |
| 3.14.11 | 2.4.0 | 12.0.0 | 2026.5.2 | Full |
| 3.15.3 | 2.5.5 | 13.0.0 | 2026.12.12 | Full and focused |

Each focused run passed 219 tests with deprecation warnings treated as
errors. All six environments produced the same calibration report, including
the 28 installed lookup tables. In both RGB8 CLI paths Pillow now infers RGB
from the three-channel byte array. The earlier explicit mode raised a
deprecation warning on 11.3.0.

The first complete run on 3.15 had 12 failures. All 12 reproduced in the
DNG tests. The new TIFF writer added ExtraSamples to three-channel fixtures.
The 2024 writer also required flat rational pairs. Explicit fixture metadata
fixed the writer differences. The camera reader still rejects ExtraSamples.
All six environments read all 24 generated files (contiguous and planar,
with and without previews) with identical pixel hashes. Each rejected the
two original mislabeled files. The 144 synthetic preview exports also
matched a per-channel calculation using the common C519 tables. The CLI
identified them as uncalibrated. The 61 DNG and linear TIFF checks passed
in each environment. The test requiring a real Sony DNG remains skipped.

All 13 offline evidence verifiers passed. The calibration and five-pair
geometry inventories reproduced. The capture census retains the same 28
classifications. Its additional decoded-hash references point to new
evidence reports. A wheel installed in a temporary directory outside the
checkout on Python 3.10.19 matched the seven admitted native RGB8 TIFFs
with zero differences over 149,496 components. Both low-variance cases
rejected without creating an output in the source run. The installed CLI
also preserved existing RGB8 and X5 files on rejection, then succeeded on
retry with an admitted input. The installed command reproduced the saved
full-resolution color-negative RGB8 hash. The installed command on 3.15
also matched 79 synthetic inputs across 25 distinct RGB8 outputs and
preserved prior output files for all seven unsupported inputs. The repository preflight has no
automatic test discovery for root-level pytest files. Pytest ran separately.

### September 23

Integrated run on September 23 with restored public sources and variants,
installed ICC profiles, and the historical Gamma/Mode admission:
**948 passed, 14 skipped, 2 subtests passed in 185.22 seconds**. The skips are
five unavailable camera-input cases and nine missing native-TIFF comparisons;
none are counted as passing coverage.

The nine native-TIFF comparisons require these exact files relative to
`FC_DIRECT_FIXTURES` (default `/private/tmp`). All nine corresponding source
FFFs are restored. A read-only SHA-256 scan of the 38 distinct TIFF files in
the oracle, original project, installer tree, and `/private/tmp` found none of
the pinned TIFF hashes; the restored public-variants directory and this
worktree contain no TIFFs. Four cases also require a second file beside the
listed reference, with the **same** pinned SHA-256: `gray127-hooked-native.tif`,
`gray2-hooked-native.tif`, `highlight15104-hooked-native.tif`, and
`mixed-anchors-hooked-native.tif`, respectively. No native TIFF was generated
from the Python renderer to satisfy these comparisons.

| Case | Required TIFF path | SHA-256 |
| --- | --- | --- |
| Positive | `public-3f-positive-usm-state-v2/native.tif` | `32830a50ae7024b4a629bd994e140e18e761a348b9768fc871c7d88b93877168` |
| Positive linear master | `public-3f-positive-history-index9/native.tif` | `706feb57488f87d12d63c60ea419f01f3b052e4c76c76c0ab13be41594185b82` |
| B&W original | `public-3f-bw-gray-boundary-v2/native-original.tif` | `8b77a7c16da3d1132dd26743215040d89407894c1163980004599b835e5dd2a9` |
| B&W USM | `public-3f-bw-history-index18-v2/native.tif` | `97e43a60b9f8642ecb661f9b353377cbe3d853917b8223d9234a2ace05276d94` |
| B&W Shadow-0 | `public-3f-bw-shadow-boundary-v1/shadow0-reference-native.tif` | `351883c0158b8b214720d3fff5db1bf2d5b65eae22f3c62c5b68f1c2472ca43e` |
| B&W Gray R127 | `public-3f-c519-next-gray127-v1/gray127-reference-native.tif` | `6989793d3867eb072848004471f4ea252767918657f752b0d49b6b54628549b1` |
| B&W Gray G127 | `public-3f-c519-next-gray2-127-v1/gray2-reference-native.tif` | `22b888f84821f3f9aad1c2d6d6bb7a39c8a795e8f1a0ae5f9066f46a557ccad2` |
| B&W Highlight R15104 | `public-3f-c519-next-highlight15104-v1/highlight15104-reference-native.tif` | `b56009e10656c90fdf7e188939007da0848013e91722b3098cddf7e8c383d3cf` |
| B&W mixed anchors | `public-3f-c519-mixed-anchors-v1/mixed-anchors-reference-native.tif` | `5e348580bd1074d785fd026db849ec47e18401386fb5617f0f24026340e3145c` |

```sh
FC_PUBLIC_SAMPLES=/Users/rohan/Projects/scanners/flexcolor-oracle/public-samples \
FC_DIRECT_FIXTURES=/Users/rohan/Projects/scanners/flexcolor-oracle/public-variants \
FLEXCOLOR_ICC_DIR=/Users/rohan/Projects/scanners/hasselblad_fc4891/RE \
FLEXCOLOR_RE=/Users/rohan/Projects/scanners/hasselblad_fc4891/RE \
  python3 -m pytest -q --full -rs
```

### September 21 historical baseline

The earlier integrated run included restored public sources.
**823 passed, 78 skipped, 2 subtests passed in 185.81 seconds**.

```sh
FC_PUBLIC_SAMPLES=/Users/rohan/Projects/scanners/flexcolor-oracle/public-samples \
  python3 -m pytest -q -rs
```

The full run's 78 skips were 11 ICC-profile tests not found by the default
lookup, 5 optional camera-input fixture tests, and 62 missing controlled
direct-scanner source/native-evidence tests. Supplemental runs with the
available installed profiles passed **11 ICC application tests in 0.07 seconds**
and **1 Day-5 ICC parser test in 0.06 seconds**:

```sh
FLEXCOLOR_ICC_DIR=/Users/rohan/Projects/scanners/hasselblad_fc4891/RE \
  python3 -m pytest -q -rs test_iccapply.py
FLEXCOLOR_RE=/Users/rohan/Projects/scanners/hasselblad_fc4891/RE \
  python3 -m pytest -q -rs test_day5.py::test_icc
```

These supplemental checks do not rewrite the full-run total. The 11 skipped
ICC cases are now covered. The seven pinned camera files were not found under
`/Users/rohan/Projects/scanners` or `/Users/rohan/Downloads`, including hidden
and ignored files: `DSC00448.ARW`, `DSC00449.ARW`, `DSC00450.ARW`,
`GFX-RGB-002.raf`, `GFX-RGB-003.raf`, `GFX-RGB-004.raf`, and
`Roll001_Frame001.dng`. Their five regression cases remain unavailable.
No unexecuted case is counted as passing coverage.

Seven historical direct-scanner variants were subsequently rebuilt from the
original public sources. Every complete file matches its existing pinned
SHA-256; no native output was generated. **53 previously skipped source-only
tests passed in 4.34 seconds**, including the existing B&W sharpening output
hash and block-invariance checks. The exact nodeids and outcomes are retained
in `public_variant_restoration.json`. No previously passing tests or full suite
were rerun for this supplemental check.

Five new complete-image regressions then passed in **4.45 seconds**, comparing
all 50,692,380 RGB8 bytes per image against the existing native decoded-pixel
hashes for Shadow-0, Gray-R127, Gray-G127, Highlight-R15104, and mixed-anchor
monochrome variants. Each source also matches its existing complete-file hash.
Their outcomes are separately recorded under
`supplemental_full_output_verification` in the restoration report; expected
hashes were not changed and native TIFF files were not generated.

```sh
python3 -m research.restore_public_variants \
  /Users/rohan/Projects/scanners/flexcolor-oracle/public-samples \
  /Users/rohan/Projects/scanners/flexcolor-oracle/public-variants
```

The tests used `FC_PUBLIC_SAMPLES` for the original public-source directory
and `FC_DIRECT_FIXTURES` for the reconstructed variants directory. The latter
defaults to the historical `/private/tmp` location. Source files remain
external. Fourteen cases were unavailable at the end of the September
campaign, comprising nine native TIFF comparisons and five camera-input
cases. The 12 ICC, 53 restored-source and five full-image-hash passes were
recorded separately from the September 21 run. The restoration script and
test-path changes passed Ruff and `git diff --check`.

Before this campaign: **764 passed, 94 skipped, 2 subtests passed**, rerun on
September 21 in 154.49 seconds. The focused curve/geometry/noise suite passed
57 tests. All **13 retained offline evidence `verify.py` scripts passed**;
these are separate from pytest and do not require native FlexColor execution.
The 27 changed/new Python files have no new Ruff findings; four pre-existing
findings in the two legacy hook/runner research scripts remain. `git diff
--check` passed. Preserve failures and negative controls; do not re-label old
captures as newly executed native sessions.

### September research-only continuation checks

The offline graph audit passed all 33 saved settings cases and four typed
capture checks. `python3 -m pytest -q test_direct_graph_recovery.py` passed
**45 portable tests in 1.40 seconds**, including seven numerical negative
controls and rejection of unproven combinations. The geometry inventory passed
both existing RGB8 comparisons, preserved both scratch rejections, and exactly
matched the explicitly initialized 40×32 calibrated RGB16 export. Reproduction:

```sh
python3 -m research.direct_graph_audit \
  --samples /Users/rohan/Projects/scanners/flexcolor-oracle/public-samples \
  --variants /Users/rohan/Projects/scanners/flexcolor-oracle/public-variants \
  --modern /Users/rohan/Downloads/20200606-01-01-Superia800/20200606-01-01-05-Superia800-base-2000PPI.fff \
  --oracle /Users/rohan/Projects/scanners/flexcolor-oracle \
  --output direct-graph-audit.json
python3 -m research.curve_geometry_inventory \
  /Users/rohan/Projects/scanners/flexcolor-oracle \
  /Users/rohan/Projects/scanners/flexcolor-tool --output geometry-inventory.json
```

Report counts, table hashes, typed-graph outcomes, and all four compressed
RGB16 evidence payload hashes were checked independently. Scoped Ruff and
`git diff --check` passed. This continuation changes research helpers, tests,
evidence, and documentation only; production code and admission are unchanged.
The full production suite was not repeated, and its recorded totals above
are unchanged. No DLL or native application was loaded by these offline checks.
