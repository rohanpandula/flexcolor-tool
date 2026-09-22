#!/usr/bin/env python3
"""Execute native curve composition with an explicit post-table poison.

The Gamma=0 input is generated from the recovered conversion. This experiment
proves unchecked native lookup behavior; it does not infer real heap contents.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

import numpy as np
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_MEM_READ
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_ESP

from flexcolor.inversion import _c519_outer_negative_lut
from research.emulate_pixel_correction import load_image
from research.run_exact_oracle import EXPECTED_DLL_SHA256


def probe(dll: Path) -> dict:
    if hashlib.sha256(dll.read_bytes()).hexdigest() != EXPECTED_DLL_SHA256:
        raise ValueError('unexpected DLL identity')
    exponent = 1 / (1 - 2 * 0.8)
    gamma = []
    indefinite = 0
    for index in range(16384):
        value = math.inf if not index else math.pow(index / 16383, exponent) * 16383
        if not math.isfinite(value) or value >= 2**31:
            gamma.append(0)
            indefinite += 1
        else:
            gamma.append(math.trunc(value) & 0xffff)
    gamma = np.asarray(gamma, dtype='<u2')
    outer = _c519_outer_negative_lut().astype('<u2')
    expected_oob = gamma[outer] >= 16384
    engine = Uc(UC_ARCH_X86, UC_MODE_32)
    load_image(engine, str(dll))
    data, stack, end = 0x1000000, 0x2000000, 0x3000000
    engine.mem_map(data, 0x100000)
    engine.mem_map(stack, 0x10000)
    engine.mem_map(end, 0x1000)
    pointers = (data + 0x10000, data + 0x30000, data + 0x50000)
    engine.mem_write(pointers[0], outer.tobytes())
    engine.mem_write(pointers[1], gamma.tobytes())
    engine.mem_write(pointers[2], np.arange(16384, dtype='<u2').tobytes())
    vtable = data + 0x400
    engine.mem_write(vtable + 0x30, struct.pack('<I', 0x702661f0))
    for index, pointer in enumerate(pointers):
        obj = data + 0x200 + 0x40 * index
        engine.mem_write(obj, struct.pack('<I', vtable))
        engine.mem_write(obj + 0x14, struct.pack('<I', pointer))
        engine.mem_write(data + 0x10 + index * 4, struct.pack('<I', obj))
    engine.mem_write(data + 0x100, struct.pack('<H', 3))
    reads = []
    engine.hook_add(UC_HOOK_MEM_READ,
                    lambda uc, access, address, size, value, user: reads.append(address),
                    begin=pointers[2] + 0x8000, end=pointers[2] + 0x1ffff)
    cases = []
    outputs = []
    for poison in (0, 0x3fff):
        engine.mem_write(pointers[2] + 0x8000, struct.pack('<H', poison) * 49152)
        reads.clear()
        output = []
        for index in range(16384):
            engine.mem_write(stack + 0x8000, struct.pack('<II', end, index))
            engine.reg_write(UC_X86_REG_ESP, stack + 0x8000)
            engine.reg_write(UC_X86_REG_ECX, data)
            engine.emu_start(0x70268210, end)
            output.append(engine.reg_read(UC_X86_REG_EAX) & 0xffff)
        output = np.asarray(output, dtype='<u2')
        outputs.append(output)
        assert len(reads) == int(expected_oob.sum())
        assert np.array_equal(output[~expected_oob], gamma[outer][~expected_oob])
        assert np.all(output[expected_oob] == poison)
        cases.append({'poison': poison, 'out_of_allocation_reads': len(reads),
                      'output_sha256': hashlib.sha256(output.tobytes()).hexdigest()})
    changed = int(np.count_nonzero(outputs[0] != outputs[1]))
    assert changed == int(expected_oob.sum())
    return {'dll_sha256': EXPECTED_DLL_SHA256, 'exponent': exponent,
            'integer_indefinite_entries': indefinite,
            'gamma_table_sha256': hashlib.sha256(gamma.tobytes()).hexdigest(),
            'input_count': 16384, 'out_of_allocation_inputs': int(expected_oob.sum()),
            'poison_dependent_outputs': changed, 'cases': cases,
            'scope': 'native getter and aggregate instructions, synthetic isolated lookup tables; no actual heap claim'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dll', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = probe(args.dll)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
