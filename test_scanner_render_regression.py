import base64
import hashlib
import lzma
import struct

import numpy as np
from PIL import Image
import pytest
import tifffile

from flexcolor import scanner_mosaic_stream, scanner_render, scanner_selector
from flexcolor.cli import main
from flexcolor.scanner_fff import (
    T_B4C3,
    T_B4C7,
    T_C519,
    T_C51A,
    T_C621,
    UnsupportedFFF,
    read_scanner_fff,
)
from flexcolor.scanner_noise import reduce_aligned
from flexcolor.scanner_preprocess import correct_pixel_plane
from flexcolor.scanner_render import validate_supported
from flexcolor.scanner_selector import _score_planes, replay_selector
from test_cli import _ORACLE_MOSAIC_XZ, _oracle
from test_scanner_fff import build_synthetic_fff


# B4C3 from flexcolor-chart.fff, compressed from 19,712 bytes. Source FFF:
# 924d7a83bc7302cfe4238d7f95e7e8d92768477ca746578618299e017ca25524.
# C519-aware native TIFF: 05bd7ec78cf3e078c9a3af07bed8db75e0063aeab48d928b28d14aa843e7522c.
# Its decoded RGB8 oracle is ca011d0e0c7e3e3b71657ca502c286d14f1cafa7243b7b4ac6e7a4eabd3dc0fc.
_CHART_MOSAIC_XZ = b"""
/Td6WFoAAATm1rRGAgAhARwAAAAQz1jM4Ez/AShdAABuCoh5F2rkbMUTn6BYc7/MOiGUeRcnnZvyRLmA/tiG0C+HNJmtzCYB/ysV
sr4yyEhxW2iTXdHszgJg/35bfRez9XVakxB+euM6Rr6W7n9sQknFh7eczd3QD2mpRp0dgwwONDpsvJwkKxd7zP4FukT670lG/nir
zzj4xNqRwdVFP0WFUNLqfFWcWFsDZgmIRerQrzq+23yQd9QbvmU9Qn0iXHHd4Nz/UhEiA/TZiy+3uewuNDQWBLcfLQjIdpID0/v2
qHE4vnJREeSaFW6u2rQAnv8BX7eFuncRBnfEI1iBFGUrulu/eGCJ/poyElytnUFA8pUvxgWe4swy5qJURUZKDN1ngOOujVs6PRUM
GieOFaGOSpwMYLaKKScdlUMRg4HoA6uCCtsoAFL6+KZcQJoIAAHEAoCaAQBDYSo3scRn+wIAAAAABFla
"""


# Frozen instruction-oracle hashes for deterministic full-range descriptor
# planes, replayed from pristine FlexColor.dll
# f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17.
# The frozen interpreter artifact was
# 46a8c1fd7e81104c5988a03bd0e42a6a39bc4f41066ff74abae05b41fbb99a20.
# The last two cases exercise the selector's special-direction path.
_SELECTOR_HASHES = {
    "zero": "b9a1fac9ac0620a9aa45df51bde6a8b5e834e52a0eb56f6af2c39f3819b5e05f",
    "full": "02844be9599c31a35d5e46db726c93c25ed2ec608f3c92f228508542347d692f",
    "checker": "586b5b265d1b99f046907b99c8d8189714c448878e67b0a91b59658422398244",
    "vertical": "851f50466226745c3ba2eccbb8215f9617fcf120ff20474953ff059fa48abd69",
    "hash-a": "8670d63adcfb1a4f8a13464dfcbe8addeb1322da51014d968305a1b0924ce43e",
    "hash-b": "802ee782e083000e84c1697837a443e373f3fa077bbbb715e6cc8ef03ff33072",
}

_SCORE_PLANE_HASHES = {
    "zero": "b527dab94f6bf43c3ccbea0f804d18604204064047f4efa0f7b6d859c2d706eb",
    "full": "d57667f6aa7d4f0bacc953af2503555936c3e5fa5b35a2d9847872a0f8164b46",
    "checker": "5f731966490d4a22c0510d8504d990f2fe12e64a132dca075be0ed8e6e7af6f5",
    "vertical": "4ea625b8939db910e3a909ebf9f0d0349aaec828602f85a9818f8a700dc582e7",
    "hash-a": "304bf6d86428920739edf5f5f6b7e8ac8490e00901a57be593844634bde7acaa",
    "hash-b": "ef54e9347b87b05989a05f8e4b71f74847fade318401e94af1cb613ac5fceab3",
}


def _render_x5_oracle(tmp_path, name, curve_gamma):
    source = tmp_path / f"{name}.fff"
    build_synthetic_fff(
        source,
        width=48,
        height=32,
        margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1,
        curve_gamma=curve_gamma,
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    return scanner_render.render_x5_rgb14(fff)


def test_non_green_uniform_zero_uses_native_unordered_acceptance():
    descriptor = [[1024] * 7 for _ in range(7)]
    descriptor[3][3] = 0

    # At (3, 3), phase0=0 selects native phase 3.
    correct_pixel_plane(descriptor, phase0=0)

    assert descriptor[3][3] == 1024


def test_raw_color_correction_scalar_tail_matches_instruction_oracle():
    # Final two inputs and outputs from native 0x704FCFB0, reached after the
    # 4,016-pixel SSE2 prefix of the active 82x49 correction buffer.
    source = np.array(
        ((33467, 38179, 47839), (14588, 13774, 15007)), dtype=np.uint16,
    )
    expected = np.array(
        ((54587, 60920, 64831), (41782, 39554, 44689)), dtype=np.uint16,
    )

    assert np.array_equal(scanner_render.correct_rgb16(source, 2), expected)


def test_raw_color_correction_preserves_native_row_call_remainders():
    source = np.zeros((64, 66, 3), dtype=np.uint16)
    source[62, 64] = (15200, 16677, 16982)

    whole = scanner_render.correct_rgb16(source, 2)
    chunked = scanner_render.correct_rgb16(source, 2, rows_per_call=9)

    assert whole[62, 64].tolist() == [41036, 45298, 48857]
    assert chunked[62, 64].tolist() == [41231, 45262, 48665]


def test_full1026_tail_uses_native_vertical_ownership_boundary():
    source = np.zeros((216, 66, 3), dtype=np.uint16)
    source[197, 64] = (15200, 16677, 16982)
    source[215, 64] = (15200, 16677, 16982)

    def finish(block, *, rows_per_call):
        return scanner_render.correct_rgb16(
            block, 2, rows_per_call=rows_per_call,
        )

    corrected = scanner_render._finish_1026_tail(source, finish, 204)

    assert corrected[197, 64].tolist() == [41231, 45262, 48665]
    assert corrected[215, 64].tolist() == [41036, 45298, 48857]


def test_render_x5_rgb14_matches_corrected_boundary_oracle(tmp_path):
    pixels = _render_x5_oracle(tmp_path, "x5-base", (2, 2.2))

    assert pixels.shape == (24, 40, 3)
    assert pixels.dtype == np.dtype(np.uint16)
    assert pixels.dtype.isnative
    assert int(pixels.max()) <= 16383
    assert hashlib.sha256(
        pixels.astype("<u2", copy=False).tobytes(),
    ).hexdigest() == (
        "7520d94480b0d1c5efdb6554bb91a6a9ed3647c0a8d37314a286adda0e2f1037"
    )


def test_render_x5_rgb14_is_independent_of_c519_gamma(tmp_path):
    gamma_2_0 = _render_x5_oracle(tmp_path, "x5-gamma-2-0", (2, 2.0))
    gamma_2_2 = _render_x5_oracle(tmp_path, "x5-gamma-2-2", (2, 2.2))

    assert np.array_equal(gamma_2_0, gamma_2_2)


def test_render_x5_rgb14_changes_with_film_curve(tmp_path):
    curve_2 = _render_x5_oracle(tmp_path, "x5-curve-2", (2, 2.2))
    curve_4 = _render_x5_oracle(tmp_path, "x5-curve-4", (4, 2.2))

    assert not np.array_equal(curve_2, curve_4)


def test_render_x5_rgb14_rejects_pointer_dependent_noise(tmp_path):
    source = tmp_path / "pointer-dependent-x5.fff"
    width, height, offset = 88, 56, 4000
    y, x = np.indices((height, width), dtype=np.uint32)
    mosaic = (
        (x * 40503 + y * 27611 + x * y * 7919 + offset) & 65535
    ).astype(np.uint16)
    build_synthetic_fff(
        source,
        width=width,
        height=height,
        margins=(4, 4, 4, 4),
        mosaic=mosaic,
        current_ix=0,
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)

    with pytest.raises(
        UnsupportedFFF,
        match="pointer-dependent corrected X5 RGB14 output",
    ):
        scanner_render.render_x5_rgb14(fff)


@pytest.mark.parametrize("case", _SELECTOR_HASHES)
def test_selector_matches_frozen_instruction_oracle(case):
    y, x = np.indices((56, 72), dtype=np.uint32)
    if case == "zero":
        descriptor = np.zeros((56, 72), dtype=np.uint16)
    elif case == "full":
        descriptor = np.full((56, 72), 65535, dtype=np.uint16)
    elif case == "checker":
        descriptor = np.where((x + y) & 1, 65535, 0).astype(np.uint16)
    elif case == "vertical":
        descriptor = np.where(x & 1, 65535, 1).astype(np.uint16)
    elif case == "hash-a":
        descriptor = (
            (x * 40503 + y * 27611 + x * y * 7919) & 0xFFFF
        ).astype(np.uint16)
    else:
        descriptor = (
            (x * 1103 ^ y * 62119 ^ (x + 17) * (y + 31) * 31337) & 0xFFFF
        ).astype(np.uint16)

    source = np.zeros((56, 512), dtype=np.uint16)
    source[:, :72] = descriptor
    _, residual = scanner_render.replay_prefilters(source)
    scores_a, scores_b = _score_planes(source, residual, 72)
    score_hash = hashlib.sha256(scores_a.tobytes() + scores_b.tobytes()).hexdigest()
    assert score_hash == _SCORE_PLANE_HASHES[case]
    source_float = source.astype(np.float32)
    horizontal, vertical = scanner_render.replay_e790(source_float)
    compact = scanner_render.replay_f118(horizontal, vertical)
    f0, directions = replay_selector(
        source, residual, source_float, horizontal, vertical, compact,
    )
    actual = hashlib.sha256(f0.tobytes() + directions.tobytes()).hexdigest()
    assert actual == _SELECTOR_HASHES[case]


def test_score_planes_shifts_residual_before_zero_copy_window(monkeypatch):
    height, width = 12, 16
    y, x = np.indices((height, 512), dtype=np.int32)
    source = ((x * 40503 + y * 27611) & 0xFFFF).astype(np.uint16)
    residual = ((x * 7919 - y * 31337) & 0xFFFF).astype(np.uint16).view(np.int16)
    expected = residual.astype(np.int32) >> 2
    original = np.lib.stride_tricks.sliding_window_view
    residual_views = []

    def observe(array, window_shape):
        result = original(array, window_shape)
        if not residual_views:
            assert array.dtype == np.int32
            assert array.shape == residual.shape
            assert np.array_equal(array, expected)
            residual_views.append(np.shares_memory(result, array))
        return result

    monkeypatch.setattr(
        np.lib.stride_tricks, "sliding_window_view", observe,
    )
    _score_planes(source, residual, width)

    assert residual_views == [True]


def _replay_selector_per_block(
    source, residual, source_float, horizontal, vertical, compact, width,
):
    height = source.shape[0]
    scores_a, scores_b = _score_planes(source, residual, width)
    out = np.zeros((height, 512), np.float32)
    packed = np.zeros((height, 512), np.uint16)
    block = np.arange((width + 7) // 8, dtype=np.int64)[:, None]
    lane = np.arange(4, dtype=np.int64)[None, :]
    k = block * 4 + lane
    even_x = block * 8 + 2 * lane
    odd_x = even_x + 1
    for y in range(4, height - 4):
        x, simple_x = (odd_x, even_x) if y & 1 else (even_x, odd_x)
        for index in range(block.shape[0]):
            selected = slice(index, index + 1)
            value, selected_mask, simple_mask = scanner_selector._select_row(
                source_float, horizontal, vertical, compact, scores_a, scores_b,
                y, x[selected], k[selected], simple_x[selected],
            )
            out[y, x[selected]] = value
            packed[y, x[selected]] = selected_mask
            out[y, simple_x[selected]] = source_float[y, simple_x[selected]]
            packed[y, simple_x[selected]] = simple_mask
    return out, packed


def test_row_batched_selector_matches_per_block_high_entropy():
    height, width = 82, 496
    y, x = np.indices((height, 512), dtype=np.uint32)
    source = (
        (x * 40503 + y * 27611 + x * y * 7919 + 12345) & 0xFFFF
    ).astype(np.uint16)
    _, residual = scanner_render.replay_prefilters(source, width)
    source_float = source.astype(np.float32)
    horizontal, vertical = scanner_render.replay_e790(source_float, width)
    compact = scanner_render.replay_f118(horizontal, vertical, width)

    scalar_f0, scalar_directions = _replay_selector_per_block(
        source, residual, source_float, horizontal, vertical, compact, width,
    )
    batched_f0, batched_directions = replay_selector(
        source, residual, source_float, horizontal, vertical, compact, width,
    )

    assert np.array_equal(scalar_f0.view(np.uint32), batched_f0.view(np.uint32))
    assert np.array_equal(scalar_directions, batched_directions)


def test_multitile_chart_matches_w136_native_oracle(tmp_path):
    source = tmp_path / "chart.fff"
    output = tmp_path / "actual.tif"
    mosaic = np.frombuffer(
        lzma.decompress(base64.b64decode(_CHART_MOSAIC_XZ)), dtype="<u2",
    ).reshape(88, 112)
    build_synthetic_fff(
        source, width=112, height=88, margins=(4, 4, 4, 4), mosaic=mosaic,
    )

    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    geometry = validate_supported(fff)
    descriptor = scanner_render.rebuild_native_descriptor(fff.mosaic_u16, geometry)
    filtered = reduce_aligned(descriptor)
    assert hashlib.sha256(filtered.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "d2554d0ae4bc88e9e5101adbbddd73577f9d04c645041fa3bb287efeaf82798f"
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "ca011d0e0c7e3e3b71657ca502c286d14f1cafa7243b7b4ac6e7a4eabd3dc0fc"
    )


def test_odd_geometry_rounds_phase_then_matches_native_oracle(tmp_path):
    # Native source be6ea1790919ad4db6f03b093c1084722f1e514aa47e330b1f767507e6a47127;
    # TIFF 59fb1cbf52aac92149834888178074096c9d097d140f9cc1f91a471edb0b5bef.
    source = tmp_path / "odd-geometry.fff"
    output = tmp_path / "actual.tif"
    y, x = np.indices((57, 89), dtype=np.uint64)
    mosaic = (
        (36440 + x * 40503 + y * 27611 + x * y * 7919) & 0xFFFF
    ).astype(np.uint16)
    assert hashlib.sha256(mosaic.astype(">u2").tobytes()).hexdigest() == (
        "f20f7c2dd764e03fa8f9330a363edf995f352d3762e84aa6150bd5791c5d2f88"
    )
    build_synthetic_fff(
        source, width=89, height=57, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 2.2),
    )

    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    descriptor = scanner_render.rebuild_native_descriptor(
        fff.mosaic_u16, validate_supported(fff),
    )
    assert descriptor.shape == (82, 114)
    assert hashlib.sha256(descriptor.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "968d03ff6c34fba694f654340d3594bc66e96cb9c4edb02f4415d8aaf1766457"
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (49, 81, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "c8f44d19449acd2e1c1713b7d75717f4f684eaaef884168d09e78b7420b2f0f1"
    )


def test_odd_width_even_height_matches_native_oracle(tmp_path):
    # Geometry-only native source:
    # 1b06a8588c2fd20ad0590f0ffd387fbbf823249eca4a011f3fe8830f8392e713.
    # Native TIFF 5e7e411c5def9932fb8070a612493b75b785baba9f982e4f1327c188b90b3866.
    source = tmp_path / "odd-width-even-height.fff"
    output = tmp_path / "actual.tif"
    y, x = np.indices((58, 89), dtype=np.uint64)
    mosaic = (
        (36440 + x * 40503 + y * 27611 + x * y * 7919) & 0xFFFF
    ).astype(np.uint16)
    assert hashlib.sha256(mosaic.astype(">u2").tobytes()).hexdigest() == (
        "090144d2acb70119a9d26c0654246261cdc4f912f6efa05ac92fea95819b85d1"
    )
    build_synthetic_fff(
        source, width=89, height=58, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 2.2),
    )

    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    descriptor = scanner_render.rebuild_native_descriptor(
        fff.mosaic_u16, validate_supported(fff),
    )
    assert descriptor.shape == (82, 114)
    assert hashlib.sha256(descriptor.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "b3cba43ecb12e278936f4290afee1f69e08b91b84dd623352d92e896ee0e4e12"
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (50, 81, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "db3edc570bda104757d65f9d96e460d2c2a6466a5913e2d72b5dd921ca310f1b"
    )


@pytest.mark.parametrize(
    (
        "active_height", "mosaic_sha256", "descriptor_sha256",
        "output_sha256",
    ),
    (
        # Geometry-only source 1f5f33390359b724ebd5c7299c1e90598bcf372ebbfd99b676cad11331036a1a;
        # native TIFF 8918f26afc2db69ce62d602c1d3c2dacccaf0912146bdf249a88c16ee140c575.
        (
            49,
            "a4e03188a3522f8c906d980667209fa1247ba68b6d4b15202f63ebd898f2e632",
            "0986e80add71adac4fdec30d07f1d3957ad4499be6e577d0e535d163702f8511",
            "88b9395c9af73a1f898fd0710278ddabdcc06f453ca59b005ad607a48d4fbdf1",
        ),
        # Geometry-only source 05d538c448ca1864482d0bca7b93992d546c76317abd86d9d1afbb96f1ed4f94;
        # native TIFF 0f270b8f92ece3d3857edce20a2335b0ddbbf2a87124d416e95966d3166a3f4a.
        (
            50,
            "6f0de31be21ddedfeab879bc5dbb5b71dc6e04a84231afca2ff2de6681738c2b",
            "b599b0a99f3199f8e8bb2efdcd35d03361832098eaeb5d0877814ee39314647c",
            "bcafa5f3ca4f88cf44428fd390f1f87a62bb3e46fdf5a51ef8f21bece7959f9d",
        ),
    ),
)
def test_active_82_global_correction_tail_matches_native_oracle(
    tmp_path, active_height, mosaic_sha256, descriptor_sha256, output_sha256,
):
    source = tmp_path / f"active-82x{active_height}.fff"
    output = tmp_path / "actual.tif"
    raw_height, raw_width = active_height + 8, 90
    y, x = np.indices((raw_height, raw_width), dtype=np.uint64)
    mosaic = (
        (36440 + x * 40503 + y * 27611 + x * y * 7919) & 0xFFFF
    ).astype(np.uint16)
    assert hashlib.sha256(mosaic.astype(">u2").tobytes()).hexdigest() == mosaic_sha256
    build_synthetic_fff(
        source,
        width=raw_width,
        height=raw_height,
        margins=(4, 4, 4, 4),
        mosaic=mosaic,
        current_ix=1,
        curve_gamma=(2, 2.2),
    )

    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    descriptor = scanner_render.rebuild_native_descriptor(
        fff.mosaic_u16, validate_supported(fff),
    )
    assert descriptor.shape == (82, 114)
    assert hashlib.sha256(
        descriptor.astype("<u2", copy=False).tobytes(),
    ).hexdigest() == descriptor_sha256

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (active_height, 82, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == output_sha256


def test_w116_odd_geometry_matches_native_oracle(tmp_path):
    # Geometry-only native source:
    # 967244047dd265231b1f9b9aa4acc6e430cde32887424221b19b73c47ee9f868.
    # Native TIFF f643e5e442c01df3e26ae06d9ee3aba3bb0f7d5027ee9e08e6ae9ef070810e20.
    source = tmp_path / "w116-odd-geometry.fff"
    output = tmp_path / "actual.tif"
    y, x = np.indices((59, 91), dtype=np.uint64)
    mosaic = (
        (36440 + x * 40503 + y * 27611 + x * y * 7919) & 0xFFFF
    ).astype(np.uint16)
    assert hashlib.sha256(mosaic.astype(">u2").tobytes()).hexdigest() == (
        "006d50a97f47d2f35f21bfcf655044eafca4392e34b9b9b31256bf1bd9a7b637"
    )
    build_synthetic_fff(
        source, width=91, height=59, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 2.2),
    )

    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    descriptor = scanner_render.rebuild_native_descriptor(
        fff.mosaic_u16, validate_supported(fff),
    )
    assert descriptor.shape == (84, 116)
    assert hashlib.sha256(descriptor.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "038cf9f722876534b1b269765acfbc7c05171fce1c5350b71ce5d0e1a70860a6"
    )
    reduced = scanner_render.reduce_unaligned(descriptor)
    assert hashlib.sha256(reduced.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "f9f45f04922c90c5631043cb7a2691373ec1c3d226705d6c98706d1cc4a4ff40"
    )
    filtered = scanner_render.ap_filter(reduced)
    assert hashlib.sha256(filtered.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "5f18531adb3ae23166096ba528ef9dd3cb1c96bfa56eb7b3cca799a3c26596cc"
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (51, 83, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "b0e5b210f65f10f2eaebc3caab364a85a8d84444af8d1f54cd00fd62e8e7baa8"
    )


@pytest.mark.parametrize(
    (
        "active_width", "mosaic_sha256", "descriptor_sha256",
        "reduced_sha256", "filtered_sha256", "output_sha256",
    ),
    (
        # Native source b95049d5256c1df586f9f12a6cc587a5c8d9bb4192fe1162aa33208c48cdf7e2;
        # TIFF a26eb16002f7973f6f2888089c7c77dff4877e3fe7633aa055183fef100d7f62.
        (
            84,
            "14d0d942b4d23027acabdd5f7d002d6c7212bd00dccd8bf2c0a3c0e0586014fa",
            "501b877313188e20ee894691f0e5091fc94f539942cdc633df201ed86d2f8fc0",
            "04dd442b146a797b4c4317caf86e066538a76429931d28c2a66d557190324857",
            "564e7afc7b8dbd4c220ce2fb771630f57b379ce131767e8b5ad1b3fab233bd0b",
            "2c2bda36ec8ffe7dd87f4f620a03313362e741db1379dcc46c95b2ce4ae4195d",
        ),
        # Native source efabd983475aba88d76e272fed5865cbcf8ec13ceb405c60369a1eac5b96c9b1;
        # TIFF 65ed7590f68c1aa3668dfec5c6a49f75e8c1c4a042f5f1161e0e560354cb2847.
        (
            86,
            "c1c79588ea64751c3661948d074567d923320bcb1dd925d91ebc2422c58aa89b",
            "aeb209fef7d465d952d39611359c36dff78583679129990b9be6d055731b620a",
            "9fe88ce56f34103740a8af2430e140b4561dc639b83b380e2f0d56c71552d64f",
            "88ac8ce9fee1d1a6cb248e2b2004877793c16c5c8f874c5ce4827c0ec51990e7",
            "f968223f169ba66813fb38979f261d32f25c24f10c9d4cce10f6e688b7dd30a2",
        ),
    ),
)
def test_partial_width_even_geometry_matches_native_oracle(
    tmp_path, active_width, mosaic_sha256, descriptor_sha256,
    reduced_sha256, filtered_sha256, output_sha256,
):
    active_height = 49
    raw_width, raw_height = active_width + 8, active_height + 8
    source = tmp_path / f"partial-{active_width}x{active_height}.fff"
    output = tmp_path / "actual.tif"
    y, x = np.indices((raw_height, raw_width), dtype=np.uint64)
    mosaic = (
        (36440 + x * 40503 + y * 27611 + x * y * 7919) & 0xFFFF
    ).astype(np.uint16)
    assert hashlib.sha256(mosaic.astype(">u2").tobytes()).hexdigest() == mosaic_sha256
    build_synthetic_fff(
        source,
        width=raw_width,
        height=raw_height,
        margins=(4, 4, 4, 4),
        mosaic=mosaic,
        current_ix=1,
        curve_gamma=(2, 2.2),
    )

    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    descriptor = scanner_render.rebuild_native_descriptor(
        fff.mosaic_u16, validate_supported(fff),
    )
    assert descriptor.shape == (82, active_width + 32)
    assert hashlib.sha256(
        descriptor.astype("<u2", copy=False).tobytes(),
    ).hexdigest() == descriptor_sha256
    reduced = scanner_render.reduce_unaligned(descriptor)
    assert hashlib.sha256(
        reduced.astype("<u2", copy=False).tobytes(),
    ).hexdigest() == reduced_sha256
    filtered = scanner_render.ap_filter(reduced)
    assert hashlib.sha256(
        filtered.astype("<u2", copy=False).tobytes(),
    ).hexdigest() == filtered_sha256

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (active_height, active_width, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == output_sha256


def test_w120_partial_unaligned_padding_matches_native_filter_capture(tmp_path):
    # Native source 8360ac49a00f9a65fd05ddd544be01f75991337b12426affe1bf6db1222a35dc.
    # Live FLRE and FLPO arrays each matched all 9,840 captured words exactly.
    source = tmp_path / "w120-filter-capture.fff"
    y, x = np.indices((58, 96), dtype=np.uint64)
    mosaic = (
        (36440 + x * 40503 + y * 27611 + x * y * 7919) & 0xFFFF
    ).astype(np.uint16)
    build_synthetic_fff(
        source, width=96, height=58, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 2.2),
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    descriptor = scanner_render.rebuild_native_descriptor(
        fff.mosaic_u16, (96, 58, 4, 4, 4, 4),
    )
    assert descriptor.shape == (82, 120)
    assert hashlib.sha256(
        descriptor.astype("<u2", copy=False).tobytes(),
    ).hexdigest() == (
        "9a77f509de0b6b4b4c9135a8128980ac85f913e21c85d185582281d530f1e9ab"
    )
    reduced = scanner_render.reduce_unaligned(descriptor)
    assert hashlib.sha256(
        reduced.astype("<u2", copy=False).tobytes(),
    ).hexdigest() == (
        "d0d33953496a536be4c79fb373e7752f9c1eb803e41ba85a747cd194f9c068b1"
    )


def test_full320_reconstructed_mosaic_matches_native_oracle(tmp_path):
    # B4C3 reconstructed from flexcolor-valid-320x240.fff:
    # 03789794a52c6c18601ff498893f7fbe3b5eab5fa99b760228ee74427921ac2a.
    # The decoded RGB8 oracle was captured from that native-valid source.
    source = tmp_path / "full320.fff"
    output = tmp_path / "actual.tif"
    active_h, active_w, border = 240, 320, 4
    y, x = np.indices((active_h + 2 * border, active_w + 2 * border), dtype=np.uint32)
    sx = np.clip(x, border, border + active_w - 1) - border
    sy = np.clip(y, border, border + active_h - 1) - border
    red = sx * 16383 // (active_w - 1)
    green = sy * 16383 // (active_h - 1)
    blue = (sx * (active_h - 1) + sy * (active_w - 1)) * 16383 // (
        2 * (active_w - 1) * (active_h - 1)
    )
    mosaic = np.where(
        (y & 1) == 0,
        np.where((x & 1) == 0, red, green),
        np.where((x & 1) == 0, green, blue),
    ).astype(np.uint16) << 2
    assert hashlib.sha256(mosaic.astype(">u2", copy=False).tobytes()).hexdigest() == (
        "03789794a52c6c18601ff498893f7fbe3b5eab5fa99b760228ee74427921ac2a"
    )
    build_synthetic_fff(
        source, width=328, height=248, margins=(4, 4, 4, 4), mosaic=mosaic,
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "0f99b4eda2f66d67a67e068f7c7b253cc59cc31535cdf3ace7026d870e817ae1"
    )


def test_full640_reconstructed_mosaic_matches_native_oracle(tmp_path, monkeypatch):
    # Native source 33139932c2521f54e704e227e3fd7e3d89379114aa1162fea905049555e8de59;
    # native TIFF f2599517cb52bb5cd8c01af30014ff28dc8f9acac88ce0c5c00c52b0e1e7a157.
    source = tmp_path / "full640.fff"
    output = tmp_path / "actual.tif"
    active_h, active_w, border = 480, 640, 4
    y, x = np.indices((active_h + 2 * border, active_w + 2 * border), dtype=np.int64)
    sx = np.clip(x - border, 0, active_w - 1)
    sy = np.clip(y - border, 0, active_h - 1)
    levels = np.array((0, 16384, 32768, 49148, 65532), dtype=np.uint16)
    band = sy // 8
    phase0 = levels[(sx // 8) % 5]
    green = levels[(sx // 40 + band) % 5]
    phase3 = levels[((sx + 40 * band) // 200 + 3 * band) % 5]
    mosaic = np.where(
        (y & 1) == 0,
        np.where((x & 1) == 0, phase0, green),
        np.where((x & 1) == 0, green, phase3),
    ).astype(np.uint16)
    assert hashlib.sha256(mosaic.astype(">u2", copy=False).tobytes()).hexdigest() == (
        "c1fe90b29c36e2f4b7eae6b2c28ae7832114ae8d176c128449c81d6140975797"
    )
    build_synthetic_fff(
        source, width=648, height=488, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 2.2),
    )
    unsupported = read_scanner_fff(source, load_ifd0_pixels=False)
    unsupported.settings["ImageCorrection"]["Gamma"] = 2.0
    with pytest.raises(UnsupportedFFF, match="exact 640x480 renderer"):
        validate_supported(unsupported)

    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    with monkeypatch.context() as context:
        context.setattr(
            scanner_mosaic_stream,
            "PROVEN_STREAMING_SIZES",
            scanner_mosaic_stream.PROVEN_STREAMING_SIZES - {(640, 480)},
        )
        full_x5 = scanner_render.render_x5_rgb14(fff)
    streamed_x5 = scanner_render.render_x5_rgb14(fff)
    assert np.array_equal(full_x5, streamed_x5)
    assert hashlib.sha256(
        streamed_x5.astype("<u2", copy=False).tobytes()
    ).hexdigest() == (
        "0a917b84a786d6ae8cf2a1fbf4d4222fb8f23089f987de70d621a5f62686ec6c"
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "abbc39097fbf600a0f041d5a49513f68a8e077c2d7e2707a55f79bdae14fb39f"
    )


def test_full1024_color_chart_matches_native_oracle(tmp_path):
    # Native source 343873d404bda0bb1c0706975198fa1758eeb4106bc08b05d326cfbbc3ec92ed;
    # C519-aware RGB16 TIFF 115c70559699735336c595a9658b558d0286303ddc76bbcf38b507a41b17cb1e.
    source = tmp_path / "full1024.fff"
    output = tmp_path / "actual.tif"
    x5_output = tmp_path / "actual-x5.tif"
    active_h = active_w = 1024
    border = 4
    y, x = np.indices((active_h + 2 * border, active_w + 2 * border), dtype=np.int64)
    sx = np.clip(x - border, 0, active_w - 1)
    sy = np.clip(y - border, 0, active_h - 1)
    levels = np.array((0, 16384, 32768, 49148, 65532), dtype=np.uint16)
    patch = (sy // 8) * (active_w // 8) + sx // 8
    red = levels[patch % 5]
    green = levels[(patch // 5) % 5]
    blue = levels[(patch // 25) % 5]
    mosaic = np.where(
        (y & 1) == 0,
        np.where((x & 1) == 0, red, green),
        np.where((x & 1) == 0, green, blue),
    ).astype(np.uint16)
    assert hashlib.sha256(mosaic.astype(">u2", copy=False).tobytes()).hexdigest() == (
        "512dcf5e3dc4a902f7e50debd8fbc56d342f51ebed17de980b7d896be9a4afb1"
    )
    build_synthetic_fff(
        source, width=1032, height=1032, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 2.2),
    )
    unsupported = read_scanner_fff(source, load_ifd0_pixels=False)
    unsupported.settings["ImageCorrection"]["Gamma"] = 2.0
    with pytest.raises(UnsupportedFFF, match="exact 1024x1024 renderer"):
        validate_supported(unsupported)
    unsupported.settings["ImageCorrection"].update({"Gamma": 2.2, "Convert": True})
    with pytest.raises(UnsupportedFFF, match="exact 1024x1024 renderer"):
        validate_supported(unsupported)

    assert main([
        "fff", str(source),
        "--x5-out", str(x5_output),
        "-o", str(output),
    ]) == 0
    x5 = tifffile.imread(x5_output)
    assert x5.shape == (active_h, active_w, 3)
    assert x5.dtype == np.uint16
    assert hashlib.sha256(
        x5.astype("<u2", copy=False).tobytes()
    ).hexdigest() == (
        "df28f1854d1ffefa3146fdc5232f3f8be42707b8adb3ae01ac0df63634a59ddf"
    )
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "68c2161ca55a23ac1fac27490a1e20929073ec251b2ed1b0a7d383c58d1abe27"
    )


@pytest.mark.parametrize(
    (
        "active_w", "active_h", "oracle_source_sha256",
        "reconstruction_sha256", "native_tiff_sha256", "mosaic_sha256",
        "x5_byteorder", "x5_sha256", "rgb8_sha256",
    ),
    (
        (
            1024, 1026,
            "6a1bb0a92164152760289acf35a7ac1f5aeadcb6e1a31b05f4f5c1fdd4c32acd",
            None,
            "21a34750d9c90814a77e10d749a8f1868f7f9d9bc8171da65acb37383c96fb3c",
            "9c4b1a062eef3777b2aad6ec101147372a8f8de1b5c156dfbd2e8f33ae3986a4",
            "<u2",
            "7b546a226eaef09011972f51504f0745810392a0644ba883ed275edb34fe53ab",
            "6d8ebfceca0d263c337801e0623619d473988fb81652781b427c84ffcf6c7b64",
        ),
        (
            1024, 1248,
            "f899c821e5e9cd39fff05967a68d5747e32f4e401fc6f28545df2f0d1f083d19",
            "ae87ce7964f4f7671061573eada0c3b346bce10c90c4f5636ad9586c06d27ccd",
            "7aaf7f11e6bd38dcc3e89ff1f5024d426b28965f64f3e955c5bcc5fed6fd193b",
            "b237d7c81c2bd8d2dd36831412f39a1aa4f321b3b92f11c5c2dd0d0361ba12da",
            ">u2",
            "6261e930acfe0452be0d0f61aec41b25c2287362cf9ed0037295783c9813c996",
            "837bc6e9c644262895b2cd1384b2c3f8e3d25552f199428771889d4abc9508ea",
        ),
        (
            1024, 1250,
            "641b6f31e51b77b3579a4cf5ae2205636f004d2d6a463f6473d80247e09e32cc",
            "b89af613663c1f5e73f1f59be50ede70424e6a918600d4471ae174da17a996ba",
            "afa5f18b72da2351ecfcca44167f330ec680ebf2e6e502f73a3997b60d6c9f6a",
            "e64fd4d00dbd5bad56204baf6976f3aa741beeff9c1b7361f6fa12997c0b93e7",
            ">u2",
            "27a913cf2324faeef8e4510fbde0fe9e7e8d3d4b4581324e08b13df49141d728",
            "b110ac394c66d89c8f697b887adf8371cf4ec46c24810756b63a786d328d8b8c",
        ),
        (
            1026, 1024,
            "71d6fcc2794381842d177a7093ced884000ffb13c9063b8a9570c1af0398d75c",
            None,
            "8a8aaebdaae137665963bc308ecfed5cf1390adf33b6fb89ca26ded45fb2b0e6",
            "872c5b2c6c0e78183fd23493a4c7bab5118ab6a8ac4cf3e6b0d781dcabcf8a42",
            "<u2",
            "8c88b95f192a44f77eb4d8b2c03b418164e52789651e6fd8163c08805a7d8909",
            "15e92ed573e9359bfe96d88b52bfa6b2cb99f02111b19a0c278d237291c209d2",
        ),
        (
            1026, 1026,
            "bc200736d8f23d3d53403067a96625e631124f61dd1057de9bcaadbd9e14aaaf",
            None,
            "09ef4593b6614c53a9e68e61e93de35bc493937d1d78cf85c38b7988c01bafd9",
            "1b75fae5328aec7be12404875767fa4b2687bd65ad2ffd37fad59aa5e82f1ea9",
            "<u2",
            "6c42d7e45d13cbd69fe982cb47a2090b047e4345e75cb7e67a5c0efe3382bbf0",
            "0e8bb830a5e1b6ecd9b3ebedcbb9c8b058b06815261af84594084c0985b57d44",
        ),
        (
            1472, 1472,
            "3e73dac266c04cc9dcf652153970bb5b34f76e0365c6530b8a802c51b091d794",
            None,
            "118dce7534bfa0757b1a1e73a5430bfb81cdd84e12a66eb1926277c682bacbe7",
            "a34448f3cfd4367fec94e1c90d6f605f5f9f53edbbf70c76205122ea459c911a",
            "<u2",
            "757d0361a000de84477d53f44d8184c3cf21bd81571cd6ed3ec31da861acbe7b",
            "1181a4f1e4d25857428e4865547e26f6f5617b55b6e1780b03bfbd03aa9b9de7",
        ),
    ),
)
def test_large_color_chart_matches_native_oracle(
    tmp_path, active_w, active_h, oracle_source_sha256,
    reconstruction_sha256, native_tiff_sha256, mosaic_sha256,
    x5_byteorder, x5_sha256, rgb8_sha256,
):
    # The oracle source and TIFF hashes bind each row to its native campaign.
    # Keep oracle-input and current deterministic-reconstruction hashes distinct.
    assert len(oracle_source_sha256) == len(native_tiff_sha256) == 64
    source = tmp_path / f"full{active_w}x{active_h}.fff"
    output = tmp_path / "actual.tif"
    x5_output = tmp_path / "actual-x5.tif"
    border = 4
    y, x = np.indices((active_h + 2 * border, active_w + 2 * border), dtype=np.int64)
    sx = np.clip(x - border, 0, active_w - 1)
    sy = np.clip(y - border, 0, active_h - 1)
    levels = np.array((0, 16384, 32768, 49148, 65532), dtype=np.uint16)
    patches_across = (active_w + 7) // 8
    patch = (sy // 8) * patches_across + sx // 8
    red = levels[patch % 5]
    green = levels[(patch // 5) % 5]
    blue = levels[(patch // 25) % 5]
    mosaic = np.where(
        (y & 1) == 0,
        np.where((x & 1) == 0, red, green),
        np.where((x & 1) == 0, green, blue),
    ).astype(np.uint16)
    assert hashlib.sha256(
        mosaic.astype(">u2", copy=False).tobytes()
    ).hexdigest() == mosaic_sha256
    build_synthetic_fff(
        source, width=active_w + 8, height=active_h + 8,
        margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 2.2),
    )
    if reconstruction_sha256 is not None:
        assert hashlib.sha256(source.read_bytes()).hexdigest() == reconstruction_sha256
    unsupported = read_scanner_fff(source, load_ifd0_pixels=False)
    unsupported.settings["ImageCorrection"]["Gamma"] = 2.0
    with pytest.raises(
        UnsupportedFFF, match=rf"exact {active_w}x{active_h} renderer",
    ):
        validate_supported(unsupported)

    assert main([
        "fff", str(source),
        "--x5-out", str(x5_output),
        "-o", str(output),
    ]) == 0
    x5 = tifffile.imread(x5_output)
    assert x5.shape == (active_h, active_w, 3)
    assert x5.dtype == np.uint16
    assert hashlib.sha256(
        x5.astype(x5_byteorder, copy=False).tobytes()
    ).hexdigest() == x5_sha256
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (active_h, active_w, 3)
    if active_w == 1026:
        assert pixels[62, 1024].tolist() == [17, 4, 0]
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == rgb8_sha256


def test_full2048x2510_high_entropy_matches_native_oracle(tmp_path):
    provenance = {
        "source": "b13917ac68597db6737ae1afb67937d66234f92433fe3e6938d1bb57c241801f",
        "native_tiff": "e0206ae8366e4aebf396aaa978f223c047b721d01b7ac2fa52373e3b47c9efc4",
        "mosaic": "96d47e8a1cb3891965f973735b5529191e5f07b5a1c17023567b3d223ed59176",
        "active_mosaic": "f78b65282a9829aa0e3c0e77e1a23018caba720fd8bd46362cca223d2f27d4ef",
        "x5_be": "cb1e832e6d1dc2edc68cb7836bc3732f43823dda9e1a8f1b9379f9131caa0a7c",
        "rgb8": "277f0feff50464159c9abdb323d0b1b7cf8299d6ab47fa3824bd285a197ea629",
    }
    regions = {
        "seam_480": (
            (464, 496),
            "0fca32a7cf2b987b6ac5f556a5bf455025d5190dee3b3a7c35d89871e172251b",
            "86a3756bc6719ccead93e08d7c997bca5becfb4d2c32c6014dcb445fa173ac2b",
        ),
        "seam_960": (
            (944, 976),
            "d6ea59a9947c43aac05ae17b6013eb50bdbe91c79e9c49a2fbd0e6b27cd46153",
            "58d56cc355a486b473c93cbdcfb26e75f98451004cabc0d323257ec9062051a1",
        ),
        "seam_1440": (
            (1424, 1456),
            "7a74324b368a948b2c0a78c62c4eece9f746f1d25870fd28bf08c53d285e46a0",
            "9cff9c707202be4ff0f8b8f74e07f2c56ac5918714bebd09bb688e0674f99221",
        ),
        "seam_1920": (
            (1904, 1936),
            "d1966a57cf13f5cb3472d9e42cd38cd897913051b0cde3c8f2e75d3f7d04bc72",
            "81ca24ed950b7ba0bae3a1fba9b3aae2f28c5f3e3028abc6c0f08f5c8aeb51e7",
        ),
        "tail_owner": (
            (1920, 2048),
            "62054a803006985de5e7684d5a3460159465a98d220a1e46c5908d9561581137",
            "73151a40c768ba63e86a7c42ea2cbdf4f719fce667638280a3581f528f466f3f",
        ),
    }
    assert all(len(value) == 64 for value in provenance.values())
    assert all(
        len(x5_hash) == len(rgb8_hash) == 64
        for _bounds, x5_hash, rgb8_hash in regions.values()
    )

    active_w, active_h, border = 2048, 2510, 4
    raw_w, raw_h = active_w + 2 * border, active_h + 2 * border
    source = tmp_path / "high-entropy-2048x2510.fff"
    x5_output = tmp_path / "actual-x5.tif"
    output = tmp_path / "actual.tif"
    indices = np.arange(raw_w * raw_h, dtype=np.uint32)
    mosaic = ((indices * 40503 + 12345) & 0xFFFF).astype(np.uint16).reshape(
        raw_h, raw_w,
    )
    assert hashlib.sha256(
        mosaic.astype(">u2", copy=False).tobytes()
    ).hexdigest() == provenance["mosaic"]
    assert hashlib.sha256(
        mosaic[border:-border, border:-border].astype(
            ">u2", copy=False,
        ).tobytes()
    ).hexdigest() == provenance["active_mosaic"]
    build_synthetic_fff(
        source,
        width=raw_w,
        height=raw_h,
        margins=(border,) * 4,
        mosaic=mosaic,
        current_ix=1,
        curve_gamma=(2, 2.2),
    )
    del indices, mosaic
    assert hashlib.sha256(source.read_bytes()).hexdigest() == provenance["source"]

    assert main([
        "fff", str(source),
        "--x5-out", str(x5_output),
        "-o", str(output),
    ]) == 0
    x5 = tifffile.imread(x5_output)
    assert x5.shape == (active_h, active_w, 3)
    assert x5.dtype == np.uint16
    assert hashlib.sha256(
        x5.astype(">u2", copy=False).tobytes()
    ).hexdigest() == provenance["x5_be"]
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (active_h, active_w, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == provenance["rgb8"]

    for bounds, x5_hash, rgb8_hash in regions.values():
        left, right = bounds
        assert hashlib.sha256(
            x5[:, left:right].astype(">u2", copy=False).tobytes()
        ).hexdigest() == x5_hash
        assert hashlib.sha256(
            pixels[:, left:right].tobytes()
        ).hexdigest() == rgb8_hash


def test_96x80_color_chart_matches_native_container_oracle(tmp_path):
    provenance = {
        "source": "a1c76271e8760b2c4550e624166eff8eb111d2ca8071bc73f1873f31f1a2fe3e",
        "native_tiff": "3e958d82f15421f39899fcbf6fd008d23c5119e8145c1dafabcd8445d7e0b1a4",
        "mosaic": "1f95b72ab3c0190c0af1ea0e767e6da98f2ef0860be999064799a48eee9e83f3",
        "x5_le": "6276285a0fb579b425c2665922f0052a24afb14eb2d7db11d82fdfaca6e608d7",
        "rgb8": "f637ed2a27ca449520d0758d552523b2653b7c1cb2d205b57b3c8bbf2f50f6a1",
    }
    source = tmp_path / "chart-96x80.fff"
    output = tmp_path / "actual.tif"
    x5_output = tmp_path / "actual-x5.tif"
    active_w, active_h, border = 96, 80, 4
    y, x = np.indices((active_h + 2 * border, active_w + 2 * border), dtype=np.int64)
    sx = np.clip(x - border, 0, active_w - 1)
    sy = np.clip(y - border, 0, active_h - 1)
    levels = np.array((0, 16384, 32768, 49148, 65532), dtype=np.uint16)
    patch = (sy // 8) * ((active_w + 7) // 8) + sx // 8
    red = levels[patch % 5]
    green = levels[(patch // 5) % 5]
    blue = levels[(patch // 25) % 5]
    mosaic = np.where(
        (y & 1) == 0,
        np.where((x & 1) == 0, red, green),
        np.where((x & 1) == 0, green, blue),
    ).astype(np.uint16)
    assert hashlib.sha256(mosaic.astype(">u2").tobytes()).hexdigest() == provenance["mosaic"]
    build_synthetic_fff(
        source, width=104, height=88, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 2.2),
    )
    assert hashlib.sha256(source.read_bytes()).hexdigest() == provenance["source"]

    assert main([
        "fff", str(source), "--x5-out", str(x5_output), "-o", str(output),
    ]) == 0
    x5 = tifffile.imread(x5_output)
    assert hashlib.sha256(x5.astype("<u2").tobytes()).hexdigest() == provenance["x5_le"]
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == provenance["rgb8"]
    assert len(provenance["native_tiff"]) == 64


def test_exact_renderer_requires_native_container_signature(tmp_path):
    source = tmp_path / "container.fff"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
    )
    data = bytearray(source.read_bytes())
    ifd0 = struct.unpack_from(">I", data, 4)[0]
    entry_count = struct.unpack_from(">H", data, ifd0)[0]
    entries = {
        struct.unpack_from(">H", data, ifd0 + 2 + index * 12)[0]: ifd0 + 2 + index * 12
        for index in range(entry_count)
    }
    width_entry = entries[0x0100]
    struct.pack_into(">HHI4s", data, width_entry, 0x0100, 3, 1, struct.pack(">H", 48) + b"\0\0")
    source.write_bytes(data)
    short_width = read_scanner_fff(source, load_ifd0_pixels=False)
    assert short_width.width == 48
    with pytest.raises(UnsupportedFFF, match="native IFD0 container signature"):
        validate_supported(short_width)

    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
    )
    for tag in (T_B4C3, T_B4C7, T_C519, T_C51A, T_C621):
        candidate = read_scanner_fff(source, load_ifd0_pixels=False)
        typ, count, raw = candidate._ifds[0][tag]
        candidate._ifds[0][tag] = (typ, count + 1, raw)
        with pytest.raises(UnsupportedFFF, match="native IFD0 container signature"):
            validate_supported(candidate)


def test_exact_renderer_rejects_unproven_configuration(tmp_path):
    source = tmp_path / "supported.fff"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    acquisition = fff.acquisition

    for field, value in (
        ("gains", (1.01, 1.0, 1.0)),
        ("orientation", 1),
    ):
        fff.acquisition = {**acquisition, field: value}
        with pytest.raises(UnsupportedFFF, match=field):
            validate_supported(fff)

    fff.acquisition = acquisition
    fff.settings["ImageCorrection"]["EmbedProfile"] = False
    validate_supported(fff)
    fff.settings["ImageCorrection"]["EmbedProfile"] = "false"
    with pytest.raises(UnsupportedFFF, match="C519 ImageCorrection"):
        validate_supported(fff)
    fff.settings["ImageCorrection"]["EmbedProfile"] = True
    fff.settings["ImageCorrection"]["Convert"] = True
    validate_supported(fff)
    fff.settings["ImageCorrection"]["Convert"] = "true"
    with pytest.raises(UnsupportedFFF, match="C519 ImageCorrection"):
        validate_supported(fff)
    fff.settings["ImageCorrection"]["Convert"] = False
    fff.settings["ImageCorrection"]["Mode"] = 0
    validate_supported(fff)
    fff.settings["ImageCorrection"]["Mode"] = 2
    with pytest.raises(UnsupportedFFF, match="C519 ImageCorrection"):
        validate_supported(fff)
    fff.settings["ImageCorrection"].update({
        "Convert": True, "EmbedProfile": False, "Mode": 0,
    })
    with pytest.raises(UnsupportedFFF, match="C519 ImageCorrection"):
        validate_supported(fff)
    fff.settings["ImageCorrection"].update({
        "Convert": False, "EmbedProfile": True, "Mode": 1,
    })
    fff.settings["ImageCorrection"].update({
        "Convert": True, "FilmCurve": 4, "Gamma": 2.0,
    })
    with pytest.raises(UnsupportedFFF, match="output-control differential"):
        validate_supported(fff)
    fff.settings["ImageCorrection"].update({
        "Convert": False, "FilmCurve": 2, "Gamma": 2.2,
    })

    fff.settings["ImageCorrection"].update({"FilmCurve": 4, "Gamma": 2.1})
    with pytest.raises(UnsupportedFFF, match="C519 ImageCorrection"):
        validate_supported(fff)

    fff.settings["ImageCorrection"].update({"FilmCurve": 0, "Gamma": 2.1})
    with pytest.raises(UnsupportedFFF, match="C519 ImageCorrection"):
        validate_supported(fff)

    fff.settings["ImageCorrection"].update({"FilmCurve": 2, "Gamma": True})
    with pytest.raises(UnsupportedFFF, match="C519 ImageCorrection"):
        validate_supported(fff)


@pytest.mark.parametrize(("width", "height"), (
    (50, 32),
    (90, 59),  # 82x51 remains unproven.
    (93, 57),  # 85x49 retains two one-level native RGB8 mismatches.
    (93, 58),  # 85x50 retains two one-level native RGB8 mismatches.
    (93, 59),  # 85x51 retains one one-level native RGB8 mismatch.
    (96, 58),  # 88x50 selects a pointer-dependent noise branch.
))
def test_exact_renderer_rejects_unproven_active_size(tmp_path, width, height):
    source = tmp_path / f"unproven-size-{width}x{height}.fff"
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
    )
    with pytest.raises(UnsupportedFFF, match="proven active B4C3 size"):
        validate_supported(read_scanner_fff(source, load_ifd0_pixels=False))


@pytest.mark.parametrize(("width", "height", "extra_control"), (
    (50, 34, None),
    (48, 32, ("Saturation", 15)),
))
def test_new_generated_gammas_require_plain_40x24_cell(
    tmp_path, width, height, extra_control,
):
    source = tmp_path / f"gamma-1-{width}x{height}.fff"
    build_synthetic_fff(
        source,
        width=width,
        height=height,
        margins=(4, 4, 4, 4),
        current_ix=1,
        curve_gamma=(2, 1.0),
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    if extra_control is not None:
        key, value = extra_control
        fff.settings["ImageCorrection"][key] = value

    with pytest.raises(UnsupportedFFF, match="proven 40x24 C519 cell"):
        validate_supported(fff)


@pytest.mark.parametrize(
    "stage",
    (scanner_render.replay_directional_fill, scanner_render.replay_diagonal_chroma),
)
def test_malformed_direction_mask_uses_library_error(stage):
    plane = np.zeros((56, 512), dtype=np.float32)
    directions = np.zeros((56, 512), dtype=np.uint16)
    with pytest.raises(UnsupportedFFF, match="malformed CGradient direction mask"):
        stage(plane, plane, directions)


def _packed_direction_masks(rng, shape):
    masks = rng.integers(1, 256, shape, dtype=np.uint16)
    counts = np.zeros(shape, dtype=np.uint16)
    for bit in range(8):
        counts += (masks >> np.uint16(bit)) & np.uint16(1)
    return (counts << np.uint16(8)) | masks


def _diagonal_output_hash(outputs):
    digest = hashlib.sha256()
    for output in outputs:
        digest.update(output.view(np.uint32).tobytes(order="C"))
    return digest.hexdigest()


def _assert_diagonal_bits_equal(scalar, vector):
    for scalar_plane, vector_plane in zip(scalar, vector, strict=True):
        assert np.array_equal(
            scalar_plane.view(np.uint32), vector_plane.view(np.uint32),
        )


@pytest.mark.parametrize(("height", "width", "seed", "expected_hash"), (
    (
        56, 72, 101,
        "f7fae47b37402382cb898abbb15b2881f59d466994fb0a280fe1c8b13fba8ad0",
    ),
    (
        82, 96, 102,
        "ac9110a5e72fc97dd53929ebd25e590b6e22ff2978f9287ccfaa0ec55a98bb6a",
    ),
    (
        83, 114, 103,
        "5208b0b324c29d63987f02143ed41978cbed7922a92a000924646fd5c9794131",
    ),
    (
        120, 512, 104,
        "2637d9056234e874e898570f51aced8323b540f4e078ae827e9136b86de7fcc0",
    ),
))
def test_vector_diagonal_chroma_matches_scalar_random_masks(
    height, width, seed, expected_hash,
):
    rng = np.random.default_rng(seed)
    guide = rng.uniform(-32768, 65535, (height, 512)).astype(np.float32)
    source = rng.uniform(-32768, 65535, (height, 512)).astype(np.float32)
    directions = _packed_direction_masks(rng, (height, 512))

    scalar = scanner_render._replay_diagonal_chroma_scalar(
        guide, source, directions, width,
    )
    vector = scanner_render.replay_diagonal_chroma(
        guide, source, directions, width,
    )

    _assert_diagonal_bits_equal(scalar, vector)
    assert _diagonal_output_hash(vector) == expected_hash


def test_vector_diagonal_chroma_covers_all_masks_in_both_parities():
    height, width = 56, 72
    rng = np.random.default_rng(105)
    guide = rng.uniform(-32768, 65535, (height, 512)).astype(np.float32)
    source = rng.uniform(-32768, 65535, (height, 512)).astype(np.float32)
    masks = np.ones((height, 512), dtype=np.uint16)
    all_masks = np.arange(1, 256, dtype=np.uint16)
    for y_start, x_start in ((6, 0), (7, 1)):
        target = masks[y_start:height - 6:2, x_start:width:2]
        target[...] = np.resize(all_masks, target.shape)
        assert set(map(int, np.unique(target))) == set(range(1, 256))
    counts = np.zeros_like(masks)
    for bit in range(8):
        counts += (masks >> np.uint16(bit)) & np.uint16(1)
    directions = (counts << np.uint16(8)) | masks

    scalar = scanner_render._replay_diagonal_chroma_scalar(
        guide, source, directions, width,
    )
    vector = scanner_render.replay_diagonal_chroma(
        guide, source, directions, width,
    )

    _assert_diagonal_bits_equal(scalar, vector)
    assert _diagonal_output_hash(vector) == (
        "4c958708be618f3f7a3b1a340b3f78ac73b41a7920fb4823fd06f39ff592297c"
    )


def test_vector_diagonal_chroma_preserves_exceptional_float_bits():
    bits = np.array(
        (
            0x00000000, 0x80000000, 0x00000001, 0x80000001,
            0x007FFFFF, 0x807FFFFF, 0x3F800000, 0xBF800000,
            0x7F800000, 0xFF800000, 0x7FC00001, 0xFFC01234,
        ),
        dtype=np.uint32,
    )
    height, width = 83, 114
    tiled = np.resize(bits, height * 512).reshape(height, 512)
    guide = tiled.view(np.float32)
    source = np.roll(tiled, 17, axis=1).view(np.float32)
    masks = np.resize(
        np.array((1, 2, 3, 5, 15, 16, 85, 127, 255), dtype=np.uint16),
        height * 512,
    ).reshape(height, 512)
    counts = np.zeros_like(masks)
    for bit in range(8):
        counts += (masks >> np.uint16(bit)) & np.uint16(1)
    directions = (counts << np.uint16(8)) | masks

    with np.errstate(all="ignore"):
        scalar = scanner_render._replay_diagonal_chroma_scalar(
            guide, source, directions, width,
        )
        vector = scanner_render.replay_diagonal_chroma(
            guide, source, directions, width,
        )

    _assert_diagonal_bits_equal(scalar, vector)
    assert _diagonal_output_hash(vector) == (
        "2547e9fe79148d671bd2828c5cfc555bdfbefff4a53f9d8ede969fc535572d83"
    )


@pytest.mark.parametrize(("y", "x", "malformed"), (
    (6, 0, 0x0000),
    (6, 0, 0x0201),
    (6, 0, 0x09FF),
    (7, 1, 0x0000),
    (7, 1, 0x0201),
    (7, 1, 0x09FF),
))
def test_vector_diagonal_chroma_matches_scalar_malformed_masks(y, x, malformed):
    plane = np.ones((56, 512), dtype=np.float32)
    directions = np.full((56, 512), np.uint16(0x0101), dtype=np.uint16)
    directions[y, x] = np.uint16(malformed)

    for stage in (
        scanner_render._replay_diagonal_chroma_scalar,
        scanner_render.replay_diagonal_chroma,
    ):
        with pytest.raises(
            UnsupportedFFF, match="malformed CGradient direction mask",
        ):
            stage(plane, plane, directions, 72)


@pytest.mark.parametrize(("height", "width", "seed"), (
    (56, 72, 1),
    (82, 96, 2),
    (83, 114, 3),
    (120, 512, 4),
))
def test_vector_directional_fill_matches_scalar_reference(height, width, seed):
    rng = np.random.default_rng(seed)
    gradient = rng.uniform(1, 65535, (height, 512)).astype(np.float32)
    source = rng.uniform(-32768, 65535, (height, 512)).astype(np.float32)
    masks = rng.integers(1, 256, (height, 512), dtype=np.uint16)
    counts = np.zeros_like(masks)
    for bit in range(8):
        counts += (masks >> bit) & 1
    directions = (counts << 8) | masks

    scalar = scanner_render._replay_directional_fill_scalar(
        gradient, source, directions, width,
    )
    vector = scanner_render.replay_directional_fill(
        gradient, source, directions, width,
    )

    assert np.array_equal(scalar.view(np.uint32), vector.view(np.uint32))


def test_vector_directional_fill_preserves_exceptional_float_bits():
    bits = np.array(
        (
            0, 0x80000000, 1, 0x80000001, 0x3F800000,
            0xBF800000, 0x7F800000, 0xFF800000,
            0x7FC00001, 0xFFC01234,
        ),
        dtype=np.uint32,
    )
    tiled = np.resize(bits, 56 * 512).reshape(56, 512)
    gradient = tiled.view(np.float32)
    source = np.roll(tiled, 17, axis=1).view(np.float32)
    masks = np.resize(
        np.array((1, 2, 3, 5, 15, 16, 85, 127, 255), dtype=np.uint16),
        56 * 512,
    ).reshape(56, 512)
    counts = np.zeros_like(masks)
    for bit in range(8):
        counts += (masks >> bit) & 1
    directions = (counts << 8) | masks

    with np.errstate(all="ignore"):
        scalar = scanner_render._replay_directional_fill_scalar(
            gradient, source, directions,
        )
        vector = scanner_render.replay_directional_fill(
            gradient, source, directions,
        )

    assert np.array_equal(scalar.view(np.uint32), vector.view(np.uint32))


@pytest.mark.parametrize(("height", "width", "start", "seed"), (
    (56, 72, 8, 11),
    (82, 96, 12, 12),
    (83, 114, 8, 13),
    (120, 512, 12, 14),
))
def test_vector_neighbor_clamp_matches_scalar_reference(
    height, width, start, seed,
):
    rng = np.random.default_rng(seed)
    source = rng.uniform(-32768, 65535, (height, 512)).astype(np.float32)
    end = height - start

    scalar = scanner_render._neighbor_clamp_scalar(
        source, start, end, width,
    )
    vector = scanner_render.neighbor_clamp(source, start, end, width)

    assert np.array_equal(scalar.view(np.uint32), vector.view(np.uint32))


def test_vector_neighbor_clamp_preserves_exceptional_float_bits():
    bits = np.array(
        (
            0, 0x80000000, 1, 0x80000001, 0x3F800000,
            0xBF800000, 0x7F800000, 0xFF800000,
            0x7FC00001, 0xFFC01234,
        ),
        dtype=np.uint32,
    )
    source = np.resize(bits, 56 * 512).reshape(56, 512).view(np.float32)

    with np.errstate(all="ignore"):
        scalar = scanner_render._neighbor_clamp_scalar(source, 8, 48, 72)
        vector = scanner_render.neighbor_clamp(source, 8, 48, 72)

    assert np.array_equal(scalar.view(np.uint32), vector.view(np.uint32))


def test_f470_rejects_malformed_direction_count():
    plane = np.zeros((56, 512), dtype=np.float32)
    directions = np.zeros((56, 512), dtype=np.uint16)
    with pytest.raises(UnsupportedFFF, match="malformed CGradient direction mask"):
        scanner_render.replay_f470(
            plane, plane, plane, plane, plane, plane, directions,
        )
