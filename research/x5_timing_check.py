"""Compare X5 timing arithmetic with isolated R185 excerpts on synthetic peaks.

Run from the repository root with python3 -m research.x5_timing_check oscode.bin.
The optional dependency is Unicorn. No device operations are present.
"""

import argparse
import hashlib
import random
import struct
from pathlib import Path

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc
from unicorn.x86_const import (
    UC_X86_REG_AX,
    UC_X86_REG_BP,
    UC_X86_REG_CS,
    UC_X86_REG_DS,
    UC_X86_REG_EAX,
    UC_X86_REG_IP,
    UC_X86_REG_SP,
    UC_X86_REG_SS,
)

from research.x5_timing import Calibration, calibrate


R185_SHA256 = "da08d071fbb3dd601cf8cd492703003476928cc3ea82716867255e3bfa3a4971"
DATA = 0x20000
FRAME = 0x38000
# File offsets, end exclusive. Deliberately omit sensor reads and waits.
ARITHMETIC = (
    (0x107E9, 0x1080D),  # Set X5 / 949 mode coefficients.
    (0x10A00, 0x10A33),  # Initialize count, limits and pass counters.
    (0x10A46, 0x10A49),  # Increment the pass counter.
    (0x10A9B, 0x10BB8),  # Evaluate one supplied peak.
    (0x10BC2, 0x10C3B),  # Test convergence and apply optional scaling.
    (0xAE9A, 0xAEC1),  # Calculate reported timing.
)


def arithmetic_machine(path: Path) -> Uc:
    image = path.read_bytes()
    if hashlib.sha256(image).hexdigest() != R185_SHA256:
        raise ValueError("This check requires the exact R185 image in X5_TIMING.md")
    cpu = Uc(UC_ARCH_X86, UC_MODE_16)
    cpu.mem_map(0, 0x40000)
    for start, end in ARITHMETIC:
        cpu.mem_write(start, image[start:end])

    cpu.reg_write(UC_X86_REG_DS, DATA >> 4)
    cpu.reg_write(UC_X86_REG_SS, 0x3000)
    cpu.reg_write(UC_X86_REG_BP, 0x8000)
    cpu.reg_write(UC_X86_REG_SP, 0x7000)
    cpu.mem_write(DATA + 0x170, image[0x143A0:0x143C8])
    cpu.mem_write(FRAME + 6, struct.pack("<HH", 0xDD0, DATA >> 4))
    cpu.mem_write(DATA + 0x41C0, b"\x01")  # Uninterrupted calibration.
    cpu.reg_write(UC_X86_REG_CS, 0x1000)
    cpu.emu_start(0x107E9, 0x1080D, count=16)
    # The error exits can skip directly to the end of the loop.
    cpu.hook_add(UC_HOOK_CODE, lambda c, *_: c.emu_stop(), begin=0x10C3B, end=0x10C3B)
    return cpu


def reference(
    cpu: Uc, mode: int, peaks: list[int], scale: int
) -> tuple[Calibration, list[int]]:
    def word(address: int) -> int:
        return int.from_bytes(cpu.mem_read(address, 2), "little")

    cpu.mem_write(DATA + 0xDDF, struct.pack("<H", mode - 1))
    cpu.mem_write(DATA + 0x4182, b"\x00")
    cpu.mem_write(DATA + 0x4232, struct.pack("<I", scale))
    cpu.reg_write(UC_X86_REG_CS, 0x1000)
    cpu.emu_start(0x10A00, 0x10A33, count=32)
    cpu.emu_start(0x10A46, 0x10A49, count=2)
    counts = []
    for peak in peaks:
        counts.append(word(DATA + 0xDE1))
        cpu.reg_write(UC_X86_REG_AX, peak)
        cpu.emu_start(0x10A9B, 0x10BB8, count=120)
        if cpu.reg_read(UC_X86_REG_IP) == 0xBB8:
            cpu.emu_start(0x10BC2, 0x10A49, count=90)
        offset = cpu.reg_read(UC_X86_REG_IP)
        if offset == 0xC3B:
            break
        if offset != 0xA49:
            raise RuntimeError(f"Unexpected arithmetic stop at {offset:#x}")
    else:
        raise RuntimeError("Feedback loop exceeded the supplied sequence")

    cpu.reg_write(UC_X86_REG_CS, 0)
    cpu.emu_start(0xAE9A, 0xAEC1, count=25)
    result = Calibration(
        word(DATA + 0xDE1),
        cpu.reg_read(UC_X86_REG_EAX),
        word(FRAME - 8),
        cpu.mem_read(DATA + 0x4182, 1)[0] or None,
    )
    return result, counts


def compare(cpu: Uc, mode: int, peaks: list[int], scale: int) -> None:
    counts = []

    def read_peak(count: int) -> int:
        counts.append(count)
        return peaks[len(counts) - 1]

    expected = reference(cpu, mode, peaks, scale)
    actual = calibrate(mode, read_peak, scale_percent=scale), counts
    if actual != expected:
        raise AssertionError(f"{mode=} {peaks=} {scale=} {actual=} {expected=}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path, help="Local R185 oscode.bin")
    args = parser.parse_args()
    try:
        cpu = arithmetic_machine(args.firmware)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    rng = random.Random(42)
    values = (14749, 14750, 15250, 15251, 15782, 15783, 16383, 1, 29, 15000)
    for trial in range(400):
        peaks = [rng.choice((*values, rng.randint(1, 16383))) for _ in range(21)]
        compare(cpu, trial % 4 + 1, peaks, rng.choice((0, 1, 100, 200, 500, 1000)))
    print("All 400 synthetic timing sequences agree with the R185 arithmetic.")


if __name__ == "__main__":
    main()
