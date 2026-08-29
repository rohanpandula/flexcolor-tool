#!/usr/bin/env python3
"""Build/deploy a durable staged probe around the boot-thread F440 call."""

import os
import shutil
import struct
import sys

import pefile


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DLL_DIR = f"{WP}/drive_c/FlexColor/DLLS"
LIVE = f"{DLL_DIR}/FlexColor.dll"
PRISTINE = f"{DLL_DIR}/FlexColor.dll.prehook"
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b121_hooked.dll")

BASE = 0x70000000
HOOK = 0x7043860D
RETURN = 0x70438616
HOOK_BYTES = bytes.fromhex("8d4d18ff15b8486b70")
CAVE = 0x706D0A90
CAVE_SIZE = 0x100

LITERALS = 0x70AEAED4
SOURCE = LITERALS
DESTINATION = LITERALS + 0x30
MARKER_PATH = CAVE + 0xF2

CFILESPEC_CTOR = 0x70274C70
SAVE_FROM_3F = 0x7024F440
SOURCE_FACTORY = 0x70A3BEAC
IAT_CREATE_FILE_W = 0x706B329C
IAT_WRITE_FILE = 0x706B339C
IAT_CLOSE_HANDLE = 0x706B328C

SOURCE_BYTES = b"C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff\0"
DESTINATION_BYTES = b"C:\\users\\rohan\\Pictures\\Scratchpad\\ox_oracle.tif\0"
MARKER_PATH_BYTES = "C:\\x\0".encode("utf-16le")


def rel32(source, target):
    return struct.pack("<i", target - (source + 5))


def build_cave():
    code = bytearray()
    labels = {}
    rel8_fixups = []
    rel32_fixups = []

    def emit(data):
        code.extend(data)

    def label(name):
        labels[name] = len(code)

    def jcc(opcode, target):
        emit(bytes([opcode, 0]))
        rel8_fixups.append((len(code) - 1, target))

    def call(target):
        call_va = CAVE + len(code)
        emit(b"\xE8" + rel32(call_va, target))

    def call_label(target):
        emit(b"\xE8\x00\x00\x00\x00")
        rel32_fixups.append((len(code) - 4, target))

    emit(HOOK_BYTES)
    emit(b"\x9C\x60")                                    # pushfd; pushad
    emit(b"\x83\xEC\x10\x8B\xEC")                    # 16-byte record; EBP = ESP

    # CreateFileW(C:\b121.bin, GENERIC_WRITE, share RW, NULL,
    #             CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL)
    emit(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x03")
    emit(b"\x68\x00\x00\x00\x40")
    emit(b"\x68" + struct.pack("<I", MARKER_PATH))
    emit(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
    emit(b"\x8B\xF0")                                    # ESI = marker handle

    emit(b"\xC7\x45\x00" + struct.pack("<I", 0x31323142))

    # Build a readiness-failure mask: 1=manager, 2=task, 4=provider input,
    # 8=source-factory singleton.
    emit(b"\x33\xFF")                                    # xor edi,edi
    emit(b"\x83\xBB\xBC\x15\x00\x00\x00")
    jcc(0x75, "manager_ok")
    emit(b"\x83\xCF\x01")
    label("manager_ok")
    emit(b"\x83\xBB\x0C\x1A\x00\x00\x00")
    jcc(0x75, "task_ok")
    emit(b"\x83\xCF\x02")
    label("task_ok")
    emit(b"\x83\x7B\x18\x00")
    jcc(0x75, "provider_ok")
    emit(b"\x83\xCF\x04")
    label("provider_ok")
    emit(b"\x83\x3D" + struct.pack("<I", SOURCE_FACTORY) + b"\x00")
    jcc(0x75, "factory_ok")
    emit(b"\x83\xCF\x08")
    label("factory_ok")
    emit(b"\x89\x7D\x08")
    emit(b"\xC7\x45\x04\x02\x00\x00\x00")
    call_label("write_record")
    emit(b"\x85\xFF")
    jcc(0x75, "close")

    emit(b"\xC7\x45\x04\x03\x00\x00\x00")
    call_label("write_record")

    # F440 arguments, right-to-left: format, flags, provider, destination, source.
    emit(b"\x6A\x01\x6A\x00\x6A\x00\x6A\x00")
    for path in (DESTINATION, SOURCE):
        emit(b"\x81\xEC\x24\x04\x00\x00\x89\xE0")
        emit(b"\xB9" + struct.pack("<I", path))
        emit(b"\x6A\x00\x6A\x00")
        call(CFILESPEC_CTOR)
    emit(b"\x31\xD2\x8B\xCB")
    call(SAVE_FROM_3F)

    emit(b"\x89\x45\x08")
    emit(b"\xC7\x45\x04\x04\x00\x00\x00")
    call_label("write_record")

    label("close")
    emit(b"\x56\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE))
    emit(b"\x83\xC4\x10")
    emit(b"\x61\x9D")
    jump_va = CAVE + len(code)
    emit(b"\xE9" + rel32(jump_va, RETURN))

    label("write_record")
    emit(b"\x6A\x00")
    emit(b"\x8D\x45\x0C\x50")
    emit(b"\x6A\x0C")
    emit(b"\x55")
    emit(b"\x56")
    emit(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
    emit(b"\xC3")

    for displacement_offset, target in rel8_fixups:
        displacement = labels[target] - (displacement_offset + 1)
        assert -128 <= displacement <= 127, (target, displacement)
        code[displacement_offset] = displacement & 0xFF
    for displacement_offset, target in rel32_fixups:
        instruction_end = CAVE + displacement_offset + 4
        code[displacement_offset:displacement_offset + 4] = struct.pack(
            "<i", CAVE + labels[target] - instruction_end
        )

    assert len(code) <= 0xF2, f"code too large: {len(code):#x}"
    cave = bytearray(CAVE_SIZE)
    cave[:len(code)] = code
    cave[0xF2:0xF2 + len(MARKER_PATH_BYTES)] = MARKER_PATH_BYTES
    return bytes(cave)


def build_literals():
    data = bytearray(0xB0)
    data[SOURCE - LITERALS:SOURCE - LITERALS + len(SOURCE_BYTES)] = SOURCE_BYTES
    data[DESTINATION - LITERALS:DESTINATION - LITERALS + len(DESTINATION_BYTES)] = DESTINATION_BYTES
    return bytes(data)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry"
    if mode == "--restore":
        shutil.copyfile(PRISTINE, LIVE)
        print("restored prehook DLL")
        return
    if mode not in ("--dry", "--deploy"):
        raise SystemExit("usage: b121_build_staged_boot_probe.py [--dry|--deploy|--restore]")

    image = bytearray(open(PRISTINE, "rb").read())
    pe = pefile.PE(data=image, fast_load=True)
    offset = lambda va: pe.get_offset_from_rva(va - BASE)
    assert image[offset(HOOK):offset(HOOK) + 9] == HOOK_BYTES
    assert not any(image[offset(CAVE):offset(CAVE) + CAVE_SIZE])
    assert not any(image[offset(LITERALS):offset(LITERALS) + 0xB0])
    image[offset(CAVE):offset(CAVE) + CAVE_SIZE] = build_cave()
    image[offset(LITERALS):offset(LITERALS) + 0xB0] = build_literals()
    reloc = next(section for section in pe.sections if section.Name.rstrip(b"\0") == b".reloc")
    assert reloc.Characteristics == 0x42000040
    struct.pack_into("<I", image, reloc.get_file_offset() + 36, 0x40000040)
    image[offset(HOOK):offset(HOOK) + 9] = b"\xE9" + rel32(HOOK, CAVE) + b"\x90" * 4
    with open(OUTPUT, "wb") as output:
        output.write(image)
    print(f"wrote {OUTPUT}; cave={len(build_cave()):#x}; data=0xb0")
    if mode == "--deploy":
        shutil.copyfile(OUTPUT, LIVE)
        print("deployed staged boot probe")


if __name__ == "__main__":
    main()
