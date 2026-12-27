#!/usr/bin/env python3
"""Offline selected-graph comparisons against existing source/capture hashes.

Reads source metadata and retained typed captures as data. Does not load or
execute FlexColor, generate native outputs, or change production admission.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import struct

import numpy as np

from flexcolor import scanner_direct as direct, scanner_render as render
from flexcolor.scanner_fff import read_scanner_fff
from research.build_c519_variants import read_c519, replace_c519
from research.direct_color_recovery import selected_curve_graph, sha256
from research.restore_public_variants import SOURCES, VARIANTS


def neutral(gamma=2.2):
    return {
        "FilmType": 1, "Gamma": gamma,
        "Gradations": [{"Points": [{"X": 0, "Y": 0}, {"X": 255, "Y": 255}]} for _ in range(7)],
        "Shadow": [0] * 4, "Gray": [128] * 4, "Highlight": [16383] * 4,
    }


def component_cases():
    """Effective fields established by retained graphs, not parser defaults."""
    cases = [(f"plain-gamma-{gamma}", neutral(gamma), render.RGB_LUT_SHA256[gamma])
             for gamma in sorted(render._PROVEN_GENERATED_GAMMAS)]
    for i, ((gamma, histogram), expected) in enumerate(render.HISTOGRAM_RGB_LUT_SHA256.items()):
        correction = neutral(gamma)
        correction.update(zip(("Shadow", "Gray", "Highlight"), map(list, histogram)))
        cases.append((f"histogram-{i}", correction, expected))
    portra = neutral()
    portra["Gradations"] = [{"Points": [{"X": x, "Y": y, "DY": dy} for x, y, dy in points]}
                           for points in render._PORTRA_160_NC_GRADATIONS]
    cases.append(("portra-master", portra, render.PORTRA_GRADATIONS_GAMMA_2_2_RGB_LUT_SHA256))
    disabled = deepcopy(portra)
    disabled["ApplyCurves"] = False
    cases.append(("portra-curves-disabled", disabled, render.RGB_LUT_SHA256[2.2]))
    for gamma in (2.1, 2.2):
        correction = neutral(gamma)
        correction.update(zip(("Shadow", "Gray", "Highlight"), map(list, render._PORTRA_160_NC_HISTOGRAM)))
        correction["ApplyHistogram"] = False
        cases.append((f"histogram-disabled-stored-gamma-{gamma}", correction, render.RGB_LUT_SHA256[2.0]))
    bw = neutral()
    bw["FilmType"] = 2
    cases.append(("filmtype2-gamma2.2", bw, render.FILMTYPE_2_GAMMA_2_2_RGB_LUT_SHA256))
    enhanced = neutral()
    enhanced["EnhancedShadow"] = True
    cases.append(("enhanced-shadow", enhanced, render.ENHANCED_SHADOW_RGB_LUT_SHA256))
    dots = neutral()
    dots["DotColor"] = list(render._DOT_COLOR_25_230)
    cases.append(("dotcolor-25-230", dots, render.DOT_COLOR_RGB_LUT_SHA256[render._DOT_COLOR_25_230]))
    return cases


def compare(name, correction, expected, **provenance):
    generated = selected_curve_graph(correction)
    digest = sha256(generated.astype("<u2", copy=False).tobytes())
    assert digest == expected, (name, digest, expected)
    keys = ("Gamma", "FilmType", "Gradations", "Shadow", "Gray", "Highlight",
            "ApplyHistogram", "ApplyCurves", "EnhancedShadow", "DotColor", "EndPoints")
    # Preserve only graph inputs, not photographs, names, or profile paths.
    inputs = {key: correction[key] for key in keys if key in correction}
    return {"name": name, "inputs": inputs, "expected_native_sha256": expected,
            "generated_sha256": digest, "entries": int(generated.size), **provenance}


_MODERN_BASE_SHA256 = "8963af3399320524acf9e49db330b3d652d8f3c96babbb6e51699b0217a6922d"
_MODERN_CHANGES = (
    ({"ApplyCurves": False}, "c382b5d36d44304caad5dc508227d40a8f9d528b9ef16aeb4798c3140cbc1310",
     direct._DIRECT_CURVES_OFF_CORRECTION_SHA256, direct._DIRECT_LUT_SHA256),
    ({"ApplyHistogram": False}, "96848d1545cef7bfe4d46db0cd98a5f9f1e8630117261f31d03c92e06c59c8a5",
     direct._DIRECT_HISTOGRAM_OFF_CORRECTION_SHA256, render.RGB_LUT_SHA256[2.0]),
    ({"ApplyHistogram": False, "ApplyUSM": False},
     "24ed74e7467add6a45ed112d205ece8074be429c171ad4c4a173373accc53b8d",
     direct._DIRECT_HISTOGRAM_USM_OFF_CORRECTION_SHA256, render.RGB_LUT_SHA256[2.0]),
)


def saved_modern_cases():
    """Replay only the retained graph inputs. No source or pixel verification."""
    path = Path(__file__).with_name("direct_graph_composition_evidence.json")
    stored = json.loads(path.read_text())["cases"]
    results = []
    base = ({}, _MODERN_BASE_SHA256, direct._DIRECT_USM_ON_CORRECTION_SHA256, direct._DIRECT_LUT_SHA256)
    for _, source_hash, correction_hash, table in (base, *_MODERN_CHANGES):
        row, = (case for case in stored if case.get("source_sha256") == source_hash)
        if (row["correction_sha256"], row["expected_native_sha256"]) != (correction_hash, table):
            raise ValueError(f"saved modern provenance changed for {row['name']}")
        results.append(compare(row["name"], row["inputs"], table,
                               saved_source_sha256=source_hash,
                               saved_correction_sha256=correction_hash,
                               verification="saved graph inputs only"))
    return results


def source_cases(samples, variants, modern):
    cases = [
        (samples / "color_negative.fff",
         "e15fbef9a35c8647860ef0fdbfb63a7cca27669cfd3377e397d32ddc99f7a976", direct._LEGACY_DIRECT_LUT_SHA256),
        (samples / "color_positive.fff", SOURCES["color_positive.fff"], direct._POSITIVE_DIRECT_LUT_SHA256),
        (samples / "black&white.fff", SOURCES["black&white.fff"], direct._BW_DIRECT_LUT_SHA256),
    ]
    expected = (direct._POSITIVE_DIRECT_LINEAR_MASTER_LUT_SHA256, direct._BW_DIRECT_LUT_SHA256,
                direct._BW_SHADOW0_DIRECT_LUT_SHA256, direct._BW_SHADOW0_GRAY127_DIRECT_LUT_SHA256,
                direct._BW_SHADOW0_GRAY2_127_DIRECT_LUT_SHA256,
                direct._BW_SHADOW0_HIGHLIGHT15104_DIRECT_LUT_SHA256, direct._BW_MIXED_ANCHORS_DIRECT_LUT_SHA256)
    cases.extend((variants / record[3], record[4], table) for record, table in zip(VARIANTS, expected))
    if modern is not None:
        cases.append((modern, _MODERN_BASE_SHA256, direct._DIRECT_LUT_SHA256))
    results = []
    for source, source_hash, table in cases:
        assert sha256(source.read_bytes()) == source_hash, source
        fff = read_scanner_fff(source, load_ifd0_pixels=False)
        correction = fff.settings["ImageCorrection"]
        results.append(compare(source.name, correction, table, source_sha256=source_hash,
                               history_index=fff.current_ix,
                               correction_sha256=direct.correction_fingerprint(correction)))
    if modern is None:
        return results
    original = modern.read_bytes()
    for fields, source_hash, correction_hash, table in _MODERN_CHANGES:
        document = read_c519(original)
        correction = document["ImageSettings"][document["CurrentIx"]]["ImageCorrection"]
        correction.update(fields)
        assert sha256(replace_c519(original, document)) == source_hash
        assert direct.correction_fingerprint(correction) == correction_hash
        results.append(compare(f"modern-{fields}", correction, table, source_sha256=source_hash,
                               correction_sha256=direct.correction_fingerprint(correction)))
    return results


def negative_controls(cases):
    indexed = {row["name"]: row for row in cases}
    controls = []

    def different(name, base, changes, **options):
        original = indexed[base]["inputs"]
        modified = {**deepcopy(original), **changes}
        a = selected_curve_graph(original)
        b = selected_curve_graph(modified, **options)
        count = int(np.count_nonzero(a != b))
        assert count > 0, name
        controls.append({"name": name, "reference_case": base, "differing_entries": count})

    different("disabled-histogram-wrongly-retains-gamma", "histogram-disabled-stored-gamma-2.2",
              {"ApplyHistogram": True, "Shadow": [0] * 4, "Gray": [128] * 4, "Highlight": [16383] * 4})
    different("disabled-curves-wrongly-retains-master", "portra-curves-disabled", {"ApplyCurves": True})
    different("omit-output-endpoints", "dotcolor-25-230", {"DotColor": [0] * 7 + [255] * 7})
    different("omit-enhanced-shadow", "enhanced-shadow", {"EnhancedShadow": False})
    gray_case = "black-and-white-index17-shadow0-gray-g127.fff"
    if gray_case in indexed:
        different("round-gray-mean-up", gray_case, {}, gray_output=(128, 128, 128))
        different("ignore-common-gray-anchor", gray_case, {}, gray_output=(128, 127, 128))
        different("remove-mixed-channel-endpoints", "black-and-white-index17-mixed-anchors.fff",
                  {"Shadow": [0] * 4, "Highlight": [15040] * 4})
    return controls


def retained_graphs(oracle):
    """Read four pinned typed artifacts; no binary dependency."""
    rows = []
    for relative, gamma, capture_hash in (
        ("c519-graph-002/rgb-luts.bin", 2.2, "d874ff4cea3a4fb17bc81b74ae3f1d2ae442a11fafc8b936adc27329af4739af"),
        ("c519-graph-003/rgb-luts.bin", 2.0, "f00fa027b7334d81b2238e1f671da04f5120a820786efdef16b744d9d9b2847e"),
        ("c519-gamma18-full/capture/rgb-luts.bin", 1.8, "8517d9c670e34a106696354dfd028f435471031254f6c5c928571b2241e48e39"),
        ("c519-gamma24-full/capture/rgb-luts.bin", 2.4, "0eb369561edef1fd1bb2d81fd71582e013ec2ce924cfe77898ac4f9cd7b3921a"),
    ):
        path = oracle / "evidence" / relative
        raw = path.read_bytes()
        assert sha256(raw) == capture_hash
        control = struct.unpack_from("<I", raw)[0]
        assert control in (0x2027F, 0x4027F)
        version = control >> 16
        stored_gamma = struct.unpack_from("<f", raw, 4 + 0x52C)[0]
        assert stored_gamma == float(np.float32(gamma))
        position = 4 + 0x1300
        gray, wrappers = [], []
        for offset in list(range(8, 0x44, 4)) + list(range(0x50, 0x84, 4)):
            observed, pointer = struct.unpack_from("<II", raw, position)
            position += 8
            assert observed == offset
            if not pointer:
                continue
            body = raw[position:position + 32]
            position += 32
            vtable = struct.unpack_from("<I", body)[0]
            if vtable == 0x707197DC:
                position += 0xE4
            elif vtable == 0x70719794:
                body += raw[position:position + 0x14]
                position += 0x14
                wrappers.append(struct.unpack_from("<HHHHffII", body, 0x1C))
            else:
                assert vtable in (0x70719944, 0x70719824, 0x7071974C, 0x707198B4, 0x707198FC, 0x7071986C)
                if vtable in (0x707198FC, 0x7071986C):
                    parameters = struct.unpack_from("<ff", raw, position)
                    position += 8
                    if offset in (0x68, 0x6C, 0x70):
                        gray.append(parameters)
                if (struct.unpack_from("<I", body, 0x14)[0]
                        and (version == 4 or vtable != 0x707198B4)):
                    if offset in (0x68, 0x6C, 0x70):
                        assert sha256(raw[position:position + 32768]) == "139bab194f43b3569309d8192131d6ce7e6a8ae863607603999f9590c640b2a5"
                    position += 32768
        assert len(raw) - position == (98304 if version == 4 else 0)
        assert gray == [(128.0, 128.0)] * 3
        assert wrappers == [(0, 16383, 0, 16383, 1.0, 1.0, 1, 1)] * 3
        row = {"capture": str(path.relative_to(oracle)), "capture_sha256": capture_hash,
               "gamma": gamma, "captured_stored_gamma": stored_gamma,
               "captured_gray_input_output": gray,
               "captured_wrapper_fields": wrappers,
               "manager_residual": "None observed: GrayIn and GrayOut are 128 and all three captured Gray tables are identity."}
        if version == 4:
            captured = np.frombuffer(raw, dtype="<u2", count=49152, offset=position).reshape(3, 16384)
            generated = selected_curve_graph(neutral(gamma))
            differences = int(np.count_nonzero(captured != generated))
            assert differences == 0
            row.update(entries=int(captured.size), differences=differences,
                       captured_tail_sha256=sha256(raw[position:]))
        else:
            row["final_table_comparison"] = "No final table in this version-2 artifact. Component/state checks only."
        rows.append(row)
    return rows


def audit(samples=None, variants=None, modern=None, oracle=None, *, saved_modern=False):
    if (samples is None) != (variants is None):
        raise ValueError("--samples and --variants are required together")
    if modern is not None and saved_modern:
        raise ValueError("choose --modern or --saved-modern")
    if (samples is not None) != (modern is not None or saved_modern):
        raise ValueError("source audit requires --samples, --variants and either --modern or --saved-modern")
    cases = [compare(name, correction, expected) for name, correction, expected in component_cases()]
    if samples is not None:
        cases += source_cases(samples, variants, modern)
    if saved_modern:
        cases += saved_modern_cases()
    distinct = len({row["expected_native_sha256"] for row in cases})
    return {"scope": "Offline comparison with retained evidence only; no production admission changes.",
            "cases": cases, "entries_compared": sum(row["entries"] for row in cases),
            "distinct_native_table_hashes": distinct, "distinct_table_entries": distinct * 49152,
            "retained_evidence_mismatches": [],
            "negative_controls": negative_controls(cases),
            "retained_typed_graphs": retained_graphs(oracle) if oracle else [],
            "remaining_boundary": "No nonneutral manager Gray compensation is established by the retained typed captures; automatic initialization remains unresolved."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("samples", "variants", "oracle", "output"):
        parser.add_argument(f"--{name}", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--modern", type=Path, help="full original Superia base FFF")
    source.add_argument("--saved-modern", action="store_true",
                        help="replay four saved Superia table inputs without verifying the original photos")
    args = parser.parse_args()
    try:
        result = audit(args.samples, args.variants, args.modern, args.oracle,
                       saved_modern=args.saved_modern)
    except ValueError as error:
        parser.error(str(error))
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text)
    print(text, end="")
