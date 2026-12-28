# Test workflow

Use `python3 -m pytest -q` during development and `python3 -m pytest -q --full -rs`
before merging. The [verification guide](README.md#verification-and-evidence)
lists the focused commands and missing reference files.

Install the `test` extra to run the default suite with up to eight local
workers. Use `-n 2` to reduce CPU use or `-n 0` for a serial run. On a
12-core Mac with local reference files and Python 3.14.11, the median of
three default runs fell from 42.54 seconds at `a22c6a1` to 12.00 seconds.
The same 1,244 cases exercised the same 12,662 lines and 3,521 branches
in `flexcolor` and `research`. The full suite stays serial by default.

The December 28 consolidation reduced the suite from 1,627 cases at `acd0282`
to 1,353. The default selects 1,244. All 109 slow cases kept their IDs and
parameters. With the available local references, the full suite passed 1,301
cases and two subtests. The same 52 cases still need external files.

Both runs retained every previously exercised line and branch in `flexcolor`
and `research`. Checking the saved table inputs against the component catalog
added 26 lines and four branches of coverage. The scanner validation tests
preserved all 308 distinct combinations of geometry, typed settings and
outcome observed in the previous default CLI tests.

# Display and exposure checkpoint

**Judge the tagged copy before changing exposure.** Branch `codex/flexcolor-independent-check` follows `88f8eda`. In the private matching package use `./fresh-open --set 81 --scan-crop --srgb --rotate 180 --out check.png`. [Display check](research/DISPLAY_CHECK.md) covers the unchanged meter, the four reported stages, and the comparison with stored previews. Omit `--srgb` to retain the prior output.

The 949 preview control reproduced every component. On the 848 negative the display test cut mean component error from 10.55 to 2.88 with the saved Gray. Sony 81 rose from 63.89 to 77.52, while Sony 38 stayed near black. The display test uses sRGB without sharpening. Native color-managed export, the live preview and physical X5 calibration remain open. Seek a measured X5 target first, or compare representative same-film frames and reserve independent checks.

# Fresh negative checkpoint

**Keep the encoded orange base intact and test automatic border metering with the original negative preset.** Branch `codex/flexcolor-fresh-open` follows `cd6b82e`. [Fresh scan and history](research/FRESH_OPEN.md) explains the two Auto gates and [automatic crop](research/scan_crop.py). The private `flexcolor-fresh-open-<short commit>` package includes a side-by-side PDF and `./fresh-open --set 81 --scan-crop --out preview.png`. The image remains intact. Omit the crop option to return to the earlier meter.

The last gate matched all 240 tested words. The crop replay matched 40 trims, 40 physical coordinates and all ten resulting meters on prepared inputs. Sony 81 moved from 45.165 to 63.892. Sony 38 stayed at 2.430. Settings, light response and the live X5 raster remain unverified. Next priority is an original model 15 scan with independent color and density measurements. Keep stored histories, fresh Auto and fitted prints distinct.

# Raw input checkpoint

**Keep standard Auto separate from the previous fitted print.** The new branch `codex/flexcolor-raw-response` follows `82bdb64`. See [raw exposure and untouched Auto](research/RAW_AUTO.md) and the private `flexcolor-raw-response-<short commit>` package. Run `./raw-auto --set 43 --bounds` there. It estimates Sony transmission from the matching light and flat ARWs or uses a held-out Fuji roll reference. Eight independent raw exports replayed all 360,734,034 RGB8 components in the local graph. The Sony reference changes the result but does not recover the earlier bright midtones. Standard Auto can also be dark on a genuine scanner negative.

Actual X5 validation, the true light response and a usable Fuji open-gate reference remain unresolved. Without a measured scanner target, avoid treating a preferred print as proof of raw equivalence. The original preset, original scans and previous print commands are unchanged.

# Exposure and midtone checkpoint

**For a borderless negative try `--auto-balance` first.** On branch `codex/flexcolor-no-edges` after `588a991`, see [the print and exposure tests](research/EDGE_FREE_PRINT.md). The local package `flexcolor-no-edges-<short commit>` also provides `--set N --fit-print` on three named groups. This retains scanner Auto levels and Gray while fitting a custom Gamma and RGB curves. Existing defaults and original scans remain available.

A held-out roll reference agreed with 84 candidate edge readings to a median 0.0097 stop. The picture-only and fitted methods worked on 86 physically cropped test images and declined two near-blanks. Eight fitted recipes replayed pixel for pixel locally. The standard negative curves and near-clear film signal explain much of the darkness. The next independent check is an existing model 15 scan of a measured target across densities. Exact X5 transfer, scene intent and native color-managed export remain open. Avoid treating these custom print choices as factory Auto.

# Film exposure checkpoint

**Use the optional film meter when a negative includes clear film.** On branch `codex/flexcolor-film-meter` after `5f78e95`, see [metering and optical comparisons](research/FILM_METER.md). Film uses the 17,406 white scaling branch after the 15,000 calibration target. Camera exposure normalization and scanner Auto remain separate.

The new `--film-meter` checks per-light strips and uses matching spatial gains on the two named Sony rolls. It labels single-edge estimates and fallback. An archive pass found 191 candidates among 222 eligible images. In eight renders the standard preset still left some Sony frames dark. Keep the original defaults. Kodak DAA remains the best of the three tested curves on the shared chart. The two LINEX plots do not resolve the exact lamp. A measured X5 response or a model 15 target 3F with its own reference would let us test the physical transfer directly.

# Acquisition checkpoint

**Keep the prior three-light default.** On branch `codex/flexcolor-acquisition` after `accbb21`, see the [X5 acquisition report](research/X5_ACQUISITION.md) and the private `flexcolor-acquisition-<short commit>` package. The original firmware calibration calculation matched 400 synthetic sequences and the tested row arithmetic matched 18 synthetic components. The scanner measures a calibration line. Its integration time cannot be read off the picture.

The optional `--kli-8023` experiment uses a candidate sensor, fitted illumination, a modeled offset and a 949 base. The new `--codes-out` writes estimated RGB14 samples before Auto, including on flat targets. Eight camera examples round-tripped and repeated their Auto decisions. The CCD variant, actual white and dark lines, X5 spectral response and final 3F storage path remain unresolved. Do not promote this model from an ICC fit alone. The best next check is an authenticated existing model 15 scan of an independently measured target across densities.

# Scanner Auto checkpoint

**Use the selected negative setup and meter the scanner preview when reproducing
a fresh Auto click.** Branch `codex/flexcolor-auto-decisions` follows `54d42e2`.
[How Auto works](research/SCANNER_AUTO_ROUTE.md) gives the calculation,
assumptions, controls, limits and commands.

- The [offline comparison](research/verify_auto.json) reproduced crop, black
  and white points, display precision and retained Gray for 39 settings from
  four 3Fs, using original 4.8.9.1 arithmetic on supplied pixels. Three
  controlled scenes across 90 setups and 256 further tests agreed. The
  selected gray adjustment survives Auto. Reset and the picker are separate.
- Use `python3 -m research.scanner_auto` on a supported scanner 3F. A saved
  recipe is not necessarily an Auto result. For the original edits keep using
  the exact renderer on supported files.
- `research.rgb_preview --scanner-auto` is optional. The private package
  `flexcolor-decisions-<short commit>` has two launchers, four comparison
  sheets and results from eight real three-light sets. The old default is
  unchanged. In particular, the standard setup can make a dark scene darker.
- For a physical X5 match we still need information about the scanner
  signal across densities, the active setup and crop. The strongest next
  independent check of the UI is a preserved negative before and after Auto
  with the same crop and original scanner preview. Neither test requires
  duplicating the user's camera photographs.

# Measured transparency reference checkpoint

**Keep the three-light preview default.** On branch
`codex/flexcolor-target-response` following `8187478`, the
[4062 report](research/HCT_4062.md) identifies the measured 4×5 Velvia
reference behind the shared X5/949 ICC. The 528 Lab/XYZ rows reproduce
exactly after conversion. Holding out the entire 63-patch near-neutral strip
gave 0.65 levels RMS in profile RGB. The original X5 raw plane remains missing.

- `--rvp` tries an alternative scanner model inferred from 2,301 spectra.
  It improved the spectral fit to the slide profile but increased the error
  on the only checked 949 negative base. `--tone-profile FILE` borrows a
  color negative recipe with fresh levels. The exact FFF renderer is unchanged.
- The private `flexcolor-target-<short commit>` package contains the launcher,
  source, verification record, references and matched comparisons on eight
  Sony and Fuji captures. Changing the model moved signed mean midtone
  brightness within −0.19 to +1.17 levels. Two low-key frames stayed dark.
- The next useful evidence is a preserved X5 3F scan of a chart with matching
  measurements, followed separately by a known-crop negative Auto example.
  The profile characterizes slide colors. It cannot identify the raw exposure
  or select a negative's gray adjustment by itself.

# FlexColor response checkpoint

**Use the new three-light preview only for separate R, G and B RAWs.**
Branch `codex/flexcolor-rgb-response` follows `8fc31ed`. See
[the calibration, evidence and commands](research/RGB_RESPONSE.md).
The single-shot Sony workflow, paired-calibration requirements and exact
FFF renderer have unchanged defaults.

- Re-read 245 groups and checked 735 distinct exposure measurements.
  The fit retains 187 Sony and 36 Fuji groups. Median off-channel errors on
  withheld days or roll blocks were 0.320 and 0.545 percentage points.
  See [profiles](research/rgb_group_fit.json) and
  [masked-channel tests](research/rgb_tile_check.json).
- The [shared ICC and 949 check](research/shared_response.json) establishes
  a plausible square-root estimate. Its gains transfer one Superia film base
  to other stocks by assumption. The X5 hardware and FlexColor's automatic
  choices remain unverified. An archived X5 target with measured spectra
  across densities would test this without a paired camera scan.
- The private launcher, capture index and preview examples are outside Git.
  Use the local package named `flexcolor-response-<short commit>`.
  No scanner calibration is needed at runtime. The preview requires a film
  assumption and protects existing files.

# FlexColor reverse-engineering handoff, 2026-12-27
## RGB archive and midtones without paired scans

**Use the chart command as before, or add `--linked` to test the transmission
color at the chart midpoint.** The new option estimates the target from each
frame. It is slower and still a preview. Engine `54fc556679bb6b0ba39c2d53945165d0e681aecb`
on `codex/flexcolor-rgb-verification` follows `902e0dc`. The local package is
`flexcolor-rgb-54fc556`. The earlier two commands remain unchanged. See the
[checks and reproduction steps](research/RGB_VERIFICATION.md).

- Metered the two projections separately. Kept the transmission levels and
  Gray inputs while applying only the chart target. On one portrait the
  target rose from 85 to 109 and average absolute midtone brightness
  difference from the chart fell from 24.90 to 3.95 out of 255. Five
  full-resolution checks improved. The 37-frame test used reduced metering
  and needed a same-roll edge reference for six and manual borders for two.
- Archive checks use separate Sony and Fuji fits, independent captured
  fields, rejected clipped examples and one original hash-verified Sony
  triplet. The full inventory, split files, field paths and photo examples
  stay in the local package outside Git. Do not apply the three-band matrices
  to Skier white-light captures.
- The scanner ID in the Superia record maps to 949 and the public scans to
  848 under the available third-party mapping. No independently verified
  X5 original with measured spectral references was found. The ideal next
  evidence is an archived X5 transmission target with its own measurements.
  The exact scanner adapter is unchanged.
- The full suite ran with 1,414 passes, 52 skips and two passing subtests.
  A follow-up focused run passed eight checks including two additional
  real-field analysis tests with synthetic inputs. The host preflight passed.
  The package was tested on a reopened 60 MP output and repeat rendering.

## Spectral evidence without new scans

**Use the chart preview first. Keep the transmission trial experimental.**
Engine `62d744e94b5188b1edff0e0fdf2719b062bede1f` is on
`codex/flexcolor-spectral-evidence` following `7bd2bac`. The local
`flexcolor-spectra-62d744e` package includes `./sony-spectral`,
`./sony-spectral --trial` and the previous `./sony-density`. See the
[measurements and reproducible commands](research/SPECTRAL_EVIDENCE.md).

- Wētā A7R IV is a proxy for the A7CR. It improved the three-band
  comparison and worsened red/green on the actual film edge. The Skier
  plot agrees with all 37 associated light settings within 0.68% of peak
  RMS. Neither the physical unit nor stock was independently identified.
- The opt-in X5 chart estimate reduced RMS on 108 internal test colors from
  0.788 to 0.474 out of 255. No decreases on the 528 fixed XYZ rays.
  This guarantee stops at that stage. The density limits and automatic
  midtones have no such guarantee.
- Reconstructed a possible effective response using measured Velvia
  transmissions. One existing Superia base allowed an exploratory encoding
  check. A common 2.2 root and gain fitted to red left green 1.58% and
  blue 0.47% low. The same frame informed the choice of power. No validation
  of negative image colors or generalization across film stocks.
- The packaged 60 MP chart, trial and previous frame 070 TIFFs matched their
  respective controls byte for byte. The chart result changed by 0.71 and
  the trial by 18.69 levels on average from the previous preview. Verified
  a 180° rotation on 047 and explicit border selection on 062. Existing
  output and conflicting options were refused. Original ARWs, scans,
  proprietary profiles, raw spectral reference files and image examples
  remain outside Git.

The final pytest run recorded 1407 passed, 53 skipped, 2 subtests passed.
The skipped checks require external camera files or the original Superia corpus.
The preflight gate passed. Pytest ran separately.

The next decisive check would use an existing X5/949 transmission target
FFF with its own reference data, independent of this film base. No new
scan or matching Sony photograph was required for the estimates above.

## Independent camera, copy light and X5 estimates

**Keep the Sony density workflow experimental.** Engine
`9f746083fb07dc9bc327ff661d9a57464d1c8b79` on
`codex/flexcolor-independent-gates` follows `454b340`. The accompanying
documentation commit adds this checkpoint. The local package is
`flexcolor-station-9f74608`. Use `./sony-density` for the UltraMax / Skier
assumption or `./sony-x5` for the preceding DCP approach.
[Reproduction guide and boundaries](research/INDEPENDENT_STATION.md)

- Independent Sony observations include two Lento reference arrays and
  three verified public red, green and blue exposures. The latter fit
  relative channel response on one half of a frame. Recovering signals
  from their artificial sum on the other half gave median relative errors
  of 1.23%, 2.08% and 1.30%. No measured white-to-RGB transfer was assumed.
- Reject the old Lento reference for Roll 2. Frame 070 recorded 1.72 times
  the empty reference's brightest red. Transferring only the broadband
  gains worsened median variation on the 26 vertical strips from 0.89% to
  1.27%. Leaving each frame out and using the other vertical strips gave
  0.62%. This does not establish the shape of the interior light field.
- The enhanced guarded chart regression scored 0.788 vs 5.616 RMS out of
  255 on the same 108 reserved profile patches. This is internal to the ICC.
  The link to raw X5 negative codes is unverified. Some extrapolated rays
  still reverse. The new film fit uses simulated spectra and a generic sensor.
- The scene refinement changed the estimate on 070 and 062, and retained
  the stock midpoint on 047. Examples have no measured matching gate.
  The white-gate path passed synthetic correction and crop tests. A real
  negative presented as an empty holder was correctly refused.
- The full run before final balance and gate changes passed 1,361 with
  50 skips and two subtests. The final focused run passed 665 and skipped
  the absent Fuji triplet and Sony linear DNG. The host preflight script
  passed and had no automatic pytest discovery. Numerical reports and
  the UltraMax station reproduced. The three recovered public Sony ARWs
  are external fixtures. Local photos and proprietary profiles remain outside Git.

For final validation, measure an empty white field with this rig, record
spectra or certified transmission standards on each device independently,
and establish how the scanner encodes negative data before measuring native
export differences. No automated or exact FlexColor color match is certified.

## Sony estimates without paired negatives

**Use an unedited ILCE-7CR ARW with a visible film edge. Treat the result
as a preview.** Engine `a3917b187d8403bf9f034b00dc96c389f39d5b29` and roll
checker `c29cdb37c5cd4e54b332a96a052bcde9f5fa00e2` are on
`codex/flexcolor-unpaired-sony`, following `8971e25`.
[The guide](research/UNPAIRED_SONY.md) covers the pinned DCP and X5 ICC,
manual recovery and optional film references. The local launchers in
`flexcolor-sony-a3917b1` use the engine wheel without installing it.

- The profile model's chart RMS was 5.616 on 108 reserved patches out of
  528. The conversion from chart codes to raw negative codes and the actual
  Sony-to-X5 color error are unknown. No paired negatives were used.
- On 37 real Sony files, two edges agreed on 29 frames. The color ratios
  from one frame admitted six more. Two remaining frames rendered using
  explicit patches. An additional frame with conflicting camera identifiers
  on another roll was rejected. Do not override the Sony check from a
  thumbnail alone.
- The optional film density fit improved 19 synthetic neutrals but degraded
  a 19-patch subset with absorption near 630 nm. Leave it off by default.
  On the 60 MP example, all 278,301 negative green predictions in that mode
  were outside the metered area. Replaying only that area matched the
  original levels and Gray with zero out-of-range components.
- Reproduced all three numerical reports. The three packaged modes matched
  their source TIFFs byte for byte. The existing automatic default also
  reproduced its original TIFF byte for byte. The preflight script passed
  and found no built-in pytest runner. Pytest ran separately.
- The complete engine run passed 1282 tests and 2 subtests with 52
  fixture skips. After adding the roll checker, the focused suite passed
  211 with five skips. No native application, remote service or original
  negative was changed.

The next physical test is to measure the copy light and calibrate each
device independently against characterized transmission targets. Reserve
unused measurements for validation. Final pixel equivalence still needs
native reference output with matching settings.

## Calibration and midtone balance

**Use the saved film setup when available. For a camera rig, measure
corresponding patches on the same negative before trusting its colors.**
Implementation `e43f66d78553580d07100c3a6b62e7b5331e69f1` on
`codex/flexcolor-calibration-balance` follows `a79b041`. The accompanying
documentation commit adds this checkpoint. The exact renderer is unchanged.

- [Gray inheritance](research/BALANCE.md) reproduced the edited Kodak
  negative's full native pixel hash with Gray withheld. The original levels
  and curves uniquely selected a profile. All other final edits were known.
  A Gray reset changed 38,789,415 RGB8 components. Automatic levels remain
  unverified. Reusing this scan's tone alone with new spatial endpoints still
  yielded a mean absolute difference of 7.41 per channel on a 0–255 scale.
- [Camera-back selection](research/CALIBRATION_PROVENANCE.md) explains the
  Leica request in both snapshots, the 4892 K calibrated path and the 5454 K
  missing-profile path. Eight calibrated exports and one fallback export
  matched. The other six XML predictions, the secondary selector's origin
  and the pristine reader's handling of these fixtures need independent data.
- [Paired calibration](research/PAIRED_PATCHES.md) now fits, tests and applies
  measured camera-to-scanner mappings. The two-image synthetic example scored
  zero error on eight new patches. No paired physical measurement was found.
  A real 9504 × 6336 Sony preview preserved the previous default TIFF byte
  for byte. Sampling a presumed neutral surface separately gave 152 in each
  channel. That is a picker check only.
- A full run before the final guards and selector tests passed 1174 with
  52 fixture skips and two subtests. The final focused run passed 754 with
  five missing camera fixtures. The preflight script passed and had no
  built-in root pytest discovery. All four research reports reproduced.
  No native session or remote publication occurred.
- The decisive next capture is the same color negative on the camera rig
  and target scanner, including blank film and independent color patches.
  Reserve another frame for verification. For the separate Auto question,
  record before and after settings, the analysis raster, crop, setup and
  export for two different midtone hues with the same highlight/shadow tails.

## Automatic preview checkpoint

**Use the new automatic preview for unfamiliar negatives. Keep exact admission
unchanged.** Implementation commit `fc1be8d72f240c2fa441266cd1d038a85ca5a50d`
on `codex/flexcolor-auto-levels` follows `e5a1bc3`. The documentation commit
adds this checkpoint. See [Auto Levels](research/AUTO_LEVELS.md) for commands,
formulas and reproducible reports. The original user worktree stays read-only.
Use a separate checkout of this branch for further work on Auto.

- `detect-film` estimates the two color classes. Both color negatives and
  the positive matched the saved class under a gamma 2 input hypothesis.
  The B&W control came back positive. Use explicit `--monochrome`.
- `auto-negative` analyzes a new frame and writes a preview only with `-o`.
  Camera mapping, border detection and midtone estimates are local heuristics.
  Full-resolution output was decoded and inspected for the two color FFFs,
  one B&W FFF and one 9504×6336 camera RAW.
- The three new evidence reports reproduced byte for byte. The 73 numerical
  regions matched across the two archived binaries. None of 39 saved history
  records matched all six measured crop endpoints exactly. The histories
  include preset choices and edits with no explicit Auto marker.
- The next decisive comparison needs independently recorded before/after
  Auto settings, the input prescan raster, the exact crop and the full
  exported image from the same scanner session on different color negatives.
  The Leica calibration below is a separate mosaic investigation.
- No native session, automatic push or merge took place. The last code
  changes passed 605 focused tests with five unavailable fixture skips.
  The separately run full suite and package checks are recorded alongside
  the local release files.

## December checkpoint

Code and evidence are at `ec74fe2692020bd0e8d63c0f8acedfd2526b63e3` on
`codex/diavert-exactness-checkpoint`. The later documentation commit updates
this handoff. No new native session was run. The original checkout and
external evidence were left intact.

- The [selected settings checks](research/SELECTED_PIPELINE.md) cover 86
  distinct files using one synthetic 40×24 active image, with 25 distinct
  decoded RGB8 results. The public renderer matches 79. Each of the seven
  rejected files matches offline against a control differing in one field.
- [Calibration](research/CALIBRATION_PROVENANCE.md) reconstructs the stored
  matrix and eight full exports from the explicitly selected Leica XML.
  The profile predicts 4892 K and the identity control gives 5454 K. This is
  one calibrated state and four distinct outputs. Automatic profile choice
  and the general temperature rule remain open.
- [Legacy direct RGB](research/DIRECT_COLOR_RECOVERY.md) matches all ten
  full-image pixel hashes from the actual selected settings. The original
  native TIFFs are unavailable for those hash checks. Seven separately
  preserved RGB8 TIFFs match the CLI at 0/149,496 components in total.
- The renderer computes the admitted white-balance, EV, contrast and
  brightness values. It rejects unverified TIFF transforms, changed legacy
  histories or descriptions, Boolean history indices and selected mosaic
  descriptions. An omitted `CurrentIx` still selects record zero.
- **980 passed, 52 skipped, 2 subtests passed** on each of Python 3.14 and 3.15. The skips
  include 38 tests for missing Superia originals, nine missing native TIFF
  comparisons and five camera-input tests.

Read [the current ledger](research/REVERSE_ENGINEERING_STATUS.md) for the
verification boundary. The three older `research/HANDOFF_flexcolor_oracle*.md`
files are historical records. Their checkout, VM and push instructions are
obsolete. C621 is ColorMatrix1 here.

## Start without changing evidence

1. The previous exactness checkpoint remains in `/Users/rohan/.codex/worktrees/6f03/flexcolor-tool`, branch `codex/diavert-exactness-checkpoint`. Keep further Auto work on the separate `codex/flexcolor-auto-levels` branch. Run `pwd`, `git status --short`, `git branch --show-current`, and `git log -5 --oneline` first. Inspect any local changes before editing and preserve them.
2. Treat `/Users/rohan/Projects/scanners/flexcolor-tool` as **read-only user work**. The retained oracle root is `/Users/rohan/Projects/scanners/flexcolor-oracle`; original public photos and restored variants are there under `public-samples/` and `public-variants/`. Installer resources are under `/Users/rohan/Projects/scanners/hasselblad_fc4891/RE`. Preserve raw captures, controls, manifests, hash values, and negative results. Keep proprietary files and photos out of Git.
3. Do **not** run FlexColor, Wine, the DLL, the dedicated VM, or native capture scripts as part of this handoff. Earlier native setup/capture and a broad audit were rejected by platform safety screening. Do not retry or route around those screened tasks. A future native campaign needs separately allowed conditions. The named Colima VM was stopped with its disk intact; its existence is not permission to start it.
4. The pristine installer DLL SHA-256 is `429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4`. The historical prehook baseline is `f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17` **and contains compatibility patches**. Never present results from the latter as pristine behavior without checking the relevant instruction regions against the former.
5. No automatic push, PR, merge, or edit to the original checkout. Make small reviewable local commits after verification. Do not loosen an admission guard merely to make an existing case render.

## Establish the baseline yourself

The December runs used Python 3.14.11 and 3.15.3. Set `FC_SUPERIA_DIR` if
the 21 originals become available in another directory. The prior September
verification included these inputs.

```sh
export FC_ORACLE_ROOT=/Users/rohan/Projects/scanners/flexcolor-oracle
export FC_PUBLIC_SAMPLES="$FC_ORACLE_ROOT/public-samples"
export FC_DIRECT_FIXTURES="$FC_ORACLE_ROOT/public-variants"
export FLEXCOLOR_RE=/Users/rohan/Projects/scanners/hasselblad_fc4891/RE
export FLEXCOLOR_ICC_DIR="$FLEXCOLOR_RE"
python3 -m pytest -q --full -rs
python3 -m research.support_boundary
for verifier in research/evidence/*/verify.py; do python3 "$verifier" || exit 1; done
python3 -m research.verify_selected_pipeline
python3 -m research.verify_c519_sources
python3 -m research.verify_calibration_provenance "$FC_ORACLE_ROOT" \
  --installer "$FLEXCOLOR_RE/FlexColor.dll" --profiles "$FLEXCOLOR_RE"
git diff --check
git diff --cached --check
```

The runtime validators decide which candidates in `support_boundary` can
render. The 13 `verify.py` scripts check recorded data offline, separately
from pytest. Check fixture paths and dependencies before treating a failure
as a regression.

## Double-check the earlier work independently

Do these checks before accepting the ledger's conclusions. Recompute, compare, and record your own result; do not merely quote a JSON report.

| Check | How to challenge it | Expected observation / stop condition |
| --- | --- | --- |
| Capture provenance | Inspect `research/retained_capture_inventory.json` and representative original manifest/control/TIFF files in the oracle. Re-run `python3 -m research.retained_capture_inventory /Users/rohan/Projects/scanners/flexcolor-oracle --output /tmp/flexcolor-census-review.json`; compare counts and hashes. | 28 native-export attempts: 5 exact public RGB8, 4 public fallback mismatches, 1 rejected RGB8, 2 RGB16, 2 wrong-geometry, 14 failed/incomplete. Do not count `python*.tif` or 1×1 placeholders as native full exports. Stop if source or TIFF hashes disagree. |
| Preserved native TIFF equality | Use the runnable comparison below on original compressed FFF/TIFF bytes. Independently verify bundle hashes, capture manifest, and control record. Then compare native uint8 pixels with Python, including shape, dtype, and all components. | FilmCurve 1/3 and the three Gamma/Mode historical cells each show 0/2,880 RGB8 differences under their recorded controls. A shifted uint16 array is not a native RGB8 export. Stop on any differing component or source/control hash. |
| Complete-image hash only | Inspect `test_scanner_direct.py::test_public_bw_controlled_variant_matches_saved_native_rgb8_hash` and `research/public_variant_restoration.json`. Recompute each full Python pixel hash from the restored original FFF and compare to the pinned native decoded-pixel hash. | Five controlled B&W images match hashes across all 50,692,380 RGB8 bytes per image, but their original native TIFFs are **missing**. This is complete-image hash equality, not direct inspection of a retained TIFF; all five corresponding TIFF comparison tests remain skipped. |
| Selected graph and constructors | Run `python3 -m pytest -q test_direct_graph_recovery.py test_scanner_curve_constructors.py test_curve_recovery.py`. Inspect raw table counts, hashes, and the seven deliberately wrong graph controls in `research/direct_graph_composition_evidence.json`. | The 33 graph cases give 25 distinct matching table fingerprints; component constructors match their pinned full tables. A matching final hash alone is weaker than full table and control checks. No general graph initialization follows from neutral Gray captures. |
| Calibration | Compare all 28 grids and five bounds. Derive the default temperature from the flash matrix and white point before computing the sensor and correction matrices. | At 4892 K the intermediate matrix and all three copies of the final matrix match all nine doubles. Confirm the independent identity control and the 4891/4893 K counterexamples. A second independent calibrated state is still needed. |
| Geometry and memory dependence | Re-run `python3 -m research.curve_geometry_inventory /Users/rohan/Projects/scanners/flexcolor-oracle /Users/rohan/Projects/scanners/flexcolor-tool --output /tmp/flexcolor-geometry-review.json`; inspect both rejected low-variance cases and `test_noise_scratch_invariance.py`. | Scoped corpus has five source/native-TIFF pairs: two exact admitted RGB8, two scratch-dependent rejections, one explicitly calibrated RGB16 research match. Do not turn the RGB16 fixture into general output support or assume a scratch allocation value. |
| Metadata and admission | Inspect `test_scanner_metadata_boundary.py` and `flexcolor/scanner_render.py::validate_supported`; try mutated serialized C621 and unmodeled C628/8769/927C/014A tags through **mosaic RGB8 and X5/RGB14** entry points. Inspect `flexcolor/scanner_direct.py::_validated_direct_cell` separately for direct-RGB admission. | Only the observed 72-byte big-endian SRATIONAL identity C621 is admitted for the pinned mosaic cells; unmodeled selectors reject. Direct-RGB has its own layout/history/fingerprint guards. Gamma 0/missing Gamma reject because the native lookup reads beyond its child table. Keep negative tests passing. |

Files in `research/evidence/`, `research/historical_gamma_native/`, and `research/curve_rgb16_native/` have different provenance and output domains. A successful constructor, raw stage, or explicit-state replay **does not** imply automatic whole-image selection.

To independently compare the three preserved historical Gamma/Mode exports (data reading plus Python rendering only), run from the repo root:

```sh
python3 - <<'PY'
import gzip, hashlib, io, json, tempfile
from pathlib import Path
import numpy as np
import tifffile
from flexcolor.scanner_fff import read_scanner_fff
from flexcolor.scanner_render import render_rgb8

root = Path('research/historical_gamma_native')
for case in json.loads((root / 'manifest.json').read_text())['captures']:
    data = {}
    for entry in case['files']:
        compressed = (root / entry['file']).read_bytes()
        assert hashlib.sha256(compressed).hexdigest() == entry['gzip_sha256']
        raw = gzip.decompress(compressed)
        assert len(raw) == entry['bytes']
        assert hashlib.sha256(raw).hexdigest() == entry['sha256']
        data[entry['file']] = raw
    source, native_tiff = data[case['source_file']], data[case['native_file']]
    assert hashlib.sha256(source).hexdigest() == case['source_sha256']
    assert hashlib.sha256(native_tiff).hexdigest() == case['native_tiff_sha256']
    control = json.loads(data[case['control_file']])
    capture = json.loads(data[case['capture_file']])
    assert control['source_sha256'] == capture['source']['sha256'] == case['source_sha256']
    assert control['returncode'] == 0 and capture['success'] is True
    assert capture['artifacts']['ox_oracle.tif']['sha256'] == case['native_tiff_sha256']
    assert control['profiles_unchanged'] and control['original_xml_unchanged']
    assert len(control['disabled']) == 1
    assert Path(control['disabled'][0]['path']).name == 'LUTTableleica.xml'
    assert control['restored'][control['disabled'][0]['path']] == control['disabled'][0]['sha256']
    native = tifffile.imread(io.BytesIO(native_tiff))
    assert native.dtype == np.uint8 and native.shape == (24, 40, 3)
    assert hashlib.sha256(native.tobytes()).hexdigest() == case['native_rgb8_sha256']
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'input.fff'
        path.write_bytes(source)
        actual = render_rgb8(read_scanner_fff(path, load_ifd0_pixels=False))
    assert actual.dtype == native.dtype and actual.shape == native.shape
    differences = int(np.count_nonzero(actual != native))
    print(case['gamma'], case['mode'], differences, '/', native.size)
    assert differences == 0
PY
```

Expected output is three lines, each `0 / 2880`. The control and restoration flags are **recorded capture claims**; their hashes make the records tamper-evident, but no offline check can observe that past machine's live profile state. FilmCurve 1/3 preserved TIFF comparison lives in `test_curve_recovery.py` and `research/curve_13_native/`. Do not confuse any of these retained TIFF checks with the five B&W full-image hashes whose TIFFs are absent.

## Work queue, in order

For each task: write down the exact source/control/native-output identity, vary one factor at a time, keep a wrong-rule control, compare complete outputs, add one meaningful regression check, then update the ledger and support boundary only if justified. If native evidence is absent, leave a precise open item rather than guessing.

1. **Challenge calibration on independent evidence.** The single-state
   derivation is in `research/calibration_matrix.py`. Existing repeats do
   not select a second temperature. A prediction with a fractional part
   above 0.5 would distinguish nearest from truncated Kelvin. Distinct
   `mf` and `mfd` matrices are needed to identify the flash variant. A
   profile name or a matching output alone cannot establish the selector.
2. **Distinguish automatic initialization from selected settings.** The
   [observation table](research/SELECTED_PIPELINE.md#missing-observations-that-would-distinguish-the-remaining-rules)
   records the unresolved interactions. The existing 33 graph comparisons,
   seven wrong-rule controls and four typed records were rechecked. Run
   the following with saved Superia graph inputs when the sources are absent.

   ```sh
   python3 -m research.direct_graph_audit \
     --samples /Users/rohan/Projects/scanners/flexcolor-oracle/public-samples \
     --variants /Users/rohan/Projects/scanners/flexcolor-oracle/public-variants \
     --saved-modern \
     --oracle /Users/rohan/Projects/scanners/flexcolor-oracle \
     --output /tmp/flexcolor-direct-graph-review.json > /dev/null
   ```

   Replace `--saved-modern` with `--modern "$FC_SUPERIA_DIR/20200606-01-01-05-Superia800-base-2000PPI.fff"`
   when that source is available. The saved option verifies just the four
   modern graph inputs. Ten legacy sources are verified in either mode.
3. **Preserve the checked format and output boundaries.** Compare the
   [recorded header types](docs/FLEXCOLOR_FORMAT.md#6-tiff-encodings-and-scanner-fff-decoding)
   with the [geometry inventory](research/curve_geometry_inventory.json).
   Continue to require the original output domain, actual dimensions and
   memory-independent rendering for new geometry. A high byte of RGB16
   cannot establish native RGB8 serialization.
4. **Recover missing evidence from authentic originals.** The December
   search did not locate the 21 Superia files, matching camera fixtures or
   nine missing TIFF references. The [ledger](research/REVERSE_ENGINEERING_STATUS.md#verification-record)
   lists the required TIFF paths and SHA-256 values. The camera tests need
   `DSC00448.ARW`, `DSC00449.ARW`, `DSC00450.ARW`, `GFX-RGB-002.raf`,
   `GFX-RGB-003.raf`, `GFX-RGB-004.raf` and `Roll001_Frame001.dng`. Check
   newly available storage read-only. Preserve the skips if the originals
   are unavailable.
5. **Report what changed.** Run focused tests and the integrated suite for
   production changes. Record full-image comparisons and limitations in the
   ledger. Update `research/support_boundary.py` only for verified changes.

The ledger's open categories all remain on the queue. Use this map to avoid silently declaring one finished:

| Category | Done criterion; otherwise keep it open |
| --- | --- |
| Automatic histogram/base selection | Distinguishing selected-state and full-render controls for initialization, endpoints, and RemoveCast interactions. |
| General profile graph | Proven effective-field/graph selection on interacting and nonneutral settings, beyond the 33 saved cases. |
| Profiles and calibration | Deterministic matrix derivation plus independently observed metadata-to-profile selection and calibrated scalar/other ICC branches. |
| Raw controls | Native constructor and adversarial whole-image evidence for EV, temperature/tint, color-noise, dust, and any other active control. |
| Geometry | Full native outputs and memory-invariance proof across new dimensions, phase, tiling, halos, and callback boundaries. |
| Direct RGB | Complete native exports with correct acquisition identity/layout/settings and all runtime guards for each newly admitted family; 39 fingerprints are current scope. |
| Formats | Authentic FFF/3F/TIFF variants and parser/selection evidence for alternate tags, IFDs, history, and camera sources. |
| Outputs | Direct native rendered RGB16 plus CMYK/gray/ICC/orientation/serialization comparisons per output domain; current `--bits 16` source export is not rendered-RGB16 proof. |
| Hardware/device stack | Known-state SCSI transaction traces or deterministic firmware/device evidence for acquisition and calibration workflows; names/strings do not suffice. |
| Evidence retention | Authentic hash-verified missing TIFFs and camera inputs, or separately permitted fresh captures; skipped tests remain skips until then. |

## Evidence and stop rules

- A **native full-render proof** needs original FFF bytes and SHA-256, exact external settings/ICC/calibration controls, successful native capture provenance, original native TIFF bytes and SHA-256, decoded shape/type, and **zero differing components over the entire output** against the same source and settings. Keep the Python renderer's result separate. Pixel equality need not mean TIFF container-byte equality.
- A **component proof** needs the pristine instruction region or a captured native component table/stage, full domain or stated bounded-domain comparison, and negative controls. Call it component proof, not complete rendering. A patched prehook DLL must not silently become pristine evidence.
- The current public boundary is strict: 39 fingerprinted direct-RGB configurations and admitted mosaic candidates guarded by exact container/settings/metadata/noise checks. These are **not** every combination of listed dimensions, curves, and controls. Source-profile names, TIFF extension, constructor equality, or native exit code alone do not admit a new cell.
- Preserve failures: Gamma 0 heap dependence, unknown noise scratch word, two low-variance geometry rejections, four real public fallback mismatches, missing native TIFFs, and failed/incomplete attempts. If a new calculation contradicts a pinned result, keep both records until the conflict is resolved with source and control hashes.
- Native execution, device behavior, acquisition workflows, and fresh oracle captures are **outside this handoff's permitted workflow** because the prior attempt was screened. Do not instruct another agent to restart the VM or reuse the old patch/capture playbook. Describe the evidence that would be required if separately permitted later.

Deliver a short factual report with the independent checks you ran, exact new evidence (or no new evidence), code/tests changed, the integrated test result, and unresolved items. An honest narrower support boundary is preferable to an unverified claim of full reversal.
