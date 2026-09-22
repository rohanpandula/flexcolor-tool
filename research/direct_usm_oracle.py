#!/usr/bin/env python3
"""Run the original USM tone/gate constructor instructions without Wine."""

import argparse
import hashlib
import json
from pathlib import Path
import struct

import numpy as np
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
from unicorn.x86_const import (
    UC_X86_REG_ESP, UC_X86_REG_ESI, UC_X86_REG_FPCW, UC_X86_REG_MXCSR,
)

from flexcolor.scanner_direct import direct_usm_tone_lut, positive_direct_usm_gate_lut
from research.emulate_pixel_correction import load_image
from research.direct_color_recovery import static_regions


def audit(binary):
    identity = static_regions(binary)
    uc = Uc(UC_ARCH_X86, UC_MODE_32)
    load_image(uc, str(binary))
    obj, tone, gate, stack, stop = 0x01000000, 0x01010000, 0x01020000, 0x02000000, 0x03000000
    uc.mem_map(obj, 0x30000)
    uc.mem_map(stack, 0x20000)
    uc.mem_map(stop, 0x1000)
    # Select native SSE truncation helper, not a Python replacement for it.
    uc.mem_write(0x70A6A240, struct.pack("<I", 1))
    uc.mem_write(0x707B6B9A, bytes(2))
    initial = uc.context_save()

    def run(entry, body):
        uc.context_restore(initial)
        uc.reg_write(UC_X86_REG_FPCW, 0x027F)
        uc.reg_write(UC_X86_REG_MXCSR, 0x1FA0)
        uc.mem_write(obj, bytes(body))
        uc.mem_write(stack + 0x10000, struct.pack("<II", stop, obj))
        uc.reg_write(UC_X86_REG_ESP, stack + 0x10000)
        uc.reg_write(UC_X86_REG_ESI, obj)
        uc.emu_start(entry, stop)

    rows = []
    for amount, reverse in ((-60, 1), (0, 0), (50, 0), (250, 1)):
        body = bytearray(0x200)
        struct.pack_into("<iI", body, 4, amount, tone)
        struct.pack_into("<H", body, 0xB0, 640)
        body[0xB9] = reverse
        run(0x7036D590, body)
        raw = bytes(uc.mem_read(tone, 65536))
        native = np.frombuffer(raw, dtype="<i4")
        differences = int(np.count_nonzero(native != direct_usm_tone_lut(amount)))
        assert differences == 0, amount
        rows.append({"kind": "tone", "amount": amount, "reverse": bool(reverse),
                     "native_sha256": hashlib.sha256(raw).hexdigest(),
                     "entries": 16384, "differences": differences})

    for threshold in (0, 1, 64, 128, 192, 1024, 16320):
        body = bytearray(0x200)
        struct.pack_into("<HI", body, 0xBA, threshold, gate)
        run(0x7036D9A0, body)
        raw = bytes(uc.mem_read(gate, 16384))
        native = np.frombuffer(raw, dtype=np.uint8)
        width = max(threshold >> 2, 128)
        generated = np.clip((np.arange(16384) - threshold + width) * 255 // width, 0, 255).astype(np.uint8)
        differences = int(np.count_nonzero(native != generated))
        assert differences == 0, threshold
        if threshold == 192:
            np.testing.assert_array_equal(native, positive_direct_usm_gate_lut())
        rows.append({"kind": "gate", "threshold": threshold, "width": width,
                     "native_sha256": hashlib.sha256(raw).hexdigest(),
                     "entries": 16384, "differences": differences})
    return {"dll_sha256": identity["sha256"], "x87_control": "0x027f",
            "tone_builder": "0x7036d590", "gate_builder": "0x7036d9a0",
            "scope": "Original native constructor instructions; synthetic initialized object, no whole-application claim.",
            "historical_amount250_endpoint": {
                "old_table_sha256": "54ce96e113f1483bbf53a4df544034f5bb57aa68a1eb5d6654df9ed57c5f6e9e",
                "index": 16383, "old_value": 250, "native_value": -100,
                "maximum_admitted_luma_index": (298 + 587 + 114) * 16383 // 1000,
            }, "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = audit(args.binary)
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text)
    print(text, end="")
