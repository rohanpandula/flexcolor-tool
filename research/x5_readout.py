"""Offline arithmetic probes for one scanner row path. See X5_READOUT.md.

Requires a local copy of the original Windows build. Reads it as data.
No photos are needed. The examples exercise individual arithmetic stages.
"""

import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

import pefile


SHA256 = "429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4"


def corrected(raw_word, dark, net_white, target, pedestal):
    """Single column and channel, ordinary dark subtraction, no spatial filtering."""
    if not (0 <= raw_word <= 65535 and 0 <= dark <= 16383):
        raise ValueError("outside the transport or dark count range")
    signal = max(0, (raw_word >> 2) - dark)
    gain = 10000 if net_white < 1 else target * 10000 / net_white
    fixed = int(struct.unpack("<f", struct.pack("<f", gain))[0])
    product = fixed * signal
    if product > 2**31 - 1:
        raise OverflowError("model excludes signed product overflow")
    return min(16383, ((product // 10000) + pedestal) & 65535)


def verify_rows(data, base):
    """Exercise just the numerical row kernels on synthetic calibration arrays."""
    import unicorn as uc
    from unicorn import x86_const as x86

    # Six synthetic columns include a dark input, clipping, fractional gains,
    # an invalid net white (< 1), an underflow and distinct RGB positions.
    n = 18
    dark = [100 + k for k in range(n)]
    white = [12000, 10001, 13003, 0, 14999, 15000] * 3
    signal = [0, -20, 0, 0, 8001, 12001, 6000, 6000, 6000,
              12000, 15000, 15900, 12000, 4000, 2000, 25, 195, 1295]
    words = [4 * (s + d) + i % 4 for i, (s, d) in enumerate(zip(signal, dark))]
    obj, stack, row, offsets, gains, out = range(0x10000, 0x16000, 0x1000)
    vm = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
    vm.mem_map(obj, 0x6000)
    vm.mem_map(base, (len(data) + 4095) & ~4095, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    vm.mem_write(base, data)

    def run(a, end, **registers):
        for name, value in registers.items():
            vm.reg_write(getattr(x86, "UC_X86_REG_" + name), value)
        vm.emu_start(a, end, count=5000)
        if vm.reg_read(x86.UC_X86_REG_EIP) != end:
            raise ValueError("arithmetic replay exceeded its bound")

    def put(address, *values, fmt="I"):
        vm.mem_write(address, struct.pack(f"<{len(values)}{fmt}", *values))

    put(obj + 0x38, n // 3)
    put(obj + 0x478, n // 3)
    put(obj + 0x64, 15)
    put(obj + 0x3F4, offsets)
    put(obj + 0x404, gains)
    put(obj + 0x3FC, 35, fmt="H")
    put(offsets, *dark)
    put(gains, *(w + d for w, d in zip(white, dark)), fmt="f")
    put(row, *words, fmt="H")
    put(stack + 4, row, n)
    run(0x7044B8B0, 0x7044B8DC, ECX=obj, ESP=stack)
    run(0x70348360, 0x70348380, EDI=row, EBP=offsets, ECX=n)
    run(0x70347F83, 0x70347FC5, ESI=obj)
    # Skip the framing routine, which finds the usable sensor boundaries.
    run(0x70347FF1, 0x703480EF, ESI=obj, EDI=2)
    put(stack + 0x18, out, 0, 0, gains)
    put(stack + 0x2C, row, row, row)
    run(0x7034F977, 0x7034FAD9, EBX=obj)
    result = struct.unpack(f"<{n}H", vm.mem_read(out, 2 * n))
    expected = tuple(corrected(u, d, w, 17406, 35) for u, d, w in zip(words, dark, white))
    if result != expected:
        raise ValueError(f"replay mismatch {result} vs {expected}")
    return n


def probe(path, replay=False):
    binary = path.read_bytes()
    if hashlib.sha256(binary).hexdigest() != SHA256:
        raise ValueError("unexpected Windows build")
    pe = pefile.PE(data=binary, fast_load=True)
    data = pe.get_memory_mapped_image()

    def at(addr, fmt="I"):
        return struct.unpack_from("<" + fmt, data, addr - pe.OPTIONAL_HEADER.ImageBase)[0]

    vtable = 0x7072BF6C
    entries = [at(vtable + k) for k in (0x40, 0x90, 0x94, 0xC0)]
    if entries != [0x7034F760, 0x703608D0, 0x70360920, 0x7044B8B0]:
        raise ValueError("unexpected scanner dispatch")
    for model in (12, 15):
        if (at(0x706DCAC0 + model * 88), at(0x706DC4FC + model * 88)) != (2, 0):
            raise ValueError("unexpected scanner family")
    pitch = at(0x70734630, "d")
    lag = at(0x706DCA33, "B")
    width = at(0x7035655B)
    pedestal = int(at(0x70733D50, "f"))
    targets = [int(at(v, "f")) for v in (0x70735278, 0x70735270)]
    full = int(at(0x70733988, "d"))
    if (full, targets, pedestal, at(0x70733680, "d")) != (16383, [17406, 13000], 35, 10000):
        raise ValueError("unexpected count constants")
    if (at(0x707334E8, "d"), at(0x70733548, "d")) != (0.5, 2):
        raise ValueError("unexpected LUT exponents")
    lut = {math.isqrt(i * full) for i in range(full + 1)}
    absent = set(range(full + 1)) - lut
    if len(lut) != 12289 or max(absent) != 8080:
        raise ValueError("unexpected square root range")
    samples = {}
    for signal in (0, 3000, 6000, 12000):
        code = corrected((signal + 100) << 2, 100, 12000, targets[0], pedestal)
        samples[signal] = [code, math.isqrt(code * full)]
    if samples[0] != [35, 757] or samples[6000] != [8738, 11964]:
        raise ValueError("unexpected readout arithmetic")
    result = {
        "windows_sha256": SHA256,
        "models": [12, 15],
        "nominal_pixel_um": pitch * 10000,
        "nominal_width": width,
        "full_resolution_row_lag": lag,
        "ring_rows": 2 * lag + 1,
        "targets_by_frame_flag": targets,
        "pedestal": pedestal,
        "ideal_sqrt_unique_codes": len(lut),
        "ideal_sqrt_highest_unreachable": max(absent),
        "synthetic_net_signal_to_corrected_and_encoded_frame0_netwhite12000": samples,
    }
    if replay:
        result["synthetic_samples_matched_by_offline_x86_replay"] = verify_rows(
            data, pe.OPTIONAL_HEADER.ImageBase
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dll", type=Path)
    parser.add_argument("--replay", action="store_true", help="run offline arithmetic checks with Unicorn")
    args = parser.parse_args()
    print(json.dumps(probe(args.dll, args.replay), indent=2))
