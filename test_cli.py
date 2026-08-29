import base64
import hashlib
import lzma

import numpy as np
from PIL import Image
import pytest

from flexcolor.cli import main
from test_scanner_fff import build_synthetic_fff


# Native oracle provenance. These source FFFs differ only at byte 286
# (C519 CurrentIx 1 vs 0), and FlexColor 4.8.9 wrote the same TIFF for both:
#   5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426
#   da2ff87003fae5017ced006b550304e2e98975b7a00f4ab1a509b8bcd3c75a90
# Native TIFF: 520698d2e20e02f84f1c376e9849b655aa8777b325c3ec0ec9b924edb3c3a505.
# Decoded RGB8: 7c51eff71d556b0318657c1cb6c459f117dae8699afa229080d15a9d3e79b79f.
_ORACLE_MOSAIC_XZ = b"""
/Td6WFoAAATm1rRGAgAhARwAAAAQz1jM4Av/AxJdAABsQk/H/8ICKiTpA+NkH8megWmvrXFntCufNNF1ZayOwTyGE8Eh1H1/Bs7V
Kx3785aZajzgz/99tNW7xGUjZLmukJ3eS7LFKsZ2gNI87pX9yOkX5LkYpnBBc8v2VD6nI8Xv/n7tdZFWcTIdsWLe1ipYh9II4NjU
aG3mTU+8gRQ0l/M0+OoTfIk3ws+L9MFZCSmJZ8bPa6rPEB/D3SHla4IEJWBk2aHAIU++1xe07F8Yw7Ss1NP0KAC+9BcmEnjHwQVj
zsqPUkbQ+Vzrc1Wj8lt4OsKyQpfoCKbpGb0929vh/Y7wI4OHMUDucwQa365ojV3Z6+GMRuYsaAv+EwYAAowskSm9vWSoeeoeZHhn
8VtjnbyYsj7k/EyFyJH3EOenD+bzOSUeHohbCsVY+PeDIlOxmSC+czVIyQAHLoaOOBvlcsHaKJ3hEAozLgr1Eziff4YGzJVMW/8h
QFurHS8Df3VqF+DptPsMJ8qCboYcESNQv6u0Am8eSQS/EMgGuhZoz6EefAIB/k6WJ/KiuSrQb8HPXRuBkbWzJuQD6gBOXs1jWZrT
riEI4NIRzrPqy7R1C1MKFFbIA26j1vl8yukIM4ACxkQcff4VTeWQYI0I3Nmv51ElVoQKYSTQE1abMccDCQkszho/ZZkin6ru8Shz
3rdCIznA1bf6DsCllUHDS7PSmcqBnjVwBfBMa/MN5z2uvFahsQi9qXLabuHfIwcWyUdOmPyvxADPgrnkhPcqVE3713QBJZpliOgd
Bw3KgZzxjTWhqrBsHsUfk6+0w6kdA8EwUnBvd0by3LhJtJV+lTRZPdr65p6RYRUPg+Key6WIB6w1YH39wQNqSu3o6DPsSdtkB3C2
RU9V+HfBVqOFSOh2Jcb9I5HHI53ZVSs/2vr2uG6X7jN+OLWnGlm8Di01vFm8kPahGtf+P3bvM0wJppuituBgljMr/qUMENiRKfI5
BBdLl4bZ0YPJNbS7qXSD8L7o86Tm//TdBbI0w0Q5Ga58Eg11EyFK+FL1dHL65xJAs1Mg3VbQO0KwIN/VMLp9d/pr0gAAAFVcgPVQ
2Tk5AAGuBoAYAAAQFW+QscRn+wIAAAAABFla
"""

_ORACLE_RGB8_XZ = b"""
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
"""


def _oracle(payload, dtype, shape):
    return np.frombuffer(lzma.decompress(base64.b64decode(payload)), dtype).reshape(shape)


def test_compare_is_exact(tmp_path):
    pixels = np.arange(36, dtype=np.uint8).reshape(3, 4, 3)
    actual = tmp_path / "actual.png"
    reference = tmp_path / "reference.png"
    Image.fromarray(pixels, "RGB").save(actual)
    Image.fromarray(pixels, "RGB").save(reference)
    assert main(["compare", str(actual), str(reference)]) == 0

    changed = pixels.copy()
    changed[1, 2, 0] += 1
    Image.fromarray(changed, "RGB").save(actual)
    assert main(["compare", str(actual), str(reference)]) == 1


def test_exact_render_rejects_unsupported_geometry(tmp_path):
    source = tmp_path / "unsupported.fff"
    build_synthetic_fff(source)
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "--bits", "8", "-o", str(tmp_path / "out.tif")])


@pytest.mark.parametrize("current_ix", (0, 1))
def test_exact_render_matches_native_oracle(tmp_path, current_ix):
    source = tmp_path / "oracle.fff"
    output = tmp_path / "actual.tif"
    reference = tmp_path / "native.png"
    mosaic = _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
    expected = _oracle(_ORACLE_RGB8_XZ, "u1", (24, 40, 3))
    fixture = build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=current_ix,
    )
    if current_ix == 0:
        data = bytearray(source.read_bytes())
        offset = fixture["ifd0_strip_offset"]
        data[offset:offset + 48 * 32 * 6] = bytes(48 * 32 * 6)
        source.write_bytes(data)
    Image.fromarray(expected, "RGB").save(reference)

    assert main(["fff", str(source), "-o", str(output)]) == 0
    assert main(["compare", str(output), str(reference)]) == 0


def test_exact_render_skips_ifd0_rgb_arrays(tmp_path, monkeypatch):
    source = tmp_path / "source.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(source)
    retained = None

    def render(fff):
        nonlocal retained
        retained = (
            fff.pixels_u16,
            fff.pixels_u16_native,
            fff.pixels_u14,
            fff.active_pixels_u14,
            fff.preview_rgb8,
            fff.preview_rgb16,
            fff.data,
        )
        assert fff.mosaic_u16 is not None
        return np.zeros((1, 1, 3), dtype=np.uint8)

    monkeypatch.setattr("flexcolor.scanner_render.render_rgb8", render)
    assert main(["fff", str(source), "-o", str(output)]) == 0
    assert retained == (None,) * 7


def test_exact_render_matches_high_entropy_native_oracle(tmp_path):
    # Source FFF 048ab3f2a8a8faa9d4a2c77bafe98212184fdd823b9b5b4bf5aa88f4d2cb7bef;
    # native TIFF 837978de47f751bc5a1ef5237230f41b315c30c51c7be45a8472042638287740.
    source = tmp_path / "random.fff"
    output = tmp_path / "actual.tif"
    values = (np.arange(48 * 32, dtype=np.uint32) * 40503 + 12345) & 65535
    build_synthetic_fff(
        source,
        width=48,
        height=32,
        margins=(4, 4, 4, 4),
        mosaic=values.astype(np.uint16).reshape(32, 48),
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "2a8e67772eed286fa0456b161a673d339b3ffc8f73e540013869d4fe2b675b66"
    )


def test_exact_render_matches_hot_pixel_threshold_oracle(tmp_path):
    source = tmp_path / "threshold.fff"
    output = tmp_path / "actual.tif"
    y, x = np.indices((32, 48), dtype=np.uint32)
    mosaic = ((x * 40503 + y * 14352 + 29113) & 65535).astype(np.uint16)
    for index, value in enumerate((1, 16, 32, 47, 48)):
        start = 6 + 6 * index
        mosaic[6:11, start:start + 5] = value
        mosaic[8, start + 2] = 0
    for index, value in enumerate((64, 96, 256, 512, 1024)):
        start = 7 + 6 * index
        mosaic[13:18, start:start + 5] = value
        mosaic[15, start + 2] = 0
    mosaic[19, 33] = 20000
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4), mosaic=mosaic,
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "3e5959914ef230c7a851b162c4565f4156a319fd8708e490d86065a7e2a42a13"
    )


def test_exact_render_matches_full_range_w136_native_oracle(tmp_path):
    source = tmp_path / "random-large.fff"
    output = tmp_path / "actual.tif"
    mosaic = (
        (np.arange(112 * 88, dtype=np.uint32) * 40503 + 12345) & 65535
    ).astype(np.uint16).reshape(88, 112)
    build_synthetic_fff(
        source, width=112, height=88, margins=(4, 4, 4, 4), mosaic=mosaic,
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "909be48ccb77e8e53827a182096705256993bd8d3bae12b73a3bf61c0d2c0bfd"
    )


def test_exact_render_matches_unaligned_native_oracle(tmp_path):
    source = tmp_path / "unaligned.fff"
    output = tmp_path / "actual.tif"
    width, height, offset = 50, 34, 34112
    y, x = np.indices((height, width), dtype=np.uint32)
    mosaic = (
        (x * 40503 + y * 27611 + x * y * 7919 + offset) & 65535
    ).astype(np.uint16)
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4), mosaic=mosaic,
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "42ccfa1b59546b945d8b7a5832b9a17ae61f0387af06c80c7111f41b9d7d3826"
    )


def test_exact_render_rejects_pointer_dependent_noise_result(tmp_path):
    source = tmp_path / "pointer-dependent.fff"
    output = tmp_path / "actual.tif"
    width, height, offset = 88, 56, 4000
    y, x = np.indices((height, width), dtype=np.uint32)
    mosaic = (
        (x * 40503 + y * 27611 + x * y * 7919 + offset) & 65535
    ).astype(np.uint16)
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4), mosaic=mosaic,
    )

    with pytest.raises(SystemExit, match="pointer-dependent RGB8 output"):
        main(["fff", str(source), "-o", str(output)])
