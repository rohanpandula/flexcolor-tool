#!/usr/bin/env python3
"""Census retained FFF/TIFF evidence without native execution or guard bypass.

Only successful, complete native uint8 RGB exports are eligible for a public
RGB8 comparison. Native uint16 exports remain a separate evidence category.
"""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import struct

import numpy as np
import tifffile

from flexcolor import scanner_direct, scanner_render
from flexcolor.scanner_fff import UnsupportedFFF, read_scanner_fff


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def reference_index(repo):
    portable = defaultdict(list)
    texts = []
    for path in sorted((repo / "research").rglob("*.gz")):
        if path.name.endswith((".fff.gz", ".tif.gz", ".tiff.gz")):
            portable[sha256(gzip.decompress(path.read_bytes()))].append(str(path.relative_to(repo)))
    for path in sorted(repo.rglob("*")):
        if (path.is_file() and path.suffix in (".py", ".md", ".json")
                and not path.name.lower().startswith("retained_capture_inventory")
                and ".git" not in path.parts and ".pytest_cache" not in path.parts):
            texts.append((str(path.relative_to(repo)), path.read_text(errors="replace")))
    return portable, texts


def control_state(directory, root):
    for path in (directory / "control.json", directory.parent / "control.json"):
        if not path.is_relative_to(root) or not path.is_file():
            continue
        value = json.loads(path.read_text())
        disabled = [{"name": Path(item["path"]).name, "sha256": item.get("sha256")}
                    for item in value.get("disabled", [])]
        state = {
            "control_path": str(path.relative_to(root)), "control_sha256": digest(path),
            "returncode": value.get("returncode"), "disabled_files": disabled,
            "control_source_sha256": value.get("source_sha256"),
            "profiles_unchanged": value.get("profiles_unchanged"),
            "original_xml_unchanged": value.get("original_xml_unchanged"),
            "recorded_restored_files": {Path(name).name: sha for name, sha in value.get("restored", {}).items()},
        }
        state["calibration"] = (
            "Leica XML explicitly disabled for this capture"
            if any(item["name"].lower() == "luttableleica.xml" for item in disabled)
            else "No explicit Leica XML selection in retained control"
        )
        return state
    return {"calibration": "Not established by a retained control; source profile name is insufficient."}


def source_metadata(path):
    fff = read_scanner_fff(path, load_ifd0_pixels=False)
    acquisition = fff.acquisition or {}
    active = (
        acquisition.get("raw_height", fff.height) - acquisition.get("top", 0) - acquisition.get("bottom", 0),
        acquisition.get("raw_width", fff.width) - acquisition.get("left", 0) - acquisition.get("right", 0),
        3,
    )
    details = {
        "dimensions": [fff.width, fff.height], "expected_active_rgb_shape": list(active),
        "history_index": fff.current_ix, "selected_correction": (fff.settings or {}).get("ImageCorrection"),
        "container_tags": {hex(tag): list(fff._ifds[0][tag][:2])
                           for tag in (0x100, 0x101, 0xB4C3, 0xB4C7, 0xC519, 0xC51A, 0xC621)
                           if tag in fff._ifds[0]},
        "mosaic_present": fff.mosaic_u16 is not None,
    }
    return fff, details


def compare(actual, expected):
    delta = actual.astype(np.int64) - expected.astype(np.int64)
    return {"components": int(actual.size), "differences": int(np.count_nonzero(delta)),
            "maximum_delta": int(np.abs(delta).max(initial=0)),
            "actual_sha256": sha256(actual.tobytes()), "native_sha256": sha256(expected.tobytes())}


def explicit_calibration_replay(root):
    """Pinned whole-source research pipeline; never chooses a calibration."""
    state = (root / "baseline-007-no-legacy/raw-correction-state.bin").read_bytes()
    state_hash = sha256(state)
    assert state_hash == "8e0f36c93d84338bc56555a0d8d7f525353a346d6b887b23df982ab3bf665e6d"
    matrix = np.frombuffer(state, dtype="<f8", count=9, offset=0x5A4).reshape(3, 3)
    bounds = struct.unpack_from("<5i", state, 0x68C)
    x0, x1, y0, y1, _ = bounds
    grid = np.frombuffer(state, dtype="<f8", offset=0x406F0).reshape(y1 - y0 + 1, x1 - x0 + 1, 2)
    chain = (root / "baseline-009-rgb-pair/rgb-chain.bin").read_bytes()
    assert sha256(chain) == "428bd2ac8849f7e9283433ae76908ce2a0d6398cc214f1b3a4c0d41162a4ebda"
    stages = np.frombuffer(chain, dtype="<u2").reshape(3, 24, 40, 3)
    rows = []
    for name, gamma, source_hash, native_hash in (
        ("baseline-008-mode0", 2.2, "76be5e0c79e2cfca03a10888b44b4772dd9bb24a282ff0f449ce1b631c584d24",
         "7f16742a4d324c0ab44256d78cff94f7b3cee595c20c188b0c9776f7eb5915cb"),
        ("c519-graph-003", 2.0, "49c762c577f800fa5dedb673f10b575cf4f225c2ea96e426b5e8d46198be911a",
         "14b2354155e9fd2b61a3c061df1ad7f8134e642631dc7ae9aba7592a5337f47b"),
    ):
        source_path, native_path = root / name / "input.fff", root / name / "ox_oracle.tif"
        assert digest(source_path) == source_hash and digest(native_path) == native_hash
        fff = read_scanner_fff(source_path, load_ifd0_pixels=False)
        native = tifffile.imread(native_path)
        assert native.dtype == np.uint8 and native.shape == (24, 40, 3)
        descriptor = scanner_render.rebuild_native_descriptor(fff.mosaic_u16, (48, 32, 4, 4, 4, 4))
        branches = {}
        for branch, reducer in (("aligned", scanner_render.reduce_aligned),
                                ("unaligned", scanner_render.reduce_unaligned)):
            raw = scanner_render._render_descriptor_rgb16(scanner_render.ap_filter(reducer(descriptor)))
            values = {"demosaic_vs_retained_stage": compare(raw, stages[0])}
            for label, calibration in (("fallback", None), ("explicit_captured", (matrix, bounds, grid))):
                corrected = scanner_render._correct_x5_949_simd(
                    raw, scanner_render.x5_949_lut0(2), calibration=calibration,
                )
                rgb8 = scanner_render.rgb8_tail(corrected, gamma, 1)
                values[label] = {
                    "corrected_vs_retained_stage": compare(corrected, stages[1]),
                    "native_uint8_export": compare(rgb8, native),
                }
            assert values["demosaic_vs_retained_stage"]["differences"] == 0
            assert values["explicit_captured"]["native_uint8_export"]["differences"] == 0
            assert values["fallback"]["native_uint8_export"]["differences"] > 0
            branches[branch] = values
        rows.append({"capture": name, "gamma": gamma, "source_sha256": source_hash,
                     "native_tiff_sha256": native_hash, "branches": branches})
    return {
        "scope": "Explicit external matrix/grid supplied to existing Python helpers on pinned source bytes. Separate from public rendering; no calibration or noise-selector inference.",
        "calibration_state_sha256": state_hash, "native_chain_sha256": sha256(chain), "cases": rows,
        "noise_selection_limit": "Both known reducers yield identical demosaic output for these two inputs; selector policy is not distinguished.",
    }


def inventory(oracle, repo):
    root = oracle / "evidence"
    portable, texts = reference_index(repo)
    manifests = sorted(root.rglob("manifest.json"))
    records, other_manifests, used_sources, native_outputs = [], [], set(), set()
    for path in manifests:
        manifest = json.loads(path.read_text())
        if "source" not in manifest or "success" not in manifest:
            other_manifests.append({"path": str(path.relative_to(root)), "sha256": digest(path),
                                    "kind": "component experiment; not a native-export manifest"})
            continue
        directory = path.parent
        source = directory / "input.fff"
        if not source.is_file():
            source = Path(manifest["source"]["path"])
        native = directory / "ox_oracle.tif"
        row = {
            "capture": str(directory.relative_to(root)), "manifest_sha256": digest(path),
            "manifest_success": manifest["success"], "mode": manifest.get("mode"),
            "recorded_environment": {key: value for key, value in manifest.get("environment", {}).items()
                                     if key not in ("FC_WINEPREFIX", "FC_HOOK_OUTPUT")},
            "phase_returncodes": {phase["name"]: phase.get("returncode") for phase in manifest.get("phases", [])},
            "native_state": control_state(directory, root),
            "source_expected_sha256": manifest["source"]["sha256"],
        }
        row["source_available"] = source.is_file()
        control_source = row["native_state"].get("control_source_sha256")
        row["control_source_hash_verified"] = control_source is None or control_source == row["source_expected_sha256"]
        if source.is_file():
            used_sources.add(source.resolve())
            row["source_sha256"] = digest(source)
            row["source_hash_verified"] = row["source_sha256"] == row["source_expected_sha256"]
            row["portable_source_files"] = portable[row["source_sha256"]]
            try:
                fff, details = source_metadata(source)
                row.update(details)
            except (UnsupportedFFF, ValueError, KeyError) as error:
                fff = None
                row["source_parse_error"] = str(error)
        else:
            fff = None
        row["native_available"] = native.is_file()
        expected = manifest.get("artifacts", {}).get("ox_oracle.tif")
        if native.is_file():
            native_outputs.add(native.resolve())
            row["native_tiff_sha256"] = digest(native)
            row["native_bytes"] = native.stat().st_size
            row["native_hash_verified"] = bool(expected and row["native_tiff_sha256"] == expected["sha256"]
                                                and row["native_bytes"] == expected["bytes"])
            row["portable_native_files"] = portable[row["native_tiff_sha256"]]
            if row["native_bytes"]:
                try:
                    with tifffile.TiffFile(native) as image:
                        page = image.pages[0]
                        bounded = (
                            len(page.dataoffsets) == len(page.databytecounts) > 0
                            and all(0 <= offset and 0 < size and offset + size <= row["native_bytes"]
                                    for offset, size in zip(page.dataoffsets, page.databytecounts))
                        )
                        if not bounded:
                            raise ValueError("native pixel strip extends beyond retained file")
                        pixels = page.asarray()
                        row.update(native_shape=list(pixels.shape), native_dtype=str(pixels.dtype),
                                   native_photometric=int(page.photometric),
                                   native_pixels_sha256=sha256(pixels.tobytes()))
                except (tifffile.TiffFileError, ValueError, IndexError, OSError) as error:
                    row["native_parse_error"] = str(error)
        row["existing_pixel_hash_references"] = [name for name, text in texts
                                                 if row.get("native_pixels_sha256", "no-digest") in text]
        phases_ok = (row["phase_returncodes"].get("capture") == 0
                     and all(code == 0 for code in row["phase_returncodes"].values()))
        success = (row["manifest_success"] is True and phases_ok and row["control_source_hash_verified"]
                   and row.get("source_hash_verified")
                   and row.get("native_hash_verified") and "native_pixels_sha256" in row)
        if not success:
            row["classification"] = "failed_or_incomplete_native_capture"
        elif row.get("native_shape") != row.get("expected_active_rgb_shape"):
            row["classification"] = "declared_success_but_output_geometry_mismatch"
        elif row["native_dtype"] == "uint16" and row["native_photometric"] == 2:
            row["classification"] = "native_rgb16_export_separate_format"
            row["comparison_policy"] = "Not converted to uint8 or counted as native RGB8 evidence."
        elif row["native_dtype"] != "uint8" or row["native_photometric"] != 2:
            row["classification"] = "other_native_output_format"
        elif fff is None:
            row["classification"] = "native_rgb8_source_parser_rejected"
        else:
            try:
                actual = (scanner_render.render_rgb8(fff) if fff.mosaic_u16 is not None
                          else np.concatenate(list(scanner_direct.render_blocks(fff))))
            except UnsupportedFFF as error:
                row["classification"] = "native_rgb8_public_admission_rejected"
                row["public_rejection"] = str(error)
                if "container signature" in str(error):
                    row["unmodeled_container"] = (
                        "This source uses SHORT dimensions and a 284-byte B4C7 record; "
                        "the current historical-container exceptions do not include this selected C519 cell."
                    )
            else:
                if actual.shape != pixels.shape:
                    row["classification"] = "native_rgb8_public_shape_mismatch"
                    row["public_shape"] = list(actual.shape)
                else:
                    delta = actual.astype(np.int16) - pixels.astype(np.int16)
                    mismatch = int(np.count_nonzero(delta))
                    row["classification"] = "native_rgb8_exact" if not mismatch else "native_rgb8_public_mismatch"
                    row["public_comparison"] = {
                        "components": int(pixels.size), "differences": mismatch,
                        "maximum_delta": int(np.abs(delta).max(initial=0)),
                        "actual_pixels_sha256": sha256(actual.tobytes()),
                    }
        records.append(row)

    source_groups = defaultdict(list)
    for row in records:
        if row.get("native_dtype") == "uint8" and row["manifest_success"] is True:
            source_groups[row["source_expected_sha256"]].append(row)
    differing_states = []
    for source_hash, rows in source_groups.items():
        if len({row["native_pixels_sha256"] for row in rows}) > 1:
            differing_states.append({"source_sha256": source_hash, "captures": [
                {"capture": row["capture"], "native_pixels_sha256": row["native_pixels_sha256"],
                 "native_state": row["native_state"]} for row in rows]})
    extra_tiffs = [{"path": str(path.relative_to(root)), "sha256": digest(path),
                    "kind": "unclaimed TIFF; filename may identify a Python output, never assumed native"}
                   for path in sorted(root.rglob("*.tif")) if path.resolve() not in native_outputs]
    unpaired_sources = [{"path": str(path.relative_to(root)), "sha256": digest(path)}
                        for path in sorted(root.rglob("*.fff")) if path.resolve() not in used_sources]
    known_controls = {row["native_state"].get("control_path") for row in records}
    orphan_controls = [{"path": str(path.relative_to(root)), "sha256": digest(path),
                        "returncode": json.loads(path.read_text()).get("returncode")}
                       for path in sorted(root.rglob("control.json"))
                       if str(path.relative_to(root)) not in known_controls]
    return {
        "scope": "External evidence directory only; geometry inventoried separately. No executable inspection/execution, source mutation, guard bypass, or uint16-to-RGB8 conversion.",
        "manifest_count": len(manifests), "native_export_manifest_count": len(records),
        "classification_counts": dict(sorted(Counter(row["classification"] for row in records).items())),
        "source_file_count": len(list(root.rglob("*.fff"))), "tiff_file_count": len(list(root.rglob("*.tif"))),
        "records": records, "component_manifests": other_manifests,
        "same_source_different_native_rgb8_outputs": differing_states,
        "unclaimed_tiffs": extra_tiffs, "unpaired_sources": unpaired_sources,
        "controls_without_export_manifest": orphan_controls,
        "explicit_calibration_research_pipeline": explicit_calibration_replay(root),
        "inventory_mutates_production": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle_root", type=Path)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(inventory(args.oracle_root, args.repo), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    else:
        print(result, end="")
