"""Compare anchored point curves with native x86 instructions, without Wine.

Run: python -m research.curve_point_oracle /path/to/FlexColor.dll
Only local emulator allocation/free stubs replace native routines. No DLL,
Wine prefix, calibration, or profile on disk is modified.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP, UC_X86_REG_FPCW,
)

from flexcolor.scanner_curves import highshadow_curve_lut, point_curve_lut
from research.emulate_pixel_correction import load_image


DLL_SHA256 = "429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4"
REGIONS = {
    "builder": (0x70268fc0, 0x70269298),
    "knots": (0x70269860, 0x702698c0),
    "point_evaluator": (0x702698c0, 0x702699cf),
    "basis_evaluator": (0x702699e0, 0x70269b85),
    "integer_conversion": (0x7061c3c0, 0x7061c46b),
    "highshadow_evaluator": (0x70267720, 0x70267863),
    "highshadow_initializer": (0x70268080, 0x70268176),
    "child_table_getter": (0x702661f0, 0x702661ff),
}
HIGHSHA_CASES = [
    (256, 14400, 1606, 14776, low_mode, high_mode)
    for low_mode in range(3) for high_mode in range(3)
] + [
    (0, 16383, 0, 16383, 1, 1),
    (0, 1, 1606, 14776, 1, 1),
    (16382, 16383, 0, 16383, 1, 1),
    (1, 16382, 63, 16380, 1, 1),
    (8000, 8001, 1000, 1000, 1, 1),
]
CASES = [
    ((0, 255), (0, 255)),
    ((0, 123, 255), (0, 126, 255)),
    ((0, 116, 255), (0, 145, 255)),
    ((0, 93, 216, 255), (0, 124, 187, 255)),
    ((0, 2, 50, 255), (0, 39, 50, 255)),
    ((0, 1, 128, 254, 255), (0, 220, 20, 240, 255)),
    ((0, 3, 48, 100, 200, 255), (0, 25, 145, 33, 200, 255)),
    ((0, 20, 63, 120, 160, 220, 255), (0, 100, 0, 255, 40, 240, 255)),
    ((0, 1, 2, 3, 128, 200, 254, 255), (0, 3, 60, 15, 0, 255, 230, 255)),
    ((0, 10, 20, 40, 70, 130, 200, 230, 255), (0, 100, 20, 0, 255, 60, 240, 255, 255)),
    ((0, 1, 10, 30, 60, 100, 150, 200, 254, 255), (0, 220, 0, 255, 40, 5, 240, 30, 255, 255)),
    ((0, 4, 128, 252, 255), (0, 4, 128, 252, 255)),
]


class PointCurveOracle:
    def __init__(self, binary):
        if hashlib.sha256(Path(binary).read_bytes()).hexdigest() != DLL_SHA256:
            raise ValueError("unrecognized original native binary")
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        load_image(self.uc, str(binary))
        for address, size in ((0x01000000, 0x20000), (0x02000000, 0x20000), (0x03000000, 0x1000)):
            self.uc.mem_map(address, size)
        self.uc.mem_write(0x704a47fa, bytes.fromhex("b800800101c3"))
        self.uc.mem_write(0x704a458a, b"\xc3")
        self.context = self.uc.context_save()

    def run(self, xs, ys):
        if not 2 <= len(xs) == len(ys) <= 10:
            raise ValueError("native point object holds 2–10 points")
        obj = bytearray(0x100)
        obj[8] = 1
        struct.pack_into("<H", obj, 0xe4, len(xs))
        for index, (x, y) in enumerate(zip(xs, ys)):
            struct.pack_into("BB", obj, 0x24 + index * 20, x, y)
        self.uc.context_restore(self.context)
        self.uc.mem_write(0x01000000, bytes(obj))
        self.uc.mem_write(0x01001000, b"\xff" * 32768)
        self.uc.mem_write(0x0201f000, struct.pack("<II", 0x03000000, 0x01001000))
        self.uc.reg_write(UC_X86_REG_ESP, 0x0201f000)
        self.uc.reg_write(UC_X86_REG_ECX, 0x01000000)
        self.uc.reg_write(UC_X86_REG_FPCW, 0x027f)
        self.uc.emu_start(0x70268fc0, 0x03000000, timeout=120_000_000)
        if self.uc.reg_read(UC_X86_REG_EIP) != 0x03000000:
            raise RuntimeError("native point constructor did not return")
        return np.frombuffer(self.uc.mem_read(0x01001000, 32768), dtype="<u2").copy()

    def run_highshadow(self, child, shadow, highlight, output_shadow, output_highlight, shadow_mode, highlight_mode):
        obj = bytearray(0x40)
        struct.pack_into(
            "<I4H2f2I", obj, 0x18, 0x01000100,
            shadow, highlight, output_shadow, output_highlight,
            np.float32(16383 / (highlight - shadow)),
            np.float32((output_highlight - output_shadow) / 16383),
            shadow_mode, highlight_mode,
        )
        self.uc.context_restore(self.context)
        self.uc.mem_write(0x01000000, bytes(obj))
        self.uc.mem_write(0x01000100, struct.pack("<I", 0x01000200) + b"\0" * 16 + struct.pack("<I", 0x01001000))
        self.uc.mem_write(0x01000230, struct.pack("<I", 0x702661f0))
        self.uc.mem_write(0x01001000, child.astype("<u2").tobytes())
        self.uc.reg_write(UC_X86_REG_FPCW, 0x027f)
        result = []
        for value in range(16384):
            self.uc.mem_write(0x0201f000, struct.pack("<II", 0x03000000, value))
            self.uc.reg_write(UC_X86_REG_ESP, 0x0201f000)
            self.uc.reg_write(UC_X86_REG_ECX, 0x01000000)
            self.uc.emu_start(0x70267720, 0x03000000, count=1000)
            if self.uc.reg_read(UC_X86_REG_EIP) != 0x03000000:
                raise RuntimeError("native high/shadow evaluator did not return")
            result.append(self.uc.reg_read(UC_X86_REG_EAX) & 65535)
        return np.array(result, dtype="<u2")


def audit_highshadow(binary):
    oracle = PointCurveOracle(binary)
    # Deliberately nonidentity child with nondefault endpoint outputs.
    child = ((np.arange(16384, dtype=np.uint32) * 3 + 257) % 16384).astype("<u2")
    records = []
    for shadow, highlight, low, high, low_mode, high_mode in HIGHSHA_CASES:
        parameters = dict(shadow=shadow, highlight=highlight, output_shadow=low,
                          output_highlight=high, shadow_mode=low_mode, highlight_mode=high_mode)
        native = oracle.run_highshadow(child, **parameters)
        generated = highshadow_curve_lut(child, **parameters)
        delta = native.astype(np.int32) - generated.astype(np.int32)
        records.append({**parameters, "entries": 16384,
                        "native_sha256": hashlib.sha256(native.tobytes()).hexdigest(),
                        "generated_sha256": hashlib.sha256(generated.tobytes()).hexdigest(),
                        "different_entries": int(np.count_nonzero(delta)),
                        "maximum_delta": int(np.max(np.abs(delta)))})
    return {"child": "(arange(16384)*3+257)%16384",
            "child_sha256": hashlib.sha256(child.tobytes()).hexdigest(), "cases": records}


def region_provenance(binary, compare_binary=None):
    original = pefile.PE(str(binary))
    compared = pefile.PE(str(compare_binary)) if compare_binary else None
    records = {}
    for name, (start, end) in REGIONS.items():
        data = original.get_data(start - original.OPTIONAL_HEADER.ImageBase, end - start)
        record = {"start": hex(start), "end_exclusive": hex(end), "sha256": hashlib.sha256(data).hexdigest()}
        if compared:
            other = compared.get_data(start - compared.OPTIONAL_HEADER.ImageBase, end - start)
            record["comparison_sha256"] = hashlib.sha256(other).hexdigest()
            record["comparison_byte_differences"] = sum(a != b for a, b in zip(data, other))
            assert data == other, f"native {name} differs in comparison image"
        records[name] = record
    return {
        "original_dll_sha256": hashlib.sha256(Path(binary).read_bytes()).hexdigest(),
        "comparison_dll_sha256": hashlib.sha256(Path(compare_binary).read_bytes()).hexdigest() if compare_binary else None,
        "regions": records,
    }


def audit(binary, compare_binary=None):
    oracle = PointCurveOracle(binary)
    records = []
    for xs, ys in CASES:
        native = oracle.run(xs, ys)
        generated = point_curve_lut(xs, ys)
        delta = native.astype(np.int32) - generated.astype(np.int32)
        records.append({
            "xs": xs, "ys": ys, "entries": len(native),
            "native_sha256": hashlib.sha256(native.tobytes()).hexdigest(),
            "generated_sha256": hashlib.sha256(generated.tobytes()).hexdigest(),
            "different_entries": int(np.count_nonzero(delta)),
            "maximum_delta": int(np.max(np.abs(delta))),
        })
        print(f"{len(xs)} points: {records[-1]['different_entries']} differing words", file=sys.stderr, flush=True)
    return {
        "scope": "CPointCurve constructor component only; no profile/settings admission",
        "dll_sha256": DLL_SHA256, "builder": "0x70268fc0",
        "point_evaluator": "0x702698c0", "basis_evaluator": "0x702699e0",
        "x87_control": "0x027f", "cases": records,
        "instruction_provenance": region_provenance(binary, compare_binary),
        "highshadow": audit_highshadow(binary),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--compare-binary", type=Path)
    args = parser.parse_args()
    evidence = audit(args.binary, args.compare_binary)
    print(json.dumps(evidence, indent=2))
    assert all(case["different_entries"] == 0 for case in evidence["cases"])
    assert all(case["different_entries"] == 0 for case in evidence["highshadow"]["cases"])
