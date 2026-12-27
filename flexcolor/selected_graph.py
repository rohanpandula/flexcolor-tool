"""Experimental selected-curve constructor shared with offline comparisons."""

import math

import numpy as np

from .inversion import (
    _C519_CHANNEL_NEGATIVE_POINTS,
    _C519_GLOBAL_NEGATIVE_POINT,
    _c519_gamma_lut,
    _c519_limit_rising_slope,
    _c519_outer_negative_lut,
    _c519_single_point_lut,
)
from .scanner_curves import highshadow_curve_lut, point_curve_lut


def selected_curve_graph(correction, *, gray_output=None):
    """Research graph for selected endpoints, without automatic initialization.

    Endpoints and Gray must already have their effective constructor values.
    The manager branch at 0x702D48EE is bypassed on both negative film
    types. For positives with manager compensation, supply gray_output. This does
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
    # 0x702D4887..0x702D48AA uses the float32 mean, truncated toward
    # zero. The three byte values sum to at most 765. Integer division
    # gives the same result for every possible sum.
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
