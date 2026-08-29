#!/usr/bin/env python3
"""Instrument the boot-thread F440 call with durable one-byte stage markers."""

import os
import shutil
import struct
import sys

import pefile


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DLL_DIR = f"{WP}/drive_c/FlexColor/DLLS"
LIVE = f"{DLL_DIR}/FlexColor.dll"
PREHOOK = f"{DLL_DIR}/FlexColor.dll.prehook"
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b121_probe.dll")

BASE = 0x70000000
HOOK = 0x7043860D
RETURN = 0x70438616
HOOK_BYTES = bytes.fromhex("8d4d18ff15b8486b70")
CAVE = 0x706D0A90
CAVE_SIZE = 0x100
DATA = 0x70995950
DATA_SIZE = 0xB0
SOURCE = DATA
DESTINATION = DATA + 0x30
MARKER_PATH = DATA + 0x70
HANDLE = DATA + 0x88
WRITTEN = DATA + 0x8C
STAGE_ENTERED = DATA + 0x90
STAGE_BEFORE = DATA + 0x91
STAGE_RETURNED = DATA + 0x92

CFILESPEC_CTOR = 0x70274C70
SAVE_FROM_3F = 0x7024F440
SOURCE_FACTORY = 0x70A3BEAC
IAT_CREATE_FILE_W = 0x706B329C
IAT_WRITE_FILE = 0x706B339C
IAT_CLOSE_HANDLE = 0x706B328C

SOURCE_BYTES = b"C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff\0"
DESTINATION_BYTES = b"C:\\users\\rohan\\Pictures\\Scratchpad\\ox_oracle.tif\0"
MARKER_BYTES = "C:\\b121.bin\0".encode("utf-16le")


def rel32(source, target):
    return struct.pack("<i", target - (source + 5))


def build_payload():
    code = bytearray()
    done_fixups = []

    def emit(data):
        code.extend(data)

    def jump_done(opcode=b"\x0f\x84"):
        emit(opcode + b"\0\0\0\0")
        done_fixups.append(len(code) - 4)

    def write_stage(address):
        emit(b"\x6a\x00")                                     # overlapped
        emit(b"\x68" + struct.pack("<I", WRITTEN))
        emit(b"\x6a\x01")                                     # one byte
        emit(b"\x68" + struct.pack("<I", address))
        emit(b"\xff\x35" + struct.pack("<I", HANDLE))
        emit(b"\xff\x15" + struct.pack("<I", IAT_WRITE_FILE))

    emit(HOOK_BYTES)
    emit(b"\x9c\x60")                                         # pushfd; pushad

    # CreateFileW(C:\b121.bin, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, NORMAL, 0)
    emit(b"\x6a\x00\x68\x80\x00\x00\x00\x6a\x02\x6a\x00\x6a\x00")
    emit(b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", MARKER_PATH))
    emit(b"\xff\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
    emit(b"\xa3" + struct.pack("<I", HANDLE))
    emit(b"\x83\xf8\xff")
    jump_done()
    write_stage(STAGE_ENTERED)

    for field in (0x15BC, 0x1A0C):
        emit(b"\x83\xbb" + struct.pack("<I", field) + b"\x00")
        jump_done()

    write_stage(STAGE_BEFORE)
    emit(b"\x6a\x01\x6a\x00\x6a\x00\x6a\x00")
    for path in (DESTINATION, SOURCE):
        emit(b"\x81\xec\x24\x04\x00\x00\x89\xe0")
        emit(b"\xb9" + struct.pack("<I", path) + b"\x6a\x00\x6a\x00")
        call = CAVE + len(code)
        emit(b"\xe8" + rel32(call, CFILESPEC_CTOR))
    emit(b"\x31\xd2\x8b\xcb")
    call = CAVE + len(code)
    emit(b"\xe8" + rel32(call, SAVE_FROM_3F))
    emit(b"\x85\xc0\x74\x07")                              # status byte 4 or 0x84
    emit(b"\xc6\x05" + struct.pack("<I", STAGE_RETURNED) + b"\x84")
    write_stage(STAGE_RETURNED)

    done = len(code)
    for fixup in done_fixups:
        displacement = done - (fixup + 4)
        code[fixup:fixup + 4] = struct.pack("<i", displacement)
    emit(b"\xff\x35" + struct.pack("<I", HANDLE))
    emit(b"\xff\x15" + struct.pack("<I", IAT_CLOSE_HANDLE))
    emit(b"\x61\x9d")
    jump = CAVE + len(code)
    emit(b"\xe9" + rel32(jump, RETURN))
    assert len(code) <= CAVE_SIZE, f"probe cave overflow: {len(code):#x}"

    data = bytearray(DATA_SIZE)
    data[0:len(SOURCE_BYTES)] = SOURCE_BYTES
    data[0x30:0x30 + len(DESTINATION_BYTES)] = DESTINATION_BYTES
    data[0x70:0x70 + len(MARKER_BYTES)] = MARKER_BYTES
    data[0x90:0x93] = bytes((1, 3, 4))
    return bytes(code).ljust(CAVE_SIZE, b"\0"), bytes(data), len(code)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry"
    if mode == "--restore":
        shutil.copyfile(PREHOOK, LIVE)
        print("restored prehook DLL")
        return
    if mode not in ("--dry", "--deploy"):
        raise SystemExit("usage: b121_build_f440_stage_probe.py [--dry|--deploy|--restore]")

    image = open(PREHOOK, "rb").read()
    pe = pefile.PE(data=image, fast_load=True)
    offset = lambda va: pe.get_offset_from_rva(va - BASE)
    assert image[offset(HOOK):offset(HOOK) + len(HOOK_BYTES)] == HOOK_BYTES
    assert not any(image[offset(CAVE):offset(CAVE) + CAVE_SIZE])
    assert not any(image[offset(DATA):offset(DATA) + DATA_SIZE])
    assert image[offset(0x7017C760):offset(0x7017C760) + 3] == b"\x31\xc0\xc3"
    assert image[offset(0x7033BC87):offset(0x7033BC87) + 6] == b"\x90" * 6

    cave, data, code_size = build_payload()
    patched = bytearray(image)
    patched[offset(CAVE):offset(CAVE) + CAVE_SIZE] = cave
    patched[offset(DATA):offset(DATA) + DATA_SIZE] = data
    patched[offset(HOOK):offset(HOOK) + len(HOOK_BYTES)] = (
        b"\xe9" + rel32(HOOK, CAVE) + b"\x90" * 4
    )
    with open(OUTPUT, "wb") as output:
        output.write(patched)
    print(f"wrote {OUTPUT}; probe code={code_size:#x}")
    if mode == "--deploy":
        shutil.copyfile(OUTPUT, LIVE)
        print("deployed F440 stage probe")


if __name__ == "__main__":
    main()
