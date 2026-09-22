#!/usr/bin/env python3
"""Offline complete-domain direct-color checks and Gamma=0 range audit.

The Gamma=0 component here is an instruction-derived candidate, not a native
capture. Its safe-subset comparison conditions on the preceding captured tail
word because the native rising-step limiter carries state across unsafe reads.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import lzma
import math
from pathlib import Path

import numpy as np

from flexcolor import scanner_direct as direct
from flexcolor._scanner_positive_data import (
    POSITIVE_DIRECT_LINEAR_MASTER_RGB_LUTS_B85,
    POSITIVE_DIRECT_RGB_LUTS_B85,
    POSITIVE_DIRECT_USM_GATE_B85,
    POSITIVE_DIRECT_USM_TONE_B85,
)
from flexcolor.inversion import (
    _C519_CHANNEL_NEGATIVE_POINTS,
    _C519_GLOBAL_NEGATIVE_POINT,
    _c519_gamma_lut,
    _c519_limit_rising_slope,
    _c519_outer_negative_lut,
    _c519_single_point_lut,
)
from flexcolor.scanner_curves import highshadow_curve_lut, point_curve_lut
from flexcolor.scanner_render import RGB_LUT_SHA256, _GAMMA_0_RGB_LUTS_B85


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def gamma_zero_component():
    """Replay pow, signed FISTP, then low-word truncation without saturation."""
    exponent = 1.0 / (1.0 - (2.0 - 0.0) * 0.8)
    with np.errstate(divide="ignore"):
        values = 16383.0 * np.power(np.arange(16384) / 16383.0, exponent)
    finite_int32 = np.isfinite(values) & (values >= -(2**31)) & (values < 2**31)
    # Invalid x87 FISTP returns integer indefinite (0x80000000), whose low
    # 16 bits are zero. The native builder copies only those low bits.
    words = np.where(finite_int32, values, 0).astype(np.int64) & 65535
    return words.astype("<u2"), int(np.count_nonzero(~finite_int32))


def selected_curve_graph(correction, *, gray_output=None):
    """Research graph for selected endpoints, without automatic initialization.

    Endpoints and Gray must already have their effective constructor values.
    Native color-manager Gray compensation is not reconstructed here; callers
    can provide the observed three-channel gray_output explicitly. This does
    not admit a new scanner setting and does not include post-LUT processing.
    """
    gamma, film_type = correction["Gamma"], correction["FilmType"]
    if type(gamma) not in (int, float):
        raise ValueError("Gamma must be a finite number")
    with np.errstate(over="ignore"):
        stored_gamma = float(np.float32(gamma))
    if (not math.isfinite(gamma)
            or not math.isfinite(stored_gamma) or stored_gamma <= 0.75
            or type(film_type) is not int or film_type not in (0, 1, 2)):
        raise ValueError("research graph requires finite positive-exponent Gamma and FilmType 0/1/2")
    if correction.get("Contrast", 0) or correction.get("Brightness", 0):
        raise ValueError("combined Contrast/Brightness requires an independent graph capture")
    histogram_active = correction.get("ApplyHistogram", True)
    curves_active = correction.get("ApplyCurves", True)
    if type(histogram_active) is not bool or type(curves_active) is not bool:
        raise ValueError("Histogram and Curves gates must be Boolean")
    dots = correction.get("DotColor", [0] * 7 + [255] * 7)
    if (correction.get("EndPoints", [1, 1]) != [1, 1]
            or dots not in ([0] * 7 + [255] * 7, [25] * 7 + [230] * 7)):
        raise ValueError("research graph requires proven uniform output endpoints")
    if not histogram_active and dots != [0] * 7 + [255] * 7:
        raise ValueError("disabled Histogram with DotColor has no retained graph proof")
    enhanced = correction.get("EnhancedShadow", False)
    if type(enhanced) is not bool:
        raise ValueError("EnhancedShadow must be Boolean")
    curves = []
    selected_curves = correction["Gradations"] if curves_active else [
        {"Points": [{"X": 0, "Y": 0}, {"X": 255, "Y": 255}]}
    ] * 7
    if type(selected_curves) is not list or len(selected_curves) != 7:
        raise ValueError("expected seven selected Gradations")
    for item in selected_curves:
        points = item["Points"]
        curves.append(point_curve_lut(tuple(p["X"] for p in points), tuple(p["Y"] for p in points)))
    fields = {}
    for name, maximum in (("Shadow", 16383), ("Gray", 255), ("Highlight", 16383)):
        values = correction[name] if histogram_active else {
            "Shadow": [0] * 4, "Gray": [128] * 4, "Highlight": [16383] * 4,
        }[name]
        if (type(values) is not list or len(values) != 4
                or any(type(v) is not int or not 0 <= v <= maximum for v in values)):
            raise ValueError(f"invalid selected {name}")
        fields[name] = values
    if any(v == 0 for v in fields["Gray"][1:]):
        raise ValueError("Gray zero has no finite single-point constructor")
    if gray_output is None:
        gray_output = (sum(fields["Gray"][1:]) // 3,) * 3
    if (type(gray_output) is not tuple or len(gray_output) != 3
            or any(type(v) is not int or not 0 <= v <= 255 for v in gray_output)):
        raise ValueError("invalid constructor Gray output")
    identity = np.arange(16384, dtype=np.uint16)
    if not histogram_active:
        if film_type != 1 or any(np.any(curve != identity) for curve in curves):
            raise ValueError("disabled Histogram is proven only with FilmType 1 and identity curves")
        # Retained Gamma-2.1/2.2 Histogram-off captures select Gamma 2.0 too.
        gamma = 2.0
    source = identity if film_type == 0 else _c519_outer_negative_lut(enhanced_shadow=enhanced)
    child = curves[0][_c519_gamma_lut(gamma)]
    if film_type == 1:
        child = _c519_single_point_lut(*_C519_GLOBAL_NEGATIVE_POINT)[child]
    tables = []
    for channel in range(3):
        values = (
            _c519_single_point_lut(*_C519_CHANNEL_NEGATIVE_POINTS[channel])[child]
            if film_type == 1 else child
        )
        values = np.clip(
            values.astype(np.int32) + curves[channel + 1][values]
            - curves[channel + 4][values], 0, 16383,
        ).astype(np.uint16)
        values = _c519_single_point_lut(fields["Gray"][channel + 1], gray_output[channel])[values]
        wrapped = highshadow_curve_lut(
            values, fields["Shadow"][channel + 1], fields["Highlight"][channel + 1],
            output_shadow=dots[0] * 16383 // 255,
            output_highlight=dots[7] * 16383 // 255,
        )
        tables.append(_c519_limit_rising_slope(wrapped[source]))
    return np.stack(tables)


def source_graph_audit(samples):
    from flexcolor.scanner_fff import read_scanner_fff

    results = []
    for name, index, expected_source, expected_table in (
        ("color_negative.fff", None,
         "e15fbef9a35c8647860ef0fdbfb63a7cca27669cfd3377e397d32ddc99f7a976",
         direct._LEGACY_DIRECT_LUT_SHA256),
        ("color_positive.fff", None,
         "17ad0258bf6f3da2d8e821b60b79d2f9b0957c29ab6c7e454566d3b1fc3517bb",
         direct._POSITIVE_DIRECT_LUT_SHA256),
        ("color_positive.fff", 9,
         "17ad0258bf6f3da2d8e821b60b79d2f9b0957c29ab6c7e454566d3b1fc3517bb",
         direct._POSITIVE_DIRECT_LINEAR_MASTER_LUT_SHA256),
        ("black&white.fff", None,
         "c1d8c860377587e538d9dc1ab73fa1bce0bf52bc5467f13dae12dbf491c1af39",
         direct._BW_DIRECT_LUT_SHA256),
    ):
        source = Path(samples) / name
        assert sha256(source.read_bytes()) == expected_source
        fff = read_scanner_fff(source, load_ifd0_pixels=False)
        correction = (fff.settings if index is None else fff.all_settings[index])["ImageCorrection"]
        generated = selected_curve_graph(correction)
        digest = sha256(generated.astype("<u2", copy=False).tobytes())
        assert digest == expected_table, (name, index, digest)
        results.append({"source": name, "history_index": fff.current_ix if index is None else index,
                        "source_sha256": expected_source, "constructor_sha256": digest,
                        "entries": int(generated.size)})
    return results


def audit():
    table_cases = (
        ("modern_negative", direct.direct_rgb_luts, direct._DIRECT_RGB_LUTS_B85, "<u2"),
        ("legacy_negative", direct.legacy_direct_rgb_luts, direct._LEGACY_DIRECT_RGB_LUTS_B85, "<u2"),
        ("positive", direct.positive_direct_rgb_luts, POSITIVE_DIRECT_RGB_LUTS_B85, "<u2"),
        ("positive_linear_master", direct.positive_direct_linear_master_rgb_luts,
         POSITIVE_DIRECT_LINEAR_MASTER_RGB_LUTS_B85, "<u2"),
        ("positive_usm_tone", lambda: direct.direct_usm_tone_lut(50), POSITIVE_DIRECT_USM_TONE_B85, "<i4"),
        ("positive_usm_gate", direct.positive_direct_usm_gate_lut, POSITIVE_DIRECT_USM_GATE_B85, "u1"),
    )
    comparisons = []
    for name, builder, capture, dtype in table_cases:
        captured = lzma.decompress(base64.b85decode(capture))
        expected = np.frombuffer(captured, dtype=dtype)
        generated = builder().astype(dtype, copy=False).ravel()
        differences = int(np.count_nonzero(generated != expected))
        assert differences == 0, name
        comparisons.append({"name": name, "entries": int(expected.size),
                            "differences": differences, "sha256": sha256(captured)})

    component, invalid = gamma_zero_component()
    indices = component[_c519_outer_negative_lut()]
    safe = indices < 16384
    captured_bytes = lzma.decompress(base64.b85decode(_GAMMA_0_RGB_LUTS_B85))
    assert sha256(captured_bytes) == RGB_LUT_SHA256[0.0]
    captured = np.frombuffer(captured_bytes, dtype="<u2").reshape(3, 16384)
    global_negative = _c519_single_point_lut(*_C519_GLOBAL_NEGATIVE_POINT)
    differences = []
    for channel, point in enumerate(_C519_CHANNEL_NEGATIVE_POINTS):
        expected = _c519_single_point_lut(*point)[global_negative[indices[safe]]]
        previous = np.r_[16383, captured[channel, :-1]].astype(np.int32)
        expected = np.minimum(expected, previous[safe] + 64)
        differences.append(int(np.count_nonzero(expected != captured[channel, safe])))
    assert differences == [0, 0, 0]
    assert int(np.count_nonzero(~safe)) == 12089
    return {
        "direct_constructors": comparisons,
        "gamma_zero": {
            "status": "STATIC_OUT_OF_BOUNDS_WITH_CAPTURE_CONSISTENCY",
            "exponent": 1.0 / (1.0 - 2.0 * 0.8),
            "candidate_component_sha256": sha256(component.tobytes()),
            "invalid_int32_conversions": invalid,
            "component_maximum": int(component.max()),
            "component_outside_rgb14_entries": int(np.count_nonzero(component >= 16384)),
            "composed_outside_rgb14_indices": int(np.count_nonzero(~safe)),
            "composed_in_range_indices": int(np.count_nonzero(safe)),
            "safe_subset_differences_per_channel": differences,
            "captured_tail_sha256": sha256(captured_bytes),
            "limitation": "Safe comparisons use the preceding captured word for the +64 limiter; they do not reconstruct or validate out-of-bounds reads.",
        },
    }


def static_regions(binary):
    import pefile

    data = Path(binary).read_bytes()
    digest = sha256(data)
    if digest not in {
        "429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4",
        "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17",
    }:
        raise ValueError("unrecognized FlexColor DLL")
    pe = pefile.PE(data=data)
    regions = {}
    for name, start, end in (
        ("buffered_unchecked_word_getter", 0x702661F0, 0x702661FF),
        ("gamma_word_builder", 0x70266830, 0x702668CE),
        ("highshadow_evaluator", 0x70267720, 0x70267864),
        ("aggregate_evaluator", 0x70268210, 0x702682DF),
        ("usm_tone_builder", 0x7036D590, 0x7036D82C),
        ("usm_noise_gate_builder", 0x7036D9A0, 0x7036DA3E),
    ):
        offset = pe.get_offset_from_rva(start - 0x70000000)
        regions[name] = {"start": hex(start), "end_exclusive": hex(end),
                         "sha256": sha256(data[offset:offset + end - start])}
    return {"sha256": digest, "regions": regions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--samples", type=Path)
    args = parser.parse_args()
    result = audit()
    if args.binary:
        result["binary"] = static_regions(args.binary)
    if args.samples:
        result["source_derived_research_graphs"] = source_graph_audit(args.samples)
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text)
    print(text, end="")
