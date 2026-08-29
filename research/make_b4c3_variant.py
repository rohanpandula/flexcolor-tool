#!/usr/bin/env python3
"""Make a valid tiny Imacon B4C3 fixture from the synthetic scanner FFF."""

import argparse
import struct
from pathlib import Path


def ifd0_entries(data):
    if data[:4] != b"MM\0*":
        raise ValueError("expected a big-endian TIFF")
    offset = struct.unpack_from(">I", data, 4)[0]
    count = struct.unpack_from(">H", data, offset)[0]
    return {
        struct.unpack_from(">H", data, offset + 2 + index * 12)[0]: offset + 2 + index * 12
        for index in range(count)
    }


def ifd_chain_entries(data):
    """Return every top-level IFD in the TIFF next-IFD chain."""
    offset = struct.unpack_from(">I", data, 4)[0]
    result = []
    while offset:
        count = struct.unpack_from(">H", data, offset)[0]
        result.append({
            struct.unpack_from(">H", data, offset + 2 + index * 12)[0]:
                offset + 2 + index * 12
            for index in range(count)
        })
        offset = struct.unpack_from(">I", data, offset + 2 + count * 12)[0]
    return result


def entry(data, offset):
    return struct.unpack_from(">HHII", data, offset)


def append(data, payload, alignment=4):
    offset = (len(data) + alignment - 1) & -alignment
    data.extend(b"\0" * (offset - len(data)))
    data.extend(payload)
    return offset


def swap16(value):
    return (value >> 8) | ((value & 0xFF) << 8)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--border", type=int, default=0)
    parser.add_argument("--color-chart", action="store_true",
                        help="replace the source pixels with 8px RGB-cube patches")
    parser.add_argument("--zero-mosaic", action="store_true",
                        help="zero only B4C3 to test native source selection")
    parser.add_argument("--zero-proxy", action="store_true",
                        help="zero only the IFD0 RGB strip to test native source selection")
    parser.add_argument("--zero-all-proxies", action="store_true",
                        help="zero every RGB strip in the top-level IFD chain")
    parser.add_argument("--zero-proxy-ifd", type=int, action="append", default=[],
                        help="zero one indexed RGB strip in the top-level IFD chain")
    parser.add_argument("--invert-proxy-ifd", type=int, action="append", default=[],
                        help="invert one indexed RGB strip in the top-level IFD chain")
    parser.add_argument("--swap-proxy-rg-ifd", type=int, action="append", default=[],
                        help="swap red and green in one indexed RGB8 strip")
    parser.add_argument("--mutate-existing", action="store_true",
                        help="preserve an existing fixture and apply only proxy mutations")
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        raise SystemExit("output must be a separate file")
    if not 0 <= args.border <= 7:
        raise SystemExit("border must be between 0 and 7 (the B4C7 field is 3 bits)")
    indexed_proxy_mutation = (
        args.zero_all_proxies or args.zero_proxy_ifd
        or args.invert_proxy_ifd or args.swap_proxy_rg_ifd
    )
    if indexed_proxy_mutation and not args.mutate_existing:
        raise SystemExit("indexed proxy mutations require --mutate-existing")

    data = bytearray(args.source.read_bytes())
    tags = ifd0_entries(data)
    if args.mutate_existing:
        if not (
            args.zero_mosaic or args.zero_proxy or args.zero_all_proxies
            or args.zero_proxy_ifd or args.invert_proxy_ifd or args.swap_proxy_rg_ifd
        ):
            raise SystemExit(
                "--mutate-existing needs --zero-mosaic, --zero-proxy, "
                "--zero-all-proxies, --zero-proxy-ifd, --invert-proxy-ifd, "
                "or --swap-proxy-rg-ifd"
            )
        if args.zero_mosaic:
            if 0xB4C3 not in tags:
                raise SystemExit("source has no B4C3 tag")
            _, typ, count, offset = entry(data, tags[0xB4C3])
            if typ != 3:
                raise SystemExit("B4C3 is not SHORT")
            data[offset:offset + count * 2] = bytes(count * 2)
        if args.zero_proxy:
            if not all(tag in tags for tag in (0x0111, 0x0117)):
                raise SystemExit("source has no IFD0 strip")
            _, _, _, offset = entry(data, tags[0x0111])
            _, _, _, count = entry(data, tags[0x0117])
            data[offset:offset + count] = bytes(count)
        if args.zero_all_proxies or args.zero_proxy_ifd:
            ifds = ifd_chain_entries(data)
            selected = range(len(ifds)) if args.zero_all_proxies else args.zero_proxy_ifd
            for ifd_index in selected:
                if ifd_index < 0:
                    raise SystemExit("top-level IFD indices must be non-negative")
                try:
                    ifd_tags = ifds[ifd_index]
                except IndexError:
                    raise SystemExit(f"no top-level IFD {ifd_index}") from None
                if not all(tag in ifd_tags for tag in (0x0111, 0x0117)):
                    if args.zero_all_proxies:
                        continue
                    raise SystemExit(f"top-level IFD {ifd_index} has no strip")
                _, offset_type, offset_count, strip_offset = entry(
                    data, ifd_tags[0x0111],
                )
                _, count_type, count_count, strip_bytes = entry(
                    data, ifd_tags[0x0117],
                )
                if (offset_type, offset_count, count_type, count_count) != (4, 1, 4, 1):
                    raise SystemExit("only single LONG strips can be zeroed")
                data[strip_offset:strip_offset + strip_bytes] = bytes(strip_bytes)
        if args.invert_proxy_ifd:
            ifds = ifd_chain_entries(data)
            for ifd_index in args.invert_proxy_ifd:
                if not 0 <= ifd_index < len(ifds):
                    raise SystemExit(f"no top-level IFD {ifd_index}")
                ifd_tags = ifds[ifd_index]
                if not all(tag in ifd_tags for tag in (0x0111, 0x0117)):
                    raise SystemExit(f"top-level IFD {ifd_index} has no strip")
                _, offset_type, offset_count, strip_offset = entry(
                    data, ifd_tags[0x0111],
                )
                _, count_type, count_count, strip_bytes = entry(
                    data, ifd_tags[0x0117],
                )
                if (offset_type, offset_count, count_type, count_count) != (4, 1, 4, 1):
                    raise SystemExit("only single LONG strips can be inverted")
                strip = data[strip_offset:strip_offset + strip_bytes]
                data[strip_offset:strip_offset + strip_bytes] = bytes(
                    value ^ 0xFF for value in strip
                )
        if args.swap_proxy_rg_ifd:
            ifds = ifd_chain_entries(data)
            for ifd_index in args.swap_proxy_rg_ifd:
                if not 0 <= ifd_index < len(ifds):
                    raise SystemExit(f"no top-level IFD {ifd_index}")
                ifd_tags = ifds[ifd_index]
                required = (0x0102, 0x0103, 0x0106, 0x0111, 0x0115, 0x0117)
                if not all(tag in ifd_tags for tag in required):
                    raise SystemExit(f"top-level IFD {ifd_index} is not an RGB strip")
                _, bits_type, bits_count, bits_offset = entry(
                    data, ifd_tags[0x0102],
                )
                if bits_type != 3 or bits_count != 3:
                    raise SystemExit("proxy is not three-channel RGB8")
                bits = struct.unpack_from(">3H", data, bits_offset)

                def short_value(tag):
                    _, value_type, value_count, value = entry(data, ifd_tags[tag])
                    if value_type != 3 or value_count != 1:
                        raise SystemExit("proxy has unsupported TIFF metadata")
                    return value >> 16

                planar = short_value(0x011C) if 0x011C in ifd_tags else 1
                if (
                    bits != (8, 8, 8)
                    or short_value(0x0103) != 1
                    or short_value(0x0106) != 2
                    or short_value(0x0115) != 3
                    or planar != 1
                ):
                    raise SystemExit("proxy is not uncompressed chunky RGB8")
                _, offset_type, offset_count, strip_offset = entry(
                    data, ifd_tags[0x0111],
                )
                _, count_type, count_count, strip_bytes = entry(
                    data, ifd_tags[0x0117],
                )
                if (offset_type, offset_count, count_type, count_count) != (4, 1, 4, 1):
                    raise SystemExit("only single LONG strips can be channel-swapped")
                if strip_bytes % 3:
                    raise SystemExit("RGB8 strip byte count is not divisible by three")
                strip = data[strip_offset:strip_offset + strip_bytes]
                strip[0::3], strip[1::3] = strip[1::3], strip[0::3]
                data[strip_offset:strip_offset + strip_bytes] = strip
        args.output.write_bytes(data)
        assert len(args.output.read_bytes()) == len(data)
        print(f"wrote {args.output}: preserved fixture with selected proxy mutations")
        return
    required = (0x0100, 0x0101, 0x0111, 0x0116, 0x0117, 0xB4C5)
    if not all(tag in tags for tag in required):
        raise SystemExit("source lacks the required synthetic-FFF entries")
    _, _, _, width = entry(data, tags[0x0100])
    _, _, _, height = entry(data, tags[0x0101])
    _, _, _, strip_offset = entry(data, tags[0x0111])
    _, _, _, strip_bytes = entry(data, tags[0x0117])
    output_width = width + args.border * 2
    output_height = height + args.border * 2
    pixels = output_width * output_height
    if strip_bytes < width * height * 6:
        raise SystemExit("source RGB strip is truncated")

    source_rgb = [
        struct.unpack_from(">HHH", data, strip_offset + index * 6)
        for index in range(width * height)
    ]
    if any(value & 3 for rgb in source_rgb for value in rgb):
        source_rgb = [tuple(swap16(value) for value in rgb) for rgb in source_rgb]
    if any(value & 3 for rgb in source_rgb for value in rgb):
        raise SystemExit("source is neither native nor byte-swapped 14-bit RGB")
    if args.color_chart:
        levels = tuple(round(index * 16383 / 4) * 4 for index in range(5))
        source_rgb = []
        patches_across = (width + 7) // 8
        for row in range(height):
            for column in range(width):
                patch = row // 8 * patches_across + column // 8
                source_rgb.append(tuple(levels[(patch // (5 ** channel)) % 5]
                                        for channel in range(3)))

    plane = bytearray(pixels * 2)
    padded_rgb = bytearray(pixels * 6)
    for output_row in range(output_height):
        source_row = min(max(output_row - args.border, 0), height - 1)
        for output_column in range(output_width):
            source_column = min(max(output_column - args.border, 0), width - 1)
            source_index = source_row * width + source_column
            output_index = output_row * output_width + output_column
            rgb = source_rgb[source_index]
            active_row = output_row - args.border
            active_column = output_column - args.border
            channel = 0 if not (active_row & 1 or active_column & 1) else 2 if active_row & 1 and active_column & 1 else 1
            struct.pack_into(">H", plane, output_index * 2, rgb[channel])
            struct.pack_into(">HHH", padded_rgb, output_index * 6, *rgb)

    if args.zero_mosaic:
        plane[:] = bytes(len(plane))
    if args.zero_proxy:
        padded_rgb[:] = bytes(len(padded_rgb))

    padded_offset = append(data, padded_rgb)
    for tag, value in (
        (0x0100, output_width), (0x0101, output_height),
        (0x0111, padded_offset), (0x0116, output_height), (0x0117, len(padded_rgb)),
    ):
        struct.pack_into(">I", data, tags[tag] + 8, value)

    b4c3_offset = append(data, plane)
    struct.pack_into(">HHII", data, tags[0xB4C5], 0xB4C3, 3, pixels, b4c3_offset)

    # LibRaw documents the old Imacon B4C7 geometry fields at byte 78.
    b4c7 = bytearray(282)
    struct.pack_into(">I", b4c7, 0, len(b4c7) - 4)
    struct.pack_into(">H", b4c7, 27, 6300)
    struct.pack_into(">H", b4c7, 29, 1)
    b4c7[32:53] = b"English v. 4.8.9 (PC)"
    b4c7[54:64] = b"FX04096013"
    struct.pack_into(">6I", b4c7, 78, output_width, output_height,
                     args.border, args.border, args.border, args.border)
    struct.pack_into(">3f", b4c7, 154, 1.0, 1.0, 1.0)
    b4c7_offset = append(data, b4c7)
    struct.pack_into(">HHII", data, tags[0xB4C7], 0xB4C7, 1, len(b4c7), b4c7_offset)

    # C621 is DNG ColorMatrix1, not a camera-model string.
    matrix = b"".join(struct.pack(">ii", value, 1) for value in (1, 0, 0, 0, 1, 0, 0, 0, 1))
    matrix_offset = append(data, matrix)
    struct.pack_into(">HHII", data, tags[0xC621], 0xC621, 10, 9, matrix_offset)

    args.output.write_bytes(data)

    # Small self-check: all three payload pointers and geometry must survive serialization.
    check = args.output.read_bytes()
    check_tags = ifd0_entries(check)
    assert entry(check, check_tags[0xB4C3]) == (0xB4C3, 3, pixels, b4c3_offset)
    assert struct.unpack_from(">6I", check, b4c7_offset + 78) == (
        output_width, output_height, args.border, args.border, args.border, args.border)
    assert entry(check, check_tags[0xC621]) == (0xC621, 10, 9, matrix_offset)
    print(f"wrote {args.output}: {output_width}x{output_height}, RGGB B4C3 SHORT[{pixels}] at {b4c3_offset}")


if __name__ == "__main__":
    main()
