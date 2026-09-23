# FlexColor reverse-engineering handoff (current as of 2026-09-23)

**Objective:** Continue the FlexColor 4.8.9.1 compatibility reconstruction, but independently check earlier claims before extending public exact-render support. **The reverse engineering is incomplete.** Read this file first, then [`research/REVERSE_ENGINEERING_STATUS.md`](research/REVERSE_ENGINEERING_STATUS.md), the current completion ledger. The three `research/HANDOFF_flexcolor_oracle*.md` files are historical records, **not operating instructions**. Their old checkout, temporary Wine prefix, DLL patches, process-kill commands, `git push gitea main`, and claim that C621 means UniqueCameraModel are obsolete. C621 is ColorMatrix1 here.

## Start without changing evidence

1. Work in `/Users/rohan/.codex/worktrees/6f03/flexcolor-tool`, branch `codex/diavert-exactness-checkpoint`. The last clean committed checkpoint *before this handoff was added* was `0a51eb8ff0be3c8706494ebacddf0e85bd45a0bd`; expect a later `HEAD` once this file is committed. Run `pwd`, `git status --short`, `git branch --show-current`, and `git log -5 --oneline` first. If state has changed, inspect the diff and adapt; do not reset anyone's work.
2. Treat `/Users/rohan/Projects/scanners/flexcolor-tool` as **read-only user work**. The retained oracle root is `/Users/rohan/Projects/scanners/flexcolor-oracle`; original public photos and restored variants are there under `public-samples/` and `public-variants/`. Installer resources are under `/Users/rohan/Projects/scanners/hasselblad_fc4891/RE`. Preserve raw captures, controls, manifests, hash values, and negative results. Keep proprietary files and photos out of Git.
3. Do **not** run FlexColor, Wine, the DLL, the dedicated VM, or native capture scripts as part of this handoff. Earlier native setup/capture and a broad audit were rejected by platform safety screening. Do not retry or route around those screened tasks. A future native campaign needs separately allowed conditions. The named Colima VM was stopped with its disk intact; its existence is not permission to start it.
4. The pristine installer DLL SHA-256 is `429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4`. The historical prehook baseline is `f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17` **and contains compatibility patches**. Never present results from the latter as pristine behavior without checking the relevant instruction regions against the former.
5. No automatic push, PR, merge, or edit to the original checkout. Make small reviewable local commits after verification. Do not loosen an admission guard merely to make an existing case render.

## Establish the baseline yourself

The September 23 integrated run, using the following exact environment, recorded **948 passed, 14 skipped, 2 subtests passed**. The 14 skips are **nine missing native TIFF comparisons plus five tests needing unavailable camera inputs**; none count as passing. A different local dependency set may produce different skips, so record the actual outcome instead of copying the number.

```sh
FC_PUBLIC_SAMPLES=/Users/rohan/Projects/scanners/flexcolor-oracle/public-samples \
FC_DIRECT_FIXTURES=/Users/rohan/Projects/scanners/flexcolor-oracle/public-variants \
FLEXCOLOR_ICC_DIR=/Users/rohan/Projects/scanners/hasselblad_fc4891/RE \
FLEXCOLOR_RE=/Users/rohan/Projects/scanners/hasselblad_fc4891/RE \
  python3 -m pytest -q -rs
python3 -m research.support_boundary
for verifier in research/evidence/*/verify.py; do python3 "$verifier" || exit 1; done
python3 -m research.verify_calibration_provenance /Users/rohan/Projects/scanners/flexcolor-oracle
git diff --check
# If changes are staged, also run: git diff --cached --check
```

`support_boundary` emits **candidate lists, not a Cartesian product**. Runtime validators make the final decision. The 13 `verify.py` scripts are retained, offline data checks; they are separate from pytest and from new native observations. If a baseline check fails, determine whether a path/dependency is missing or a real regression occurred before changing implementation.

## Double-check the earlier work independently

Do these checks before accepting the ledger's conclusions. Recompute, compare, and record your own result; do not merely quote a JSON report.

| Check | How to challenge it | Expected observation / stop condition |
| --- | --- | --- |
| Capture provenance | Inspect `research/retained_capture_inventory.json` and representative original manifest/control/TIFF files in the oracle. Re-run `python3 -m research.retained_capture_inventory /Users/rohan/Projects/scanners/flexcolor-oracle --output /tmp/flexcolor-census-review.json`; compare counts and hashes. | 28 native-export attempts: 5 exact public RGB8, 4 public fallback mismatches, 1 rejected RGB8, 2 RGB16, 2 wrong-geometry, 14 failed/incomplete. Do not count `python*.tif` or 1×1 placeholders as native full exports. Stop if source or TIFF hashes disagree. |
| Preserved native TIFF equality | Use the runnable comparison below on original compressed FFF/TIFF bytes. Independently verify bundle hashes, capture manifest, and control record. Then compare native uint8 pixels with Python, including shape, dtype, and all components. | FilmCurve 1/3 and the three Gamma/Mode historical cells each show 0/2,880 RGB8 differences under their recorded controls. A shifted uint16 array is not a native RGB8 export. Stop on any differing component or source/control hash. |
| Complete-image hash only | Inspect `test_scanner_direct.py::test_public_bw_controlled_variant_matches_saved_native_rgb8_hash` and `research/public_variant_restoration.json`. Recompute each full Python pixel hash from the restored original FFF and compare to the pinned native decoded-pixel hash. | Five controlled B&W images match hashes across all 50,692,380 RGB8 bytes per image, but their original native TIFFs are **missing**. This is complete-image hash equality, not direct inspection of a retained TIFF; all five corresponding TIFF comparison tests remain skipped. |
| Selected graph and constructors | Run `python3 -m pytest -q test_direct_graph_recovery.py test_scanner_curve_constructors.py test_curve_recovery.py`. Inspect raw table counts, hashes, and the seven deliberately wrong graph controls in `research/direct_graph_composition_evidence.json`. | The 33 graph cases give 25 distinct matching table fingerprints; component constructors match their pinned full tables. A matching final hash alone is weaker than full table and control checks. No general graph initialization follows from neutral Gray captures. |
| Calibration | Run the verifier above and inspect XML and captured state **as data**. Compare all 18,690 grid doubles and five bounds, then independently compare the captured 3×3 matrix to XML `mf`, `mfd`, and `mt`. Inspect `research/RETAINED_CAPTURE_INVENTORY.md`. | Grid and bounds match; the matrix is not directly one of those XML matrices. Explicit captured state reproduces two full RGB8 exports, while public fallback differs by 1,136 and 1,020 components. **Automatic selection and matrix derivation remain open.** Stop if a proposed rule depends only on the C519 profile-name string. |
| Geometry and memory dependence | Re-run `python3 -m research.curve_geometry_inventory /Users/rohan/Projects/scanners/flexcolor-oracle /Users/rohan/Projects/scanners/flexcolor-tool --output /tmp/flexcolor-geometry-review.json`; inspect both rejected low-variance cases and `test_noise_scratch_invariance.py`. | Scoped corpus has five source/native-TIFF pairs: two exact admitted RGB8, two scratch-dependent rejections, one explicitly calibrated RGB16 research match. Do not turn the RGB16 fixture into general output support or assume a scratch allocation value. |
| Metadata and admission | Inspect `test_scanner_metadata_boundary.py` and `flexcolor/scanner_render.py::validate_supported`; try mutated serialized C621 and unmodeled C628/8769/927C/014A tags through **mosaic RGB8 and X5/RGB14** entry points. Inspect `flexcolor/scanner_direct.py::_validated_direct_cell` separately for direct-RGB admission. | Only the observed 72-byte big-endian SRATIONAL identity C621 is admitted for the pinned mosaic cells; unmodeled selectors reject. Direct-RGB has its own layout/history/fingerprint guards. Gamma 0/missing Gamma reject because the native lookup reads beyond its child table. Keep negative tests passing. |

The old full-suite total in `README.md` may be stale; use the dated ledger and your own run. Files in `research/evidence/`, `research/historical_gamma_native/`, and `research/curve_rgb16_native/` have different provenance and output domains. A successful constructor, raw stage, or explicit-state replay **does not** imply automatic whole-image selection.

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

1. **Recover the calibrated 3×3 matrix rule using retained data.** Inputs: `research/CALIBRATION_PROVENANCE.md`, `research/RETAINED_CAPTURE_INVENTORY.md`, `flexcolor/lut.py`, the pinned Leica XML, and `baseline-007-no-legacy/raw-correction-state.bin` in the oracle. First verify matrix layout, units, precision, channel order, and whether existing XML matrices/white points can explain all nine captured values through a **documented deterministic transform**. Test the proposed transform on a second independent captured calibration state if one exists. **Stop** at a hypothesis if only one state fits or if coefficients are fitted from target output; do not add public automatic calibration.
2. **Audit general settings composition offline.** Inputs: `research/direct_graph_composition_evidence.json`, `research/direct_graph_audit.py`, `research/DIRECT_COLOR_RECOVERY.md`, saved selected-state/typed-graph records, and existing C519 `verify.py` bundles. Reproduce all 33 cases with the command below, then inventory what input factors and interactions have *no* native selected-state plus full output. Priority gaps: automatic histogram/base points; RemoveCast; nonneutral Gray manager state; EV and temperature/tint; noise radii; dust; mixed settings. **Stop** where captures contain only a constructor table or neutral state. Report exactly which next native observation would distinguish competing rules; do not generalize the 33 cases.

   ```sh
   python3 -m research.direct_graph_audit \
     --samples /Users/rohan/Projects/scanners/flexcolor-oracle/public-samples \
     --variants /Users/rohan/Projects/scanners/flexcolor-oracle/public-variants \
     --modern /Users/rohan/Downloads/20200606-01-01-Superia800/20200606-01-01-05-Superia800-base-2000PPI.fff \
     --oracle /Users/rohan/Projects/scanners/flexcolor-oracle \
     --output /tmp/flexcolor-direct-graph-review.json > /dev/null
   ```

   Inspect `/tmp/flexcolor-direct-graph-review.json` for case counts, table hashes, and mismatches.
3. **Reconcile source formats and output domains.** Inputs: `docs/FLEXCOLOR_FORMAT.md`, `research/curve_geometry_inventory.json`, the five scoped geometry pairs, and direct-RGB source/variant reports. Check tag-selected encoding and active area against actual headers. Keep direct RGB, B4C3 mosaic, calibrated RGB16, and native RGB8 as separate proof categories. For any proposed new geometry, require a full native output with correct dimensions and scratch independence. **Stop** when only a hypothetical RGB8 derived from native RGB16 is available.
4. **Recover missing evidence without fabrication.** Nine exact expected native TIFF paths and SHA-256s are in the ledger; all nine corresponding FFFs were restored, but the TIFF hashes were absent from the searched locations. Five camera tests need `DSC00448.ARW`, `DSC00449.ARW`, `DSC00450.ARW`, `GFX-RGB-002.raf`, `GFX-RGB-003.raf`, `GFX-RGB-004.raf`, and `Roll001_Frame001.dng`. Search read-only for authentic originals; verify hashes before enabling comparisons. **Stop** if absent. Python-generated TIFFs cannot fill native slots; a skip cannot become a pass by replacing an oracle.
5. **Maintain an honest completion boundary.** After each proven increment, run focused tests and then the integrated suite for production changes; report pass/skip/fail counts, changed files, exact native-output comparisons, and remaining gaps. Update `research/REVERSE_ENGINEERING_STATUS.md`, relevant evidence docs, and `research/support_boundary.py` only to reflect demonstrated cells. Hardware commands, arbitrary FFF/3F layouts, general calibrated selection, other profile transforms, general RGB16, and CMYK/gray/ICC output still need evidence. Do not mark the project complete while these remain open.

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
