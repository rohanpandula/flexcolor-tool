"""Offline FlexColor 4.8.9.1 arithmetic comparison on prepared RGB14 data.

Use the original local image as data in a bounded x86 emulator. No Win32
process, device, program installation, image decoding or UI event loop.
A small in-memory test fixture provides the raster and image services.
Only the hash-checked version and named calculation ranges are used.
"""

from __future__ import annotations

from functools import lru_cache
import hashlib
from pathlib import Path
import struct

import numpy as np

from research.auto_level_regions import INSTALLER_SHA256

# Synthetic image services and local data in the emulator, never host pointers.
UI = 0x100000
DOC = 0x110000
PANEL = 0x120000
METER = 0x130000
CORR = 0x140000
FRAME = 0x150000
ROW_LUT = 0x160000
BINS = 0x170000
STACK = 0x19F000
SERVICE = 0x1A0000
WORK = 0x1B0000
RASTER = 0x200000
ENDPOINT_DISPATCH = 0x7016F2F7
BEFORE_REDRAW = 0x7016EB0D
GRAY_CONSTRUCTOR = 0x702D4840


@lru_cache(maxsize=3)
def reference_table(scale):
    """Use exact arithmetic for the assumed ordinary and enhanced transfer."""
    if scale == 0:
        return np.arange(16384, dtype="<u2")
    denominator = scale**10
    return np.fromiter(
        (16383 * (scale * scale - k * k) ** 5 // denominator for k in range(16384)),
        dtype="<u2",
        count=16384,
    )


class NativeAuto:
    """Run the Auto handler from device selection to master/cache sync."""

    def __init__(self, path):
        import pefile
        import unicorn as uc
        from unicorn import x86_const as x

        with Path(path).open("rb") as stream:
            raw = stream.read(20000001)
        if hashlib.sha256(raw).hexdigest() != INSTALLER_SHA256:
            raise ValueError("expected original Windows 4.8.9.1 FlexColor image")
        pe = pefile.PE(data=raw, fast_load=True)
        cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
        self.cpu, self.x = cpu, x
        start = pe.OPTIONAL_HEADER.ImageBase
        cpu.mem_map(start, pe.OPTIONAL_HEADER.SizeOfImage)
        cpu.mem_write(start, pe.get_memory_mapped_image())
        cpu.mem_map(UI, RASTER - UI + 0x600000)
        self.put(
            0x70A6A240, "I", 1
        )  # The arithmetic library's SSE2 float-to-int option.
        self.put(UI + 0x9218, "I", DOC)
        self.put(PANEL + 0x2640, "I", METER)
        self.put(METER + 4, "II", FRAME + 0x200, RASTER)
        self.put(METER + 0x18, "III", CORR, FRAME + 0x100, 1)
        self.put(METER + 0x28, "I", FRAME)
        self.put(FRAME, "I", FRAME + 0x300)
        self.put(FRAME + 0x200, "I", FRAME + 0x400)
        self.put(FRAME + 0x43C, "I", 0x7025B560)  # Original RGB deinterleaver.
        # Fixed test services for dimensions. Each returns a supplied
        # width/height (integer pixels or floating document units).
        for slot, off, code in (
            (0x44, 4, b"\x8b\x41\x04\xc3"),
            (0x48, 8, b"\x8b\x41\x08\xc3"),
            (0x24, 12, b"\xd9\x41\x0c\xc3"),
            (0x28, 16, b"\xd9\x41\x10\xc2\x08\x00"),
        ):
            self.put(FRAME + 0x300 + slot, "I", SERVICE + off * 8)
            cpu.mem_write(SERVICE + off * 8, code)
        # Four short-lived line buffers, local only.
        self.put(0x706B3910, "I", SERVICE)
        self.put(0x706B3860, "I", SERVICE + 1)
        cpu.mem_write(SERVICE, b"\xc3\xc3")
        cpu.hook_add(uc.UC_HOOK_CODE, self._row, begin=SERVICE, end=SERVICE)
        for i in range(3):
            curve = FRAME + 0x500 + i * 0x80
            self.put(CORR + 0x1C + 4 * i, "I", curve)
            self.put(curve + 0x14, "I", ROW_LUT)
            self.put(CORR + 0x68 + 4 * i, "I", curve + 0x40)
            self.put(METER + 0x40 + i * 4, "I", BINS + i * 0x500)
        self.put(CORR + 0x18, "I", FRAME + 0x500)
        self.put(CORR + 0x1200, "BB", 1, 1)
        self.written = set()
        cpu.hook_add(uc.UC_HOOK_CODE, self._window, begin=0x702DA910, end=0x702DA910)
        cpu.hook_add(uc.UC_HOOK_MEM_WRITE, self._output, begin=CORR, end=CORR + 0x14FF)
        cpu.reg_write(x.UC_X86_REG_FPCW, 0x27F)
        cpu.reg_write(x.UC_X86_REG_MXCSR, 0x1FA0)
        self.state = cpu.context_save()

    def _window(self, cpu, _address, _size, _data):
        stack = cpu.reg_read(self.x.UC_X86_REG_ESP)
        self.rect = tuple(v & 65535 for v in self.get(stack + 8, "4I"))

    def _row(self, cpu, _address, _size, _data):
        (size,) = self.get(cpu.reg_read(self.x.UC_X86_REG_ESP) + 4, "I")
        if self.row_count >= 4 or not 0 < size <= 0x4000:
            raise ValueError("unexpected line storage request")
        cpu.reg_write(self.x.UC_X86_REG_EAX, WORK + 0x4000 * self.row_count)
        self.row_count += 1

    def _output(self, cpu, access, address, size, value, user):
        self.written.update(range(address - CORR, address - CORR + size))

    def put(self, address, fmt, *values):
        self.cpu.mem_write(address, struct.pack("<" + fmt, *values))

    def get(self, address, fmt):
        return struct.unpack(
            "<" + fmt, self.cpu.mem_read(address, struct.calcsize("<" + fmt))
        )

    def _run(self, start, stop, limit, **registers):
        cpu = self.cpu
        cpu.context_restore(self.state)
        cpu.reg_write(self.x.UC_X86_REG_ESP, STACK)
        for key, value in registers.items():
            cpu.reg_write(getattr(self.x, "UC_X86_REG_" + key), value)
        cpu.emu_start(start, stop, count=limit, timeout=15000000)
        if cpu.reg_read(self.x.UC_X86_REG_EIP) != stop:
            raise RuntimeError("numerical replay did not reach expected end")

    def measure(self, pixels, correction, device=0, *, crop=(0, 0, 0, 0), frame=None):
        h, w, c = pixels.shape
        if (
            pixels.dtype.kind != "u"
            or c != 3
            or not 3 <= min(h, w)
            or max(h, w) > 1024
            or pixels.max() > 16383
            or device not in (0, 1)
            or correction["FilmType"] not in (0, 1, 2)
        ):
            raise ValueError(
                "expected a prepared 3..1024 pixel unsigned RGB14 test raster"
            )
        fw, fh = (w, h) if frame is None else frame
        left, top, right, bottom = crop
        if not (
            0 < fw
            and 0 < fh
            and (
                not any(crop)
                or (
                    0 <= left < right <= fw * 1.00001
                    and 0 <= top < bottom <= fh * 1.00001
                )
            )
        ):
            raise ValueError("invalid document crop")
        self.put(FRAME + 4, "IIff", h, w, fh, fw)
        self.put(FRAME + 0x10C, "ffff", left, right, top, bottom)
        # ImageDescription is separate from the correction record. Seed
        # observed Exposure and AdaptiveLight, then compare the whole region.
        self.put(FRAME + 0x12C, "I", 12)
        self.put(FRAME + 0x137, "B", 0)
        before = self.cpu.mem_read(FRAME + 0x100, 0x50)
        self.put(DOC + 0x1504, "I", device)
        self.put(CORR + 0x52C, "f", correction["Gamma"])
        self.put(CORR + 0x51C, "I", correction["FilmType"])
        self.put(CORR + 0x518, "B", correction["EnhancedShadow"])
        self.put(
            CORR + 0x8B, "bb", correction["AutoHighlight"], correction["AutoShadow"]
        )
        self.put(
            CORR + 0x974,
            "BB",
            correction["RemoveCastHighlight"],
            correction["RemoveCastShadow"],
        )
        self.put(CORR + 0x536, "4H", *correction["Gray"])
        self.put(CORR + 0x53E, "4H", *correction["Highlight"])
        self.put(CORR + 0x11E6, "4H", *correction["Shadow"])
        # The app constructs this lookup before Auto. Supply the default
        # negative mapping independently of the project's vector routine.
        scale = 17700 if correction["EnhancedShadow"] else 16383
        lut = reference_table(scale if correction["FilmType"] else 0)
        self.cpu.mem_write(ROW_LUT, lut.tobytes())
        self.cpu.mem_write(RASTER, pixels.astype("<u2", copy=False).tobytes())
        if device == 1:
            if any(crop):
                raise ValueError("supply a pre-cropped histogram raster")
            for i in range(3):
                hist = np.bincount((lut[pixels[..., i]] >> 6).ravel(), minlength=256)
                self.cpu.mem_write(BINS + i * 0x500 + 4, hist.astype("<u4").tobytes())
        self.row_count = 0
        self.rect = None
        self.written.clear()
        self._run(
            ENDPOINT_DISPATCH, BEFORE_REDRAW, 1000000 + 400 * h * w, EAX=UI, ESI=PANEL
        )
        offsets = sorted(self.written)
        if self.get(CORR + 0x52C, "f")[0] != float(np.float32(correction["Gamma"])):
            raise AssertionError("unexpected Gamma change")
        if self.cpu.mem_read(FRAME + 0x100, 0x50) != before:
            raise AssertionError("unexpected ImageDescription change")
        points = None
        if correction["FilmType"]:
            self.put(STACK, "I", SERVICE + 2)
            self._run(GRAY_CONSTRUCTOR, SERVICE + 2, 5000, ECX=CORR, EDX=FRAME + 0x200)
            points = [self.get(FRAME + 0x560 + i * 0x80, "ff") for i in range(3)]
        return dict(
            shadow=self.get(CORR + 0x11E6, "4H"),
            highlight=self.get(CORR + 0x53E, "4H"),
            gray=self.get(CORR + 0x536, "4H"),
            points=points,
            writes=offsets,
            meter_xywh=self.rect,
            display=self.get(PANEL + 0x2638, "6B"),
            line_buffers=self.row_count,
        )
