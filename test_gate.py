"""White flat tests use synthetic data. No Sony or scanner files are required."""

from contextlib import nullcontext
from copy import deepcopy
import json
from types import SimpleNamespace

import numpy as np
import pytest

from flexcolor import gate
from flexcolor.inversion import LinearRGB


_H, _W = 340, 500
_RGB = np.array([.29, .72, .42])
_SHAPE = (_H, _W)


def _metadata():
    exif = {
        "LensModel": "Test Macro", "FocalLength": (900, 10),
        "ExposureTime": (1, 30), "FNumber": (80, 10), "ISOSpeedRatings": 100,
        "PixelXDimension": _W, "PixelYDimension": _H,
    }
    tags = {33422: b"\x00\x01\x01\x02", 50719: (8, 10), 50720: (_W, _H),
            29456: (512,) * 4, 50717: 16383}
    raw = SimpleNamespace(photometric=32803, samplesperpixel=1, shape=(_H+20, _W+24),
                          bitspersample=14,
                          tags={key: SimpleNamespace(value=value) for key, value in tags.items()})
    return SimpleNamespace(tags={271: SimpleNamespace(value="SONY"),
                                 272: SimpleNamespace(value="ILCE-7CR"),
                                 34665: SimpleNamespace(value=exif)}, pages=[raw])


@pytest.fixture
def pair(monkeypatch, tmp_path):
    flat = tmp_path / "gate.ARW"
    source = tmp_path / "scene.arw"
    flat.touch()
    source.touch()
    pages = {flat: _metadata(), source: _metadata()}
    monkeypatch.setattr(gate.tifffile, "TiffFile",
                        lambda p: nullcontext(SimpleNamespace(pages=[pages[p]])))

    def unexpected_decode(*args, **kwargs):
        pytest.fail("metadata checks must precede pixel decoding")

    monkeypatch.setattr(gate, "load_raw_linear", unexpected_decode)
    return SimpleNamespace(flat=flat, source=source, pages=pages,
                           run=lambda: gate.load_gate(flat, source, _SHAPE))


@pytest.fixture
def capture(pair, monkeypatch):
    pair.image = np.broadcast_to(_RGB, (_H, _W, 3)).astype(np.float32)
    pair.decoded = []

    def read(path, *, fixed_scale):
        assert fixed_scale
        assert path == pair.flat, "must not decode the negative again"
        pair.decoded.append(path)
        return LinearRGB(pair.image, "camera-native", {"adapter": "rawpy-linear",
                                                       "camera_model": "sony ilce-7cr"})

    monkeypatch.setattr(gate, "load_raw_linear", read)
    return pair


def test_camera_signal_is_preserved_and_report_is_json_safe(capture):
    # Equivalent EXIF fractions must compare exactly.
    capture.pages[capture.flat].tags[34665].value["ExposureTime"] = (2, 60)
    result = capture.run()
    assert capture.decoded == [capture.flat]
    np.testing.assert_allclose(result.center, _RGB)
    flags = json.loads(json.dumps(result.report(), allow_nan=False))
    assert "gate.ARW" not in str(flags)
    assert flags["central_gate_rgb"] == result.center.tolist()
    assert flags["exposure_s"] == 1/30 and flags["iso"] == 100 and flags["f_number"] == 8
    assert flags["tag_white_level"] == 16383
    assert flags["grid_hw"] == [17, 25]
    assert flags["min_over_peak_rgb"] == [1., 1., 1.]
    original = capture.image[10:30, 22:30]
    corrected = result.correct(original, 22, 10)
    np.testing.assert_allclose(corrected, original)
    assert not np.shares_memory(corrected, original)


def test_spatial_illumination_interpolates_before_division_and_crop_alignment(capture):
    # Relative slopes vary by channel. The grid centers are 20 px apart here.
    y = (np.arange(_H)[:, None, None] + .5) / _H - .5
    x = (np.arange(_W)[None, :, None] + .5) / _W - .5
    factor = 1 + x*[.20, -.22, .08] + y*[-.12, .08, .18]
    flat = capture.image
    flat[:] = _RGB * factor
    result = capture.run()
    rng = np.random.default_rng(31)
    scene = flat * rng.uniform(.1, .9, flat.shape)
    copy = scene.copy()
    all_pixels = result.correct(scene, 0, 0)
    np.testing.assert_array_equal(scene, copy)
    # Interpolated field is exact in the interior for a linear gradient.
    np.testing.assert_allclose(all_pixels[10:-10, 10:-10],
                               (scene / factor)[10:-10, 10:-10], atol=1e-7)
    # Outer portions of the field clamp to the last measured tile center.
    for x, y, w, h in [(0, 0, 12, 23), (73, 44, 93, 68), (_W-1, _H-1, 1, 1)]:
        patch = scene[y:y+h, x:x+w]
        np.testing.assert_array_equal(result.correct(patch, x, y), all_pixels[y:y+h, x:x+w])
    assert result.correct(np.ones((1, 1, 3)), 0, 0).max() > 1


@pytest.mark.parametrize("field, mismatch, malformed, label", [
    ("LensModel", "another macro", "----", "lens"),
    ("FocalLength", (80, 1), (0, 1), "focal length"),
    ("FNumber", (56, 10), (0, 10), "aperture"),
    ("ExposureTime", (1, 50), (1, 0), "exposure"),
    ("ISOSpeedRatings", 160, 0, "ISO"),
])
def test_exif_must_be_valid_and_match_before_decode(pair, field, mismatch, malformed, label):
    exif = pair.pages[pair.source].tags[34665].value
    exif[field] = mismatch
    with pytest.raises(ValueError, match=f"differ in {label}"):
        pair.run()
    exif[field] = malformed
    with pytest.raises(ValueError, match="missing lens model|nonpositive EXIF"):
        pair.run()
    del exif[field]
    with pytest.raises(ValueError, match=field):
        pair.run()


@pytest.mark.parametrize("tag, mismatch, invalid, label, error", [
    (50717, 4095, (65535, 510), "white level", "invalid black or white"),
    (29456, (511,) * 4, ((512, 512, 511, 512),), "black level", "invalid black or white"),
    (50719, (8, 8), ((-2, 2),), "crop origin", "inconsistent active dimensions"),
])
def test_raw_levels_and_crop_must_be_valid_and_match(pair, tag, mismatch, invalid, label, error):
    field = pair.pages[pair.flat].pages[0].tags[tag]
    field.value = mismatch
    with pytest.raises(ValueError, match=f"differ in {label}"):
        pair.run()
    for value in invalid:
        field.value = value
        with pytest.raises(ValueError, match=error):
            pair.run()


def test_gate_requires_rggb_data(pair):
    pair.pages[pair.flat].pages[0].tags[33422].value = bytes(4)
    with pytest.raises(ValueError, match="RGGB"):
        pair.run()


def test_active_dimensions_must_fit_the_sensor_and_match_exif(pair):
    pair.pages[pair.flat].pages[0].tags[50720].value = (700, 500)
    with pytest.raises(ValueError, match="inconsistent active dimensions"):
        pair.run()
    pair.pages[pair.flat] = _metadata()
    pair.pages[pair.source].tags[34665].value["PixelYDimension"] = 22
    with pytest.raises(ValueError, match="inconsistent active dimensions"):
        pair.run()


def test_refuse_same_file_wrong_size_model_and_missing_exif(pair):
    with pytest.raises(ValueError, match="separate"):
        gate.load_gate(pair.source, pair.source, _SHAPE)
    with pytest.raises(ValueError, match="dimensions"):
        gate.load_gate(pair.flat, pair.source, (_H-1, _W))
    with pytest.raises(ValueError, match="dimensions"):
        pair.pages[pair.source].pages[0].shape = (_H+20, _W+26)
        pair.run()
    pair.pages[pair.source] = deepcopy(pair.pages[pair.flat])
    pair.pages[pair.source].tags[272].value = "wrong"
    with pytest.raises(ValueError, match="ILCE-7CR"):
        pair.run()
    pair.pages[pair.source] = deepcopy(pair.pages[pair.flat])
    del pair.pages[pair.flat].tags[34665]
    with pytest.raises(ValueError, match="metadata"):
        pair.run()


@pytest.mark.parametrize("bad", [1., 0., float("nan"), float("inf")])
def test_even_a_single_rail_or_invalid_value_is_rejected(capture, bad):
    capture.image[0, 0, 2] = bad
    with pytest.raises(ValueError, match="clipped|non-finite"):
        capture.run()


@pytest.mark.parametrize("mode", ["too dark", "broad white", "shadows", "texture", "step"])
def test_bad_flat_fields(capture, mode):
    pixels = capture.image
    if mode == "too dark":
        pixels *= .1
    elif mode == "broad white":
        pixels[:] = [.04, .08, .78]
    elif mode == "shadows":
        pixels[:20] *= .4
    elif mode == "texture":
        pixels[::2] *= .7
    else:
        pixels[:, :100] *= .75
    with pytest.raises(ValueError, match=mode if mode in ("too dark", "broad white") else "uniform"):
        capture.run()


def test_flux_block_out_of_bounds_rejected(capture):
    result = capture.run()
    for x, y in [(-1, 0), (0, -1), (_W-1, 0), (0, _H-1)]:
        with pytest.raises(ValueError, match="outside"):
            result.correct(np.ones((2, 2, 3)), x, y)
    with pytest.raises(ValueError, match="linear RGB"):
        result.correct(np.ones((4, 5, 3), dtype=np.uint16), 0, 0)


def test_preflight_gate_has_no_negative_and_does_not_write(capture, capsys):
    before = set(capture.flat.parent.iterdir())
    gate.main([str(capture.flat)])
    report = json.loads(capsys.readouterr().out)
    assert report["physical_calibration"] is False
    np.testing.assert_allclose(report["central_gate_rgb"], _RGB)
    np.testing.assert_allclose(report["peak_tile_rgb"], _RGB)
    capture.image[0, 0] = 1
    with pytest.raises(SystemExit):
        gate.main([str(capture.flat)])
    assert "clipped" in capsys.readouterr().err
    assert set(capture.flat.parent.iterdir()) == before
