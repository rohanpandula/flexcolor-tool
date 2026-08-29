"""Bit-exact FlexColor 4.8.9 scanner renderer for the proven X5/949 path."""

from __future__ import annotations

import base64
from functools import cache
import hashlib
import lzma
import math
import struct

import numpy as np

from .scanner_fff import UnsupportedFFF
from .scanner_noise import reduce_aligned, reduce_unaligned
from .scanner_preprocess import correct_pixel_plane
from .scanner_selector import replay_selector


WIDTH = 72
HEIGHT = 56
STRIDE = 512
ACTIVE_WIDTH = 40
ACTIVE_HEIGHT = 24
PROVEN_ACTIVE_SIZES = {
    (ACTIVE_WIDTH, ACTIVE_HEIGHT),
    (42, 26),
    (80, 48),
    (96, 80),
    (104, 80),
}
_EXACT_ALIGNED_NOISE_WIDTHS = frozenset((72, 112, 128, 136))

_SUPPORTED_CORRECTION = {
    "Convert": False,
    "FilmType": 1,
    "InputProfile": "Flextight X5 & 949",
    "Mode": 1,
    "RGBProfile": "sRGB Color Space Profile.icm",
}
_SUPPORTED_CURVE_GAMMA = {(2, 2.2), (4, 2.0)}

_LUT0_B85 = b"""{Wp48S^xk9=GL@E0stWa8~^|S5YJf5;Q#*z$z1>dEhX0zUSE)&gr-pO?Oy}HHHBMU$wHjTI!zI2LCY8to-PNMB1HV)L0+T`sK3+|t1fn1VD@`B9ru-bJbrDJjRNc`Y=_9A#_wj|QSxN+*=P8s^)JbnX!MxSxisG}GUl70IBb5o@Y8<&$b?}j+}Kh^9Pxc!>E`6v;Wt2^bev;Gd5>nXi<AR=LV0`<B`&}FTJ-v+cx`_>17*J1bL9_xC*G5?mO6^ed$teh{D#0>8U~vd@#hE``M5AnUXtvrI_<vzO~|4qI6xh5sRAq~YT!<_@9nRNW6V+L)l^tw3K3p!g4hqd&4H^~YK;=+ZIvdj%{7Qk$tZid-GrIV7F>cMk>!vUC+3o9Uca(ExlLg<*u)nqD%5@U1qA28l%#NYBCos=>aQ5*as9>R6qNZe8v!*OXu7u)$7{q+IZj}p1}S>J25hSYi~BpZITj^c^?RnC;T#Z<`!n0odSx3ZdqHWx5EW*nbZ{HiHoU*9A!%R*RRPD+-)}dsZEn;mkwBL1235tJujoOwk{~8MD?d;I-qMM_=vq4{u%`Ka?*SE2JUh`0(~Timy7Wb44I~&QA3xNW<NXEV@=ZNAEBE#u7>BgZYVpx#2(cKxw#)S9=#5)}aMEDAXa4I8qz=4qTn+e{co=`+l)U~}QSm}eVN0C97nXWk8qG-_mY(q|gCmRWIA)>0m|q9-d<+d95$ZS~8-l~dnSE6TmT$I(Jy#ny^Arg#ULdlz1pX-wh5H}uz%3X0iekmrKDi0RPYI2#{>5*^R9dFb70KZu<4p6cU41U^R?{20KnP7iVrA~$>~dR4qY$VhZgVVdVn<>HgR!$UPGayAH`a?N+w_5WQUUMihSBG`d|d)*7)`DyS-V!FtWGg@%XI3UU|{ng@Tzkr$9rU0R@cd-5vq?xi#0m)h@7G+WroHmM5q_uW6h>z*N>E)87ycf9O$j9ZcX3(AS>1B0GlZ_m2JVp#?S8G)eJ%WQ2BbGIq$bNyw~j^zpI%eyq1Ky`7%*()JgP#)Gz?&P!wV<F}Au5^S0xK18JKkN^?2-a95j7pkz#$az26wst)SyU`jf`QZIAAtU8qE%8W^bD)qw6UZ55R9O-cH7C<MPt5Wq>2sfc#$V%|vuC&yjxiSDkitiE+Zdr8262gtoXatou(Q1`J(24NWF}d&Y?u(^pgy1%N5{q@I&w+({hS5gXHs~0GMumLT%2-&=KZ`0yxJc@=-?K2AwmUC<T3ftH{h3%=2`LLlK_#$3%i;ZiXVU4^0^0-J`reFv_RbgV;&*^dj!Q{m1WI?MrXr{UZC`){r(={*@r!itc#wKMdad^QTWReed?uhprU;G3ptCypg$Ny1vPB^tXMnb10%tJWbuKxD<>u!0E!{Bn^p3ymXgHQnk-cG;+7c2Zo;%#a<Wng-&Z_r}<u6cgk2s<<*zSaa(}o!=eK4blgubTwPN_eB@<v}UWt<Ce;~<NL`3+tP%|UEa&<Ng@E~4_haNI<PCrBvNllr^JwQ^#k*V_BzO?4s;1s9@MXv1v8gE=<8?NNn?NciM0GNK0w>|=MXoukohz}TEQS)s=j0xMNxDcuumt>`U<N@uuHY(THiAPY+QIUB*md>4K&swxPAysK-VqdG>8jusTLeShz9*TU7>q3AXInetMf)A#D2DiC9Yi^^I2h@d)!MupJTG9ECv>n*GLOl%C5RHzL0-*;Jc%r=$)XoE-7^~rJATdfHTHa<;;k$FUie=0b}19>P@CIV<{4&D`y0SzXT4ngqpLo=w-U7Y=iu96z3eXxE2K)<gQ`{VrL0ZsE!?0JJY{aZr7)`d4Pb<&Q1qqcQm7&1^pL#-8f)g}k`o~2pz_UW)r-zapI=o+KBT_fx>v@{sY^bk5uI0Y&^NOGel_Hx<PNj6ZqiiuJ;4j7$61eD-#mkA%US@gp|IWY^BoylzX^rA6zOTCtb?NW5J7XC0*-L8Zu9b`7AcH|A_-F=W`DP;hU21@f&?ab-%(ZDY3X=yncZ}Y5}u-?ovFe9MDP9nanr%w}lBsHJ7+fLl!4>eN<GsmE%-0&V~S{Ym<LhsC=qHHtS;oW-*sHuUkfno?-S(pPikd<Ene?gFFLYAXMO_J(0nBH532q!@E3UpVW^DLB)(;Zgj)aYKse8?;<U5<+K&9tXokd;A}0pFWPtzZBG6u$n?GB+>OH2K+Q%dBExu=;fhp9Yz??%}8-czDra4?J==-$J(V6O;yJ)#zV$L9;C-W$8J@Bhblia^P!TTHt85=;9%JtlN3fnnB+<*1xgGy3&?yOQ&y+HegE^iz9vykU%-iK&9grz_rsS40B|rvA5RBu8R^+%oc0)3(`c&-~byxBVKG6Cwa2pV6`lIG9jsr-=X911UY!raiseSM)8?uWcWSDZI!RsBgVj;?L#byioJa&2t@}m95@e9eT6erAT)ldGjxLcBr{7pz6IKDFqPgX=q8UK@}UWQcFzm*VB8dll12ARU)c|dunKkE9Hn8x;1Zo{EMu)VI@L=u5zTp?vg-UWP*<VTJ36Nv7>->1tT~)gz!IzCQkEW_-^du!lgG6H00000ubIGO5U^qK00HF>fPe%5f}xCWvBYQl0ssI200dcD"""


def fail(message: str) -> None:
    raise UnsupportedFFF(message)


def validate_supported(fff) -> tuple[int, int, int, int, int, int]:
    """Reject every scanner/render configuration not proven bit-exact."""
    acquisition = fff.acquisition or {}
    keys = ("raw_width", "raw_height", "left", "top", "right", "bottom")
    try:
        geometry = tuple(int(acquisition[key]) for key in keys)
    except (KeyError, TypeError, ValueError):
        fail("exact renderer requires complete B4C7 crop geometry")
    full_w, full_h, left, top, right, bottom = geometry
    active_w, active_h = full_w - left - right, full_h - top - bottom
    if min(full_w, full_h, left, top, right, bottom) < 0 or active_w <= 0 or active_h <= 0:
        fail(f"invalid B4C7 crop geometry {geometry}")
    if (left, top, right, bottom) != (4, 4, 4, 4):
        fail("exact renderer requires four-pixel B4C7 crop margins")
    mosaic = getattr(fff, "mosaic_u16", None)
    if mosaic is None or mosaic.shape != (full_h, full_w):
        fail(f"exact renderer requires a {full_w}x{full_h} B4C3 sample plane")
    active = getattr(fff, "active_mosaic_u16", None)
    if active is None or active.shape != (active_h, active_w):
        fail(f"exact renderer requires a {active_w}x{active_h} active B4C3 crop")
    if (active_w, active_h) not in PROVEN_ACTIVE_SIZES:
        fail(f"exact renderer requires a proven active B4C3 size, got {active_w}x{active_h}")
    for key, expected in (("orientation", 0), ("gains", (1.0, 1.0, 1.0))):
        if acquisition.get(key) != expected:
            fail(f"exact renderer requires B4C7 {key}={expected!r}")
    correction = (fff.settings or {}).get("ImageCorrection")
    if isinstance(correction, dict):
        correction = {key: value for key, value in correction.items() if key != "EmbedProfile"}
        curve_gamma = (correction.pop("FilmCurve", None), correction.pop("Gamma", None))
    else:
        curve_gamma = None
    if correction != _SUPPORTED_CORRECTION or curve_gamma not in _SUPPORTED_CURVE_GAMMA:
        fail("exact renderer does not support the selected C519 ImageCorrection")
    return geometry


def f32(value: float) -> float:
    """Round one operation result to native IEEE-754 binary32."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


AP_RECIPROCAL = f32(1.0 / 10535.0)
def ap_filter(source: np.ndarray, phase0: int = 0) -> np.ndarray:
    """Exact 0x7057CB80 highlight repair, including float32 rounding."""
    result = np.asarray(source, dtype=np.uint16).copy()
    height, width = result.shape
    if height < 2 or width < 2:
        fail("AP filter needs at least a 2x2 sample plane")

    for y in range(height):
        armed = False
        alpha = 0.0
        for x in range(width):
            phase = (phase0 + (x & 1) - 2 * (y & 1)) & 3
            pixel = int(result[y, x])
            if phase in (0, 3):
                armed = pixel > 55000
                if armed:
                    alpha = f32((pixel - 55000) * AP_RECIPROCAL)
                continue
            if not armed or pixel == 65535:
                continue

            xm = 1 if x == 0 else x - 1
            xp = width - 2 if x == width - 1 else x + 1
            ym = 1 if y == 0 else y - 1
            yp = height - 2 if y == height - 1 else y + 1
            neighbors = [
                int(result[ym, xm]), int(result[yp, xm]),
                int(result[ym, xp]), int(result[yp, xp]),
            ]
            mean = f32(0.25 * sum(neighbors))
            limit = abs(f32(pixel - mean))
            kept = [value for value in neighbors if abs(f32(mean - value)) < limit]
            if kept:
                total = 0.0
                for value in kept:
                    total = f32(total + value)
                average = f32(total / len(kept))
            else:
                average = f32(pixel)

            output = f32((1.0 - alpha) * pixel + alpha * average)
            result[y, x] = 65535 if output >= 65535 else 0 if output <= 0 else int(output)
    return result


def rebuild_native_descriptor(
    full: np.ndarray,
    geometry: tuple[int, int, int, int, int, int],
    active_x: int = 0,
    active_y: int = 0,
    active_width: int | None = None,
    active_height: int | None = None,
) -> np.ndarray:
    """Rebuild and correct the native 16-pixel-halo descriptor from B4C3."""
    full_w, full_h, left, top, right, bottom = geometry
    active_right, active_bottom = full_w - right, full_h - bottom
    active_width = active_right - left if active_width is None else active_width
    active_height = active_bottom - top if active_height is None else active_height
    if not (0 <= active_x <= active_right - left - active_width
            and 0 <= active_y <= active_bottom - top - active_height):
        fail("requested B4C3 tile lies outside the active crop")
    descriptor = np.empty(
        (active_height + 32, active_width + 32), dtype=np.uint16,
    )
    flat = np.asarray(full, dtype=np.uint16).reshape(-1)
    for output_y, y in enumerate(range(
        top + active_y - 16,
        top + active_y + active_height + 16,
    )):
        if y < top:
            source_y = top + ((y - top) & 1)
        elif y >= active_bottom:
            source_y = active_bottom - 2 + ((y - active_bottom) & 1)
        else:
            source_y = y
        for output_x, x in enumerate(range(
            left + active_x - 16,
            left + active_x + active_width + 16,
        )):
            # Native repairs the first same-phase sample from x+2 and extends
            # that two-sample pair leftward.  Its right halo keeps advancing
            # through the contiguous B4C3 allocation rather than clipping x.
            source_x = left + (2 if (x - left) & 1 == 0 else 1) if x <= left else x
            source_index = source_y * full_w + source_x
            if not 0 <= source_index < flat.size:
                fail("B4C3 allocation is too small for the native descriptor halo")
            descriptor[output_y, output_x] = flat[source_index]
    pixels = descriptor.tolist()
    correct_pixel_plane(pixels)
    return np.asarray(pixels, dtype=np.uint16)


def pavgw(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return ((a.astype(np.uint32) + b.astype(np.uint32) + 1) >> 1).astype(np.uint16)


def replay_prefilters(
    source: np.ndarray, width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x70583040 and 0x70582C60."""
    source = np.asarray(source, dtype=np.uint16)[:, :width]
    height = source.shape[0]
    smooth = np.zeros((height, STRIDE), dtype=np.uint16)
    vertical = pavgw(pavgw(source[1:-1], source[:-2]), pavgw(source[1:-1], source[2:]))
    left = np.pad(vertical[:, :-1], ((0, 0), (1, 0)))
    right = np.pad(vertical[:, 1:], ((0, 0), (0, 1)))
    smooth[1:-1, :width] = pavgw(pavgw(vertical, left), pavgw(vertical, right))

    residual = np.zeros((height, STRIDE), dtype=np.int16)
    vertical = pavgw(smooth[1:-3, :width], smooth[3:-1, :width])
    left = np.pad(vertical[:, :-1], ((0, 0), (1, 0)))
    right = np.pad(vertical[:, 1:], ((0, 0), (0, 1)))
    estimate = pavgw(left, right) >> 1
    residual[2:-2, :width] = (
        (smooth[2:-2, :width] >> 1).astype(np.int32) - estimate.astype(np.int32)
    ).astype(np.int16)
    return smooth, residual


def fadd(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.add(a, b, dtype=np.float32)


def fsub(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.subtract(a, b, dtype=np.float32)


def fmul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.multiply(a, b, dtype=np.float32)


def fdiv(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.divide(a, b, dtype=np.float32)


def fabsdiff(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return fsub(np.maximum(a, b), np.minimum(a, b))


def rcpps(value: np.ndarray) -> np.ndarray:
    source = np.asarray(value, dtype=np.float32)
    value = source.view(np.uint32)
    sign = value & np.uint32(0x80000000)
    exponent = (value >> np.uint32(23)) & np.uint32(0xFF)
    fraction = value & np.uint32(0x7FFFFF)
    denominator = np.uint32(4097) + np.uint32(2) * (fraction >> np.uint32(12))
    quotient = (
        np.uint32(1 << 25) + denominator // np.uint32(2)
    ) // denominator
    normal = (
        sign
        | ((np.uint32(253) - exponent) << np.uint32(23))
        | ((quotient - np.uint32(4096)) << np.uint32(11))
    )
    bits = np.where(exponent == 0, sign | np.uint32(0x7F800000), normal)
    bits = np.where(exponent >= 253, sign, bits)
    bits = np.where(
        exponent == 0xFF,
        np.where(
            fraction == 0,
            sign,
            sign | np.uint32(0x7F800000) | fraction | np.uint32(0x400000),
        ),
        bits,
    ).astype(np.uint32)
    result = bits.view(np.float32)
    return result[()] if result.ndim == 0 else result


def zero_safe_rcpps(value: np.float32) -> np.float32:
    value = np.asarray(value, dtype=np.float32)
    zero = value == np.float32(0)
    reciprocal = rcpps(fadd(value, zero.astype(np.float32)))
    return np.where(zero, np.float32(0), reciprocal).astype(np.float32)


def zero_safe_divide(numerator: np.float32, denominator: np.float32) -> np.float32:
    numerator = np.asarray(numerator, dtype=np.float32)
    denominator = np.asarray(denominator, dtype=np.float32)
    zero = denominator == np.float32(0)
    quotient = fdiv(numerator, fadd(denominator, zero.astype(np.float32)))
    return np.where(zero, np.float32(0), quotient).astype(np.float32)


def gradient_metric(t: float, u: float, center: float, d: float, b: float) -> np.float32:
    """Replay lanes of 0x7056E790."""
    t, u, center, d, b = (
        np.asarray(value, dtype=np.float32) for value in (t, u, center, d, b)
    )
    top_sum = fadd(center, t)
    top_inverse = zero_safe_rcpps(top_sum)
    top_ratio = fmul(fadd(u, u), top_inverse)
    top_gradient = fmul(fsub(np.maximum(t, center), np.minimum(t, center)), top_inverse)

    bottom_sum = fadd(b, center)
    bottom_inverse = zero_safe_rcpps(bottom_sum)
    bottom_ratio = fmul(fadd(d, d), bottom_inverse)
    bottom_gradient = fmul(
        fsub(np.maximum(b, center), np.minimum(b, center)), bottom_inverse,
    )

    middle_sum = fadd(d, u)
    center_ratio = zero_safe_divide(middle_sum, fadd(center, center))
    middle_gradient = zero_safe_divide(
        fsub(np.maximum(u, d), np.minimum(u, d)), middle_sum,
    )
    gradient_sum = fadd(fadd(middle_gradient, top_gradient), bottom_gradient)
    numerator = fmul(fsub(gradient_sum, middle_gradient), center_ratio)
    ratio_sum = fadd(fadd(center_ratio, top_ratio), bottom_ratio)
    numerator = fadd(numerator, fmul(fsub(gradient_sum, top_gradient), top_ratio))
    numerator = fadd(numerator, fmul(fsub(gradient_sum, bottom_gradient), bottom_ratio))
    high = zero_safe_divide(fadd(gradient_sum, gradient_sum), numerator)
    low = zero_safe_divide(np.float32(3), ratio_sum)
    return np.where(np.float32(0.05) < gradient_sum, high, low).astype(np.float32)


def replay_e790(
    source: np.ndarray, width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x7056E790's compact horizontal and vertical metrics."""
    source = np.asarray(source, dtype=np.float32)
    height = source.shape[0]
    half_width = width // 2
    horizontal = np.zeros((height, STRIDE), dtype=np.float32)
    vertical = np.zeros((height, STRIDE), dtype=np.float32)
    odd = source[:, 1:width:2]
    even = source[:, :width:2]
    vertical[2:height - 2:2, :half_width] = gradient_metric(
        odd[0:height - 4:2], odd[1:height - 3:2], odd[2:height - 2:2],
        odd[3:height - 1:2], odd[4:height:2],
    )
    vertical[3:height - 2:2, :half_width] = gradient_metric(
        even[1:height - 3:2], even[2:height - 2:2], even[3:height - 1:2],
        even[4:height:2], even[5:height + 1:2],
    )

    padded = np.pad(source[:, :width], ((0, 0), (2, 2)))
    rows = padded[2:height - 2:2]
    horizontal[2:height - 2:2, :half_width] = gradient_metric(
        rows[:, 1:width:2], rows[:, 2:width + 1:2], rows[:, 3:width + 2:2],
        rows[:, 4:width + 3:2], rows[:, 5:width + 4:2],
    )
    rows = padded[3:height - 2:2]
    horizontal[3:height - 2:2, :half_width] = gradient_metric(
        rows[:, 0:width - 1:2], rows[:, 1:width:2], rows[:, 2:width + 1:2],
        rows[:, 3:width + 2:2], rows[:, 4:width + 3:2],
    )
    return horizontal, vertical


def neighbor_clamp(source: np.ndarray, start: int, end: int, width: int) -> np.ndarray:
    """Replay 0x705721D0's immutable-source eight-neighbor clamp."""
    source = np.asarray(source, dtype=np.float32)
    output = source.copy()
    for y in range(start + 1, end - 1):
        for x in range(1, width - 1):
            neighbors = np.concatenate((
                source[y - 1, x - 1:x + 2],
                source[y, (x - 1, x + 1)],
                source[y + 1, x - 1:x + 2],
            ))
            output[y, x] = np.minimum(
                np.maximum(source[y, x], np.min(neighbors)), np.max(neighbors),
            )
    return output


def replay_phase_conversion(
    a: np.ndarray, b: np.ndarray, c: np.ndarray, width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay 0x7029FAC0 and slot0's 0x705721D0 neighbor clamp."""
    a = np.clip(a, np.float32(0), np.float32(65535))
    b = np.clip(b, np.float32(0), np.float32(65535))
    c = np.clip(c, np.float32(0), np.float32(65535))
    height = a.shape[0]
    region = np.s_[8:height - 8, 8:width - 8]
    denominator = fadd(fadd(fadd(fadd(np.float32(1), c[region]), a[region]), a[region]), b[region])
    scale = fmul(rcpps(denominator), np.float32(32767))
    first = np.zeros((height, STRIDE), dtype=np.float32)
    second = np.zeros((height, STRIDE), dtype=np.float32)
    luminance = np.zeros((height, STRIDE), dtype=np.float32)
    first[region] = fmul(fsub(c[region], a[region]), scale)
    second[region] = fmul(fsub(b[region], a[region]), scale)
    luminance[region] = fmul(denominator, np.float32(0.25))

    return neighbor_clamp(luminance, 8, height - 8, width), first, second


def replay_directional_fill(
    gradient: np.ndarray,
    source: np.ndarray,
    packed_directions: np.ndarray,
    width: int = WIDTH,
) -> np.ndarray:
    """Replay 0x702A3450/0x702A3D00 for one source plane."""
    gradient = np.asarray(gradient, dtype=np.float32)
    source = np.asarray(source, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    output = source.copy()
    offsets = ((-1, 0), (1, 0), (0, -1), (0, 1))  # N, S, W, E
    pairs = ((0, 1), (2, 3), (0, 1), (2, 3), (0, 3), (1, 3), (1, 2), (2, 0))
    reciprocals = np.array(
        (0, 0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)

    height = source.shape[0]
    targets = (
        ((y, x) for y in range(8, height - 8, 2) for x in range(9, width - 8, 2)),
        ((y, x) for y in range(9, height - 8, 2) for x in range(8, width - 8, 2)),
    )
    for parity_targets in targets:
        for y, x in parity_targets:
            center = gradient[y, x]
            neighbors = [gradient[y + dy, x + dx] for dy, dx in offsets]
            distances = [
                fadd(
                    np.float32(1),
                    fsub(np.maximum(center, neighbor), np.minimum(center, neighbor)),
                )
                for neighbor in neighbors
            ]
            candidates = []
            for first, second in pairs:
                denominator = fadd(
                    fadd(
                        fmul(distances[first], neighbors[second]),
                        fmul(distances[second], neighbors[first]),
                    ),
                    np.float32(1),
                )
                ratio = fdiv(center, denominator)
                candidates.append(fmul(
                    fadd(
                        fmul(distances[first], source[y + offsets[second][0], x + offsets[second][1]]),
                        fmul(distances[second], source[y + offsets[first][0], x + offsets[first][1]]),
                    ),
                    ratio,
                ))

            packed = int(packed_directions[y, x])
            mask, count = packed & 0xFF, packed >> 8
            if count != mask.bit_count() or not 1 <= count <= 8:
                fail("malformed CGradient direction mask")
            total = np.float32(0)
            for bit, candidate in enumerate(candidates):
                if mask & 1 << bit:
                    total = fadd(total, candidate)
            output[y, x] = fmul(total, reciprocals[count])
    return output


def replay_diagonal_chroma(
    guide: np.ndarray,
    source: np.ndarray,
    packed_directions: np.ndarray,
    width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x702AE330/0x702AE9D0 before the directional fill."""
    guide = np.asarray(guide, dtype=np.float32)
    source = np.asarray(source, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    height = source.shape[0]
    first = np.zeros((height, STRIDE), dtype=np.float32)  # +F4
    second = np.zeros((height, STRIDE), dtype=np.float32)  # +EC
    guide_flat, source_flat = guide.reshape(-1), source.reshape(-1)
    offsets = (-STRIDE - 1, -STRIDE + 1, STRIDE + 1, STRIDE - 1)  # UL, UR, DR, DL
    pairs = ((0, 1), (1, 2), (2, 3), (3, 0), (1, 3), (0, 2), (1, 3), (0, 2))
    reciprocals = np.array(
        (0, 0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)

    def interpolate(y: int, x: int) -> np.float32:
        index = y * STRIDE + x
        center = guide_flat[index]
        neighbors = [guide_flat[index + offset] for offset in offsets]
        values = [source_flat[index + offset] for offset in offsets]
        weights = [
            fadd(
                np.float32(1),
                fsub(np.maximum(center, neighbor), np.minimum(center, neighbor)),
            )
            for neighbor in neighbors
        ]
        candidates = []
        for a, b in pairs:
            denominator = fadd(
                fadd(fmul(weights[a], neighbors[b]), fmul(weights[b], neighbors[a])),
                np.float32(1),
            )
            ratio = fdiv(center, denominator)
            candidates.append(fmul(
                ratio,
                fadd(fmul(weights[a], values[b]), fmul(weights[b], values[a])),
            ))
        packed = int(packed_directions[y, x])
        mask, count = packed & 0xFF, packed >> 8
        if count != mask.bit_count() or not 1 <= count <= 8:
            fail("malformed CGradient direction mask")
        total = np.float32(0)
        for bit, candidate in enumerate(candidates):
            if mask & 1 << bit:
                total = fadd(total, candidate)
        return fmul(total, reciprocals[count])

    for y in range(6, height - 6, 2):
        second[y, :width] = source[y, :width]
        for x in range(0, width, 2):
            first[y, x] = interpolate(y, x)
    for y in range(7, height - 6, 2):
        first[y, :width] = source[y, :width]
        for x in range(1, width, 2):
            second[y, x] = interpolate(y, x)
    return first, second


def replay_slot1_prefilter(
    source: np.ndarray, weighted: bool, width: int = WIDTH,
) -> np.ndarray:
    """Replay the interior written by 0x70582E10 or 0x70582AF0."""
    source = np.asarray(source, dtype=np.float32)
    height = source.shape[0]
    output = np.zeros((height, STRIDE), dtype=np.float32)
    up = source[8:height - 10, :width]
    center = source[9:height - 9, :width]
    down = source[10:height - 8, :width]
    if weighted:
        vertical = fadd(fadd(fadd(up, center), center), down)
    else:
        vertical = fsub(
            fsub(fadd(fadd(center, up), down), np.maximum(np.maximum(up, down), center)),
            np.minimum(np.minimum(up, down), center),
        )
    left, middle, right = vertical[:, :-2], vertical[:, 1:-1], vertical[:, 2:]
    if weighted:
        horizontal = np.multiply(
            fadd(fadd(fadd(middle, left), middle), right),
            np.float32(0.0625),
            dtype=np.float32,
        )
    else:
        horizontal = fsub(
            fsub(
                fadd(fadd(middle, left), right),
                np.maximum(np.maximum(left, right), middle),
            ),
            np.minimum(np.minimum(left, right), middle),
        )
    output[9:height - 9, 1:width - 1] = horizontal
    return output


def replay_f470(
    y_plane: np.ndarray,
    chroma0_plane: np.ndarray,
    chroma1_plane: np.ndarray,
    filtered_y: np.ndarray,
    filtered0: np.ndarray,
    filtered1: np.ndarray,
    directions: np.ndarray,
    width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay 0x7056F470 and its two following 0x705721D0 clamps."""
    one, zero = np.float32(1), np.float32(0)
    height = y_plane.shape[0]
    core = np.s_[10:height - 10, 8:width]
    y = y_plane[core]
    chroma0 = chroma0_plane[core]
    chroma1 = chroma1_plane[core]

    def candidate(dy: int, dx: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        y_minus = filtered_y[10 - dy:height - 10 - dy, 8 - dx:width - dx]
        y_plus = filtered_y[10 + dy:height - 10 + dy, 8 + dx:width + dx]
        c0_minus = filtered0[10 - dy:height - 10 - dy, 8 - dx:width - dx]
        c0_plus = filtered0[10 + dy:height - 10 + dy, 8 + dx:width + dx]
        c1_minus = filtered1[10 - dy:height - 10 - dy, 8 - dx:width - dx]
        c1_plus = filtered1[10 + dy:height - 10 + dy, 8 + dx:width + dx]
        pivot = fadd(y, one)
        gradient_minus = fadd(
            fadd(fadd(fabsdiff(chroma0, c0_minus), fabsdiff(pivot, y_minus)),
                 fabsdiff(chroma1, c1_minus)),
            one,
        )
        gradient_plus = fadd(
            fadd(fadd(fabsdiff(chroma0, c0_plus), fabsdiff(pivot, y_plus)),
                 fabsdiff(chroma1, c1_plus)),
            one,
        )
        reciprocal = rcpps(fadd(gradient_plus, gradient_minus))
        interpolated_y = fmul(
            fadd(fmul(gradient_plus, y_minus), fmul(gradient_minus, y_plus)), reciprocal,
        )
        interpolated0 = fmul(
            fadd(fmul(gradient_plus, c0_minus), fmul(gradient_minus, c0_plus)), reciprocal,
        )
        interpolated1 = fmul(
            fadd(fmul(gradient_plus, c1_minus), fmul(gradient_minus, c1_plus)), reciprocal,
        )
        alpha = fdiv(fabsdiff(pivot, interpolated_y), fadd(interpolated_y, pivot))
        alpha = np.minimum(fadd(alpha, alpha), one)
        candidate0 = fadd(fmul(fsub(one, alpha), chroma0), fmul(alpha, interpolated0))
        candidate1 = fadd(fmul(fsub(one, alpha), chroma1), fmul(alpha, interpolated1))
        return candidate0, candidate1, alpha

    axes = (candidate(0, 1), candidate(1, 0), candidate(1, 1), candidate(1, -1))
    candidates = tuple(axes[index] for index in (0, 1, 0, 1, 2, 3, 2, 3))
    direction = np.asarray(directions, dtype=np.uint16)[core]
    sums = [np.zeros(direction.shape, dtype=np.float32) for _ in range(3)]
    for bit, values in enumerate(candidates):
        selected = (direction & 1 << bit) != 0
        for index in range(3):
            sums[index] = fadd(sums[index], np.where(selected, values[index], zero))

    normalizers = np.array(
        (0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)
    direction_count = direction >> 8
    if np.any((direction_count < 1) | (direction_count > 8)):
        fail("malformed CGradient direction mask")
    normalizer = normalizers[direction_count - 1]
    guided0, guided1 = fmul(sums[0], normalizer), fmul(sums[1], normalizer)
    confidence = fmul(fmul(sums[2], normalizer), np.float32(16384))

    minimum_alpha = axes[0][2]
    for axis in axes[1:]:
        minimum_alpha = np.minimum(minimum_alpha, axis[2])
    fade = fmul(minimum_alpha, np.float32(1 / 16384))
    fade = fmul(fade, filtered_y[core])
    fade = np.minimum(np.maximum(fsub(one, fade), zero), one)
    guided0, guided1 = fmul(fade, guided0), fmul(fade, guided1)
    fallback0, fallback1 = filtered0[core], filtered1[core]
    use_fallback = fadd(np.abs(fallback0), np.abs(fallback1)) < fadd(
        np.abs(guided0), np.abs(guided1),
    )

    output0, output1 = chroma0_plane.copy(), chroma1_plane.copy()
    output_confidence = np.zeros_like(chroma0_plane)
    output0[core] = np.where(use_fallback, fallback0, guided0)
    output1[core] = np.where(use_fallback, fallback1, guided1)
    output_confidence[core] = confidence
    return (
        neighbor_clamp(output0, 12, height - 12, width),
        neighbor_clamp(output1, 12, height - 12, width),
        output_confidence,
    )


def replay_f118(
    primary: np.ndarray, guide: np.ndarray, width: int = WIDTH,
) -> np.ndarray:
    """Replay 0x7056E610/0x7056E6D0's compact float rows."""
    primary = np.asarray(primary, dtype=np.float32)
    guide = np.asarray(guide, dtype=np.float32)
    height = primary.shape[0]
    half_width = width // 2
    output = np.zeros((height, STRIDE), dtype=np.float32)
    for y in range(3, height - 3):
        center = primary[y, :half_width]
        neighbor = (
            primary[y, 1:half_width + 1]
            if y & 1 else np.pad(primary[y, :half_width - 1], (1, 0))
        )
        above, below = guide[y - 1, :half_width], guide[y + 1, :half_width]
        total = fadd(fadd(fadd(center, above), neighbor), below)
        high = np.maximum(np.maximum(np.maximum(above, center), neighbor), below)
        low = np.minimum(np.minimum(np.minimum(above, center), neighbor), below)
        output[y, :half_width] = np.multiply(
            fsub(fsub(total, high), low), np.float32(0.5), dtype=np.float32,
        )
    return output


def wrap_i32(values: np.ndarray) -> np.ndarray:
    return values.astype(np.uint32).view(np.int32)


def trunc_div2(values: np.ndarray) -> np.ndarray:
    return np.where(values >= 0, values // 2, -((-values) // 2))


def convert_slot1_planes(
    luminance: np.ndarray, chroma0: np.ndarray, chroma1: np.ndarray,
    width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay slot1's CVTPS2DQ/packing loops for rows 12..43."""
    values = [
        np.rint(np.asarray(value, dtype=np.float32)).astype(np.int64)
        for value in (luminance, chroma0, chroma1)
    ]
    height = luminance.shape[0]
    region = np.s_[12:height - 12, :width]
    y = np.zeros((height, STRIDE), dtype=np.uint16)
    y[region] = (
        np.clip(values[0][region] >> 1, 0, 32767) * 2
    ).astype(np.uint16)
    signed = []
    for value in values[1:]:
        plane = np.zeros((height, STRIDE), dtype=np.int16)
        plane[region] = np.clip(
            value[region], -32768, 32767,
        ).astype(np.int16)
        signed.append(plane)
    return y, signed[0], signed[1]


def planar_to_rgb(
    y_plane: np.ndarray, cr_plane: np.ndarray, cb_plane: np.ndarray,
    width: int = WIDTH,
) -> np.ndarray:
    """Replay 0x702EE81F..0x702EE909 for the active crop."""
    height = y_plane.shape[0]
    crop = np.s_[16:height - 16, 16:width - 16]
    y = np.asarray(y_plane, dtype=np.uint16)[crop].astype(np.int64)
    cr = np.asarray(cr_plane, dtype=np.int16)[crop].astype(np.int64)
    cb = np.asarray(cb_plane, dtype=np.int16)[crop].astype(np.int64)
    half = y >> 1
    red = wrap_i32((3 * cr - cb + 0x8000) * half).astype(np.int64) >> 14
    blue = wrap_i32((3 * cb - cr + 0x8000) * half).astype(np.int64) >> 14
    green = trunc_div2(4 * y - red - blue)
    return np.stack((red, green, blue), axis=-1).clip(0, 65535).astype(np.uint16)


LUT0_SHA256 = "7fcc155dd18bac34dc0ccaa1298282e568cfa14c1aec1f9dd9624bcafe42f8b4"


def _hf(value: str) -> float:
    return float.fromhex(value)


def decode_lut0(encoded: str | bytes) -> np.ndarray:
    """Decode the exact 2,060-byte xz / 2,575-char Base85 LUT payload."""
    packed = base64.b85decode(encoded)
    increments = np.frombuffer(lzma.decompress(packed), dtype=np.uint8)
    if increments.shape != (65536,):
        raise ValueError(f"bad LUT0 increment count: {increments.size}")
    lut = np.cumsum(increments, dtype=np.uint32).astype(np.uint16)
    digest = hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != LUT0_SHA256:
        raise ValueError(f"bad LUT0 sha256: {digest}")
    return lut


def correct_x5_949(rgb16: np.ndarray, lut0: np.ndarray) -> np.ndarray:
    """Replay native mode-0 CRawColorCorrection with exact float32 op ordering."""
    original_shape = rgb16.shape
    pixels = np.asarray(rgb16, dtype=np.uint16).reshape(-1, 3).astype(np.float32)
    if pixels.shape[0] % 4:
        raise ValueError("native SIMD correction requires a multiple of four RGB pixels")
    if np.asarray(lut0).shape != (65536,):
        raise ValueError("LUT0 must contain exactly 65536 uint16 entries")

    def f(value) -> np.ndarray:
        return np.asarray(value, dtype=np.float32)

    def add(a, b) -> np.ndarray:
        return np.add(a, b, dtype=np.float32)

    def sub(a, b) -> np.ndarray:
        return np.subtract(a, b, dtype=np.float32)

    def mul(a, b) -> np.ndarray:
        return np.multiply(a, b, dtype=np.float32)

    def div(a, b) -> np.ndarray:
        return np.divide(a, b, dtype=np.float32)

    red, green, blue = pixels.T
    one_third = struct.unpack("<f", bytes.fromhex("abaaaa3e"))[0]
    mean = mul(add(add(green, red), blue), f(one_third))
    spread = np.maximum(
        np.maximum(np.abs(sub(red, mean)), np.abs(sub(green, mean))),
        np.abs(sub(blue, mean)),
    )

    matrix = f([
        [_hf("0x1.e825ef3e40f7cp-5"), _hf("0x1.bd1982c6b9fb6p-1"), _hf("0x1.6b838eb96d7eep-4")],
        [_hf("-0x1.d491c21cb610cp-7"), _hf("-0x1.167cc8bdf46cdp-1"), _hf("0x1.5a37a6bed3e26p-1")],
        [_hf("0x1.37e7e1676de04p+0"), _hf("-0x1.f05b3c03efd75p-1"), _hf("-0x1.fd7e640c8396ep-3")],
    ])
    q0 = add(add(mul(green, matrix[0, 1]), mul(red, matrix[0, 0])), mul(blue, matrix[0, 2]))
    q1 = add(add(mul(green, matrix[1, 1]), mul(red, matrix[1, 0])), mul(blue, matrix[1, 2]))
    q2 = add(add(mul(green, matrix[2, 1]), mul(red, matrix[2, 0])), mul(blue, matrix[2, 2]))
    q0 = np.maximum(q0, f(1.0))

    threshold0 = _hf("0x1.1eb851eb851ecp-4")
    threshold1 = _hf("0x1.47ae147ae147bp-8")
    saturation = mul(
        div(spread, sub(mean, f(threshold1))),
        f(1.0 / (threshold0 - threshold1)),
    )
    saturation = np.where(
        spread < mul(mean, f(threshold0)), saturation, f(1.0),
    ).astype(np.float32)

    low = _hf("0x1.4500000000000p+9")
    high = _hf("0x1.e460000000000p+13")
    c0 = _hf("-0x1.19b49d629e004p-31")
    c1 = _hf("0x1.0a818ea4bbd9ep-16")
    c2 = _hf("0x1.c0f7e3b761e23p-1")
    c3 = _hf("0x1.65b9c9cb4e792p-10")
    curve = mul(mul(q0, q0), f(c0))
    curve = add(add(curve, mul(q0, f(c1))), f(c2))
    cap = np.where(
        q0 < f(low),
        mul(q0, f(c3)),
        np.where(q0 < f(high), curve, f(1.0)),
    ).astype(np.float32)
    saturation = np.minimum(saturation, cap)

    x0, x1, y0, y1, scale = -13, 54, -19, 35, 20
    # Keep the native four-tap bilinear path. Algebraically replacing this
    # identity-coordinate grid changes float32 rounding on general inputs.
    grid = np.stack(
        np.meshgrid(
            np.arange(x0, x1 + 1, dtype="<f8"),
            np.arange(y0, y1 + 1, dtype="<f8"),
        ),
        axis=-1,
    ).astype(np.float32)
    ratio = div(f(scale), q0)
    u = np.minimum(np.maximum(sub(mul(ratio, q1), f(x0)), f(0)), f(x1 - x0 - 1))
    v = np.minimum(np.maximum(sub(mul(ratio, q2), f(y0)), f(0)), f(y1 - y0 - 1))
    iu, iv = np.trunc(u).astype(np.int32), np.trunc(v).astype(np.int32)
    fu, fv = sub(u, iu.astype(np.float32)), sub(v, iv.astype(np.float32))

    def interpolate(component: int) -> np.ndarray:
        top = add(
            mul(grid[iv, iu, component], sub(f(1.0), fu)),
            mul(grid[iv, iu + 1, component], fu),
        )
        bottom = add(
            mul(grid[iv + 1, iu, component], sub(f(1.0), fu)),
            mul(grid[iv + 1, iu + 1, component], fu),
        )
        return add(mul(top, sub(f(1.0), fv)), mul(bottom, fv))

    delta0 = mul(mul(interpolate(0), q0), saturation)
    delta1 = mul(mul(interpolate(1), q0), saturation)
    inverse_scale = f(1.0 / scale)
    coefficients = (
        (_hf("-0x1.f75104d551d69p-14"), _hf("0x1.66f9335d249e4p+0")),
        (_hf("-0x1.61ecd4aa10e02p-2"), _hf("-0x1.6dd052934acb0p-1")),
        (_hf("0x1.c56191148fda0p+0"), _hf("-0x1.3a92a30553261p-13")),
    )
    channels = []
    for delta0_coefficient, delta1_coefficient in coefficients:
        channel = add(
            add(
                mul(delta1, f(float(inverse_scale) * delta1_coefficient)),
                mul(delta0, f(float(inverse_scale) * delta0_coefficient)),
            ),
            q0,
        )
        channel = np.maximum(np.minimum(channel, f(65535.0)), f(0.0))
        channels.append(lut0[np.rint(channel).astype(np.int32)])
    return np.stack(channels, axis=1).reshape(original_shape)


def finish_demosaic(
    descriptor: np.ndarray,
    f0: np.ndarray,
    packed_directions: np.ndarray,
) -> np.ndarray:
    """Finish CGradient after the selector's F0/direction outputs."""
    descriptor = np.asarray(descriptor, dtype=np.uint16)
    f0 = np.asarray(f0, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    height, width = descriptor.shape
    if f0.shape != (height, STRIDE):
        fail(f"selector F0 shape {f0.shape} != {(height, STRIDE)}")
    if packed_directions.shape != (height, STRIDE):
        fail(
            f"selector direction shape {packed_directions.shape} "
            f"!= {(height, STRIDE)}"
        )

    source = np.zeros((height, STRIDE), dtype=np.float32)
    source[:, :width] = np.maximum(descriptor, 1).astype(np.float32)
    diagonal0, diagonal1 = replay_diagonal_chroma(
        f0, source, packed_directions, width,
    )
    filled0 = replay_directional_fill(f0, diagonal0, packed_directions, width)
    filled1 = replay_directional_fill(f0, diagonal1, packed_directions, width)
    luminance, chroma0, chroma1 = replay_phase_conversion(
        f0, filled0, filled1, width,
    )
    filtered_y = replay_slot1_prefilter(luminance, True, width)
    filtered0 = replay_slot1_prefilter(chroma0, False, width)
    filtered1 = replay_slot1_prefilter(chroma1, False, width)
    chroma0, chroma1, _ = replay_f470(
        luminance,
        chroma0,
        chroma1,
        filtered_y,
        filtered0,
        filtered1,
        packed_directions,
        width,
    )
    return planar_to_rgb(
        *convert_slot1_planes(luminance, chroma0, chroma1, width), width
    )


@cache
def x5_949_lut0() -> np.ndarray:
    """Return the verified native 65,536-entry correction LUT."""
    lut = decode_lut0(_LUT0_B85)
    lut.flags.writeable = False
    return lut


def correct_rgb16(rgb16: np.ndarray) -> np.ndarray:
    """Apply the state-free exact X5/949 CRawColorCorrection boundary."""
    return correct_x5_949(rgb16, x5_949_lut0())


@cache
def native_gamma_rgb8_lut() -> np.ndarray:
    """Recover FlexColor's exact scanner >>2, gamma, >>6 RGB8 mapping."""
    gamma = struct.unpack("<f", struct.pack("<f", 2.2))[0]
    exponent = 1.0 / (gamma - 1.0)
    lut = np.fromiter(
        (
            int(
                math.pow(
                    min((value * 16383) // 16320, 16383) / 16383.0,
                    exponent,
                )
                * 16383.0
            )
            >> 6
            for value in range(16384)
        ),
        dtype=np.uint8,
        count=16384,
    )
    lut.flags.writeable = False
    return lut


def rgb8_tail(corrected_rgb16: np.ndarray) -> np.ndarray:
    """Apply the proven native RGB16-to-RGB8 serializer tail."""
    source = np.asarray(corrected_rgb16, dtype=np.uint16)
    return native_gamma_rgb8_lut()[source >> 2]


def finish_rgb8(
    descriptor: np.ndarray,
    f0: np.ndarray,
    packed_directions: np.ndarray,
) -> np.ndarray:
    """Finish demosaic, correction, and RGB8 encoding after the selector."""
    return rgb8_tail(correct_rgb16(finish_demosaic(
        descriptor, f0, packed_directions,
    )))


def _render_descriptor_rgb8(descriptor: np.ndarray) -> np.ndarray:
    height, width = descriptor.shape
    source = np.zeros((height, STRIDE), dtype=np.uint16)
    source[:, :width] = np.maximum(descriptor, 1)
    _, residual = replay_prefilters(source, width)
    source_float = source.astype(np.float32)
    horizontal, vertical = replay_e790(source_float, width)
    compact = replay_f118(horizontal, vertical, width)
    f0, directions = replay_selector(
        source, residual, source_float, horizontal, vertical, compact, width,
    )
    return finish_rgb8(descriptor, f0, directions)


def _tile_starts(length: int, size: int) -> list[int]:
    starts = list(range(0, length - size + 1, size))
    if starts[-1] != length - size:
        starts.append(length - size)
    return starts


def _render_tiles(descriptor: np.ndarray, active_w: int, active_h: int) -> np.ndarray:
    output = np.empty((active_h, active_w, 3), dtype=np.uint8)
    for y in _tile_starts(active_h, ACTIVE_HEIGHT):
        for x in _tile_starts(active_w, ACTIVE_WIDTH):
            output[y:y + ACTIVE_HEIGHT, x:x + ACTIVE_WIDTH] = (
                _render_descriptor_rgb8(descriptor[y:y + HEIGHT, x:x + WIDTH])
            )
    return output


def render_rgb8(fff) -> np.ndarray:
    """Render a supported scanner FFF through the exact recovered RGB8 path."""
    full_w, full_h, left, top, right, bottom = validate_supported(fff)
    active_w, active_h = full_w - left - right, full_h - top - bottom
    width = active_w + 32
    if not width & 7 and width not in _EXACT_ALIGNED_NOISE_WIDTHS:
        fail(f"aligned native noise branch is not exact for descriptor width {width}")
    descriptor = rebuild_native_descriptor(
        fff.mosaic_u16,
        (full_w, full_h, left, top, right, bottom),
    )
    if width & 7:
        return _render_tiles(ap_filter(reduce_unaligned(descriptor)), active_w, active_h)

    aligned = _render_tiles(ap_filter(reduce_aligned(descriptor)), active_w, active_h)
    unaligned = _render_tiles(ap_filter(reduce_unaligned(descriptor)), active_w, active_h)
    if not np.array_equal(aligned, unaligned):
        fail("native noise branches produce pointer-dependent RGB8 output")
    return aligned
