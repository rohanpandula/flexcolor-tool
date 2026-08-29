#!/usr/bin/env python3
"""Build/deploy the single-threaded SaveFrom3f oracle hook."""

import os
import shutil
import struct
import sys

import pefile


WP = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix"
DLL_DIR = f"{WP}/drive_c/FlexColor/DLLS"
LIVE = f"{DLL_DIR}/FlexColor.dll"
BACKUP = f"{DLL_DIR}/FlexColor.dll.prehook"
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b119_hooked.dll")

BASE = 0x70000000
HOOK = 0x7043860D
RETURN = 0x70438616
HOOK_BYTES = bytes.fromhex("8d4d18ff15b8486b70")
CAVE = 0x706D0A90
CAVE_SIZE = 0x100
SOURCE_OFFSET = 0x90
DESTINATION_OFFSET = 0xC0
GUARD_OFFSET = 0xFF

CFILESPEC_CTOR = 0x70274C70
SAVE_FROM_3F = 0x7024F440
SOURCE_FACTORY = 0x70A3BEAC
SOURCE = b"C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff\0"
DESTINATION = b"C:\\users\\rohan\\Pictures\\Scratchpad\\ox_oracle.tif\0"


def rel32(source, target):
    return struct.pack("<i", target - (source + 5))


def build_cave():
    cave = bytearray(CAVE_SIZE)
    code = bytearray()
    fixups = []

    def emit(data):
        code.extend(data)

    def jump_if_zero():
        emit(b"\x74\x00")
        fixups.append(len(code) - 1)

    emit(HOOK_BYTES)                                        # stolen body
    emit(b"\x9c\x60")                                     # pushfd; pushad
    emit(b"\x80\x3d" + struct.pack("<I", CAVE + GUARD_OFFSET) + b"\x00")
    guard_jump = len(code)
    emit(b"\x75\x00")                                     # jne done
    emit(b"\xc6\x05" + struct.pack("<I", CAVE + GUARD_OFFSET) + b"\x01")

    emit(b"\x83\xbb\xbc\x15\x00\x00\x00")             # [mgr+0x15bc]
    jump_if_zero()
    emit(b"\x83\xbb\x0c\x1a\x00\x00\x00")             # [mgr+0x1a0c]
    jump_if_zero()
    emit(b"\x83\x7b\x18\x00")                           # [mgr+0x18]
    jump_if_zero()
    emit(b"\x83\x3d" + struct.pack("<I", SOURCE_FACTORY) + b"\x00")
    jump_if_zero()

    # F440 arguments, right-to-left: format, flags, provider, destination, source.
    emit(b"\x6a\x01\x6a\x00\x6a\x00\x6a\x00")
    for path_offset in (DESTINATION_OFFSET, SOURCE_OFFSET):
        emit(b"\x81\xec\x24\x04\x00\x00")               # sub esp,0x424
        emit(b"\x89\xe0")                                 # eax = CFileSpec storage
        emit(b"\xb9" + struct.pack("<I", CAVE + path_offset))
        emit(b"\x6a\x00\x6a\x00")
        call_va = CAVE + len(code)
        emit(b"\xe8" + rel32(call_va, CFILESPEC_CTOR))

    emit(b"\x31\xd2\x8b\xcb")                             # edx=0; ecx=serverMgr
    call_va = CAVE + len(code)
    emit(b"\xe8" + rel32(call_va, SAVE_FROM_3F))

    done = len(code)
    code[guard_jump + 1] = (done - (guard_jump + 2)) & 0xFF
    for displacement_offset in fixups:
        displacement = done - (displacement_offset + 1)
        assert 0 <= displacement <= 0x7F
        code[displacement_offset] = displacement

    emit(b"\x61\x9d")                                     # popad; popfd
    jump_va = CAVE + len(code)
    emit(b"\xe9" + rel32(jump_va, RETURN))

    assert len(code) <= SOURCE_OFFSET, f"code overlaps source path: {len(code):#x}"
    assert SOURCE_OFFSET + len(SOURCE) <= DESTINATION_OFFSET
    assert DESTINATION_OFFSET + len(DESTINATION) <= GUARD_OFFSET
    cave[:len(code)] = code
    cave[SOURCE_OFFSET:SOURCE_OFFSET + len(SOURCE)] = SOURCE
    cave[DESTINATION_OFFSET:DESTINATION_OFFSET + len(DESTINATION)] = DESTINATION
    return bytes(cave), len(code)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry"
    if mode == "--restore":
        if not os.path.exists(BACKUP):
            raise SystemExit("prehook backup is missing")
        shutil.copyfile(BACKUP, LIVE)
        print("restored prehook DLL")
        return
    if mode not in ("--dry", "--deploy"):
        raise SystemExit("usage: b119_build_bootthread_oracle.py [--dry|--deploy|--restore]")

    image = open(LIVE, "rb").read()
    pe = pefile.PE(data=image, fast_load=True)
    offset = lambda va: pe.get_offset_from_rva(va - BASE)

    actual_hook = image[offset(HOOK):offset(HOOK) + len(HOOK_BYTES)]
    assert actual_hook == HOOK_BYTES, f"hook mismatch: {actual_hook.hex()}"
    assert not any(image[offset(CAVE):offset(CAVE) + CAVE_SIZE]), "cave is dirty"
    assert image[offset(0x7017C760):offset(0x7017C760) + 3] == b"\x31\xc0\xc3"
    assert image[offset(0x7033BC87):offset(0x7033BC87) + 6] == b"\x90" * 6
    assert any(image[offset(0x706B2525):offset(0x706B2580)]), "source wrapper is absent"

    cave, code_size = build_cave()
    patched = bytearray(image)
    patched[offset(CAVE):offset(CAVE) + CAVE_SIZE] = cave
    patched[offset(HOOK):offset(HOOK) + len(HOOK_BYTES)] = (
        b"\xe9" + rel32(HOOK, CAVE) + b"\x90" * 4
    )
    with open(OUTPUT, "wb") as output:
        output.write(patched)
    print(f"wrote {OUTPUT}; cave code={code_size:#x}, data={CAVE_SIZE - code_size:#x}")

    if mode == "--deploy":
        if not os.path.exists(BACKUP):
            shutil.copyfile(LIVE, BACKUP)
            print("saved prehook backup")
        shutil.copyfile(OUTPUT, LIVE)
        print("deployed boot-thread oracle hook")


if __name__ == "__main__":
    main()
