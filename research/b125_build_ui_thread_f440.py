#!/usr/bin/env python3
"""Capture serverMgr during init, then invoke F440 once from the UI WndProc."""

import os
import shutil
import struct
import sys

import pefile


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DLL_DIR = f"{WP}/drive_c/FlexColor/DLLS"
LIVE = f"{DLL_DIR}/FlexColor.dll"
PRISTINE = f"{DLL_DIR}/FlexColor.dll.prehook"
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b125_hooked.dll")

BASE = 0x70000000
CAPTURE_HOOK = 0x700EF406
CAPTURE_RETURN = 0x700EF40E
CAPTURE_BYTES = bytes.fromhex("c68424fc08000006")
UI_HOOK = 0x701799D0
UI_RETURN = 0x701799D6
UI_BYTES = bytes.fromhex("53558b6c240c")

CAVE = 0x70AEAED4
CAPTURE_CAVE = CAVE
UI_CAVE = CAVE + 0x60
CAPTURE_MARKER = CAVE + 0x120
SOURCE = CAVE + 0x140
DESTINATION = CAVE + 0x170
PRE_MARKER = CAVE + 0x190
POST_MARKER = CAVE + 0x1A0
MANAGER = CAVE + 0x1B0
GUARD = CAVE + 0x1B4
CAVE_SIZE = 0x1B8

CFILESPEC_CTOR = 0x70274C70
SAVE_FROM_3F = 0x7024F440
IAT_CREATE_FILE_W = 0x706B329C
IAT_CLOSE_HANDLE = 0x706B328C
SOURCE_BYTES = b"C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff\0"
DESTINATION_BYTES = b"C:\\users\\rohan\\Pictures\\Scratchpad\\ox_oracle.tif\0"
PRE_MARKER_BYTES = "C:\\z\0".encode("utf-16le")
POST_MARKER_BYTES = "C:\\q\0".encode("utf-16le")
CAPTURE_MARKER_BYTES = "C:\\m\0".encode("utf-16le")


def rel32(source, target):
    return struct.pack("<i", target - (source + 5))


def build_capture():
    code = bytearray(CAPTURE_BYTES)
    code += b"\xA3" + struct.pack("<I", MANAGER)          # [manager] = eax
    code += b"\x50"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x03"
    code += b"\x68\x00\x00\x00\x40"
    code += b"\x68" + struct.pack("<I", CAPTURE_MARKER)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x50\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE)
    code += b"\x58"
    jump_va = CAPTURE_CAVE + len(code)
    code += b"\xE9" + rel32(jump_va, CAPTURE_RETURN)
    assert len(code) <= UI_CAVE - CAPTURE_CAVE
    return bytes(code)


def build_ui():
    code = bytearray()
    done_fixups = []
    touch_fixups = []

    def emit(data):
        code.extend(data)

    def jump_done(opcode):
        emit(bytes([opcode, 0]))
        done_fixups.append(len(code) - 1)

    def call(target):
        call_va = UI_CAVE + len(code)
        emit(b"\xE8" + rel32(call_va, target))

    emit(UI_BYTES)                                          # push ebx; push ebp; load msg
    emit(b"\x81\xFD\xEA\x22\x00\x00")                # cmp ebp,0x22ea
    jump_done(0x75)
    emit(b"\x80\x3D" + struct.pack("<I", GUARD) + b"\x00")
    jump_done(0x75)
    emit(b"\x83\x3D" + struct.pack("<I", MANAGER) + b"\x00")
    jump_done(0x74)
    emit(b"\xC6\x05" + struct.pack("<I", GUARD) + b"\x01")

    emit(b"\x9C\x60")                                    # preserve WndProc state
    emit(b"\x68" + struct.pack("<I", PRE_MARKER))
    emit(b"\xE8\x00\x00\x00\x00")
    touch_fixups.append(len(code) - 4)
    emit(b"\x6A\x01\x6A\x00\x6A\x00\x6A\x00")
    for path in (DESTINATION, SOURCE):
        emit(b"\x81\xEC\x24\x04\x00\x00\x89\xE0")
        emit(b"\xB9" + struct.pack("<I", path))
        emit(b"\x6A\x00\x6A\x00")
        call(CFILESPEC_CTOR)
    emit(b"\x31\xD2")
    emit(b"\x8B\x0D" + struct.pack("<I", MANAGER))
    call(SAVE_FROM_3F)
    emit(b"\x68" + struct.pack("<I", POST_MARKER))
    emit(b"\xE8\x00\x00\x00\x00")
    touch_fixups.append(len(code) - 4)
    emit(b"\x61\x9D")

    done = len(code)
    jump_va = UI_CAVE + len(code)
    emit(b"\xE9" + rel32(jump_va, UI_RETURN))
    for offset in done_fixups:
        displacement = done - (offset + 1)
        assert 0 <= displacement <= 0x7F
        code[offset] = displacement

    touch = len(code)
    emit(b"\x8B\x44\x24\x04")
    emit(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x03")
    emit(b"\x68\x00\x00\x00\x40\x50")
    emit(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
    emit(b"\x50\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE))
    emit(b"\xC2\x04\x00")
    for offset in touch_fixups:
        instruction_end = UI_CAVE + offset + 4
        code[offset:offset + 4] = struct.pack("<i", UI_CAVE + touch - instruction_end)
    assert len(code) <= SOURCE - UI_CAVE
    return bytes(code)


def build_cave():
    cave = bytearray(CAVE_SIZE)
    capture = build_capture()
    ui = build_ui()
    cave[:len(capture)] = capture
    cave[UI_CAVE - CAVE:UI_CAVE - CAVE + len(ui)] = ui
    cave[CAPTURE_MARKER - CAVE:CAPTURE_MARKER - CAVE + len(CAPTURE_MARKER_BYTES)] = CAPTURE_MARKER_BYTES
    cave[SOURCE - CAVE:SOURCE - CAVE + len(SOURCE_BYTES)] = SOURCE_BYTES
    cave[DESTINATION - CAVE:DESTINATION - CAVE + len(DESTINATION_BYTES)] = DESTINATION_BYTES
    cave[PRE_MARKER - CAVE:PRE_MARKER - CAVE + len(PRE_MARKER_BYTES)] = PRE_MARKER_BYTES
    cave[POST_MARKER - CAVE:POST_MARKER - CAVE + len(POST_MARKER_BYTES)] = POST_MARKER_BYTES
    return bytes(cave), len(capture), len(ui)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry"
    if mode == "--restore":
        shutil.copyfile(PRISTINE, LIVE)
        print("restored prehook DLL")
        return
    if mode not in ("--dry", "--deploy"):
        raise SystemExit("usage: b125_build_ui_thread_f440.py [--dry|--deploy|--restore]")

    image = bytearray(open(PRISTINE, "rb").read())
    pe = pefile.PE(data=image, fast_load=True)
    offset = lambda va: pe.get_offset_from_rva(va - BASE)
    assert image[offset(CAPTURE_HOOK):offset(CAPTURE_HOOK) + 8] == CAPTURE_BYTES
    assert image[offset(UI_HOOK):offset(UI_HOOK) + 6] == UI_BYTES
    assert not any(image[offset(CAVE):offset(CAVE) + CAVE_SIZE])
    cave, capture_size, ui_size = build_cave()
    image[offset(CAVE):offset(CAVE) + CAVE_SIZE] = cave

    reloc = next(section for section in pe.sections if section.Name.rstrip(b"\0") == b".reloc")
    assert reloc.Characteristics == 0x42000040
    struct.pack_into("<I", image, reloc.get_file_offset() + 36, 0xE0000040)

    image[offset(CAPTURE_HOOK):offset(CAPTURE_HOOK) + 8] = (
        b"\xE9" + rel32(CAPTURE_HOOK, CAPTURE_CAVE) + b"\x90" * 3
    )
    image[offset(UI_HOOK):offset(UI_HOOK) + 6] = (
        b"\xE9" + rel32(UI_HOOK, UI_CAVE) + b"\x90"
    )
    with open(OUTPUT, "wb") as output:
        output.write(image)
    print(f"wrote {OUTPUT}; capture={capture_size:#x}; ui={ui_size:#x}")
    if mode == "--deploy":
        shutil.copyfile(OUTPUT, LIVE)
        print("deployed UI-thread F440 hook")


if __name__ == "__main__":
    main()
