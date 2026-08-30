from types import SimpleNamespace

import numpy as np
import pytest
import tifffile

from flexcolor.input_adapters import (
    _assign_axis_summaries,
    _layout_from_pattern,
    _linear_postprocess_kwargs,
    load_linear_tiff,
)


def test_bayer_layout_identifies_rggb_and_photosite_offsets():
    layout = _layout_from_pattern([[0, 1], [3, 2]], b"RGBG")

    assert layout["positions"] == {
        "r": ((0, 0),),
        "g": ((0, 1), (1, 0)),
        "b": ((1, 1),),
    }
    assert layout["offsets"] == {
        "r": (0.25, 0.25),
        "g": (0.0, 0.0),
        "b": (-0.25, -0.25),
    }


def test_narrowband_raw_decode_never_applies_prophoto_or_white_balance():
    fake_rawpy = SimpleNamespace(
        ColorSpace=SimpleNamespace(raw=object(), ProPhoto=object()),
        DemosaicAlgorithm=SimpleNamespace(AHD=object()),
    )

    kwargs = _linear_postprocess_kwargs(
        fake_rawpy, white_level=15360, black_level=512
    )

    assert kwargs["output_color"] is fake_rawpy.ColorSpace.raw
    assert kwargs["output_color"] is not fake_rawpy.ColorSpace.ProPhoto
    assert kwargs["user_wb"] == [1, 1, 1, 1]
    assert kwargs["use_camera_wb"] is False
    assert kwargs["use_auto_wb"] is False
    assert kwargs["gamma"] == (1, 1)
    assert kwargs["no_auto_bright"] is True
    assert kwargs["user_sat"] == 15360 - 512


def test_rgb_light_assignment_uses_unique_dominant_native_axes():
    summaries = [
        {"path": "green.arw", "dominant_axis": "g", "dominance_ratio": 4.1},
        {"path": "blue.arw", "dominant_axis": "b", "dominance_ratio": 2.3},
        {"path": "red.arw", "dominant_axis": "r", "dominance_ratio": 6.5},
    ]

    assigned = _assign_axis_summaries(summaries, "auto", 1.1)

    assert [assigned[axis]["path"] for axis in "rgb"] == [
        "red.arw", "green.arw", "blue.arw"
    ]


def test_linear_tiff_adapter_preserves_rgb_order_and_linear_values(tmp_path):
    values = np.array(
        [[[0, 32768, 65535], [65535, 16384, 0]]], dtype=np.uint16
    )
    path = tmp_path / "linear.tif"
    tifffile.imwrite(path, values, photometric="rgb", metadata=None)

    loaded = load_linear_tiff(path)

    assert loaded.space == "linear-rgb"
    np.testing.assert_allclose(loaded.pixels, values / 65535.0, rtol=0, atol=1e-7)


def test_linear_tiff_adapter_rejects_ambiguous_rgb8(tmp_path):
    path = tmp_path / "not-proven-linear.tif"
    tifffile.imwrite(path, np.zeros((2, 2, 3), np.uint8), photometric="rgb")

    with pytest.raises(ValueError, match="16-bit or float"):
        load_linear_tiff(path)
