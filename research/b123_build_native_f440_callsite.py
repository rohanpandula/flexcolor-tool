#!/usr/bin/env python3
"""Redirect the native late F440 caller to fixed oracle source/destination specs."""

import os
import shutil
import struct
import sys

import pefile


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DLL_DIR = f"{WP}/drive_c/FlexColor/DLLS"
LIVE = f"{DLL_DIR}/FlexColor.dll"
PRISTINE = f"{DLL_DIR}/FlexColor.dll.prehook"
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b123_hooked.dll")

BASE = 0x70000000
HOOK = 0x703A0315
RETURN = 0x703A031A
CAVE = 0x706D0A90
CAVE_SIZE = 0x100
SOURCE = CAVE + 0x80
DESTINATION = CAVE + 0xB0
MARKER_PATH = CAVE + 0x70

CFILESPEC_CTOR = 0x70274C70
SAVE_FROM_3F = 0x7024F440
IAT_CREATE_FILE_W = 0x706B329C
IAT_CLOSE_HANDLE = 0x706B328C
SOURCE_BYTES = b"C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff\0"
DESTINATION_BYTES = b"C:\\users\\rohan\\Pictures\\Scratchpad\\ox_oracle.tif\0"
MARKER_PATH_BYTES = "C:\\y\0".encode("utf-16le")


def rel32(source, target):
    return struct.pack("<i", target - (source + 5))


def build_cave():
    cave = bytearray(CAVE_SIZE)
    code = bytearray()

    def emit(data):
        code.extend(data)

    def call(target):
        call_va = CAVE + len(code)
        emit(b"\xE8" + rel32(call_va, target))

    # Preserve the exact native F440 register arguments while replacing its two
    # already-constructed by-value CFileSpecs in place.
    emit(b"\x51\x52")                                    # push ecx; push edx
    emit(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x03")
    emit(b"\x68\x00\x00\x00\x40")
    emit(b"\x68" + struct.pack("<I", MARKER_PATH))
    emit(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
    emit(b"\x50\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE))
    emit(b"\x8D\x84\x24\x2C\x04\x00\x00")          # destination = saved ESP+0x42c
    emit(b"\xB9" + struct.pack("<I", DESTINATION))
    emit(b"\x6A\x00\x6A\x00")
    call(CFILESPEC_CTOR)
    emit(b"\x8D\x44\x24\x08")                         # source = saved ESP+8
    emit(b"\xB9" + struct.pack("<I", SOURCE))
    emit(b"\x6A\x00\x6A\x00")
    call(CFILESPEC_CTOR)
    emit(b"\x5A\x59")                                    # restore edx; ecx
    emit(b"\xC7\x84\x24\x54\x08\x00\x00\x01\x00\x00\x00")
    call(SAVE_FROM_3F)
    jump_va = CAVE + len(code)
    emit(b"\xE9" + rel32(jump_va, RETURN))

    assert len(code) <= 0x70
    assert 0x70 + len(MARKER_PATH_BYTES) <= 0x80
    assert 0x80 + len(SOURCE_BYTES) <= 0xB0
    assert 0xB0 + len(DESTINATION_BYTES) <= CAVE_SIZE
    cave[:len(code)] = code
    cave[0x70:0x70 + len(MARKER_PATH_BYTES)] = MARKER_PATH_BYTES
    cave[0x80:0x80 + len(SOURCE_BYTES)] = SOURCE_BYTES
    cave[0xB0:0xB0 + len(DESTINATION_BYTES)] = DESTINATION_BYTES
    return bytes(cave), len(code)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry"
    if mode == "--restore":
        shutil.copyfile(PRISTINE, LIVE)
        print("restored prehook DLL")
        return
    if mode not in ("--dry", "--deploy"):
        raise SystemExit("usage: b123_build_native_f440_callsite.py [--dry|--deploy|--restore]")

    image = bytearray(open(PRISTINE, "rb").read())
    pe = pefile.PE(data=image, fast_load=True)
    offset = lambda va: pe.get_offset_from_rva(va - BASE)
    expected_call = b"\xE8" + rel32(HOOK, SAVE_FROM_3F)
    assert image[offset(HOOK):offset(HOOK) + 5] == expected_call
    assert not any(image[offset(CAVE):offset(CAVE) + CAVE_SIZE])
    cave, code_size = build_cave()
    image[offset(CAVE):offset(CAVE) + CAVE_SIZE] = cave
    image[offset(HOOK):offset(HOOK) + 5] = b"\xE9" + rel32(HOOK, CAVE)
    with open(OUTPUT, "wb") as output:
        output.write(image)
    print(f"wrote {OUTPUT}; cave code={code_size:#x}")
    if mode == "--deploy":
        shutil.copyfile(OUTPUT, LIVE)
        print("deployed native F440 callsite hook")


if __name__ == "__main__":
    main()
