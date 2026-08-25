"""3F / FFF / 3FR raw decoder and Linear-RGB converter (Hasselblad Flextight).

FlexColor's raw files (`.3fr`, `.fff`, colloquially "3F") are TIFF-family
containers whose pixels are stored as **LogLuv32** (SGI LogLuv, Greg Ward) —
a 32-bit packing of log luminance + CIE u',v' chroma, run-length compressed
per byte-plane (plane-split PackBits-style). That is *not* linear RGB, which is why generic
negative-inversion tools (NLP et al.) that assume linear (or sRGB) RGB fail on
them, worst on the red channel (per-channel sensor black/gain is the biggest
on red; the C-41 cyan record is the weakest-separation layer).

This module:
  1. parses the TIFF container and pulls the LogLuv32 strip(s),
  2. decodes the RLE back to packed LogLuv32 pixels,
  3. converts LogLuv32 -> XYZ -> linear sRGB (Rec.709),
  4. optionally normalises per-channel black/white (rebate -> 1, Dmax -> 0),
  5. writes a linear (or known-gamma) 16-bit negative TIFF an external
     inversion tool can consume.

The decode/encode math below mirrors libtiff's reference `tif_luv.c`
(LogLuv32toXYZ / LogLuv32fromXYZ / LogL16toY / LogL16fromY, UVSCALE=410,
U_NEU/V_NEU neutral point). Required reads are reproduced here in numpy for
dependency-light operation (numpy + Pillow only).

NOTE: constants are from the published LogLuv spec and libtiff; the 3F/FFF
factories also prepend their own header before the TIFF image data, so the
parser searches for the TIFF magic rather than assuming offset 0. Verify against
a real scanner sample once available.
"""
from pathlib import Path
import struct

import numpy as np

M_LN2 = 0.69314718055994530942
UVSCALE = 410.0
U_NEU = 0.210526316
V_NEU = 0.473684211

# libtiff tiff.h constants
COMPRESSION_SGILOG = 34676
COMPRESSION_SGILOG24 = 34677
PHOTOMETRIC_LOGL = 32844
PHOTOMETRIC_LOGLUV = 32845

# TIFF tags we care about
T_IMAGEWIDTH = 256
T_IMAGELENGTH = 257
T_BITSPERSAMPLE = 258
T_COMPRESSION = 259
T_PHOTOMETRIC = 262
T_STRIPOFFSETS = 273
T_SAMPLESPERPIXEL = 277
T_ROWSPERSTRIP = 278
T_STRIPBYTECOUNTS = 279

_TAG_TYPES = {1: "B", 2: "c", 3: "H", 4: "I", 5: "II", 6: "b", 7: "B",
              8: "s", 9: "i", 11: "f", 12: "d"}
_TAG_SIZE = {"B": 1, "c": 1, "H": 2, "I": 4, "b": 1, "s": 2, "i": 4,
             "f": 4, "d": 8, "II": 8}


# --------------------------------------------------------------------------- #
# LogLuv16 luminance
# --------------------------------------------------------------------------- #
def _logl16_to_y(ptop):
    """ptop: int32 array = the top 16 bits (signed) of each LogLuv32 pixel.

    Matches libtiff LogL16toY: Le = p & 0x7fff; Y = 2^((Le+.5)/256 - 64);
    sign bit (0x8000) negates.
    """
    top = ptop.astype(np.int32)
    le = top & 0x7fff
    sign = (top & 0x8000) != 0
    y = np.exp(M_LN2 / 256.0 * (le.astype(np.float64) + 0.5) - M_LN2 * 64.0)
    y = np.where(sign, -y, y)
    y = np.where(le != 0, y, 0.0)
    return y


def _logl16_from_y(y, dtype=np.int32):
    """Inverse of _logl16_to_y (no dithering), for the synthetic encoder."""
    y = np.asarray(y, dtype=np.float64)
    le = np.floor(256.0 * (np.log2(np.abs(y)) + 64.0)).astype(np.int64)
    le = np.clip(le, 0, 0x7FFF)
    le = np.where(y <= 0, 0, le)
    return le.astype(dtype)


# --------------------------------------------------------------------------- #
# LogLuv32 <-> XYZ
# --------------------------------------------------------------------------- #
def logluv32_to_xyz(packed):
    """packed: (N,3) uint32 or (H,W) uint32 LogLuv32 -> XYZ float (...,3).

    LogLuv32toXYZ (libtiff): top 16 bits luminance, [8:16] u code, [0:8] v code.
    u,v = (code + .5)/UVSCALE; x=9u/s, y=4v/s, s=1/(6u-16v+12);
    X = x/y*L, Y=L, Z=(1-x-y)/y*L. L<=0 -> black.
    """
    p = np.asarray(packed, dtype=np.uint32)
    out = np.empty(p.shape + (3,), dtype=np.float64)

    top = (p.view(np.int32) >> 16)  # arithmetic shift -> signed top 16
    L = _logl16_to_y(top)

    u = ((p >> 8) & 0xFF).astype(np.float64) + 0.5
    v = (p & 0xFF).astype(np.float64) + 0.5
    u = u / UVSCALE
    v = v / UVSCALE

    s = 6.0 * u - 16.0 * v + 12.0
    s = 1.0 / s
    x = 9.0 * u * s
    yv = 4.0 * v * s

    out[..., 0] = x / yv * L
    out[..., 1] = L
    out[..., 2] = (1.0 - x - yv) / yv * L

    ok = L > 0.0
    out[~ok] = 0.0
    return out


def xyz_to_logluv32(xyz):
    """Inverse of logluv32_to_xyz (no dithering), for synthetic testing."""
    xyz = np.asarray(xyz, dtype=np.float64)
    X, Y, Z = xyz[..., 0], xyz[..., 1], xyz[..., 2]

    Le = _logl16_from_y(Y)

    s = X + 15.0 * Y + 3.0 * Z
    with np.errstate(divide="ignore", invalid="ignore"):
        u = np.where(s > 0, 4.0 * X / s, U_NEU)
        v = np.where(s > 0, 9.0 * Y / s, V_NEU)
    u = np.where(Le != 0, u, U_NEU)
    v = np.where(Le != 0, v, V_NEU)

    ue = np.clip(np.trunc(UVSCALE * u), 0, 255).astype(np.uint32)
    ve = np.clip(np.trunc(UVSCALE * v), 0, 255).astype(np.uint32)
    le = Le.astype(np.uint32) & 0x7FFF
    return (le << 16) | (ue << 8) | ve


# --------------------------------------------------------------------------- #
# LogLuv24 (SGILOG24): 10-bit log luminance + 14-bit uv index
#   data = libtiff uvcode.h table (Greg Ward, v1.0)
#   24-bit pixel is 3 uncompressed bytes: p = b0<<16 | b1<<8 | b2
#   Le10 = (p>>14) & 0x3ff;  Ce14 = p & 0x3fff   -> uv via uv_row table
# --------------------------------------------------------------------------- #
UV_SQSIZ = 0.003500
UV_VSTART = 0.016940
UV_NVS = 163
UV_NDIVS = 16289

# (ustart, nus, ncum) per row, copied from libtiff uvcode.h
uv_row = [
    (0.247663, 4, 0), (0.243779, 6, 4), (0.241684, 7, 10), (0.237874, 9, 17),
    (0.235906, 10, 26), (0.232153, 12, 36), (0.228352, 14, 48),
    (0.226259, 15, 62), (0.222371, 17, 77), (0.220410, 18, 94),
    (0.214710, 21, 112), (0.212714, 22, 133), (0.210721, 23, 155),
    (0.204976, 26, 178), (0.202986, 27, 204), (0.199245, 29, 231),
    (0.195525, 31, 260), (0.193560, 32, 291), (0.189878, 34, 323),
    (0.186216, 36, 357), (0.186216, 36, 393), (0.182592, 38, 429),
    (0.179003, 40, 467), (0.175466, 42, 507), (0.172001, 44, 549),
    (0.172001, 44, 593), (0.168612, 46, 637), (0.168612, 46, 683),
    (0.163575, 49, 729), (0.158642, 52, 778), (0.158642, 52, 830),
    (0.158642, 52, 882), (0.153815, 55, 934), (0.153815, 55, 989),
    (0.149097, 58, 1044), (0.149097, 58, 1102), (0.142746, 62, 1160),
    (0.142746, 62, 1222), (0.142746, 62, 1284), (0.138270, 65, 1346),
    (0.138270, 65, 1411), (0.138270, 65, 1476), (0.132166, 69, 1541),
    (0.132166, 69, 1610), (0.126204, 73, 1679), (0.126204, 73, 1752),
    (0.126204, 73, 1825), (0.120381, 77, 1898), (0.120381, 77, 1975),
    (0.120381, 77, 2052), (0.120381, 77, 2129), (0.112962, 82, 2206),
    (0.112962, 82, 2288), (0.112962, 82, 2370), (0.107450, 86, 2452),
    (0.107450, 86, 2538), (0.107450, 86, 2624), (0.107450, 86, 2710),
    (0.100343, 91, 2796), (0.100343, 91, 2887), (0.100343, 91, 2978),
    (0.095126, 95, 3069), (0.095126, 95, 3164), (0.095126, 95, 3259),
    (0.095126, 95, 3354), (0.088276, 100, 3449), (0.088276, 100, 3549),
    (0.088276, 100, 3649), (0.088276, 100, 3749), (0.081523, 105, 3849),
    (0.081523, 105, 3954), (0.081523, 105, 4059), (0.081523, 105, 4164),
    (0.074861, 110, 4269), (0.074861, 110, 4379), (0.074861, 110, 4489),
    (0.074861, 110, 4599), (0.068290, 115, 4709), (0.068290, 115, 4824),
    (0.068290, 115, 4939), (0.068290, 115, 5054), (0.063573, 119, 5169),
    (0.063573, 119, 5288), (0.063573, 119, 5407), (0.063573, 119, 5526),
    (0.057219, 124, 5645), (0.057219, 124, 5769), (0.057219, 124, 5893),
    (0.057219, 124, 6017), (0.050985, 129, 6141), (0.050985, 129, 6270),
    (0.050985, 129, 6399), (0.050985, 129, 6528), (0.050985, 129, 6657),
    (0.044859, 134, 6786), (0.044859, 134, 6920), (0.044859, 134, 7054),
    (0.044859, 134, 7188), (0.040571, 138, 7322), (0.040571, 138, 7460),
    (0.040571, 138, 7598), (0.040571, 138, 7736), (0.036339, 142, 7874),
    (0.036339, 142, 8016), (0.036339, 142, 8158), (0.036339, 142, 8300),
    (0.032139, 146, 8442), (0.032139, 146, 8588), (0.032139, 146, 8734),
    (0.032139, 146, 8880), (0.027947, 150, 9026), (0.027947, 150, 9176),
    (0.027947, 150, 9326), (0.023739, 154, 9476), (0.023739, 154, 9630),
    (0.023739, 154, 9784), (0.023739, 154, 9938), (0.019504, 158, 10092),
    (0.019504, 158, 10250), (0.019504, 158, 10408), (0.016976, 161, 10566),
    (0.016976, 161, 10727), (0.016976, 161, 10888), (0.016976, 161, 11049),
    (0.012639, 165, 11210), (0.012639, 165, 11375), (0.012639, 165, 11540),
    (0.009991, 168, 11705), (0.009991, 168, 11873), (0.009991, 168, 12041),
    (0.009016, 170, 12209), (0.009016, 170, 12379), (0.009016, 170, 12549),
    (0.006217, 173, 12719), (0.006217, 173, 12892), (0.005097, 175, 13065),
    (0.005097, 175, 13240), (0.005097, 175, 13415), (0.003909, 177, 13590),
    (0.003909, 177, 13767), (0.002340, 177, 13944), (0.002389, 170, 14121),
    (0.001068, 164, 14291), (0.001653, 157, 14455), (0.000717, 150, 14612),
    (0.001614, 143, 14762), (0.000270, 136, 14905), (0.000484, 129, 15041),
    (0.001103, 123, 15170), (0.001242, 115, 15293), (0.001188, 109, 15408),
    (0.001011, 103, 15517), (0.000709, 97, 15620), (0.000301, 89, 15717),
    (0.002416, 82, 15806), (0.003251, 76, 15888), (0.003246, 69, 15964),
    (0.004141, 62, 16033), (0.005963, 55, 16095), (0.008839, 47, 16150),
    (0.010490, 40, 16197), (0.016994, 31, 16237), (0.023659, 21, 16268),
]
_u_start = np.array([r[0] for r in uv_row], dtype=np.float64)
_u_nus = np.array([r[1] for r in uv_row], dtype=np.int64)
_u_ncum = np.array([r[2] for r in uv_row], dtype=np.int64)


def _logl10_to_y(p10):
    """libtiff LogL10toY: Y = 2^((p10+.5)/64 - 12); p10==0 -> 0."""
    p10 = np.asarray(p10, dtype=np.int64)
    y = np.exp(M_LN2 / 64.0 * (p10 + 0.5) - M_LN2 * 12.0)
    return np.where(p10 != 0, y, 0.0)


def _logl10_from_y(y):
    """libtiff LogL10fromY (no dither): 0x3ff if >=15.742, 0 if <=.00024283."""
    y = np.asarray(y, dtype=np.float64)
    le = np.floor(64.0 * (np.log2(y) + 12.0)).astype(np.int64)
    le = np.select([y <= 0.00024283, y >= 15.742], [0, 0x3FF], le)
    return np.clip(le, 0, 0x3FF)


def uv_decode_index(ce):
    """uv index (0..16288) -> (u', v'). vectorized (libtiff uv_decode)."""
    ce = np.asarray(ce, dtype=np.int64)
    vi = np.searchsorted(_u_ncum, ce, side="right") - 1
    vi = np.clip(vi, 0, UV_NVS - 1)
    ui = ce - _u_ncum[vi]
    u = _u_start[vi] + (ui + 0.5) * UV_SQSIZ
    v = UV_VSTART + (vi + 0.5) * UV_SQSIZ
    bad = (ce < 0) | (ce >= UV_NDIVS)
    u = np.where(bad, U_NEU, u)
    v = np.where(bad, V_NEU, v)
    return u, v


def logluv24_to_xyz(packed):
    """packed (...,3) uint16/uint32 24-bit LogLuv -> XYZ (...,3)."""
    p = np.asarray(packed, dtype=np.uint32)
    le10 = (p >> 14) & 0x3FF
    ce = p & 0x3FFF
    L = _logl10_to_y(le10)
    u, v = uv_decode_index(ce)

    s = 6.0 * u - 16.0 * v + 12.0
    s = 1.0 / s
    x = 9.0 * u * s
    yv = 4.0 * v * s
    out = np.empty(p.shape + (3,), dtype=np.float64)
    out[..., 0] = x / yv * L
    out[..., 1] = L
    out[..., 2] = (1.0 - x - yv) / yv * L
    ok = L > 0.0
    out[~ok] = 0.0
    return out


def uv_encode_index(u, v):
    """(u', v') -> uv index. Out-of-gamut -> neutral (libtiff uv_encode)."""
    u = np.asarray(u, dtype=np.float64)
    v = np.asarray(v, dtype=np.float64)
    vi = np.trunc((v - UV_VSTART) / UV_SQSIZ).astype(np.int64)
    valid = (vi >= 0) & (vi < UV_NVS) & (u >= _u_start[vi])
    ui = np.where(valid, np.trunc((u - _u_start[np.clip(vi, 0, UV_NVS - 1)])
                                   / UV_SQSIZ).astype(np.int64), 0)
    ui = np.clip(ui, 0, 2 ** 31)
    valid &= (ui < _u_nus[np.clip(vi, 0, UV_NVS - 1)])
    ce = _u_ncum[np.clip(vi, 0, UV_NVS - 1)] + ui
    # neutral fallback code (in-gamut, near the top of the table)
    neut = int(np.searchsorted(_u_ncum, 0, side="right"))  # neutral-ish row
    return np.where(valid, ce, neut).astype(np.int64)


def xyz_to_logluv24(xyz):
    """Inverse of logluv24_to_xyz (no dither), for synthetic testing."""
    xyz = np.asarray(xyz, dtype=np.float64)
    X, Y, Z = xyz[..., 0], xyz[..., 1], xyz[..., 2]
    le10 = _logl10_from_y(Y)
    s = X + 15.0 * Y + 3.0 * Z
    with np.errstate(divide="ignore", invalid="ignore"):
        u = np.where(s > 0, 4.0 * X / s, U_NEU)
        v = np.where(s > 0, 9.0 * Y / s, V_NEU)
    u = np.where(le10 != 0, u, U_NEU)
    v = np.where(le10 != 0, v, V_NEU)
    ce = uv_encode_index(u, v).astype(np.uint32)
    return (le10.astype(np.uint32) & 0x3FF) << 14 | (ce & 0x3FFF)


# --------------------------------------------------------------------------- #
# XYZ -> linear sRGB (Rec.709 / sRGB primaries, D65) [libtiff XYZtoRGB24 matrix]
# --------------------------------------------------------------------------- #
_XYZ_TO_LRGB = np.array([
    [2.690, -1.276, -0.414],
    [-1.022, 1.978, 0.044],
    [0.061, -0.224, 1.163],
], dtype=np.float64)


def xyz_to_linear_rgb(xyz):
    """XYZ (...,3) -> linear sRGB float (...,3), unbounded (dense values <0)."""
    xyz = np.asarray(xyz, dtype=np.float64)
    v = np.moveaxis(xyz, -1, 0).reshape(3, -1)
    rgb = _XYZ_TO_LRGB @ v
    return np.moveaxis(rgb.reshape(3, *xyz.shape[:-1]), 0, -1)


# --------------------------------------------------------------------------- #
# plane-split PackBits-style RLE (byte-plane) decode/encode for LogLuv32 strips
# --------------------------------------------------------------------------- #
def decode_strip(compressed, npixels):
    """Decode a LogLuv32 strip's RLE into npixels uint32 LogLuv values.

    Mirrors libtiff LogLuvDecode32: four byte-planes (shifts 24,16,8,0) are
    run-length coded into one stream; runs >=128 are count+value, else literals.
    """
    buf = np.asarray(list(memoryview(compressed)), dtype=np.uint8)
    n = buf.shape[0]
    pixels = np.zeros(npixels, dtype=np.uint32)
    pos = 0
    for shft in (24, 16, 8, 0):
        i = 0
        while i < npixels and pos < n:
            cnt = buf[pos]
            if cnt >= 128:
                if pos + 1 >= n:
                    break
                rc = int(cnt) - 126
                val = np.uint32(buf[pos + 1]) << shft
                pos += 2
                seg = min(rc, npixels - i)
                pixels[i:i + seg] |= val
                i += seg
            else:
                pos += 1
                seg = min(int(cnt), npixels - i, n - pos)
                pixels[i:i + seg] |= buf[pos:pos + seg].astype(np.uint32) << shft
                pos += seg
                i += seg
    return pixels


def encode_strip(pixels):
    """Encode npixels uint32 LogLuv values back to a PackBits-style plane-split RLE byte stream."""
    pixels = np.asarray(pixels, dtype=np.uint32).ravel()
    n = pixels.size
    out = bytearray()
    for shft in (24, 16, 8, 0):
        plane = ((pixels >> shft) & 0xFF).astype(np.uint8)
        for start in range(0, n, 127):
            chunk = plane[start:start + 127]
            out.append(len(chunk))
            out += bytes(chunk)
    return bytes(out)


# --------------------------------------------------------------------------- #
# Minimal TIFF container reader / writer
# --------------------------------------------------------------------------- #
def find_tiff_offset(data, limit=65536):
    """Locate the TIFF header (II/MM + 42) within the first `limit` bytes.

    Flextight 3F/FFF files may prepend a proprietary header; search lets us
    start at the real image data. Returns (offset, little_endian) or raises.
    """
    for i in range(0, min(len(data) - 8, limit)):
        b = data[i]
        if b == 0x49 and data[i + 1] == 0x49 and data[i + 2] == 0x2A and \
                data[i + 3] == 0x00:
            return i, True   # 'II*\x00' little-endian
        elif b == 0x4D and data[i + 1] == 0x4D and data[i + 2] == 0x00 and \
                data[i + 3] == 0x2A:
            return i, False
    raise ValueError("TIFF header not found")


def _read_value(typ, count, chunk, order):
    fmt = "<" if order else ">"
    needed = count * _TAG_SIZE[typ]
    chunk = chunk[:needed]
    if typ == "B":
        out = list(chunk)
    elif typ == "H":
        out = list(struct.unpack(fmt + "%dH" % count, chunk))
    elif typ == "I":
        out = list(struct.unpack(fmt + "%dI" % count, chunk))
    elif typ == "f":
        out = list(struct.unpack(fmt + "%df" % count, chunk))
    elif typ == "II":
        vals = struct.unpack(fmt + "%dI" % (count * 2), chunk)
        out = [(vals[i], vals[i + 1]) for i in range(0, len(vals), 2)]
    else:
        out = list(chunk)
    return out[0] if count == 1 else out


def read_ifd(data, off, order):
    """Read one TIFF IFD starting at `off`; returns (tags dict, next_ifd)."""
    fmt = "<" if order else ">"
    count = struct.unpack_from(fmt + "H", data, off)[0]
    tags = {}
    p = off + 2
    for _ in range(count):
        tag, typ, cnt, raw = struct.unpack_from(fmt + "HHI4s", data, p)
        t = _TAG_TYPES.get(typ)
        if t:
            size = _TAG_SIZE[t]
            if cnt * size <= 4:
                chunk = raw
            else:
                voff = struct.unpack_from(fmt + "I", data, p + 8)[0]
                chunk = data[voff:voff + cnt * size]
            tags[tag] = _read_value(t, cnt, chunk, order)
        p += 12
    next_ifd = struct.unpack_from(fmt + "I", data, p)[0]
    return tags, next_ifd


def parse_tiff(path):
    """Parse a (possibly header-prefixed) TIFF file.

    Returns dict with width, height, compression, photometric, samples, bits,
    and a list of (offset, byte_count) strip descriptors.
    """
    data = Path(path).read_bytes()
    off, order = find_tiff_offset(data)
    fmt = "<" if order else ">"
    first = struct.unpack_from(fmt + "I", data, off + 4)[0]
    tags, _ = read_ifd(data, off + first, order)

    w = tags.get(T_IMAGEWIDTH, [0])[0] if isinstance(tags.get(T_IMAGEWIDTH), list) \
        else tags.get(T_IMAGEWIDTH, 0)
    h = tags.get(T_IMAGELENGTH, [0])[0] if isinstance(tags.get(T_IMAGELENGTH), list) \
        else tags.get(T_IMAGELENGTH, 0)
    rps = tags.get(T_ROWSPERSTRIP, h)
    rps = rps[0] if isinstance(rps, list) else rps

    offs = tags.get(T_STRIPOFFSETS)
    offs = offs if isinstance(offs, list) else [offs]
    counts = tags.get(T_STRIPBYTECOUNTS)
    counts = counts if isinstance(counts, list) else [counts] if counts else \
        [h * w * 4] * len(offs)

    strips = [(o, c) for o, c in zip(offs, counts)]
    return {
        "width": int(w), "height": int(h),
        "compress": tags.get(T_COMPRESSION),
        "photometric": tags.get(T_PHOTOMETRIC),
        "bits": tags.get(T_BITSPERSAMPLE),
        "samples": tags.get(T_SAMPLESPERPIXEL),
        "rowsperstrip": int(rps),
        "strips": strips,
        "order": order,
        "data": data,
    }


def write_tiff(path, width, height, rowsperstrip, strip_bytes, samples=3,
               bits=32, compress=COMPRESSION_SGILOG,
               photometric=PHOTOMETRIC_LOGLUV):
    """Write a minimal LogLuv32 TIFF (used by the synthetic round-trip test)."""
    strips = strip_bytes if isinstance(strip_bytes, list) else [strip_bytes]

    # IFD entries, sorted by tag; payload is either the inline 4-byte value
    # (when it fits) or the raw value bytes to store in the extra-data area.
    def ent(tag, typ, count, value_bytes):
        return (tag, typ, count, value_bytes)

    ents = [
        ent(T_IMAGEWIDTH, 4, 1, struct.pack("<I", width)),
        ent(T_IMAGELENGTH, 4, 1, struct.pack("<I", height)),
        ent(T_BITSPERSAMPLE, 3, samples,
            struct.pack("<%dH" % samples, *([bits] * samples))),
        ent(T_COMPRESSION, 3, 1, struct.pack("<H", compress)),
        ent(T_PHOTOMETRIC, 3, 1, struct.pack("<H", photometric)),
        ent(T_STRIPOFFSETS, 4, len(strips),
            struct.pack("<%dI" % len(strips), *([0] * len(strips)))),
        ent(T_SAMPLESPERPIXEL, 3, 1, struct.pack("<H", samples)),
        ent(T_ROWSPERSTRIP, 4, 1, struct.pack("<I", rowsperstrip)),
        ent(T_STRIPBYTECOUNTS, 4, len(strips),
            struct.pack("<%dI" % len(strips), *([0] * len(strips)))),
    ]
    ents.sort(key=lambda e: e[0])

    n = len(ents)
    ifd_size = 2 + n * 12 + 4
    extra_off = 8 + ifd_size

    def needs_ext(tag, typ, count):
        return count * _TAG_SIZE[_TAG_TYPES[typ]] > 4

    ext_len = sum(len(e[3]) for e in ents if needs_ext(*e[:3]))
    image_off = extra_off + ext_len

    # image data offsets
    strip_offsets = []
    pos = image_off
    for sb in strips:
        strip_offsets.append(pos)
        pos += len(sb)

    # fill strip offset/count entries with real values
    for i, (tag, typ, count, _) in enumerate(ents):
        if tag == T_STRIPOFFSETS:
            ents[i] = ent(tag, typ, count, struct.pack("<%dI" % count,
                                                       *strip_offsets))
        elif tag == T_STRIPBYTECOUNTS:
            ents[i] = ent(tag, typ, count, struct.pack("<%dI" % count,
                                                       *[len(s) for s in strips]))

    header = b"II" + struct.pack("<H", 42) + struct.pack("<I", 8)
    ifd = struct.pack("<H", n)
    extra = b""
    for tag, typ, count, vb in ents:
        if needs_ext(tag, typ, count):
            off = extra_off + len(extra)
            extra += vb
            ifd += struct.pack("<HHII", tag, typ, count, off)
        else:
            ifd += struct.pack("<HHI", tag, typ, count)
            ifd += vb.ljust(4, b"\x00")[:4]
    ifd += struct.pack("<I", 0)

    out = header + ifd + extra
    for sb in strips:
        out += sb
    Path(path).write_bytes(out)


# --------------------------------------------------------------------------- #
# Decode pipeline
# --------------------------------------------------------------------------- #
def load_3f(path):
    """Decode a 3F/FFF/3FR file to XYZ + linear sRGB + metadata.

    Handles the two real-world encodings found in Flextight raws:
      * SGILOG / SGILOG24 (LogLuv32/24) -> XYZ -> linear sRGB, and
      * uncompressed RGB (compression 1, 8/16-bit interleaved; a documented
        .fff variant, e.g. read by the imaconfilm tool).

    Returns dict: {xyz, linear_rgb, width, height, logluv_packed,
    rowsperstrip, strips, photometric, compression}.
    """
    t = parse_tiff(path)
    comp = t["compress"]
    if comp in (None, 0, 1):
        return _load_uncompressed_rgb(t)

    if comp == COMPRESSION_SGILOG24:
        bpp, px_to_xyz = 3, logluv24_to_xyz
        dec = None  # 24-bit pixels are stored uncompressed (3 bytes / pixel)
    elif comp == COMPRESSION_SGILOG:
        bpp, px_to_xyz = 4, logluv32_to_xyz
        dec = decode_strip
    else:
        raise NotImplementedError(
            "unsupported compression tag %r (expected SGILOG 34676, "
            "SGILOG24 34677, or uncompressed 1)" % (comp,))

    w, h = t["width"], t["height"]
    rps = t["rowsperstrip"]
    npixels_total = w * h
    packed = np.empty(npixels_total, dtype=np.uint32)
    filled = 0
    n_strips = len(t["strips"])
    for si, (off, cnt) in enumerate(t["strips"]):
        rows = rps if si < n_strips - 1 else (h - (n_strips - 1) * rps)
        npix = rows * w
        chunk = t["data"][off:off + cnt]
        if len(chunk) < cnt:
            raise ValueError("strip %d underrun (need %d, got %d)"
                             % (si, cnt, len(chunk)))
        if dec is None:
            # 24-bit: 3 uncompressed bytes -> b0<<16 | b1<<8 | b2
            b = np.frombuffer(chunk, dtype=np.uint8, count=npix * bpp)
            p = b.reshape(npix, 3).astype(np.uint32)
            packed[filled:filled + npix] = (p[:, 0] << 16) | (p[:, 1] << 8) | p[:, 2]
        else:
            packed[filled:filled + npix] = dec(chunk, npix)
        filled += npix
    packed = packed[:npixels_total].reshape(h, w)

    xyz = px_to_xyz(packed)
    lin = xyz_to_linear_rgb(xyz)
    return {"xyz": xyz, "linear_rgb": lin, "logluv": packed,
            "width": w, "height": h, "rowsperstrip": rps,
            "photometric": t["photometric"], "compression": comp}


def _load_uncompressed_rgb(t):
    """Decode an uncompressed interleaved RGB TIFF strip (compression 1).

    Used by one documented .fff variant (16-bit big-endian interleaved RGB,
    single strip). Values are treated as linear RGB (transmittance) in [0,1].
    """
    import struct as _s
    w, h = t["width"], t["height"]
    samples = t.get("samples", 3)
    bits = t.get("bits", 16)
    bits = bits[0] if isinstance(bits, list) else bits
    if bits not in (8, 16):
        raise NotImplementedError("uncompressed RGB with %r bits/pixel" % bits)
    bpp = 3 if samples == 3 else (4 if samples == 4 else 3)
    npix_total = w * h
    out = np.empty((npix_total, 3), dtype=np.float64)
    filled = 0
    order = t.get("order", True)  # True = little-endian
    fmt = "<" if order else ">"
    for (off, cnt) in t["strips"]:
        chunk = t["data"][off:off + cnt]
        npx = len(chunk) // (bpp * (bits // 8))
        if bits == 16:
            arr = np.frombuffer(chunk, dtype="%su2" % fmt, count=npx * bpp)
            px = arr.reshape(npx, bpp).astype(np.float64) / 65535.0
        else:
            arr = np.frombuffer(chunk, dtype=np.uint8, count=npx * bpp)
            px = arr.reshape(npx, bpp).astype(np.float64) / 255.0
        out[filled:filled + npx] = px[:, :3]
        filled += npx
    lin = out[:filled].reshape(h, w, 3)
    return {"xyz": None, "linear_rgb": lin, "logluv": None,
            "width": w, "height": h, "rowsperstrip": t["rowsperstrip"],
            "strips": t["strips"],
            "photometric": t["photometric"], "compression": t["compress"]}


# --------------------------------------------------------------------------- #
# Normalization + output
# --------------------------------------------------------------------------- #
def normalize_linear(lin, black=None, white=None, black_pct=0.2,
                     white_pct=99.8):
    """Per-channel black/white normalize, rebate(clest)->1, Dmax->0.

    Default auto black/white use the given percentiles per channel, which
    counters the per-channel black/gain that makes a generic inversion go red.
    """
    lin = np.asarray(lin, dtype=np.float64)
    flat = lin.reshape(-1, 3) if lin.ndim == 3 else lin
    lo = np.array(black, dtype=np.float64) if black is not None else \
        np.percentile(flat, black_pct, axis=0)
    hi = np.array(white, dtype=np.float64) if white is not None else \
        np.percentile(flat, white_pct, axis=0)
    out = (lin - lo) / np.maximum(hi - lo, 1e-9)
    return np.clip(out, 0, 1), lo, hi


def apply_gamma(lin, gamma):
    """Encode to a known output gamma: out = lin ** (1/gamma).

    gamma=1 -> keep linear. 2.2 -> sRGB-ish curve.
    """
    lin = np.clip(np.asarray(lin, dtype=np.float64), 0, 1)
    if gamma == 1.0:
        return lin
    return np.power(lin, 1.0 / gamma)


def convert(src, dst, gamma=1.0, black=None, white=None, black_pct=0.2,
            white_pct=99.8, bits=16, png=False):
    """Decode a 3F/FFF file and write a normalized negative for inversion.

    Returns a dict of stats (black/white points found, ranges, mean).
    """
    from PIL import Image
    r = load_3f(src)
    lin = r["linear_rgb"]
    norm, lo, hi = normalize_linear(lin, black=black, white=white,
                                    black_pct=black_pct, white_pct=white_pct)
    enc = apply_gamma(norm, gamma)

    if png or bits == 8:
        arr = (np.clip(enc, 0, 1) * 255).astype(np.uint8)
        Image.fromarray(arr, "RGB").save(dst)
    else:
        bgr = (np.clip(enc, 0, 1) * (2 ** bits - 1)).astype(np.uint16)[..., ::-1]
        try:
            import tifffile
        except ImportError:
            raise ImportError(
                "16-bit TIFF output needs `tifffile` "
                "(pip install tifffile); or pass --bits 8 / --png")
        tifffile.imwrite(dst, bgr, photometric="rgb")
    return {
        "size": (r["width"], r["height"]),
        "photometric": r["photometric"], "compression": r["compression"],
        "black": lo.tolist(), "white": hi.tolist(),
        "enc_gamma": gamma,
        "out": dst,
    }
