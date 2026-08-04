#!/usr/bin/env python3
"""Self-contained tests for the 3F/FFF LogLuv32 decoder + converter.

No real scanner sample available yet, so these validate internal consistency:
  * LogLuv32 encode -> decode round-trips XYZ (against libtiff formulas),
  * Thunder RLE encode -> decode round-trips packed pixels,
  * a minimal LogLuv32 TIFF we write is read back by load_3f,
  * convert() emits a normalized 16-bit negative and returns sane stats.
When a real .3fr/.fff appears, run the same tests against it.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from flexcolor import threef


def test_logluv32_roundtrip():
    rng = np.random.default_rng(0)
    # plausible scanner XYZ: luminance spanning several stops (transmittance 0.01..1)
    L = rng.uniform(0.01, 1.0, (32, 48))
    X = L * rng.uniform(0.5, 1.2, L.shape)
    Z = L * rng.uniform(0.5, 1.2, L.shape)
    xyz = np.stack([X, L, Z], -1).astype(np.float64)
    packed = threef.xyz_to_logluv32(xyz)
    back = threef.logluv32_to_xyz(packed)
    # exact log luminance is recoverable (16 bits); X/Z quantized to 8-bit u,v
    xyzerr = np.abs(back - xyz)
    print("   XYZ max abs err:", round(float(xyzerr.max()), 4))
    assert xyzerr[..., [1]].max() < 0.01          # Y recovered tightly
    assert xyzerr[..., [0, 2]].max() < 0.05       # X/Z close
    assert np.all(np.isfinite(back))


def test_rle_roundtrip():
    rng = np.random.default_rng(1)
    n = 5000
    packed = rng.integers(0, 2 ** 32, size=n, dtype=np.uint32)
    enc = threef.encode_strip(packed)
    dec = threef.decode_strip(enc, n)
    assert dec.shape == packed.shape
    assert (dec == packed).all()
    print("   RLE roundtrip OK (%d px -> %d bytes)" % (n, len(enc)))
    # also exercise runs: constant plane value
    const = np.full(500, 123456789, dtype=np.uint32)
    assert (threef.decode_strip(threef.encode_strip(const), 500) == const).all()
    print("   RLE constant-run OK")


def test_tiff_roundtrip(tmp):
    rng = np.random.default_rng(2)
    w, h = 40, 30
    xyz = np.empty((h, w, 3))
    yy, xx = np.mgrid[0:h, 0:w]
    t = (xx / w) * 0.9 + 0.05
    xyz[..., 1] = t
    xyz[..., 0] = t * (0.6 + 0.2 * (yy / h))
    xyz[..., 2] = t * (0.5 + 0.3 * (yy / h))
    packed = threef.xyz_to_logluv32(xyz)
    strip = threef.encode_strip(packed)
    path = tmp / "sample.3fr"
    threef.write_tiff(path, w, h, rowsperstrip=h, strip_bytes=strip)
    r = threef.load_3f(path)
    assert (r["width"], r["height"]) == (w, h)
    assert r["photometric"] == threef.PHOTOMETRIC_LOGLUV
    assert r["compression"] == threef.COMPRESSION_SGILOG
    assert (r["logluv"] == packed.reshape(h, w)).all()
    assert np.all(np.isfinite(r["linear_rgb"]))
    print("   TIFF write->load roundtrip OK:", r["width"], "x", r["height"])


def test_logluv24_roundtrip():
    rng = np.random.default_rng(7)
    L = rng.uniform(0.01, 1.0, (32, 48))
    X = L * rng.uniform(0.5, 1.2, L.shape)
    Z = L * rng.uniform(0.5, 1.2, L.shape)
    xyz = np.stack([X, L, Z], -1).astype(np.float64)
    packed = threef.xyz_to_logluv24(xyz)
    back = threef.logluv24_to_xyz(packed)
    xyzerr = np.abs(back - xyz)
    print("   LogLuv24 XYZ max abs err:", round(float(xyzerr.max()), 4))
    assert xyzerr[..., [1]].max() < 0.08          # Y (10-bit log)
    assert xyzerr[..., [0, 2]].max() < 0.15       # X/Z (14-bit uv index)
    assert np.all(np.isfinite(back))


def test_tiff24_roundtrip(tmp):
    rng = np.random.default_rng(8)
    w, h = 40, 30
    yy, xx = np.mgrid[0:h, 0:w]
    t = (xx / w) * 0.9 + 0.05
    xyz = np.empty((h, w, 3))
    xyz[..., 1] = t
    xyz[..., 0] = t * (0.6 + 0.2 * (yy / h))
    xyz[..., 2] = t * (0.5 + 0.3 * (yy / h))
    packed = threef.xyz_to_logluv24(xyz)
    b0 = ((packed >> 16) & 0xFF).astype(np.uint8)
    b1 = ((packed >> 8) & 0xFF).astype(np.uint8)
    b2 = (packed & 0xFF).astype(np.uint8)
    strip = bytes(np.stack([b0.ravel(), b1.ravel(), b2.ravel()], -1).ravel())

    path = tmp / "sample24.3fr"
    threef.write_tiff(path, w, h, rowsperstrip=h, strip_bytes=strip,
                      compress=threef.COMPRESSION_SGILOG24)
    r = threef.load_3f(path)
    assert r["compression"] == threef.COMPRESSION_SGILOG24
    assert (r["width"], r["height"]) == (w, h)
    assert (r["logluv"] == packed.reshape(h, w)).all()
    assert np.all(np.isfinite(r["linear_rgb"]))
    print("   TIFF24 write->load roundtrip OK:", r["width"], "x", r["height"])


def test_convert(tmp):
    w, h = 32, 24
    # linear transmittance negative: rebate(high) -> 1, dense -> ~0; red weakest
    yy, xx = np.mgrid[0:h, 0:w]
    t = 0.98 - 0.9 * (yy / h)          # top clear (rebate), bottom dense
    lin = np.stack([t, t, t], -1).astype(np.float64)
    lin[..., 0] *= 0.9                 # red record a touch weaker (the "3F" quirk)
    xyz = _linear_rgb_to_xyz(np.clip(lin, 1e-6, 1))
    packed = threef.xyz_to_logluv32(xyz)
    strip = threef.encode_strip(packed)
    src = tmp / "neg.3fr"
    threef.write_tiff(src, w, h, rowsperstrip=h, strip_bytes=strip)

    out = tmp / "neg_linear.tif"
    stats = threef.convert(str(src), str(out), gamma=1.0)
    assert Path(out).exists()
    print("   convert ->", out.name, "size", stats["size"],
          "black", stats["black"], "white", stats["white"])
    # rebate should be ~1 after normalization; a generic tool then can invert
    assert stats["white"][0] > stats["black"][0]


def _linear_rgb_to_xyz(rgb):
    M = np.linalg.inv(threef._XYZ_TO_LRGB)
    v = np.moveaxis(rgb, -1, 0).reshape(3, -1)
    xyz = M @ v
    return np.moveaxis(xyz.reshape(3, *rgb.shape[:-1]), 0, -1)


def main():
    tmp = Path(__file__).parent / "test_out_threef"
    tmp.mkdir(exist_ok=True)
    print("== logluv32 roundtrip =="); test_logluv32_roundtrip()
    print("== logluv24 roundtrip =="); test_logluv24_roundtrip()
    print("== rle roundtrip =="); test_rle_roundtrip()
    print("== tiff roundtrip =="); test_tiff_roundtrip(tmp)
    print("== tiff24 roundtrip =="); test_tiff24_roundtrip(tmp)
    print("== convert =="); test_convert(tmp)
    print("\nOK: 3F decoder is internally consistent")


if __name__ == "__main__":
    main()
