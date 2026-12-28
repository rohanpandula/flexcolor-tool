"""Controls for line classification. Optional original arithmetic comparison
from the repository root with python test_border_line.py PATH_TO_FLEXCOLOR_DLL.
"""

from dataclasses import astuple
import sys

import numpy as np
import pytest

from research.border_line import BorderLine, classify_line


def _line(values, **params):
    options = dict(
        scale_d0=500, mode_f9=False, flag=False, line_index=10, last_border=-1
    )
    return classify_line(np.tile(values, (64, 1)), **(options | params))


def test_strict_signal_threshold_and_angular_check():
    assert _line([120] * 3) == BorderLine(True, (120,) * 3, -1, 63, 1, None)
    assert _line([121] * 3) == BorderLine(True, (121,) * 3, 10, 7, 57, 26)
    assert _line([121] * 3, scale_d0=1250).angle == 26
    assert _line([121] * 3, scale_d0=1251).angle is None
    assert _line([70] * 3, mode_f9=True).angle == 26
    assert _line([60] * 3, mode_f9=True).angle is None


def test_recent_border_expires_after_five_lines():
    assert not _line([1000] * 3, flag=True, last_border=5).border
    vote = _line([1000] * 3, flag=True, last_border=6)
    assert vote.border and vote.last_border == 6
    assert _line([5000, 2625, 1375], flag=True).last_border == 10


def test_odd_midpoint_and_white_run():
    pixels = np.full((65, 3), 1000)
    pixels[32:42] = 15001
    vote = classify_line(
        pixels, scale_d0=500, mode_f9=False, flag=False, line_index=10, last_border=-1
    )
    assert vote.right == 25
    assert vote.angle is None


@pytest.mark.parametrize("values", [[-1] * 3, [16384] * 3, [1.0] * 3, [1, 2]])
def test_invalid(values):
    with pytest.raises(ValueError):
        _line(values)


def _reference(path):
    from research.native_auto import (
        NativeAuto,
        FRAME,
        SERVICE,
        STACK,
        RASTER,
        WORK,
        DOC,
    )

    m = NativeAuto(path)
    # x87 math services for the two imported runtime functions only.
    # acos(x) = atan2(sqrt(1-x*x),x). The stored angle uses float32.
    m.put(0x706B39AC, "I", SERVICE + 512)
    m.cpu.mem_write(SERVICE + 512, bytes.fromhex("d9 fa c3"))
    m.put(0x706B39D8, "I", SERVICE + 560)
    m.cpu.mem_write(
        SERVICE + 560, bytes.fromhex("d9 c0 d8 c8 d9 e8 de e1 d9 fa d9 c9 d9 f3 c3")
    )

    def compare(
        line, *, scale_d0, mode_f9, flag, line_index, last_border, start, width
    ):
        if (
            not 1 <= len(line) <= 300
            or line.shape != (len(line), 3)
            or not 0 <= start < start + width <= len(line)
        ):
            raise ValueError("expected bounded RGB14 line fixture")
        m.cpu.mem_write(RASTER, np.array(line, "<u2").tobytes())
        m.put(FRAME + 8, "HHH", 3, 0, 0)
        m.put(DOC + 0x44, "Iiii", FRAME, line_index, 0, last_border)
        m.put(DOC + 0xC0, "IIIIf", RASTER, 0, width, start, scale_d0)
        m.put(DOC + 0xF9, "B", int(mode_f9))
        m.put(STACK, "III", 0, WORK, int(flag))
        # Stop before diagnostic output. Read the two internal edge positions
        # and angular test as well as the returned vote, means and state.
        m._run(0x70277490, 0x70277815, 1000000, ESI=DOC)
        local = STACK - 124
        (angle,) = m.get(local + 32, "i")
        return (
            bool(m.cpu.reg_read(m.x.UC_X86_REG_BL)),
            m.get(WORK, "3H"),
            m.get(DOC + 0x50, "i")[0],
            m.get(local + 44, "I")[0],
            m.get(local + 36, "I")[0],
            None if angle == -1 else angle,
        )

    return compare


def _boundaries():
    for w in range(1, 23):
        for v in (0, 130, 15000, 16383, [6910, 3103, 1640]):
            yield np.full((w, 3), v)
    odd = np.tile([6910, 3103, 1640], (161, 1))
    odd[80:90] = 16000
    yield odd


def _options(width):
    return dict(
        scale_d0=500,
        mode_f9=False,
        flag=False,
        line_index=10,
        last_border=-1,
        start=0,
        width=width,
    )


def test_short_lines_and_ten_white_pixels_at_center():
    for row in _boundaries():
        result = classify_line(row, **_options(len(row)))
        if len(row) == 161:
            assert result == BorderLine(False, (7714, 4244, 2910), -1, 7, 73, 4)
        else:
            assert result.border and result.angle is None
            assert result.mean == tuple(row[0])


def _check(path):
    compare = _reference(path)
    rng = np.random.default_rng(13165)
    for i in range(1000):
        count = int(rng.integers(28, 300))
        data = np.tile(
            rng.choice(
                [
                    [1000, 525, 275],
                    [100, 100, 100],
                    [5000, 2725, 1234],
                    [6000, 7900, 12000],
                    [10, 200, 699],
                    [4200, 4200, 4200],
                    [5000, 99, 3500],
                    [16383, 16383, 16383],
                    [2, 2, 2],
                ]
            ),
            (count, 1),
        )
        data += rng.integers(-1, 2, (count, 3)) * rng.choice(
            [0, 10, 15, 22, 35, 60, 100, 240, 500, 2000, 8000]
        )
        data = np.clip(data, 0, 16383)
        if i % 4 == 1:
            data[: count // 4] = 0
        if i % 4 == 2:
            data[count // 2 : count // 2 + 15] = 15500
        if i % 4 == 3:
            data[-20:] = 15500
        k = dict(
            scale_d0=float(rng.choice([25, 200, 4000])),
            mode_f9=bool(i % 2),
            flag=bool(i % 3),
            line_index=10,
            last_border=int(rng.choice([-1, 4, 7, 9])),
            start=int(rng.choice([0, 3])),
            width=count - 4,
        )
        expected = compare(data, **k)
        actual = astuple(classify_line(data, **k))
        if actual != expected:
            raise AssertionError((i, k, actual, expected))
    for i, row in enumerate(_boundaries(), start=1000):
        settings = _options(len(row))
        expected = compare(row, **settings)
        actual = astuple(classify_line(row, **settings))
        if actual != expected:
            raise AssertionError((i, settings, actual, expected))
    print(f"{i + 1} synthetic line comparisons passed")


if __name__ == "__main__":
    _check(sys.argv[1])
