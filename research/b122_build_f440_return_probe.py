#!/usr/bin/env python3
"""Probe whether the boot-thread F440 call is entered and returns."""

import os
import shutil
import struct
import sys

import pefile


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DLL_DIR = f"{WP}/drive_c/FlexColor/DLLS"
LIVE = f"{DLL_DIR}/FlexColor.dll"
PREHOOK = f"{DLL_DIR}/FlexColor.dll.prehook"
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b122_probe.dll")

BASE = 0x70000000
HOOK = 0x7043860D
RETURN = 0x70438616
HOOK_BYTES = bytes.fromhex("8d4d18ff15b8486b70")
CAVE = 0x706D0A90
CAVE_SIZE = 0x100
SOURCE = CAVE + 0xC0
DESTINATION = CAVE + 0xCA
ENTER_MARKER = CAVE + 0xD4
RETURN_MARKER = CAVE + 0xE2

CFILESPEC_CTOR = 0x70274C70
SAVE_FROM_3F = 0x7024F440
IAT_CREATE_FILE_W = 0x706B329C
IAT_CLOSE_HANDLE = 0x706B328C

SOURCE_BYTES = b"C:\\4.fff\0"
DESTINATION_BYTES = b"C:\\o.tif\0"
ENTER_BYTES = "C:\\ent\0".encode("utf-16le")
RETURN_BYTES = "C:\\ret\0".encode("utf-16le")


def rel32(source, target):
    return struct.pack("<i", target - (source + 5))


def build_cave():
    code = bytearray()

    def emit(data):
        code.extend(data)

    def create_marker(path):
        # CreateFileW(path, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, NORMAL, 0)
        emit(b"\x6a\x00\x68\x80\x00\x00\x00\x6a\x02\x6a\x00\x6a\x00")
        emit(b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", path))
        emit(b"\xff\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
        emit(b"\x50\xff\x15" + struct.pack("<I", IAT_CLOSE_HANDLE))

    emit(HOOK_BYTES)
    emit(b"\x9c\x60")
    create_marker(ENTER_MARKER)

    emit(b"\x6a\x01\x6a\x00\x6a\x00\x6a\x00")
    for path in (DESTINATION, SOURCE):
        emit(b"\x81\xec\x24\x04\x00\x00\x89\xe0")
        emit(b"\xb9" + struct.pack("<I", path) + b"\x6a\x00\x6a\x00")
        call = CAVE + len(code)
        emit(b"\xe8" + rel32(call, CFILESPEC_CTOR))
    emit(b"\x31\xd2\x8b\xcb")
    call = CAVE + len(code)
    emit(b"\xe8" + rel32(call, SAVE_FROM_3F))

    create_marker(RETURN_MARKER)
    emit(b"\x61\x9d")
    jump = CAVE + len(code)
    emit(b"\xe9" + rel32(jump, RETURN))
    assert len(code) <= 0xC0, f"probe overlaps data: {len(code):#x}"

    cave = bytearray(CAVE_SIZE)
    cave[:len(code)] = code
    cave[0xC0:0xC0 + len(SOURCE_BYTES)] = SOURCE_BYTES
    cave[0xCA:0xCA + len(DESTINATION_BYTES)] = DESTINATION_BYTES
    cave[0xD4:0xD4 + len(ENTER_BYTES)] = ENTER_BYTES
    cave[0xE2:0xE2 + len(RETURN_BYTES)] = RETURN_BYTES
    return bytes(cave), len(code)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry"
    if mode == "--restore":
        shutil.copyfile(PREHOOK, LIVE)
        print("restored prehook DLL")
        return
    if mode not in ("--dry", "--deploy"):
        raise SystemExit("usage: b122_build_f440_return_probe.py [--dry|--deploy|--restore]")

    image = open(PREHOOK, "rb").read()
    pe = pefile.PE(data=image, fast_load=True)
    offset = lambda va: pe.get_offset_from_rva(va - BASE)
    assert image[offset(HOOK):offset(HOOK) + len(HOOK_BYTES)] == HOOK_BYTES
    assert not any(image[offset(CAVE):offset(CAVE) + CAVE_SIZE])
    assert image[offset(0x7017C760):offset(0x7017C760) + 3] == b"\x31\xc0\xc3"
    assert image[offset(0x7033BC87):offset(0x7033BC87) + 6] == b"\x90" * 6

    cave, code_size = build_cave()
    patched = bytearray(image)
    patched[offset(CAVE):offset(CAVE) + CAVE_SIZE] = cave
    patched[offset(HOOK):offset(HOOK) + len(HOOK_BYTES)] = (
        b"\xe9" + rel32(HOOK, CAVE) + b"\x90" * 4
    )
    with open(OUTPUT, "wb") as output:
        output.write(patched)
    print(f"wrote {OUTPUT}; probe code={code_size:#x}")
    if mode == "--deploy":
        shutil.copyfile(OUTPUT, LIVE)
        print("deployed F440 return probe")


if __name__ == "__main__":
    main()
