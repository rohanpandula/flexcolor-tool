"""C519 white balance for the admitted identity-profile mosaic cases only."""

import math


# Only the Robertson knots touched by the observed temperatures. Each entry
# gives CIE 1960 u, v and the slope of the isotherm at reciprocal megakelvin.
# The 325 row is intentionally the value recorded in this FlexColor version.
_KNOTS = {
    100: (0.19032, 0.29326, -0.47888),
    150: (0.19962, 0.30921, -0.70471),
    175: (0.20525, 0.31647, -0.84901),
    250: (0.22511, 0.33439, -1.4512),
    300: (0.24010, 0.34308, -2.0637),
    325: (0.24702, 0.34655, -2.4681),
    500: (0.30505, 0.35907, -11.324),
}

# The prior native integers remain independent admission and precision checks.
# Keep the plist spellings distinct, particularly positive and negative zero.
_EXPECTED = {
    (2000, None): (4096, 5219, 35956),
    (3200, None): (4096, 4339, 9707),
    (3200, 0.0): (4096, 4339, 9707),
    (3200, 0.01): (4096, 4532, 7691),
    (3200, -0.01): (4096, 4157, 13318),
    (4000, None): (4096, 4136, 6418),
    (6500, None): (4741, 4594, 4096),
    (10000, None): (6292, 6125, 4096),
}
_BYPASS = ((None, None), (None, 0.01), (0, 0.0))


def supported(temperature, tint) -> bool:
    if temperature is not None and type(temperature) is not int:
        return False
    if tint is not None and (type(tint) is not float or tint.hex() == "-0x0.0p+0"):
        return False
    return (temperature, tint) in _BYPASS or (temperature, tint) in _EXPECTED


def _unit(x, y):
    length = math.hypot(x, y)
    return x / length, y / length


def _gains(temperature, tint):
    """Identity XYZ response, after validated Kelvin and Tint selection."""
    reciprocal = 1_000_000.0 / temperature
    left = 25 * math.floor(reciprocal / 25)
    right = 25 * math.ceil(reciprocal / 25)
    u, v, slope = _KNOTS[left]
    if left != right:
        u1, v1, slope1 = _KNOTS[right]
        f = (reciprocal - left) / (right - left)
        u = (1 - f) * u + f * u1
        v = (1 - f) * v + f * v1
        if tint:
            # Nonzero Tint is only admitted at 3200 K, between two knots.
            # Interpolating raw slopes instead changes the applied gains.
            a, b = _unit(1, slope)
            c, d = _unit(1, slope1)
            du, dv = _unit((1 - f) * a + f * c, (1 - f) * b + f * d)
            u += tint * du
            v += tint * dv

    denominator = 2 * u - 8 * v + 4
    x, y = 3 * u / denominator, 2 * v / denominator
    response = (x, y, 1 - x - y)
    peak = max(response)
    return tuple(peak / value for value in response)


def multipliers(temperature: int | None, tint: float | None):
    """Build shift-12 Bayer gains or preserve the native bypass."""
    if not supported(temperature, tint):
        raise ValueError(f"unsupported ColorTemperature/Tint: {temperature!r}, {tint!r}")
    if (temperature, tint) in _BYPASS:
        return None
    result = tuple(math.trunc(gain * 4096) for gain in _gains(temperature, tint))
    if result != _EXPECTED[temperature, tint]:
        raise ValueError("generated ColorTemperature/Tint gains differ from native reference")
    return result
