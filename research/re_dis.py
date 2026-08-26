#!/usr/bin/env python3
"""Disassembly helpers: ILT resolution, function disasm, xrefs."""
import struct, sys
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from re_fcrp import pe, image, off, va_of, BASE

md = Cs(CS_ARCH_X86, CS_MODE_32)
md.detail = False

def rd(va, n):
    o = off(va)
    return image[o:o+n]

def dw(va):
    return struct.unpack_from("<I", image, off(va))[0]

def resolve_ilt(va):
    """ILT thunk: E9 rel32."""
    b = rd(va, 8)
    if b[0] == 0xE9:
        rel = struct.unpack("<i", b[1:5])[0]
        return va + 5 + rel
    if b[0] == 0xFF and b[1] == 0x25:  # jmp [abs]
        tgt = struct.unpack("<I", b[2:6])[0]
        return ("iat", tgt)
    return None

def disasm(va, count=80, stop_at_ret=False):
    o = off(va)
    code = image[o:o+count*8]
    lines = []
    for ins in md.disasm(code, va):
        lines.append(f"{ins.address:08X}  {ins.mnemonic} {ins.op_str}")
        if stop_at_ret and ins.mnemonic.startswith("ret"):
            break
        if len(lines) >= count:
            break
    return "\n".join(lines)

def xrefs(target_va, limit=50):
    """Find dwords equal to target_va (code refs / vtable slots / pushes use imm too)."""
    pat = struct.pack("<I", target_va)
    res = []
    start = 0
    while len(res) < limit:
        i = image.find(pat, start)
        if i < 0: break
        start = i + 1
        v = va_of(i)
        if v: res.append(v)
    return res

def call_xrefs(func_va, limit=30):
    """Scan .text for E8/E9 rel32 targeting func_va."""
    # build text range
    res = []
    for s in pe.sections:
        name = s.Name.decode(errors="replace").rstrip("\x00")
        if ".text" not in name: continue
        lo = s.PointerToRawData
        sz = s.SizeOfRawData
        data = image[lo:lo+sz]
        base_va = BASE + s.VirtualAddress
        i = 0
        while True:
            j = data.find(b"\xE8", i)
            if j < 0 or len(res) >= limit: break
            if j + 5 <= sz:
                rel = struct.unpack_from("<i", data, j+1)[0]
                src = base_va + j
                if src + 5 + rel == func_va:
                    res.append(src)
            i = j + 1
    return res

if __name__ == "__main__":
    cmd = sys.argv[1]
    arg = int(sys.argv[2], 0)
    if cmd == "ilt":
        print(hex(arg), "->", resolve_ilt(arg))
    elif cmd == "dis":
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 80
        print(disasm(arg, n))
    elif cmd == "xref":
        for v in xrefs(arg): print(hex(v))
    elif cmd == "calls":
        for v in call_xrefs(arg): print(hex(v))
