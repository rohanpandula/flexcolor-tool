#!/usr/bin/env python3
"""Install and statically verify an ABI-correct direct source wrapper."""

from pathlib import Path


DLL = Path("/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix/drive_c/FlexColor/DLLS/FlexColor.dll")
ORIG = DLL.with_suffix(".dll.orig")
BASE = 0x70000000
DELTA = 0xC00  # file offset = VA - image base - delta

CAVE = 0x706B2525
CALLSITE = 0x7033D023
OP_NEW = 0x704A48DE
MKSOURCE = 0x704E1270
RESET_SHIM = 0x706B2580
RESET_CALLSITE = 0x7033C634
RESET_CAPTURE = 0x7033D7E0

ORIGINAL_FACTORY_CALL = bytes.fromhex("8b0dacbea3708b018b5004ffd2")
NEXT_INSTRUCTION = bytes.fromhex("68f0040000")  # push 0x4f0 at 0x7033d030
ORIGINAL_RESET_CALL = bytes.fromhex("e8a7110000")


def fo(va):
    return va - BASE - DELTA


def rel32(src_end_va, target_va):
    rel = target_va - src_end_va
    assert -(2**31) <= rel < 2**31
    return rel.to_bytes(4, "little", signed=True)


def emit_call(code, target):
    return code + b"\xe8" + rel32(CAVE + len(code) + 5, target)


def build_cave():
    # Entry stack: return address followed by the caller's 0x424-byte CFileSpec.
    code = bytes.fromhex("55 8b ec 56")                # push ebp; mov ebp,esp; push esi
    code += bytes.fromhex("68 48 04 00 00")             # push 0x448
    code = emit_call(code, OP_NEW)
    code += bytes.fromhex("83 c4 04 85 c0")             # add esp,4; test eax,eax
    alloc_fail_fixup = len(code)
    code += b"\x74\x00"                                 # je fail
    code += bytes.fromhex("8d 4d 08 51 50")             # &incoming CFileSpec; push arg2; push obj
    code = emit_call(code, MKSOURCE)
    code += bytes.fromhex("85 c0")                      # test eax,eax
    ctor_fail_fixup = len(code)
    code += b"\x74\x00"                                 # je fail
    code += bytes.fromhex(
        "8b f0 "                                         # mov esi,eax
        "8b 16 8b 42 34 8b ce ff d0 "                  # source->vtable[0x34]()
        "84 c0"                                         # test al,al
    )
    valid_fixup = len(code)
    code += b"\x75\x00"                                 # jne success
    code += bytes.fromhex(
        "8b 16 8b 42 30 6a 01 8b ce ff d0"             # source->vtable[0x30](1)
    )

    fail = len(code)
    code += bytes.fromhex("33 c0 5e 5d c2 24 04")       # NULL; restore; ret 0x424
    success = len(code)
    code += bytes.fromhex("8b c6 5e 5d c2 24 04")       # source; restore; ret 0x424

    mutable = bytearray(code)
    for fixup, target in ((alloc_fail_fixup, fail), (ctor_fail_fixup, fail), (valid_fixup, success)):
        rel = target - (fixup + 2)
        assert -128 <= rel <= 127
        mutable[fixup + 1] = rel & 0xFF
    return bytes(mutable)


def build_reset_shim():
    # Entry stack: return address, raw object. Keep a complete DNG capture object;
    # otherwise tail-call the original reset with its stack and ABI untouched.
    code = bytes.fromhex(
        "8b 44 24 04 "                 # mov eax,[esp+4]
        "83 b8 f4 04 00 00 01"         # cmp dword [eax+0x4f4],1
    )
    fallback_fixups = []
    fallback_fixups.append(len(code))
    code += b"\x75\x00"               # jne fallback
    code += bytes.fromhex("8b 80 f8 04 00 00 85 c0")
    fallback_fixups.append(len(code))
    code += b"\x74\x00"               # je fallback
    code += bytes.fromhex("83 78 20 00")
    fallback_fixups.append(len(code))
    code += b"\x74\x00"               # je fallback
    code += bytes.fromhex("b0 01 c2 04 00")
    fallback = len(code)
    code += b"\xe9" + rel32(RESET_SHIM + len(code) + 5, RESET_CAPTURE)

    mutable = bytearray(code)
    for fixup in fallback_fixups:
        rel = fallback - (fixup + 2)
        assert -128 <= rel <= 127
        mutable[fixup + 1] = rel & 0xFF
    return bytes(mutable)


def main():
    original = ORIG.read_bytes()
    assert original[fo(CALLSITE):fo(CALLSITE) + 13] == ORIGINAL_FACTORY_CALL
    assert original[fo(CALLSITE) + 13:fo(CALLSITE) + 18] == NEXT_INSTRUCTION
    assert original[fo(RESET_CALLSITE):fo(RESET_CALLSITE) + 5] == ORIGINAL_RESET_CALL

    cave = build_cave()
    reset_shim = build_reset_shim()
    assert len(cave) <= 0xDB  # raw .text padding through the next section
    assert not any(original[fo(CAVE):fo(CAVE) + len(cave)])
    assert not any(original[fo(RESET_SHIM):fo(RESET_SHIM) + len(reset_shim)])
    patched = bytearray(original)
    patched[fo(CAVE):fo(CAVE) + len(cave)] = cave
    patched[fo(RESET_SHIM):fo(RESET_SHIM) + len(reset_shim)] = reset_shim
    patched[fo(CALLSITE):fo(CALLSITE) + 13] = (
        b"\xe8" + rel32(CALLSITE + 5, CAVE) + b"\x90" * 8
    )
    patched[fo(RESET_CALLSITE):fo(RESET_CALLSITE) + 5] = (
        b"\xe8" + rel32(RESET_CALLSITE + 5, RESET_SHIM)
    )

    assert patched[fo(CALLSITE) + 13:fo(CALLSITE) + 18] == NEXT_INSTRUCTION
    assert patched[fo(0x7053743F):fo(0x7053743F) + 6] == bytes.fromhex("0f84a2180000")
    assert patched[fo(0x70537490):fo(0x70537490) + 2] == bytes.fromhex("747f")
    # ctor: FUN_705373f0 returned al=0 despite successful parse -> je takes fail.
    # Force the success path so C621/DNG docs construct their capture object.
    DNG_FAIL_JMP = 0x7033BC87
    assert patched[fo(DNG_FAIL_JMP):fo(DNG_FAIL_JMP) + 6] == bytes.fromhex("0f84f1010000")
    patched[fo(DNG_FAIL_JMP):fo(DNG_FAIL_JMP) + 6] = b"\x90" * 6
    DLL.write_bytes(patched)
    print(
        f"installed {len(cave)}-byte wrapper + {len(reset_shim)}-byte DNG reset guard; "
        "factory call=13 bytes; DNG reader pristine; ctor dng-result je nopped"
    )


if __name__ == "__main__":
    main()
