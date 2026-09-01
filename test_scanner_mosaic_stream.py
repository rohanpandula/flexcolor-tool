from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
import tifffile

from flexcolor import scanner_mosaic_stream
from flexcolor.scanner_fff import UnsupportedFFF


# Local full-plane/band equivalence plus preserved native RGB8 comparisons.
# The byte-order marker records how each X5 campaign hashed its uint16 stream.
# The key-set assertion makes adding a streamable geometry require new evidence.
_PROVEN_STREAM_HASHES = {
    (640, 480): (
        "0a917b84a786d6ae8cf2a1fbf4d4222fb8f23089f987de70d621a5f62686ec6c",
        "<u2",
        "abbc39097fbf600a0f041d5a49513f68a8e077c2d7e2707a55f79bdae14fb39f",
    ),
    (1024, 1024): (
        "df28f1854d1ffefa3146fdc5232f3f8be42707b8adb3ae01ac0df63634a59ddf",
        "<u2",
        "68c2161ca55a23ac1fac27490a1e20929073ec251b2ed1b0a7d383c58d1abe27",
    ),
    (1024, 1026): (
        "7b546a226eaef09011972f51504f0745810392a0644ba883ed275edb34fe53ab",
        "<u2",
        "6d8ebfceca0d263c337801e0623619d473988fb81652781b427c84ffcf6c7b64",
    ),
    (1024, 1248): (
        "6261e930acfe0452be0d0f61aec41b25c2287362cf9ed0037295783c9813c996",
        ">u2",
        "837bc6e9c644262895b2cd1384b2c3f8e3d25552f199428771889d4abc9508ea",
    ),
    (1024, 1250): (
        "27a913cf2324faeef8e4510fbde0fe9e7e8d3d4b4581324e08b13df49141d728",
        ">u2",
        "b110ac394c66d89c8f697b887adf8371cf4ec46c24810756b63a786d328d8b8c",
    ),
    (1024, 2510): (
        "8b98d170311811fc4f7c3bed9cc1219c6dd868016e6ab01db529ecb411c1d4ad",
        ">u2",
        "54e2552b4d839cdf05df9b0f6a7c5a6ee76a83b90ae5fa799f92b51151fe5915",
    ),
    (1026, 1024): (
        "8c88b95f192a44f77eb4d8b2c03b418164e52789651e6fd8163c08805a7d8909",
        "<u2",
        "15e92ed573e9359bfe96d88b52bfa6b2cb99f02111b19a0c278d237291c209d2",
    ),
    (1026, 1026): (
        "6c42d7e45d13cbd69fe982cb47a2090b047e4345e75cb7e67a5c0efe3382bbf0",
        "<u2",
        "0e8bb830a5e1b6ecd9b3ebedcbb9c8b058b06815261af84594084c0985b57d44",
    ),
    (1472, 1472): (
        "757d0361a000de84477d53f44d8184c3cf21bd81571cd6ed3ec31da861acbe7b",
        "<u2",
        "1181a4f1e4d25857428e4865547e26f6f5617b55b6e1780b03bfbd03aa9b9de7",
    ),
    (2048, 2510): (
        "cb1e832e6d1dc2edc68cb7836bc3732f43823dda9e1a8f1b9379f9131caa0a7c",
        ">u2",
        "277f0feff50464159c9abdb323d0b1b7cf8299d6ab47fa3824bd285a197ea629",
    ),
}


def test_frozen_stream_hashes_cover_only_proven_geometries():
    assert set(_PROVEN_STREAM_HASHES) == set(
        scanner_mosaic_stream.PROVEN_STREAMING_SIZES
    )
    assert all(
        len(x5_hash) == len(rgb8_hash) == 64 and byteorder in ("<u2", ">u2")
        for x5_hash, byteorder, rgb8_hash in _PROVEN_STREAM_HASHES.values()
    )


@pytest.mark.parametrize(
    ("height", "expected"),
    (
        (
            480,
            (
                (0, 240, 0, 260, 0, 260, 11),
                (240, 480, 220, 480, 220, 480, 11),
            ),
        ),
        (
            1024,
            (
                (0, 204, 0, 224, 0, 224, 9),
                (204, 408, 184, 428, 184, 428, 10),
                (408, 612, 388, 632, 388, 632, 10),
                (612, 816, 592, 836, 592, 836, 10),
                (816, 1024, 796, 1024, 796, 1024, 10),
            ),
        ),
        (
            1026,
            (
                (0, 205, 0, 225, 0, 226, 9),
                (205, 410, 185, 430, 184, 430, 10),
                (410, 615, 390, 635, 388, 636, 10),
                (615, 820, 595, 840, 592, 840, 10),
                (820, 1026, 800, 1026, 800, 1026, 10),
            ),
        ),
        (
            1248,
            (
                (0, 249, 0, 269, 0, 270, 11),
                (249, 498, 229, 518, 228, 518, 12),
                (498, 747, 478, 767, 476, 768, 12),
                (747, 996, 727, 1016, 724, 1016, 12),
                (996, 1248, 976, 1248, 976, 1248, 11),
            ),
        ),
        (
            1250,
            (
                (0, 208, 0, 228, 0, 228, 10),
                (208, 416, 188, 436, 188, 436, 10),
                (416, 624, 396, 644, 396, 644, 10),
                (624, 832, 604, 852, 604, 852, 10),
                (832, 1040, 812, 1060, 812, 1060, 10),
                (1040, 1250, 1020, 1250, 1020, 1250, 10),
            ),
        ),
        (
            1472,
            (
                (0, 245, 0, 265, 0, 266, 11),
                (245, 490, 225, 510, 224, 510, 12),
                (490, 735, 470, 755, 468, 756, 12),
                (735, 980, 715, 1000, 712, 1000, 12),
                (980, 1225, 960, 1245, 960, 1246, 12),
                (1225, 1472, 1205, 1472, 1204, 1472, 11),
            ),
        ),
        (
            2510,
            (
                (0, 313, 0, 333, 0, 334, 14),
                (313, 626, 293, 646, 292, 646, 15),
                (626, 939, 606, 959, 604, 960, 15),
                (939, 1252, 919, 1272, 916, 1272, 15),
                (1252, 1565, 1232, 1585, 1232, 1586, 15),
                (1565, 1878, 1545, 1898, 1544, 1898, 15),
                (1878, 2191, 1858, 2211, 1856, 2212, 15),
                (2191, 2510, 2171, 2510, 2168, 2510, 14),
            ),
        ),
    ),
)
def test_vertical_schedule_preserves_requests_owners_and_phase(height, expected):
    bands = scanner_mosaic_stream._vertical_bands(height)
    actual = tuple(
        (
            band.owner_start,
            band.owner_stop,
            band.request_start,
            band.request_stop,
            band.process_start,
            band.process_stop,
            band.rows_per_correction_call,
        )
        for band in bands
    )
    assert actual == expected
    assert [band.owner_start for band in bands] == [
        0, *(band.owner_stop for band in bands[:-1])
    ]
    assert bands[-1].owner_stop == height
    assert all(band.process_start % 4 == 0 for band in bands)
    assert all(not band.process_stop & 1 for band in bands)


def test_vertical_schedule_formula_remains_restricted_to_proven_heights():
    with pytest.raises(UnsupportedFFF, match="no exact streaming schedule"):
        scanner_mosaic_stream._vertical_bands(1251)


def test_bounded_iterator_preserves_odd_request_phase_and_correction(monkeypatch):
    width = height = 1026
    geometry = (width, height, 0, 0, 0, 0)
    fff = SimpleNamespace(
        mosaic_u16=np.zeros((1, 1), np.uint16),
        settings={
            "ImageCorrection": {
                "FilmCurve": 2,
                "Gamma": 2.2,
                "FilmType": 1,
            },
        },
    )
    rebuild_calls = []
    render_widths = []
    correction_calls = []

    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render,
        "validate_supported",
        lambda value: geometry,
    )

    def rebuild(full, selected_geometry, **kwargs):
        assert selected_geometry == geometry
        start = kwargs["active_y"]
        band_height = kwargs["active_height"]
        rebuild_calls.append((start, band_height))
        y = np.clip(
            np.arange(start - 16, start + band_height + 16), 0, height - 1,
        )
        x = np.clip(np.arange(-16, width + 16), 0, width - 1)
        return (y[:, None] * 31 + x[None, :]).astype(np.uint16)

    def render(descriptor, exposure):
        assert exposure == 1.0
        render_widths.append(descriptor.shape[1])
        core = descriptor[16:-16, 16:-16]
        return np.stack((core, core + 4, core + 8), axis=2).astype(np.uint16)

    def correct(source, film_curve, *, rows_per_call):
        correction_calls.append(
            (source.shape[0], rows_per_call, int(source[0, 0, 0]))
        )
        assert film_curve == 2
        return (source + 12).astype(np.uint16)

    monkeypatch.setattr(scanner_mosaic_stream.scanner_render, "rebuild_native_descriptor", rebuild)
    monkeypatch.setattr(scanner_mosaic_stream.scanner_render, "ap_filter", lambda value: value)
    monkeypatch.setattr(scanner_mosaic_stream.scanner_render, "_render_descriptor_rgb16", render)
    monkeypatch.setattr(scanner_mosaic_stream.scanner_render, "correct_rgb16", correct)
    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render,
        "rgb8_tail",
        lambda source, gamma, film_type: (source >> 8).astype(np.uint8),
    )

    pairs = list(scanner_mosaic_stream.iter_x5_rgb14_and_rgb8(fff))
    x5 = np.concatenate([pair[0] for pair in pairs])
    rgb8 = np.concatenate([pair[1] for pair in pairs])

    y, x = np.indices((height, width), dtype=np.uint16)
    base = y * 31 + x
    corrected = np.stack((base + 12, base + 16, base + 20), axis=2)
    assert np.array_equal(x5, corrected >> 2)
    assert np.array_equal(rgb8, (corrected >> 8).astype(np.uint8))
    assert [pair[0].shape[0] for pair in pairs] == [205, 205, 205, 205, 206]
    assert rebuild_calls == [
        (0, 226), (184, 246), (388, 248), (592, 248), (800, 226),
    ]
    assert render_widths == [512, 512, 98] * 5
    assert correction_calls == [
        (225, 9, 0),
        (245, 10, 185 * 31),
        (245, 10, 390 * 31),
        (245, 10, 595 * 31),
        (226, 10, 800 * 31),
    ]


def test_width2048_five_tile_seams_and_tail_preserve_eight_band_owners(
    monkeypatch,
):
    width, height = 2048, 2510
    geometry = (2056, 2518, 4, 4, 4, 4)
    context = scanner_mosaic_stream._StreamContext(
        geometry=geometry,
        width=width,
        height=height,
        film_curve=2,
        exposure=1.0,
    )
    fff = SimpleNamespace(mosaic_u16=np.zeros((1, 1), np.uint16))
    rebuild_calls = []
    render_calls = []
    correction_calls = []
    current_process_start = []

    def rebuild(full, selected_geometry, **kwargs):
        assert full is fff.mosaic_u16
        assert selected_geometry == geometry
        assert kwargs["active_width"] == width
        start = kwargs["active_y"]
        band_height = kwargs["active_height"]
        rebuild_calls.append((start, band_height))
        current_process_start[:] = [start]
        columns = np.arange(-16, width + 16, dtype=np.int32)
        return np.broadcast_to(columns, (band_height + 32, width + 32))

    def render(descriptor, exposure):
        assert exposure == 1.0
        assert len(current_process_start) == 1
        tile_start = int(descriptor[16, 16])
        core_x = np.asarray(descriptor[16:-16, 16:-16], dtype=np.uint16)
        process_height, owned_width = core_x.shape
        global_y = np.broadcast_to(
            np.arange(
                current_process_start[0],
                current_process_start[0] + process_height,
                dtype=np.uint16,
            )[:, None],
            core_x.shape,
        )
        tile_owner = np.full(core_x.shape, tile_start, dtype=np.uint16)
        render_calls.append((tile_start, descriptor.shape[1], owned_width))
        return np.stack((core_x, global_y, tile_owner), axis=2)

    def correct(source, film_curve, *, rows_per_call):
        assert film_curve == 2
        correction_calls.append((
            source.shape[0], rows_per_call,
            int(source[0, 0, 1]), int(source[-1, 0, 1]),
        ))
        return source

    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render,
        "rebuild_native_descriptor",
        rebuild,
    )
    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render, "ap_filter", lambda value: value,
    )
    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render,
        "_render_descriptor_rgb16",
        render,
    )
    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render, "correct_rgb16", correct,
    )

    bands = scanner_mosaic_stream._vertical_bands(height)
    output = np.concatenate(
        list(scanner_mosaic_stream._iter_corrected_rgb16(fff, context))
    )
    tile_plan = [
        (0, 512, 480),
        (480, 512, 480),
        (960, 512, 480),
        (1440, 512, 480),
        (1920, 160, 128),
    ]

    assert len(bands) == 8
    assert [band.owner_stop - band.owner_start for band in bands] == [
        313, 313, 313, 313, 313, 313, 313, 319,
    ]
    assert rebuild_calls == [
        (band.process_start, band.process_stop - band.process_start)
        for band in bands
    ]
    assert render_calls == tile_plan * len(bands)
    assert correction_calls == [
        (
            band.request_stop - band.request_start,
            band.rows_per_correction_call,
            band.request_start,
            band.request_stop - 1,
        )
        for band in bands
    ]
    assert output.shape == (height, width, 3)
    assert np.array_equal(
        output[:, :, 0],
        np.broadcast_to(np.arange(width, dtype=np.uint16), (height, width)),
    )
    assert np.array_equal(
        output[:, :, 1],
        np.broadcast_to(
            np.arange(height, dtype=np.uint16)[:, None],
            (height, width),
        ),
    )

    owners = np.empty(width, dtype=np.uint16)
    for start, _input_width, owned_width in tile_plan:
        owners[start:start + owned_width] = start
    assert np.array_equal(
        output[:, :, 2],
        np.broadcast_to(owners, (height, width)),
    )
    for seam in (480, 960, 1440, 1920):
        assert output[0, seam - 1:seam + 1, 2].tolist() == [seam - 480, seam]
        assert output[0, seam - 16:seam + 16, 0].tolist() == list(
            range(seam - 16, seam + 16)
        )
    assert np.all(output[:, 1920:2048, 2] == 1920)
    assert output[0, 1920:2048, 0].tolist() == list(range(1920, 2048))


def test_stream_rejects_geometry_without_frozen_schedule(monkeypatch):
    fff = SimpleNamespace(
        settings={
            "ImageCorrection": {
                "FilmCurve": 2,
                "Gamma": 2.2,
                "FilmType": 1,
            },
        },
    )
    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render,
        "validate_supported",
        lambda value: (320, 240, 0, 0, 0, 0),
    )
    with pytest.raises(UnsupportedFFF, match="no exact bounded-memory"):
        next(scanner_mosaic_stream.iter_x5_rgb14(fff))


def test_array_api_delegates_large_cells_to_bounded_iterators(monkeypatch):
    fff = object()
    geometry = (1034, 1034, 4, 4, 4, 4)
    x5_bands = (
        np.full((2, 3, 3), 1234, np.uint16),
        np.full((1, 3, 3), 5678, np.uint16),
    )
    rgb8_bands = (
        np.full((1, 3, 3), 12, np.uint8),
        np.full((2, 3, 3), 34, np.uint8),
    )
    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render,
        "validate_supported",
        lambda value: geometry,
    )
    monkeypatch.setattr(
        scanner_mosaic_stream,
        "iter_x5_rgb14",
        lambda value: iter(x5_bands),
    )
    monkeypatch.setattr(
        scanner_mosaic_stream,
        "iter_rgb8",
        lambda value: iter(rgb8_bands),
    )

    x5 = scanner_mosaic_stream.scanner_render.render_x5_rgb14(fff)
    rgb8 = scanner_mosaic_stream.scanner_render.render_rgb8(fff)

    assert np.array_equal(x5, np.concatenate(x5_bands))
    assert np.array_equal(rgb8, np.concatenate(rgb8_bands))


def test_fixed_row_blocks_cross_owner_boundaries():
    source = np.arange(11 * 7 * 3, dtype=np.uint16).reshape(11, 7, 3)
    blocks = list(scanner_mosaic_stream._fixed_row_blocks(
        iter((source[:3], source[3:8], source[8:])),
        shape=source.shape,
        dtype=np.uint16,
        rows_per_block=4,
    ))
    assert [block.shape[0] for block in blocks] == [4, 4, 3]
    assert np.array_equal(np.concatenate(blocks), source)


def test_atomic_tiff_sink_reblocks_owner_bands(tmp_path):
    source = np.arange(11 * 7 * 3, dtype=np.uint16).reshape(11, 7, 3)
    destination = tmp_path / "stream.tif"
    scanner_mosaic_stream._write_tiff(
        destination,
        iter((source[:3], source[3:8], source[8:])),
        shape=source.shape,
        dtype=np.uint16,
        rows_per_block=4,
    )
    assert np.array_equal(tifffile.imread(destination), source)
    assert not list(tmp_path.glob(".stream.tif.*.tmp.tif"))


def test_atomic_tiff_sink_removes_partial_file_on_failure(tmp_path):
    destination = tmp_path / "broken.tif"

    def broken_stream():
        yield np.zeros((4, 7, 3), np.uint8)
        raise RuntimeError("injected stream failure")

    with pytest.raises(RuntimeError, match="injected stream failure"):
        scanner_mosaic_stream._write_tiff(
            destination,
            broken_stream(),
            shape=(8, 7, 3),
            dtype=np.uint8,
            rows_per_block=4,
        )
    assert not destination.exists()
    assert not list(tmp_path.glob(".broken.tif.*.tmp.tif"))


def test_dual_writer_demosaics_once_and_reuses_x5_boundary(tmp_path, monkeypatch):
    context = scanner_mosaic_stream._StreamContext(
        geometry=(7, 11, 0, 0, 0, 0),
        width=7,
        height=11,
        film_curve=2,
        exposure=1.0,
    )
    corrected = (
        np.arange(11 * 7 * 3, dtype=np.uint16).reshape(11, 7, 3) * 4 + 3
    )
    calls = []

    monkeypatch.setattr(
        scanner_mosaic_stream, "_stream_context", lambda fff: context,
    )

    def corrected_bands(fff, selected_context):
        calls.append((fff, selected_context))
        yield corrected[:3]
        yield corrected[3:8]
        yield corrected[8:]

    monkeypatch.setattr(
        scanner_mosaic_stream, "_iter_corrected_rgb16", corrected_bands,
    )
    monkeypatch.setattr(
        scanner_mosaic_stream.scanner_render,
        "rgb8_tail",
        lambda source, gamma, film_type: (source >> 8).astype(np.uint8),
    )
    x5_destination = tmp_path / "x5.tif"
    rgb8_destination = tmp_path / "rgb8.tif"
    sentinel = object()
    scanner_mosaic_stream.write_x5_rgb14_and_rgb8(
        sentinel,
        x5_destination,
        rgb8_destination,
        rows_per_block=4,
    )

    assert calls == [(sentinel, context)]
    x5 = tifffile.imread(x5_destination)
    rgb8 = tifffile.imread(rgb8_destination)
    assert np.array_equal(x5, corrected >> 2)
    assert np.array_equal(rgb8, (((corrected >> 2) << 2) >> 8).astype(np.uint8))


def test_dual_writer_rejects_one_path_for_two_boundaries(tmp_path):
    destination = tmp_path / "same.tif"
    with pytest.raises(ValueError, match="must use different paths"):
        scanner_mosaic_stream.write_x5_rgb14_and_rgb8(
            object(), destination, destination,
        )
