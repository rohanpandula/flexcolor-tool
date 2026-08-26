#!/usr/bin/env python3
"""Static RE helper: RTTI hunt + xrefs in FlexColor.dll (base 0x70000000)."""
import pefile, re, struct, sys, bisect

DLL = "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix/drive_c/FlexColor/DLLS/FlexColor.dll.orig"
BASE = 0x70000000

pe = pefile.PE(DLL)
image = pe.__data__
size = len(image)

# section map
secs = []
for s in pe.sections:
    va = BASE + s.VirtualAddress
    secs.append((va, va + max(s.Misc_VirtualSize, s.SizeOfRawData), s.Name.decode(errors="replace").rstrip("\x00"), s.PointerToRawData))
    # note: fileoff mapping via get_offset_from_rva instead

def off(va):
    return pe.get_offset_from_rva(va - BASE)

def va_of(off_):
    # reverse lookup
    for s in pe.sections:
        if s.PointerToRawData <= off_ < s.PointerToRawData + s.SizeOfRawData:
            return BASE + s.VirtualAddress + (off_ - s.PointerToRawData)
    return None

# 1) find all .?AV / .?AU type descriptor names
names = {}  # name_bytes -> td_va
for m in re.finditer(rb"\.\?[A-Z][AV][A-Za-z0-9_@$?]{2,120}", image):
    nm = m.group()
    off_ = m.start()
    va = va_of(off_)
    if va is None:
        continue
    # TypeDescriptor: vtable ptr (8 bytes on x86: 2 ptrs? no - x86: 1 spare ptr + col ptr? layout: {void *pVFTable; void *spare; char name[]})
    # name starts at td+8
    td = va - 8
    if td > BASE:
        names.setdefault(nm, []).append(td)

def find_names(pat):
    rx = re.compile(pat)
    return {k: v for k, v in names.items() if rx.search(k)}

if __name__ == "__main__":
    pat = sys.argv[1] if len(sys.argv) > 1 else r"CFCRP|CNDK|MFCSocket|Task|ExportJob|CSave"
    hits = find_names(pat.encode())
    print(f"{len(hits)} matches")
    for k in sorted(hits):
        print(hex(hits[k][0]), k.decode())
