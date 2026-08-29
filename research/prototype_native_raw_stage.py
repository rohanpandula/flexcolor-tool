#!/usr/bin/env python3
"""Audit the known native FlexColor B4C3 raw-stage contract.

This is deliberately a research harness, not a product decoder.  It reads the
private B4C3 TIFF tag exactly as native does after its endian-normalisation,
uses the B4C7 geometry record to select the active mosaic, and can compare
both boundaries against live native dumps:

* ``--native-pre``: the 0x70338FC0 descriptor buffer (u16 little-endian).
* ``--native-post``: ESI immediately after 0x702EDE60 (RGB16 LE).

The only RGB implementation here is explicitly labelled ``approx_bilinear``.
It is a shape/range probe, not a claim to reproduce FlexColor. Native uses the
SSE2 gradient path rooted at 0x70579DA0 / 0x70583040 / 0x70582C60, then
0x705760F0, followed by the in-place CRawColorCorrection pass at 0x70322E90.
The fixture's loader/AP-filter repair before those calls is reproduced exactly
below.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

import numpy as np


T_IMAGEWIDTH = 0x0100
T_IMAGELENGTH = 0x0101
T_B4C3 = 0xB4C3
T_B4C7 = 0xB4C7


def fail(message: str) -> "NoReturn":
    raise SystemExit(f"error: {message}")


def read_ifd0(data: bytes) -> tuple[str, dict[int, tuple[int, int, int]]]:
    """Return TIFF byte order and IFD0 entries as (type, count, value/offset)."""
    if data[:2] == b"MM":
        order = ">"
    elif data[:2] == b"II":
        order = "<"
    else:
        fail("not a TIFF byte-order marker")
    if struct.unpack_from(order + "H", data, 2)[0] != 42:
        fail("not a classic TIFF")
    offset = struct.unpack_from(order + "I", data, 4)[0]
    if offset + 2 > len(data):
        fail("IFD0 offset outside file")
    count = struct.unpack_from(order + "H", data, offset)[0]
    end = offset + 2 + 12 * count + 4
    if end > len(data):
        fail("truncated IFD0")
    tags: dict[int, tuple[int, int, int]] = {}
    for index in range(count):
        tag, typ, item_count, raw = struct.unpack_from(order + "HHI4s", data, offset + 2 + 12 * index)
        tags[tag] = (typ, item_count, struct.unpack(order + "I", raw)[0])
    return order, tags


def tag_bytes(data: bytes, order: str, entry: tuple[int, int, int]) -> bytes:
    """Extract a TIFF tag payload without interpreting private data."""
    typ, count, value = entry
    element_size = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 10: 8, 11: 4, 12: 8}.get(typ)
    if element_size is None:
        fail(f"unsupported TIFF type {typ}")
    total = element_size * count
    if total <= 4:
        return struct.pack(order + "I", value)[:total]
    if value + total > len(data):
        fail("private-tag extent outside file")
    return data[value:value + total]


def scalar_tag(entry: tuple[int, int, int], name: str) -> int:
    typ, count, value = entry
    if count != 1 or typ not in (3, 4):
        fail(f"{name} is not scalar SHORT/LONG")
    return value if typ == 4 else (value >> 16)


def load_b4c3(path: Path) -> tuple[np.ndarray, tuple[int, int, int, int, int, int], int]:
    """Decode native's post-swap B4C3 numeric plane and B4C7 crop geometry."""
    data = path.read_bytes()
    order, tags = read_ifd0(data)
    for tag in (T_IMAGEWIDTH, T_IMAGELENGTH, T_B4C3, T_B4C7):
        if tag not in tags:
            fail(f"missing tag 0x{tag:04X}")

    ifd_width = scalar_tag(tags[T_IMAGEWIDTH], "ImageWidth")
    ifd_height = scalar_tag(tags[T_IMAGELENGTH], "ImageLength")
    raw_entry = tags[T_B4C3]
    if raw_entry[0] != 3:
        fail(f"B4C3 must be TIFF SHORT, found type {raw_entry[0]}")
    raw = tag_bytes(data, order, raw_entry)

    acquisition = tag_bytes(data, order, tags[T_B4C7])
    if len(acquisition) < 282:
        fail(f"B4C7 too short for geometry fields: {len(acquisition)} bytes")
    declared = struct.unpack_from(">I", acquisition, 0)[0]
    if declared > len(acquisition) - 4:
        fail("B4C7 declared payload exceeds TIFF allocation")
    # These are on-disk offsets.  The often cited 74/150/276 offsets are
    # relative to B4C7's payload after its four-byte big-endian length.
    full_w, full_h, left, top, right, bottom = struct.unpack_from(">6I", acquisition, 78)
    orientation = struct.unpack_from(">H", acquisition, 280)[0]
    geometry = (full_w, full_h, left, top, right, bottom)
    if not full_w or not full_h:
        fail("B4C7 has zero full dimensions")
    if raw_entry[1] != full_w * full_h:
        fail(
            "this is not the one-word/pixel mosaic mode: "
            f"B4C3 count={raw_entry[1]}, B4C7 full={full_w}x{full_h}"
        )
    if (ifd_width, ifd_height) != (full_w, full_h):
        fail(
            f"IFD dimensions {ifd_width}x{ifd_height} do not match "
            f"B4C7 {full_w}x{full_h}"
        )
    if left + right >= full_w or top + bottom >= full_h:
        fail(f"invalid B4C7 margins {geometry}")

    # Reading TIFF-order u16 gives exactly the values left in memory after
    # the native 0x702E5F60 conditional byte swap: MM is >u2, II is <u2.
    dtype = ">u2" if order == ">" else "<u2"
    plane = np.frombuffer(raw, dtype=dtype).astype(np.uint16).reshape(full_h, full_w)
    return plane, geometry, orientation


def active_mosaic(full: np.ndarray, geometry: tuple[int, int, int, int, int, int]) -> np.ndarray:
    full_w, full_h, left, top, right, bottom = geometry
    assert full.shape == (full_h, full_w)
    active = full[top:full_h - bottom, left:full_w - right].copy()
    assert active.shape == (full_h - top - bottom, full_w - left - right)
    return active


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


def repair_fixture_active(raw_active: np.ndarray) -> np.ndarray:
    """Reproduce the valid fixture's loader edge fill and AP filter."""
    repaired = np.asarray(raw_active, dtype=np.uint16).copy()
    repaired[:, 0] = repaired[:, 2]
    return ap_filter(repaired)


def rebuild_native_descriptor(
    full: np.ndarray,
    geometry: tuple[int, int, int, int, int, int],
) -> np.ndarray:
    """Rebuild the native 16-pixel-halo descriptor from B4C3."""
    full_w, full_h, left, top, right, bottom = geometry
    active_right, active_bottom = full_w - right, full_h - bottom
    descriptor = np.empty(
        (active_bottom - top + 32, active_right - left + 32), dtype=np.uint16,
    )
    flat = np.asarray(full, dtype=np.uint16).reshape(-1)
    for output_y, y in enumerate(range(top - 16, active_bottom + 16)):
        if y < top:
            source_y = top + ((y - top) & 1)
        elif y >= active_bottom:
            source_y = active_bottom - 2 + ((y - active_bottom) & 1)
        else:
            source_y = y
        for output_x, x in enumerate(range(left - 16, active_right + 16)):
            # Native repairs the first same-phase sample from x+2 and extends
            # that two-sample pair leftward.  Its right halo keeps advancing
            # through the contiguous B4C3 allocation rather than clipping x.
            source_x = left + (2 if (x - left) & 1 == 0 else 1) if x <= left else x
            source_index = source_y * full_w + source_x
            if not 0 <= source_index < flat.size:
                fail("B4C3 allocation is too small for the native descriptor halo")
            descriptor[output_y, output_x] = flat[source_index]
    return ap_filter(descriptor)


def compare(name: str, actual: np.ndarray, expected: np.ndarray) -> tuple[int, int, float]:
    if actual.shape != expected.shape:
        fail(f"{name}: shape {actual.shape} != {expected.shape}")
    delta = actual.astype(np.int64) - expected.astype(np.int64)
    different = int(np.count_nonzero(delta))
    max_abs = int(np.abs(delta).max(initial=0))
    mae = float(np.abs(delta).mean())
    print(f"{name}: {different}/{actual.size} components differ; max={max_abs}; MAE={mae:.6f}")
    return different, max_abs, mae


def approximate_bilinear_rggb(mosaic: np.ndarray) -> np.ndarray:
    """A clearly non-native RGB16 baseline for isolating the unknown stage.

    It preserves native code units (no old CLI ``>> 2``) and assumes RGGB at
    active (0, 0), which is correct for the valid fixture's even crop origin.
    """
    height, width = mosaic.shape
    yy, xx = np.indices((height, width))
    masks = (
        (yy % 2 == 0) & (xx % 2 == 0),
        (yy + xx) % 2 == 1,
        (yy % 2 == 1) & (xx % 2 == 1),
    )
    channels: list[np.ndarray] = []
    for mask in masks:
        values = mosaic.astype(np.float64) * mask
        known = mask.astype(np.float64)
        values = np.pad(values, 1, mode="edge")
        known = np.pad(known, 1, mode="edge")
        numerator = np.zeros((height, width), dtype=np.float64)
        denominator = np.zeros((height, width), dtype=np.float64)
        for dy in range(3):
            for dx in range(3):
                numerator += values[dy:dy + height, dx:dx + width]
                denominator += known[dy:dy + height, dx:dx + width]
        channel = np.rint(numerator / np.maximum(denominator, 1)).astype(np.uint16)
        channel[mask] = mosaic[mask]
        channels.append(channel)
    return np.stack(channels, axis=-1)


def replay_raw_color_correction(rgb16: np.ndarray, state_path: Path) -> np.ndarray:
    """Replay the valid fixture's mode-0 0x706078F0 SIMD path exactly."""
    state = state_path.read_bytes()
    frame_size, raw_size, cc_size, lut_size = 0x40, 0x560, 0x150, 0x20000
    cc_offset = frame_size + raw_size
    lut_offset = cc_offset + cc_size
    grid_offset = lut_offset + 2 * lut_size
    if len(state) < grid_offset:
        fail(f"raw-correction state is truncated: {len(state)} bytes")

    raw = state[frame_size:cc_offset]
    cc = state[cc_offset:lut_offset]
    if struct.unpack_from("<I", raw, 0)[0] != 0x7071D830:
        fail("raw-correction state has the wrong CRawColorCorrection vtable")
    # raw+0x38 delegates to a runtime global.  This capture is mode 0, proven
    # by the native-output differential; other native modes remain unresolved.
    if struct.unpack_from("<I", raw, 0x38)[0] != 0 or cc[0x144] == 0:
        fail("only the captured mode-0 SIMD correction path is implemented")
    if rgb16.size % 12:
        fail("captured SIMD correction requires a multiple of four RGB pixels")

    def d(offset: int) -> float:
        return struct.unpack_from("<d", cc, offset)[0]

    def i(offset: int) -> int:
        return struct.unpack_from("<i", cc, offset)[0]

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

    original_shape = rgb16.shape
    pixels = np.asarray(rgb16, dtype=np.uint16).reshape(-1, 3).astype(np.float32)
    red, green, blue = pixels.T
    one_third = struct.unpack("<f", bytes.fromhex("abaaaa3e"))[0]
    mean = mul(add(add(green, red), blue), f(one_third))
    spread = np.maximum(
        np.maximum(np.abs(sub(red, mean)), np.abs(sub(green, mean))),
        np.abs(sub(blue, mean)),
    )

    matrix = f([
        [d(0x04), d(0x0C), d(0x14)],
        [d(0x1C), d(0x24), d(0x2C)],
        [d(0x34), d(0x3C), d(0x44)],
    ])
    q0 = add(add(mul(green, matrix[0, 1]), mul(red, matrix[0, 0])), mul(blue, matrix[0, 2]))
    q1 = add(add(mul(green, matrix[1, 1]), mul(red, matrix[1, 0])), mul(blue, matrix[1, 2]))
    q2 = add(add(mul(green, matrix[2, 1]), mul(red, matrix[2, 0])), mul(blue, matrix[2, 2]))
    q0 = np.maximum(q0, f(1.0))

    threshold0, threshold1 = d(0x94), d(0x9C)
    saturation = mul(div(spread, sub(mean, f(threshold1))), f(1.0 / (threshold0 - threshold1)))
    saturation = np.where(
        spread < mul(mean, f(threshold0)), saturation, f(1.0),
    ).astype(np.float32)
    low, high = d(0x11C), d(0x114)
    c0, c1, c2, c3 = d(0x124), d(0x12C), d(0x134), d(0x13C)
    curve = mul(mul(q0, q0), f(c0))
    curve = add(add(curve, mul(q0, f(c1))), f(c2))
    cap = np.where(
        q0 < f(low), mul(q0, f(c3)),
        np.where(q0 < f(high), curve, f(1.0)),
    ).astype(np.float32)
    saturation = np.minimum(saturation, cap)

    x0, x1, y0, y1, scale = i(0xEC), i(0xF0), i(0xF4), i(0xF8), i(0xFC)
    grid_height, grid_width = y1 - y0 + 1, x1 - x0 + 1
    expected_size = grid_offset + grid_width * grid_height * 16
    if len(state) != expected_size:
        fail(f"raw-correction state has {len(state)} bytes; expected {expected_size}")
    grid = np.frombuffer(state, dtype="<f8", offset=grid_offset).reshape(
        grid_height, grid_width, 2,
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

    def coefficient(offset: int) -> np.ndarray:
        return f(float(inverse_scale) * d(offset))

    lut = np.frombuffer(state, dtype="<u2", count=65536, offset=lut_offset)
    channels = []
    for delta0_offset, delta1_offset in ((0x54, 0x5C), (0x6C, 0x74), (0x84, 0x8C)):
        channel = add(
            add(mul(delta1, coefficient(delta1_offset)), mul(delta0, coefficient(delta0_offset))),
            q0,
        )
        channel = np.maximum(np.minimum(channel, f(65535.0)), f(0.0))
        channels.append(lut[np.rint(channel).astype(np.int32)])
    return np.stack(channels, axis=1).reshape(original_shape)


def read_native_pre(path: Path, active_shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    words = np.fromfile(path, dtype="<u2")
    active_h, active_w = active_shape
    expected_h, expected_w = active_h + 32, active_w + 32
    if words.size != expected_h * expected_w:
        fail(
            f"native pre dump has {words.size} words; expected {expected_w}x{expected_h} "
            "(the current descriptor dump is active image plus a 16px halo)"
        )
    descriptor = words.reshape(expected_h, expected_w)
    native_active = descriptor[16:16 + active_h, 16:16 + active_w]
    return descriptor, native_active


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fff", nargs="?", type=Path, default=Path("/tmp/flexcolor-valid.fff"))
    parser.add_argument(
        "--native-pre", type=Path, default=Path("/private/tmp/flexcolor-native-mosaic.bin"),
        help="optional 0x70338FC0 descriptor dump (u16 little-endian)",
    )
    parser.add_argument(
        "--native-post", type=Path,
        help="optional ESI dump made immediately after 0x702EDE60 (RGB16 little-endian)",
    )
    parser.add_argument(
        "--native-chain", type=Path,
        help="optional 17,280-byte post-demosaic/post-correction/serializer record",
    )
    parser.add_argument(
        "--raw-correction-state", type=Path,
        help="optional b127 CRawColorCorrection state capture",
    )
    args = parser.parse_args()

    full, geometry, orientation = load_b4c3(args.fff)
    mosaic = active_mosaic(full, geometry)
    full_w, full_h, left, top, right, bottom = geometry
    print(f"B4C3 parser oracle: {args.fff}")
    print(f"  TIFF-order u16 {full_w}x{full_h}; B4C7 crop L/T/R/B={left}/{top}/{right}/{bottom}")
    print(f"  active native mosaic {mosaic.shape[1]}x{mosaic.shape[0]}; B4C7 orientation={orientation}")

    native_active: np.ndarray | None = None
    rebuilt_descriptor = rebuild_native_descriptor(full, geometry)
    repaired = rebuilt_descriptor[16:16 + mosaic.shape[0], 16:16 + mosaic.shape[1]]
    if args.native_pre.exists():
        descriptor, native_active = read_native_pre(args.native_pre, mosaic.shape)
        print(f"  native descriptor buffer: {descriptor.shape[1]}x{descriptor.shape[0]}, active offset=16,16")
        differences, _, _ = compare("B4C3 active vs native pre-stage", mosaic, native_active)
        repaired_differences, _, _ = compare("exact repair vs native pre-stage", repaired, native_active)
        descriptor_differences, _, _ = compare(
            "rebuilt descriptor vs native pre-stage", rebuilt_descriptor, descriptor,
        )
        if args.fff.name == "flexcolor-valid.fff" and geometry == (48, 32, 4, 4, 4, 4):
            assert differences == 21, f"fixture regression: expected 21 native pre-stage deltas, got {differences}"
            assert repaired_differences == 0, (
                f"fixture regression: exact repair has {repaired_differences} native deltas"
            )
            assert descriptor_differences == 0, (
                f"fixture regression: rebuilt descriptor has {descriptor_differences} native deltas"
            )
    else:
        print(f"  native pre dump not found: {args.native_pre}")

    approx_rgb16 = approximate_bilinear_rggb(repaired)
    print(f"approx_bilinear RGB16: {approx_rgb16.shape[1]}x{approx_rgb16.shape[0]}x3 (not native)")

    expected_words = mosaic.shape[0] * mosaic.shape[1] * 3
    native_demosaic: np.ndarray | None = None
    native_corrected: np.ndarray | None = None
    if args.native_chain:
        chain = np.fromfile(args.native_chain, dtype="<u2")
        if chain.size != 3 * expected_words:
            fail(f"native chain has {chain.size * 2} bytes; expected {3 * expected_words * 2}")
        native_demosaic, native_corrected, serializer = np.split(chain, 3)
        compare("post-correction vs serializer", native_corrected, serializer)
    elif args.native_post:
        native_demosaic = np.fromfile(args.native_post, dtype="<u2")
        if native_demosaic.size != expected_words:
            fail(
                f"native post dump has {native_demosaic.size} words; expected {expected_words} "
                f"({mosaic.shape[1]}*{mosaic.shape[0]}*3)"
            )
    if native_demosaic is not None:
        native_demosaic = native_demosaic.reshape(mosaic.shape[0], mosaic.shape[1], 3)
        compare("approx_bilinear vs native post-stage", approx_rgb16, native_demosaic)

    if args.raw_correction_state:
        if native_demosaic is None or native_corrected is None:
            fail("--raw-correction-state requires --native-chain")
        replayed = replay_raw_color_correction(native_demosaic, args.raw_correction_state)
        differences, _, _ = compare(
            "CRawColorCorrection replay vs native", replayed.reshape(-1), native_corrected,
        )
        assert differences == 0, f"correction replay has {differences} native deltas"

    print("verified native implementation boundaries:")
    print("  The exact CGradient replay is in flexcolor/scanner_render.py and scanner_selector.py.")
    print("  CRawColorCorrection mode-0 SIMD replay is exact when its captured state is supplied.")
    print("  This raw-stage harness keeps bilinear only as a documented negative control.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
