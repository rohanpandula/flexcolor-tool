#!/usr/bin/env python3
"""Replay FlexColor 4.8.9's CPixelCorrection function outside Wine."""

from __future__ import annotations

import argparse
import struct

import pefile
from unicorn import Uc, UcError, UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UC_MODE_32
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP,
    UC_X86_REG_FPCW, UC_X86_REG_MXCSR,
)


FUNCTION = 0x70562740
OBJECT = 0x01000000
DESCRIPTOR = 0x01001000
PIXELS = 0x01002000
STACK = 0x02000000
RETURN = 0x03000000
PAGE = 0x1000
RECORD_SIZE = 8424
NATIVE_FPCW = 0x027F
NATIVE_MXCSR = 0x1FA0
FILTER_FUNCTION = 0x705ADE60
FILTER_MEMCPY_IAT = 0x706B39B0
FILTER_ALIGNED_MALLOC_IAT = 0x706B3958
FILTER_ALIGNED_FREE_IAT = 0x706B395C
# Keep the two filter images in independent mappings.  The original small-fixture
# addresses were only 0x3000 apart, so descriptors larger than 6,144 pixels made
# source and destination overlap and invalidated synthetic oracle probes.
FILTER_DEST = 0x04000000
FILTER_SOURCE = 0x05000000
FILTER_BUFFER_SIZE = 0x01000000
FILTER_SCRATCH = 0x06000000
FILTER_SCRATCH_SIZE = 0x01000000
FILTER_OBJECT_SIZE = 0x1CC
FILTER_RECORD_SIZE = 16620


def align(value: int) -> int:
    return (value + PAGE - 1) & -PAGE


def load_image(uc: Uc, path: str) -> None:
    pe = pefile.PE(path)
    base = pe.OPTIONAL_HEADER.ImageBase
    uc.mem_map(base, align(pe.OPTIONAL_HEADER.SizeOfImage))
    uc.mem_write(base, pe.__data__[: pe.OPTIONAL_HEADER.SizeOfHeaders])
    for section in pe.sections:
        data = section.get_data()
        if data:
            uc.mem_write(base + section.VirtualAddress, data)
    # MSVC's _CIsqrt import is an x87 stack operation.  The PE loader would
    # normally resolve this thunk; use the equivalent instruction directly.
    uc.mem_write(0x7061C47E, b"\xD9\xFA\xC3")  # fsqrt; ret


class PixelCorrectionOracle:
    def __init__(self, dll: str):
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        load_image(self.uc, dll)
        self.uc.mem_map(OBJECT, 0x10000)
        self.uc.mem_map(STACK, 0x20000)
        self.uc.mem_map(RETURN, PAGE)
        self.uc.hook_add(
            UC_HOOK_CODE,
            lambda engine, address, _size, _data: engine.emu_stop()
            if address == RETURN else None,
        )
        self.fault = []
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self._invalid)
        self.context = self.uc.context_save()

    def _invalid(self, engine, access, address, size, value, _data):
        self.fault.append(
            (access, address, size, value, engine.reg_read(UC_X86_REG_EIP)),
        )
        return False

    def run(self, obj: bytes, descriptor: bytes, pixels: bytes) -> tuple[bytes, bytes]:
        obj = bytearray(obj)
        descriptor = bytearray(descriptor)
        struct.pack_into("<I", obj, 0xD0, DESCRIPTOR)
        struct.pack_into("<I", descriptor, 4, PIXELS)
        self.uc.context_restore(self.context)
        self.uc.reg_write(UC_X86_REG_FPCW, NATIVE_FPCW)
        self.uc.reg_write(UC_X86_REG_MXCSR, NATIVE_MXCSR)
        self.uc.mem_write(OBJECT, bytes(obj))
        self.uc.mem_write(DESCRIPTOR, bytes(descriptor))
        self.uc.mem_write(PIXELS, pixels)
        stack_top = STACK + 0x1FFF0
        self.uc.mem_write(stack_top, struct.pack("<I", RETURN))
        self.uc.reg_write(UC_X86_REG_ESP, stack_top)
        self.uc.reg_write(UC_X86_REG_ECX, OBJECT)
        self.fault.clear()
        try:
            self.uc.emu_start(FUNCTION, RETURN + 1)
        except UcError as error:
            raise RuntimeError(
                f"{error}; eip=0x{self.uc.reg_read(UC_X86_REG_EIP):x} "
                f"esp=0x{self.uc.reg_read(UC_X86_REG_ESP):x} "
                f"fault={self.fault[-1:]}",
            ) from error
        return (
            bytes(self.uc.mem_read(PIXELS, len(pixels))),
            bytes(self.uc.mem_read(OBJECT, len(obj))),
        )


class NoiseFilterOracle:
    """Replay noise with independent scratch allocations and a chosen gap word.

    The native routine reads one uint16 beyond scratch. A simulated gap value
    never establishes native heap contents; old adjacency is explicit opt-in.
    """

    def __init__(self, dll: str, *, legacy_adjacent_allocations: bool = False,
                 scratch_gap_word: int = 0xA5A5):
        if type(scratch_gap_word) is not int or not 0 <= scratch_gap_word <= 65535:
            raise ValueError("scratch gap word must be uint16")
        self.legacy_adjacent_allocations = legacy_adjacent_allocations
        self.scratch_gap_word = scratch_gap_word
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        load_image(self.uc, dll)
        self.uc.mem_map(OBJECT, 0x10000)
        self.uc.mem_map(FILTER_DEST, FILTER_BUFFER_SIZE)
        self.uc.mem_map(FILTER_SOURCE, FILTER_BUFFER_SIZE)
        self.uc.mem_map(FILTER_SCRATCH, FILTER_SCRATCH_SIZE)
        self.uc.mem_map(STACK, 0x20000)
        self.uc.mem_map(RETURN, PAGE)
        memcpy_stub = RETURN + 0x100
        self.aligned_malloc_stub = RETURN + 0x200
        self.aligned_free_stub = RETURN + 0x210
        self.uc.mem_write(FILTER_MEMCPY_IAT, struct.pack("<I", memcpy_stub))
        self.uc.mem_write(
            FILTER_ALIGNED_MALLOC_IAT,
            struct.pack("<I", self.aligned_malloc_stub),
        )
        self.uc.mem_write(
            FILTER_ALIGNED_FREE_IAT,
            struct.pack("<I", self.aligned_free_stub),
        )
        self.uc.mem_write(
            memcpy_stub,
            bytes.fromhex("57568b7c240c8b7424108b4c24148bc7f3a45e5fc3"),
        )
        self.uc.mem_write(self.aligned_malloc_stub, b"\xC3")
        self.uc.mem_write(self.aligned_free_stub, b"\xC3")
        self.uc.hook_add(UC_HOOK_CODE, self._runtime_helper)
        self.scratch_offset = 0
        self.context = self.uc.context_save()

    def _runtime_helper(self, engine, address, _size, _data):
        if address not in (self.aligned_malloc_stub, self.aligned_free_stub):
            return
        stack = engine.reg_read(UC_X86_REG_ESP)
        return_address = struct.unpack(
            "<I", bytes(engine.mem_read(stack, 4)),
        )[0]
        if address == self.aligned_malloc_stub:
            size, alignment = struct.unpack(
                "<II", bytes(engine.mem_read(stack + 4, 8)),
            )
            pointer = (
                FILTER_SCRATCH + self.scratch_offset + alignment - 1
            ) & -alignment
            gap = 0 if self.legacy_adjacent_allocations else PAGE
            self.scratch_offset = pointer + size + gap - FILTER_SCRATCH
            if self.scratch_offset > FILTER_SCRATCH_SIZE:
                raise ValueError("filter scratch allocation exceeds oracle mapping")
            engine.mem_write(pointer, bytes(size))
            if gap:
                engine.mem_write(pointer + size, struct.pack("<H", self.scratch_gap_word) * (gap // 2))
            engine.reg_write(UC_X86_REG_EAX, pointer)
        engine.reg_write(UC_X86_REG_ESP, stack + 4)
        engine.reg_write(UC_X86_REG_EIP, return_address)

    def run(self, obj: bytes, pixels: bytes) -> tuple[bytes, bytes]:
        if len(obj) != FILTER_OBJECT_SIZE:
            raise ValueError(f"filter object must be {FILTER_OBJECT_SIZE} bytes")
        if len(pixels) > FILTER_BUFFER_SIZE - 15:
            raise ValueError(f"filter image must be <= {FILTER_BUFFER_SIZE - 15} bytes")
        obj = bytearray(obj)
        original_destination = struct.unpack_from("<I", obj, 0x1C)[0]
        original_source = struct.unpack_from("<I", obj, 0x24)[0]
        destination_offset = (
            struct.unpack_from("<I", obj, 0x20)[0]
            - original_destination
        ) & 0xFFFFFFFF
        destination = FILTER_DEST + (original_destination & 0xF)
        source = FILTER_SOURCE + (original_source & 0xF)
        for offset, value in (
            (0x1C, destination), (0x20, destination + destination_offset),
            (0x24, source), (0x28, 0),
        ):
            struct.pack_into("<I", obj, offset, value)
        struct.pack_into("<I", obj, 0x30, len(pixels))
        self.uc.context_restore(self.context)
        self.scratch_offset = 0
        self.uc.reg_write(UC_X86_REG_FPCW, NATIVE_FPCW)
        self.uc.reg_write(UC_X86_REG_MXCSR, NATIVE_MXCSR)
        self.uc.mem_write(OBJECT, bytes(obj))
        self.uc.mem_write(source, pixels)
        self.uc.mem_write(destination, bytes(len(pixels)))
        stack_top = STACK + 0x1FFF0
        self.uc.mem_write(stack_top, struct.pack("<I", RETURN))
        self.uc.reg_write(UC_X86_REG_ESP, stack_top)
        self.uc.reg_write(UC_X86_REG_ECX, OBJECT)
        self.uc.emu_start(FILTER_FUNCTION, RETURN)
        return (
            bytes(self.uc.mem_read(source, len(pixels))),
            bytes(self.uc.mem_read(destination, len(pixels))),
        )


def capture_state(capture: str) -> tuple[bytes, bytes, bytes, bytes]:
    blob = open(capture, "rb").read()
    if len(blob) < RECORD_SIZE:
        raise ValueError(f"short capture: {len(blob)} bytes")
    return blob[16:228], blob[312:360], blob[360:RECORD_SIZE], blob


def capture_filter_state(capture: str) -> tuple[bytes, bytes, bytes]:
    blob = open(capture, "rb").read()
    if len(blob) < FILTER_RECORD_SIZE:
        raise ValueError(f"short filter capture: {len(blob)} bytes")
    return (
        blob[32:32 + FILTER_OBJECT_SIZE],
        blob[32 + FILTER_OBJECT_SIZE:32 + FILTER_OBJECT_SIZE + 8064],
        blob,
    )


def emulate(dll: str, capture: str) -> tuple[bytes, bytes]:
    obj, descriptor, pixels, _blob = capture_state(capture)
    return PixelCorrectionOracle(dll).run(obj, descriptor, pixels)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dll")
    parser.add_argument("capture")
    args = parser.parse_args()
    pixels, obj = emulate(args.dll, args.capture)
    blob = open(args.capture, "rb").read()
    expected = blob[RECORD_SIZE + 360:2 * RECORD_SIZE]
    differences = sum(a != b for a, b in zip(pixels, expected))
    print(f"pixel byte differences: {differences}/{len(pixels)}")
    print(f"scratch c4: {struct.unpack_from('<I', obj, 0xC4)[0]}")


if __name__ == "__main__":
    main()
