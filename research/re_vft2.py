#!/usr/bin/env python3
"""Clean vftable dumper: stops at non-code entries."""
import struct, sys
from re_fcrp import pe, image, names, off, va_of, size, BASE

TEXT_LO, TEXT_HI = BASE + 0x1000, BASE + size

def is_code(e):
    return BASE < e < BASE + size  # crude: any mapped VA

def dump(va, maxn=60, label=""):
    o = off(va)
    out = [f"=== vftable @ {hex(va)} {label}"]
    n = 0
    while n < maxn:
        e = struct.unpack_from("<I", image, o + 4*n)[0]
        if not is_code(e):
            out.append(f"  [{n}] END ({hex(e)})")
            break
        out.append(f"  [{n}] {hex(e)}")
        n += 1
    return "\n".join(out)

def cols_for(td):
    res = []
    pat = struct.pack("<I", td)
    start = 0
    while True:
        i = image.find(pat, start)
        if i < 0: break
        start = i + 1
        if i < 12: continue
        if struct.unpack_from("<I", image, i - 12)[0] == 0:
            c = va_of(i - 12)
            if c: res.append(c)
    return res

def vfts_for_col(cva):
    res = []
    pat = struct.pack("<I", cva)
    start = 0
    while True:
        i = image.find(pat, start)
        if i < 0: break
        start = i + 4
        res.append(i + 4)
    return res

if __name__ == "__main__":
    want = sys.argv[1:] if len(sys.argv) > 1 else ["CFCRPConnection", "CNDKClientSocket", "CNDKServerSocket",
               "CNDKMessage", "CNDKDataBuffer", "CNDKMessageData", "CMFCSocketServer",
               "CTaskServerSaveFrom3f", "CTaskServer", "CTask@@",
               "CFCRPServerDlg", "CExportJob"]
    import re
    seen = set()
    for nm, tds in sorted(names.items()):
        s = nm.decode()
        if not any(w.encode() in nm for w in want): continue
        for td in tds:
            for c in cols_for(td):
                for fo in vfts_for_col(c):
                    v = va_of(fo)
                    if v is None or v in seen: continue
                    seen.add(v)
                    print(dump(v, 45, s))
                    print()
