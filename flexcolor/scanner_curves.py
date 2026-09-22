"""Recovered native raw film-curve constructors.

Ported from the original checkout's 2026-09-05 constructor research.
The scanner renderer separately gates settings and verifies complete LUT hashes.
"""

import base64
import hashlib
import lzma
import math
from functools import cache

import numpy as np


# Native readonly tone constants at 0x706de118 in FlexColor 4.8.9 DLL SHA256
# 429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4.
# The 1025 doubles are exactly integers/100000, stored as compressed uint16
# increments. This is the native algorithm input, not a generated 65536-entry LUT.
_TONE_SHA256 = "1e9cdec6b5d3357f0b100f399a2c00839d2dbc4f4e75a3a6cebb6952afffa491"
_TONE_B85 = (
    "{Wp48S^xk9=GL@E0stWa761SMbT8$j;0OT%2VDRFVK#erjW6gT^Fuv%4FGs^nR$I{%Kd{sXCR76!8Wi$VnesRS?Q-kG_k{;jw9Lu"
    "cTNb`vd_F^^lHoiXSf5Y4*vVqNIlr{mcD$?{y#MUztNZ6ERY)B3+~_{lsl(EbLoB+QYZ_#7f56FaE^nTy>uZakY}usvhRRx2XSaT"
    "Je((#1BbL{h4v!torDnJHa+YR)xTG-%IobJNV8B(@cmW+F12W&Ih&|XcuB|G0Vm^t_UfKW!bCkB&;mTo{$dO=$a&Ph%P4X1lwmX0"
    "%%E0@lAWKRN}XoDVpGZQVIfxk@Ww)$+O28-k!afuWn&eG(?w)`lJaRMf6f}HIScWU_vUv0fWMl(uziZ+XwSI~My94o%K8ad2Zru!"
    "*By-}F54|5GQYn6u8*ThHO_@YC+U6&5<lU{BC5hS&#ON!cD`R14zOz-{8j8AS8F<~9L4u4a2G8VrvWRo?T?G<$z5=rd2VCmdg(=e"
    "<g_hmkQb2i$49Hfgz}GfkWhx-$(~f9#I@~>e50kW5F=vh4tb=o%5^1iQ`S{6o&0pD@xJ$(qEe3fk3c@#$VOOEToGO6J=Er#=X?LN"
    "+PsDZfy)N2v6{mdsIMIIp%ph+{nh6>8nf)lOozPrq;N!V*<)EDg4%H;OAJ&IS;a22=Zm*p=t*=>$E5(YjQg^;DhL1o6h9N(=jirI"
    "00E-}f)D@zoy;rpvBYQl0ssI200dcD"
)


@cache
def _tone_table():
    increments = np.frombuffer(
        lzma.decompress(base64.b85decode(_TONE_B85)), dtype="<u2"
    )
    if len(increments) != 1025:
        raise ValueError("invalid native tone constants length")
    table = np.cumsum(increments, dtype=np.uint32).astype("<f8") / 100000.0
    if hashlib.sha256(table.tobytes()).hexdigest() != _TONE_SHA256:
        raise ValueError("native tone constants hash mismatch")
    table.flags.writeable = False
    return table


def natural_second_derivatives(x, y):
    count = len(x)
    second = np.zeros(count, dtype=np.float64)
    work = np.zeros(count, dtype=np.float64)
    for i in range(1, count - 1):
        span = x[i + 1] - x[i - 1]
        sigma = (x[i] - x[i - 1]) / span
        pivot = sigma * second[i - 1] + 2
        second[i] = (sigma - 1) / pivot
        slope = (y[i + 1] - y[i]) / (x[i + 1] - x[i]) - (y[i] - y[i - 1]) / (
            x[i] - x[i - 1]
        )
        work[i] = (6 * slope / span - sigma * work[i - 1]) / pivot
    for i in range(count - 2, -1, -1):
        second[i] = second[i] * second[i + 1] + work[i]
    return second


def interpolate(x, y, second, query):
    high = int(np.searchsorted(x, query, side="right"))
    high = min(max(high, 1), len(x) - 1)
    low = high - 1
    span = x[high] - x[low]
    a = (x[high] - query) / span
    b = (query - x[low]) / span
    curve = (
        ((a * a * a - a) * second[low] + (b * b * b - b) * second[high])
        * (span * span)
        / 6
    )
    return a * y[low] + b * y[high] + curve


def precondition(x, y, scale):
    xs = list(x)
    ys = list(y)
    for i in range(1, len(xs)):
        high = 2 * (1 - scale)
        value = 2 * scale * x[i] if x[i] < scale else high * x[i] + (1 - high)
        xs[i] = value
        ys[i] = y[i] * value / x[i]
    return xs, ys


def exposure_transfer(value, exponent):
    power = math.pow(2.0, exponent)
    if value <= 0.25:
        return power
    k = (1 - power) * 1.7777777777777777
    base = power - 0.5 * k
    polynomial = (k * value + base) * value
    remainder = (1 - k) - base
    return (polynomial + remainder) / value


def tone_transfer(value, strength, table):
    if value <= 1e-7:
        return 0.0
    scaled = value * 1024
    index = min(max(int(scaled), 0), 1023)
    fraction = scaled - index
    interpolated = (1 - fraction) * table[index] + fraction * table[index + 1]
    curve = math.pow(interpolated, 1.8)
    return (strength * curve + (1 - strength) * value) / value


def observed_curve4():
    # Native 70321e20 receives (.76, 4.1, 48.); contrast 48/50 is .96.
    output = []
    for i in range(65536):
        value = math.pow(i / 65536.0, 1 / 4.1) * 65536.0
        if value < 32768.0:
            value = ((value * value) * 0.96 / 32768.0 - 0.96 * value) + value
        elif value > 32768.0:
            distance = 65536.0 - value
            value = (
                -((0.96 / (65536.0 - 32768.0) * distance) * distance) + 0.96 * distance
            ) + value
        value = math.pow(value / 65536.0, 1 / 0.76) * 65536.0
        output.append(min(max(int(value), 0), 65535))
    return np.array(output, dtype="<u2")


def raw_lut(film_curve):
    """Construct observed native raw-correction LUTs; caller hash-gates."""
    if film_curve == 4:
        return observed_curve4()
    if film_curve not in (1, 2, 3):
        raise ValueError(f"unsupported FilmCurve: {film_curve}")
    table = _tone_table()
    points = {
        1: [0.0, 0.125, 0.25, 0.5, 0.75, 1.0],
        2: [0.0, 0.0859375, 0.21875, 0.5, 0.76171875, 1.0],
        3: [0.0, 0.05859375, 0.1875, 0.5, 0.78125, 1.0],
    }
    x, y = precondition(
        [0.0, 0.125, 0.25, 0.5, 0.75, 1.0],
        points[film_curve],
        math.pow(0.18, 0.45454545454545453),
    )
    x = np.array(x)
    y = np.array(y)
    second = natural_second_derivatives(x, y)
    exposure = math.log(math.pow(0.501953125, 2.2) / 0.18) / math.log(2.0)
    output = []
    for i in range(65536):
        value = i / 65536.0
        value = exposure_transfer(value, exposure) * value
        value = exposure_transfer(value, 0.5) * value
        value = tone_transfer(value, 0.25, table) * value
        value = exposure_transfer(value, -exposure) * value
        value = math.pow(value, 0.45454545454545453)
        ratio = interpolate(x, y, second, value) / value if value > 1e-7 else 0.0
        output.append(min(max(int(ratio * value * 65536), 0), 65535))
    return np.array(output, dtype="<u2")


def point_curve_lut(xs: tuple[int, ...], ys: tuple[int, ...]) -> np.ndarray:
    """Replay native CPointCurve's anchored 2–10-point, 14-bit constructor.

    Point count selects the spline order; four points give a cubic. This
    component does not establish which profile/channel curve the manager uses.
    """
    if (
        type(xs) is not tuple or type(ys) is not tuple
        or not 2 <= len(xs) <= 10 or len(xs) != len(ys)
        or any(type(value) is not int for value in (*xs, *ys))
        or any(value < 0 or value > 255 for value in (*xs, *ys))
        or (xs[0], ys[0], xs[-1], ys[-1]) != (0, 0, 255, 255)
        or any(left >= right for left, right in zip(xs, xs[1:]))
    ):
        raise ValueError("unsupported C519 anchored point curve")
    if xs == ys:
        result = np.arange(16384, dtype="<u2")
        result.flags.writeable = False
        return result

    count = len(xs)
    knots = (0,) * count + (1,) * count

    @cache
    def basis(index, order, t):
        if order == 1:
            return float(knots[index] <= t < knots[index + 1])
        left = right = 0.0
        left_span = knots[index + order - 1] - knots[index]
        right_span = knots[index + order] - knots[index + 1]
        if left_span:
            left = (t - knots[index]) / left_span * basis(index, order - 1, t)
        if right_span:
            right = (knots[index + order] - t) / right_span * basis(index + 1, order - 1, t)
        return left + right

    result = np.full(16384, -1, dtype=np.int32)
    previous_x = previous_y = 0

    def fill(x, y):
        dx, dy = x - previous_x, y - previous_y
        for offset in range(dx + 1):
            result[previous_x + offset] = previous_y + math.trunc(offset * dy / dx)

    t = 0.0
    step = 1.0 / 16383.0
    for sample in range(16383):
        x = y = 0
        for index, (point_x, point_y) in enumerate(zip(xs, ys)):
            weight = basis(index, count, t)
            x = math.trunc(x + 64 * point_x * weight)
            y = math.trunc(y + 64 * point_y * weight)
        if sample and x > previous_x:
            fill(x, y)
        previous_x, previous_y = x, y
        t += step
        basis.cache_clear()
    if previous_x < 16383:
        fill(16383, 16383)
    if np.any(result < 0):
        raise ValueError("native C519 point LUT has unassigned entries")
    result = result.astype("<u2")
    result.flags.writeable = False
    return result


def highshadow_curve_lut(
    child: np.ndarray, shadow: int, highlight: int, *,
    output_shadow: int = 0, output_highlight: int = 16383,
    shadow_mode: int = 1, highlight_mode: int = 1,
) -> np.ndarray:
    """Apply native CHighShadow, bypassing the child outside its input span."""
    from .inversion import _c519_highshadow_input

    child = np.asarray(child)
    if (
        child.shape != (16384,) or child.dtype.kind not in "ui"
        or int(child.min()) < 0 or int(child.max()) > 16383
        or any(type(value) is not int for value in (
            shadow, highlight, output_shadow, output_highlight,
            shadow_mode, highlight_mode,
        ))
        or not 0 <= shadow < highlight <= 16383
        or not 0 <= output_shadow <= output_highlight <= 16383
        or shadow_mode not in (0, 1, 2) or highlight_mode not in (0, 1, 2)
    ):
        raise ValueError("unsupported C519 high/shadow curve")
    source = np.arange(16384, dtype=np.int64)
    normalized = _c519_highshadow_input(source, shadow, highlight)
    scale = float(np.float32((output_highlight - output_shadow) / 16383))
    result = np.trunc(child[normalized].astype(np.float64) * scale + output_shadow).astype("<u2")
    below, above = source < shadow, source >= highlight
    if shadow_mode == 1 and shadow:
        result[below] = source[below] * output_shadow // shadow
    else:
        result[below] = output_shadow if shadow_mode == 0 else 0
    if highlight_mode == 1:
        result[above] = output_highlight + (
            (source[above] - highlight) * (16383 - output_highlight)
            // (16384 - highlight)
        )
    else:
        result[above] = output_highlight if highlight_mode == 0 else 16383
    result.flags.writeable = False
    return result
