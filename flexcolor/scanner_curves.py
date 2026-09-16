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
