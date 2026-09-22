#!/usr/bin/env python3
"""Decode the typed research-only capture_c519_graph artifact."""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import pefile


def read_graph(path, binary):
    data = Path(path).read_bytes()
    from research.run_exact_oracle import EXPECTED_DLL_SHA256
    binary_bytes = Path(binary).read_bytes()
    if hashlib.sha256(binary_bytes).hexdigest() != EXPECTED_DLL_SHA256:
        raise ValueError('unrecognized native binary identity')
    pe = pefile.PE(data=binary_bytes)
    position = 0
    def take(size):
        nonlocal position
        result = data[position:position+size]
        if len(result) != size:
            raise ValueError(f'truncated graph at {position:#x}')
        position += size
        return result
    control, = struct.unpack('<I', take(4))
    version, control = control >> 16, control & 0xffff
    correction = take(0x124c if version >=5 else 0x1300)
    records = []
    for offset in list(range(8, 0x44, 4)) + list(range(0x50, 0x84, 4)):
        observed_offset, pointer = struct.unpack('<II', take(8))
        if offset != observed_offset:
            raise ValueError(f'graph offset mismatch {offset:#x} != {observed_offset:#x}')
        record = {'correction_offset': hex(offset), 'pointer': hex(pointer)}
        if pointer:
            body = take(0x20)
            vtable, = struct.unpack_from('<I', body)
            record.update(vtable=hex(vtable), common_hex=body.hex())
            if vtable == 0x707197dc:
                body += take(0xe4)
                count, = struct.unpack_from('<H',body,0x100)
                if count > 30:
                    raise ValueError('aggregate child count exceeds native capacity')
                record['children'] = [{'pointer': hex(struct.unpack_from('<I',body,0x10+i*4)[0]), 'operation': struct.unpack_from('<I',body,0x88+i*4)[0]} for i in range(count)]
            elif vtable == 0x70719794:
                body += take(0x14)
                record['wrapper_hex'] = body.hex()
            else:
                if version >= 2 and vtable in (0x707198fc, 0x7071986c):
                    extra = take(8)
                    record['curve_parameters'] = list(struct.unpack('<ff',extra))
                getter, = struct.unpack('<I', pe.get_data(vtable + (0x34 if version >= 2 else 0x30) - 0x70000000,4))
                lut_pointer, = struct.unpack_from('<I',body,0x14)
                direct_getter, = struct.unpack('<I',pe.get_data(vtable+0x30-0x70000000,4))
                has_lut = getter == (0x70266240 if version >= 2 else 0x702661f0) or (version >= 3 and direct_getter == 0x702661f0)
                if has_lut and lut_pointer:
                    start = position
                    lut = take(0x8000)
                    record.update(lut_offset=start, lut_sha256=hashlib.sha256(lut).hexdigest())
        records.append(record)
    final_luts_offset = None
    if version >= 4:
        final_luts_offset = position
        take(3*0x8000)
    if position != len(data):
        raise ValueError(f'{len(data)-position} trailing graph bytes')
    return {'artifact':str(Path(path).resolve()), 'sha256':hashlib.sha256(data).hexdigest(), 'format_version':version, 'final_luts_offset':final_luts_offset, 'x87_control_at_serializer_hook':hex(control), 'gamma':struct.unpack_from('<f',correction,0x52c)[0], 'mode':struct.unpack_from('<I',correction,0x970)[0], 'correction_sha256':hashlib.sha256(correction).hexdigest(), 'records':records}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--binary',type=Path,default=Path(__file__).resolve().parents[2]/'hasselblad_fc4891/RE/FlexColor.dll')
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    text=json.dumps(read_graph(a.capture,a.binary),indent=2)+'\n'
    if a.output:
        a.output.write_text(text)
    else:
        print(text,end='')

if __name__=='__main__':
    main()
