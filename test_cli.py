import base64
from copy import deepcopy
import gzip
import hashlib
import json
import lzma
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest
import tifffile

from flexcolor import scanner_render
from flexcolor.cli import main
from flexcolor.inversion import map_rgb14_luts
from flexcolor.scanner_direct import _apply_usm_rgb14_rows
from flexcolor.scanner_fff import read_scanner_fff
from flexcolor.scanner_render import c519_lightness_lut, c519_rgb_luts, rgb8_tail
from research.build_c519_variants import read_c519, replace_c519
from test_input_adapters import _dng_profile_tags, write_linear_raw_dng
from test_scanner_fff import build_synthetic_fff


# Native oracle provenance. These source FFFs differ only at byte 286
# (C519 CurrentIx 1 vs 0):
#   5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426
#   da2ff87003fae5017ced006b550304e2e98975b7a00f4ab1a509b8bcd3c75a90
# Decoded native RGB8 hashes are keyed by the selected C519 record below.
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


def test_compare_streams_contiguous_uint16_tiff_as_decoded_rgb8(
    tmp_path, monkeypatch, capsys,
):
    pixels = np.arange(3 * 70 * 11, dtype=np.uint8).reshape(70, 11, 3)
    actual = tmp_path / "actual.tif"
    reference = tmp_path / "reference16.tif"
    tifffile.imwrite(actual, pixels, photometric="rgb", metadata=None)
    tifffile.imwrite(
        reference, pixels.astype(np.uint16) << 8,
        photometric="rgb", metadata=None,
    )
    calls = []
    real_memmap = tifffile.memmap

    def recording_memmap(path):
        calls.append(str(path))
        return real_memmap(path)

    monkeypatch.setattr(tifffile, "memmap", recording_memmap)

    assert main(["compare", str(actual), str(reference)]) == 0
    assert calls == [str(actual), str(reference)]
    assert "differing components: 0/2310" in capsys.readouterr().out


def test_compare_streams_uint16_gray_tiff_as_decoded_rgb8(tmp_path, capsys):
    gray = np.arange(70 * 11, dtype=np.uint16).reshape(70, 11) % 256
    actual = tmp_path / "actual-rgb.tif"
    reference = tmp_path / "reference-gray16.tif"
    tifffile.imwrite(
        actual,
        np.repeat(gray.astype(np.uint8)[..., None], 3, axis=2),
        photometric="rgb",
        metadata=None,
    )
    tifffile.imwrite(
        reference, gray << 8, photometric="minisblack", metadata=None,
    )

    assert main(["compare", str(actual), str(reference)]) == 0
    assert "differing components: 0/2310" in capsys.readouterr().out


def test_invert_linear_tiff_uses_shared_tail_without_false_color_tag(
    tmp_path, capsys,
):
    source = tmp_path / "linear-negative.tif"
    output = tmp_path / "inverted.tif"
    values = np.array(
        [[[0, 16384, 65535], [8192, 32768, 49152]]], dtype=np.uint16,
    )
    tifffile.imwrite(source, values, photometric="rgb", metadata=None)

    assert main([
        "invert", str(source), "-o", str(output),
        "--input-space", "linear-rgb",
        "--film-base", "1", "1", "1",
    ]) == 0

    rgb14 = np.rint(values.astype(np.float32) / 65535.0 * 16383).astype(np.uint16)
    tables = c519_rgb_luts(2.0, 1)
    expected = (tables[np.arange(3), rgb14] >> 6).astype(np.uint8)
    with Image.open(output) as image:
        assert image.mode == "RGB"
        np.testing.assert_array_equal(np.asarray(image), expected)
        assert image.info.get("icc_profile") is None
        assert 34675 not in image.tag_v2  # ICC profile
        assert 40961 not in image.tag_v2  # EXIF ColorSpace
    stdout = capsys.readouterr().out
    assert "input space: linear-rgb" in stdout
    assert "uncalibrated preview: no camera-to-X5 transform" in stdout


def test_invert_base_anchored_x5_preview_is_explicit_and_exact(tmp_path, capsys):
    source = tmp_path / "linear-negative.tif"
    output = tmp_path / "base-anchored-preview.tif"
    values = np.array(
        [[[65535, 65535, 65535], [32768, 16384, 8192]]], dtype=np.uint16,
    )
    tifffile.imwrite(source, values, photometric="rgb", metadata=None)

    assert main([
        "invert", str(source), "-o", str(output),
        "--input-space", "linear-rgb",
        "--film-base", "1", "1", "1",
        "--preview-x5-clear-base", "12000", "8000", "4000",
    ]) == 0

    transmission = values.astype(np.float32) / 65535.0
    endpoint = np.asarray([12000, 8000, 4000])
    rgb14 = np.rint(transmission * endpoint).astype(np.uint16)
    tables = c519_rgb_luts(2.0, 1)
    expected = (tables[np.arange(3), rgb14] >> 6).astype(np.uint8)
    with Image.open(output) as image:
        np.testing.assert_array_equal(np.asarray(image), expected)
    stdout = capsys.readouterr().out
    assert "uncalibrated base-anchored X5 preview RGB8" in stdout
    assert "uncalibrated base-anchored preview: identity density mapping" in stdout
    assert "preview X5 clear base RGB14: [12000.0, 8000.0, 4000.0]" in stdout
    assert "calibrated color still requires paired rank-3 camera/X5 samples" in stdout


def test_invert_base_anchored_x5_preview_fails_closed(tmp_path):
    common = [
        "invert", str(tmp_path / "unused.tif"),
        "-o", str(tmp_path / "unused-output.tif"),
        "--preview-x5-clear-base", "12000", "8000", "4000",
    ]

    with pytest.raises(SystemExit, match="requires --film-base or --base-rect"):
        main(common)
    with pytest.raises(SystemExit, match="cannot be combined with --x5-calibration"):
        main([
            *common, "--film-base", "1", "1", "1",
            "--x5-calibration", str(tmp_path / "unused.json"),
        ])
    with pytest.raises(SystemExit, match="applies only to camera/linear input"):
        main([
            *common, "--film-base", "1", "1", "1",
            "--input-space", "scanner-x5-rgb14",
        ])


@pytest.mark.parametrize(
    "endpoint", (("nan", "1", "1"), ("-1", "1", "1"), ("0", "1", "16384")),
)
def test_invert_base_anchored_x5_preview_rejects_invalid_endpoint(
    tmp_path, endpoint,
):
    with pytest.raises(SystemExit, match=r"three finite values in \[0, 16383\]"):
        main([
            "invert", str(tmp_path / "unused.tif"),
            "-o", str(tmp_path / "unused-output.tif"),
            "--film-base", "1", "1", "1",
            "--preview-x5-clear-base", *endpoint,
        ])


def test_invert_requires_explicit_linear_tiff_space(tmp_path):
    source = tmp_path / "undeclared.tif"
    tifffile.imwrite(
        source, np.zeros((1, 1, 3), dtype=np.uint16),
        photometric="rgb", metadata=None,
    )

    with pytest.raises(SystemExit, match="requires --input-space linear-rgb"):
        main(["invert", str(source), "-o", str(tmp_path / "unused.tif")])


def test_invert_requires_base_or_explicit_uncalibrated_preview(tmp_path, capsys):
    source = tmp_path / "linear-negative.tif"
    output = tmp_path / "inverted.tif"
    tifffile.imwrite(
        source, np.array([[[16384, 32768, 49152]]], dtype=np.uint16),
        photometric="rgb", metadata=None,
    )

    with pytest.raises(SystemExit, match="--uncalibrated-preview"):
        main([
            "invert", str(source), "-o", str(output),
            "--input-space", "linear-rgb",
        ])
    assert not output.exists()

    assert main([
        "invert", str(source), "-o", str(output),
        "--input-space", "linear-rgb", "--uncalibrated-preview",
    ]) == 0
    assert output.exists()
    assert "uncalibrated preview: no camera-to-X5 transform" in capsys.readouterr().out


def test_invert_reports_adapter_value_errors_without_traceback(tmp_path):
    source = tmp_path / "rgb8-is-not-proven-linear.tif"
    tifffile.imwrite(
        source, np.zeros((1, 1, 3), dtype=np.uint8),
        photometric="rgb", metadata=None,
    )

    with pytest.raises(
        SystemExit, match="cannot invert input: linear TIFF must contain 16-bit or float",
    ):
        main([
            "invert", str(source), "-o", str(tmp_path / "unused.tif"),
            "--input-space", "linear-rgb", "--film-base", "1", "1", "1",
        ])


def test_three_file_inversion_requires_explicit_rgb_lights_intent(tmp_path):
    with pytest.raises(SystemExit, match="requires --rgb-lights"):
        main([
            "invert", "red.arw", "green.arw", "blue.arw",
            "-o", str(tmp_path / "unused.tif"),
        ])


def test_invert_dispatches_single_raw_to_rawpy_adapter(tmp_path, monkeypatch):
    from flexcolor import input_adapters, inversion, scanner_render
    from flexcolor.inversion import LinearRGB

    source = LinearRGB(
        np.full((1, 1, 3), 0.5, dtype=np.float32),
        space="camera-native",
        metadata={"adapter": "stub", "icc_profile": None},
    )
    calls = []
    monkeypatch.setattr(
        input_adapters,
        "load_raw_linear",
        lambda path: calls.append(path) or source,
    )
    tables = object()
    monkeypatch.setattr(scanner_render, "c519_rgb_luts", lambda *_args: tables)

    def render(actual, luts, **kwargs):
        assert actual is source
        assert luts is tables
        assert kwargs["film_base"] == [1.0, 1.0, 1.0]
        return np.zeros((1, 1, 3), dtype=np.uint8), np.ones(3)

    monkeypatch.setattr(inversion, "render_linear_rgb8", render)
    output = tmp_path / "single-raw.tif"
    raw = tmp_path / "negative.arw"

    assert main([
        "invert", str(raw), "-o", str(output),
        "--film-base", "1", "1", "1",
    ]) == 0

    assert calls == [raw]
    assert output.exists()


def test_invert_dispatches_rgb_lights_with_default_demosaic(
    tmp_path, monkeypatch,
):
    from flexcolor import input_adapters, inversion, scanner_render
    from flexcolor.inversion import LinearRGB

    source = LinearRGB(
        np.full((1, 1, 3), 0.5, dtype=np.float32),
        space="camera-isolated",
        metadata={"adapter": "stub", "icc_profile": None},
    )
    calls = []

    def load(paths, **kwargs):
        calls.append((paths, kwargs))
        return source

    monkeypatch.setattr(input_adapters, "load_rgb_light_stack", load)
    tables = object()
    monkeypatch.setattr(scanner_render, "c519_rgb_luts", lambda *_args: tables)
    monkeypatch.setattr(
        inversion,
        "render_linear_rgb8",
        lambda actual, luts, **_kwargs: (
            np.zeros((1, 1, 3), dtype=np.uint8), np.ones(3)
        ),
    )
    output = tmp_path / "rgb-lights.tif"
    paths = ["red.arw", "green.arw", "blue.arw"]

    assert main([
        "invert", *paths, "--rgb-lights", "-o", str(output),
        "--film-base", "1", "1", "1",
    ]) == 0

    assert calls == [(paths, {"axis_order": "auto", "method": "demosaic"})]
    assert output.exists()


@pytest.mark.parametrize("gamma", ("0", "1.1", "3.0"))
def test_invert_cli_rejects_unproven_gamma_choice(tmp_path, capsys, gamma):
    with pytest.raises(SystemExit) as error:
        main([
            "invert",
            str(tmp_path / "unused.tif"),
            "-o",
            str(tmp_path / "unused-output.tif"),
            "--gamma",
            gamma,
        ])

    assert error.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_invert_binds_the_explicit_rig_id_to_an_x5_calibration(tmp_path):
    common = [
        "invert", str(tmp_path / "unused.tif"),
        "-o", str(tmp_path / "unused-output.tif"),
        "--film-base", "1", "1", "1",
    ]

    with pytest.raises(SystemExit, match="requires a nonempty --rig-id"):
        main([*common, "--x5-calibration", str(tmp_path / "model.json")])
    with pytest.raises(SystemExit, match="--rig-id requires --x5-calibration"):
        main([*common, "--rig-id", "a7cr-copy-stand-flash-v1"])


def _linear_x5_calibration_document(preprocessing_revision):
    return {
        "schema": "flexcolor-camera-to-x5-density",
        "version": 4,
        "density_matrix": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        "x5_clear_base_rgb14": [12000, 8000, 4000],
        "rig_id": "a7cr-copy-stand-flash-v1",
        "source_space": "linear-rgb",
        "source_adapter": "linear-tiff",
        "camera_model": None,
        "preprocessing_revision": preprocessing_revision,
        "raw_method": None,
    }


def test_invert_requires_upstream_revision_for_calibrated_linear_tiff(tmp_path):
    source = tmp_path / "linear-negative.tif"
    tifffile.imwrite(
        source, np.ones((1, 1, 3), dtype=np.uint16),
        photometric="rgb", metadata=None,
    )

    with pytest.raises(
        SystemExit, match="requires a nonempty --linear-preprocessing-revision",
    ):
        main([
            "invert", str(source), "-o", str(tmp_path / "unused.tif"),
            "--input-space", "linear-rgb", "--film-base", "1", "1", "1",
            "--x5-calibration", str(tmp_path / "unused.json"),
            "--rig-id", "a7cr-copy-stand-flash-v1",
        ])


@pytest.mark.parametrize(
    ("input_name", "input_space"),
    (("negative.arw", None), ("corrected.tif", "scanner-x5-rgb14")),
)
def test_invert_rejects_linear_revision_for_other_input_contracts(
    tmp_path, input_name, input_space,
):
    args = [
        "invert", str(tmp_path / input_name), "-o", str(tmp_path / "unused.tif"),
        "--film-base", "1", "1", "1",
        "--x5-calibration", str(tmp_path / "unused.json"),
        "--rig-id", "a7cr-copy-stand-flash-v1",
        "--linear-preprocessing-revision", "darktable-4.8.1",
    ]
    if input_space is not None:
        args.extend(("--input-space", input_space))

    with pytest.raises(SystemExit, match="applies only to calibrated linear-rgb TIFF/DNG"):
        main(args)


def test_invert_uses_versioned_x5_density_calibration(tmp_path, capsys):
    source = tmp_path / "linear-negative.tif"
    calibration = tmp_path / "camera-to-x5.json"
    output = tmp_path / "inverted.tif"
    values = np.array(
        [[[65535, 65535, 65535], [32768, 16384, 8192]]], dtype=np.uint16,
    )
    tifffile.imwrite(source, values, photometric="rgb", metadata=None)
    calibration.write_text(json.dumps(_linear_x5_calibration_document(
        "linear-tiff-v2/darktable-4.8.1",
    )), encoding="utf-8")

    args = [
        "invert", str(source), "-o", str(output),
        "--input-space", "linear-rgb",
        "--film-base", "1", "1", "1",
        "--x5-calibration", str(calibration),
        "--linear-preprocessing-revision", "darktable-4.8.1",
    ]
    with pytest.raises(SystemExit, match="does not match caller rig ID"):
        main([*args, "--rig-id", "different-flashlight"])
    assert not output.exists()

    mismatched = args.copy()
    mismatched[mismatched.index("darktable-4.8.1")] = "rawtherapee-5.11"
    with pytest.raises(SystemExit, match="does not match input revision"):
        main([*mismatched, "--rig-id", "a7cr-copy-stand-flash-v1"])
    assert not output.exists()

    assert main([*args, "--rig-id", "a7cr-copy-stand-flash-v1"]) == 0

    transmission = values.astype(np.float32) / 65535.0
    base = np.asarray([12000, 8000, 4000], dtype=np.float64)
    rgb14 = np.rint(transmission * base).astype(np.uint16)
    tables = c519_rgb_luts(2.0, 1)
    expected = (tables[np.arange(3), rgb14] >> 6).astype(np.uint8)
    with Image.open(output) as image:
        np.testing.assert_array_equal(np.asarray(image), expected)
    stdout = capsys.readouterr().out
    assert f"X5 calibration: {calibration} (schema version 4)" in stdout
    assert "rig ID: a7cr-copy-stand-flash-v1" in stdout
    assert "uncalibrated preview" not in stdout


def test_invert_rejects_adapter_only_linear_tiff_calibration_revision(tmp_path):
    source = tmp_path / "linear-negative.tif"
    calibration = tmp_path / "old-camera-to-x5.json"
    output = tmp_path / "unused.tif"
    tifffile.imwrite(
        source, np.ones((1, 1, 3), dtype=np.uint16),
        photometric="rgb", metadata=None,
    )
    calibration.write_text(json.dumps(
        _linear_x5_calibration_document("linear-tiff-v2")
    ), encoding="utf-8")

    with pytest.raises(SystemExit, match="does not match input revision"):
        main([
            "invert", str(source), "-o", str(output),
            "--input-space", "linear-rgb", "--film-base", "1", "1", "1",
            "--x5-calibration", str(calibration),
            "--rig-id", "a7cr-copy-stand-flash-v1",
            "--linear-preprocessing-revision", "darktable-4.8.1",
        ])
    assert not output.exists()


def _x5_measurement_document():
    camera_base = np.array([0.8, 0.7, 0.9])
    x5_base = np.array([12000, 10000, 8000])
    transmission = np.array([
        [0.5, 1.0, 1.0],
        [1.0, 0.5, 1.0],
        [1.0, 1.0, 0.5],
        [0.5, 0.5, 0.5],
    ])
    return {
        "schema": "flexcolor-camera-to-x5-measurements",
        "version": 2,
        "camera_linear_rgb": (camera_base * transmission).tolist(),
        "corrected_x5_rgb14": (x5_base * transmission).astype(int).tolist(),
        "camera_film_base_rgb": camera_base.tolist(),
        "x5_clear_base_rgb14": x5_base.tolist(),
        "rig_id": "a7cr-copy-stand-flash-v1",
        "source_space": "camera-native",
        "source_adapter": "rawpy-linear",
        "camera_model": "sony ilce-7cr",
        "preprocessing_revision": "rawpy-linear-v1",
        "raw_method": None,
    }


def test_calibrate_x5_cli_fits_strict_measurements_and_reports_metrics(
    tmp_path, capsys,
):
    measurements = tmp_path / "paired-measurements.json"
    output = tmp_path / "models" / "camera-to-x5.json"
    measurements.write_text(
        json.dumps(_x5_measurement_document()), encoding="utf-8",
    )

    assert main([
        "calibrate-x5", str(measurements), "-o", str(output),
    ]) == 0

    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert set(artifact) == {
        "schema", "version", "density_matrix", "x5_clear_base_rgb14",
        "source_space", "source_adapter", "camera_model",
        "preprocessing_revision", "raw_method", "rig_id",
    }
    assert artifact["schema"] == "flexcolor-camera-to-x5-density"
    assert artifact["version"] == 4
    assert artifact["rig_id"] == "a7cr-copy-stand-flash-v1"
    np.testing.assert_allclose(artifact["density_matrix"], np.eye(3), atol=1e-14)
    assert artifact["x5_clear_base_rgb14"] == [12000, 10000, 8000]
    assert artifact["source_adapter"] == "rawpy-linear"
    stdout = capsys.readouterr().out
    assert "X5 calibration schema version 4" in stdout
    assert "rig ID: a7cr-copy-stand-flash-v1" in stdout
    assert "paired samples: 4" in stdout
    assert "density RMSE:" in stdout
    assert "density max abs error:" in stdout


def test_calibrate_x5_preserves_linear_tiff_composite_revision(tmp_path):
    document = _x5_measurement_document()
    document.update(
        source_space="linear-rgb",
        source_adapter="linear-tiff",
        camera_model=None,
        preprocessing_revision="linear-tiff-v2/darktable-4.8.1",
    )
    measurements = tmp_path / "linear-tiff-measurements.json"
    output = tmp_path / "linear-tiff-calibration.json"
    measurements.write_text(json.dumps(document), encoding="utf-8")

    assert main(["calibrate-x5", str(measurements), "-o", str(output)]) == 0

    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert artifact["version"] == 4
    assert artifact["preprocessing_revision"] == (
        "linear-tiff-v2/darktable-4.8.1"
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda document: document.update(version=1), "version must be 2"),
        (lambda document: document.update(extra=True), r"unknown \['extra'\]"),
        (lambda document: document.pop("source_adapter"),
         r"missing \['source_adapter'\]"),
        (lambda document: document.update(source_adapter=""),
         "source_adapter must be a nonempty string"),
        (lambda document: document.pop("rig_id"), r"missing \['rig_id'\]"),
        (lambda document: document.update(rig_id=""),
         "rig_id must be a nonempty string"),
        (lambda document: document.update(
            corrected_x5_rgb14=document["corrected_x5_rgb14"][:-1],
        ), "paired one-to-one"),
    ],
)
def test_calibrate_x5_cli_rejects_invalid_measurement_documents(
    tmp_path, change, message,
):
    document = _x5_measurement_document()
    change(document)
    measurements = tmp_path / "invalid-measurements.json"
    output = tmp_path / "must-not-exist.json"
    measurements.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(SystemExit, match=message):
        main(["calibrate-x5", str(measurements), "-o", str(output)])

    assert not output.exists()


def test_invert_x5_calibration_rejects_whole_frame_base_fallback(tmp_path):
    source = tmp_path / "linear-negative.tif"
    output = tmp_path / "inverted.tif"
    tifffile.imwrite(
        source, np.full((1, 1, 3), 32768, dtype=np.uint16),
        photometric="rgb", metadata=None,
    )

    with pytest.raises(SystemExit, match="requires --film-base or --base-rect"):
        main([
            "invert", str(source), "-o", str(output),
            "--input-space", "linear-rgb",
            "--x5-calibration", str(tmp_path / "unused.json"),
            "--rig-id", "a7cr-copy-stand-flash-v1",
        ])
    assert not output.exists()


def test_invert_rejects_conflicting_film_base_sources(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        main([
            "invert", str(tmp_path / "unused.tif"),
            "-o", str(tmp_path / "unused-output.tif"),
            "--film-base", "1", "1", "1",
            "--base-rect", "0", "0", "1", "1",
        ])

    assert error.value.code == 2
    assert "not allowed with argument --film-base" in capsys.readouterr().err


def test_invert_declared_corrected_x5_tiff_bypasses_base(tmp_path, capsys):
    source = tmp_path / "corrected-x5.tif"
    output = tmp_path / "inverted.tif"
    values = np.array(
        [[[0, 8192, 16383], [16383, 4096, 2048]]], dtype=np.uint16,
    )
    tifffile.imwrite(source, values, photometric="rgb", metadata=None)

    assert main([
        "invert", str(source), "-o", str(output),
        "--input-space", "scanner-x5-rgb14",
    ]) == 0

    tables = c519_rgb_luts(2.0, 1)
    expected = (tables[np.arange(3), values] >> 6).astype(np.uint8)
    with Image.open(output) as image:
        np.testing.assert_array_equal(np.asarray(image), expected)
    stdout = capsys.readouterr().out
    assert "input space: scanner-x5-rgb14" in stdout
    assert "X5 boundary: already-corrected input" in stdout
    assert "film base:" not in stdout


def test_invert_declared_linear_dng_uses_tiff_adapter(tmp_path, capsys):
    source = tmp_path / "linear-negative.dng"
    output = tmp_path / "inverted.tif"
    values = np.array([[[65535, 32768, 16384]]], dtype=np.uint16)
    tifffile.imwrite(source, values, photometric="rgb", metadata=None)

    assert main([
        "invert", str(source), "-o", str(output),
        "--input-space", "linear-rgb",
        "--film-base", "1", "1", "1",
    ]) == 0

    tables = c519_rgb_luts(2.0, 1)
    rgb14 = np.rint(values.astype(np.float32) / 65535.0 * 16383).astype(np.uint16)
    expected = (tables[np.arange(3), rgb14] >> 6).astype(np.uint8)
    with Image.open(output) as image:
        np.testing.assert_array_equal(np.asarray(image), expected)
    stdout = capsys.readouterr().out
    assert "uncalibrated FlexColor-tail preview RGB8" in stdout


def test_invert_genuine_linearraw_dng_uses_camera_native_adapter(
    tmp_path, capsys,
):
    source = tmp_path / "camera-native.dng"
    output = tmp_path / "inverted.tif"
    write_linear_raw_dng(source)

    assert main([
        "invert", str(source), "-o", str(output),
        "--film-base", "1", "1", "1",
    ]) == 0

    assert output.exists()
    stdout = capsys.readouterr().out
    assert "input space: camera-native" in stdout
    assert "uncalibrated preview: no camera-to-X5 transform" in stdout


def test_invert_does_not_relabel_genuine_dng_as_declared_rgb(tmp_path):
    source = tmp_path / "camera-native.dng"
    write_linear_raw_dng(source)

    with pytest.raises(SystemExit, match="cannot relabel a genuine camera-native DNG"):
        main([
            "invert", str(source), "-o", str(tmp_path / "unused.tif"),
            "--input-space", "linear-rgb", "--film-base", "1", "1", "1",
        ])


def test_invert_does_not_treat_genuine_dng_rgb_preview_as_linear(tmp_path):
    source = tmp_path / "preview-only.dng"
    tifffile.imwrite(
        source,
        np.zeros((2, 2, 3), dtype=np.uint8),
        photometric="rgb",
        subfiletype=1,
        metadata=None,
        extratags=_dng_profile_tags(),
    )

    with pytest.raises(SystemExit, match="RGB preview IFDs are not linear input"):
        main([
            "invert", str(source), "-o", str(tmp_path / "unused.tif"),
            "--input-space", "linear-rgb", "--film-base", "1", "1", "1",
        ])


def test_invert_requires_upstream_revision_for_calibrated_linearraw_dng(
    tmp_path,
):
    source = tmp_path / "camera-native.dng"
    write_linear_raw_dng(source)

    with pytest.raises(
        SystemExit, match="requires a nonempty --linear-preprocessing-revision",
    ):
        main([
            "invert", str(source), "-o", str(tmp_path / "unused.tif"),
            "--film-base", "1", "1", "1",
            "--x5-calibration", str(tmp_path / "unused.json"),
            "--rig-id", "linearraw-rig-v1",
        ])


def _direct_cli_stub():
    return SimpleNamespace(
        has_b4c3_tag=False,
        width=1859,
        height=1400,
        summary=lambda: {
            "path": "direct.fff",
            "width": 1859,
            "height": 1400,
            "pixel_range": (0, 65532),
            "n_ifds": 1,
            "acquisition_ppi": 2000,
            "software": "English v. 4.8.9 (PC)",
            "has_settings": False,
            "has_thumbnail": False,
            "has_legacy_settings": False,
            "has_mosaic": False,
        },
    )


def _streaming_cli_stub():
    return SimpleNamespace(
        has_b4c3_tag=True,
        summary=lambda: {
            "path": "mosaic.fff",
            "width": 1034,
            "height": 1034,
            "pixel_range": (0, 65535),
            "n_ifds": 1,
            "acquisition_ppi": 2000,
            "software": "English v. 4.8.9 (PC)",
            "has_settings": True,
            "n_settings_records": 1,
            "current_ix": 0,
            "film_settings": None,
            "icc_profiles": None,
            "has_thumbnail": False,
            "has_legacy_settings": False,
            "has_mosaic": True,
            "active_mosaic_size": (1026, 1026),
        },
    )


def test_fff_cli_dispatches_non_mosaic_to_direct_adapter(
    tmp_path, monkeypatch, capsys,
):
    from flexcolor import scanner_direct, scanner_fff

    source = _direct_cli_stub()
    called = []
    monkeypatch.setattr(
        scanner_fff, "read_scanner_fff",
        lambda path, load_ifd0_pixels: source,
    )
    def write_rotated(fff, destination):
        called.append((fff, destination))
        return 1400, 1859

    monkeypatch.setattr(scanner_direct, "write_rgb8", write_rotated)
    output = tmp_path / "direct.tif"

    assert main(["fff", "direct.fff", "-o", str(output)]) == 0
    assert called == [(source, str(output))]
    assert f"wrote {output} (1400x1859, exact FlexColor RGB8)" in capsys.readouterr().out


def test_fff_cli_dispatches_direct_x5_export(tmp_path, monkeypatch):
    from flexcolor import scanner_direct, scanner_fff

    source = _direct_cli_stub()
    called = []
    monkeypatch.setattr(
        scanner_fff, "read_scanner_fff",
        lambda path, load_ifd0_pixels: source,
    )
    monkeypatch.setattr(
        scanner_direct, "write_x5_rgb14",
        lambda fff, destination: called.append((fff, destination)),
    )
    output = tmp_path / "direct-x5.tif"

    assert main(["fff", "direct.fff", "--x5-out", str(output)]) == 0
    assert called == [(source, str(output))]


def test_fff_cli_streams_large_mosaic_rgb8(tmp_path, monkeypatch):
    from flexcolor import scanner_fff, scanner_mosaic_stream, scanner_render

    source = _streaming_cli_stub()
    calls = []
    monkeypatch.setattr(
        scanner_fff, "read_scanner_fff",
        lambda path, load_ifd0_pixels: source,
    )
    monkeypatch.setattr(
        scanner_mosaic_stream,
        "write_rgb8",
        lambda fff, destination: calls.append((fff, destination)),
    )
    monkeypatch.setattr(
        scanner_render,
        "render_rgb8",
        lambda fff: pytest.fail("large CLI output assembled a full RGB8 array"),
    )
    output = tmp_path / "streamed.tif"

    assert main(["fff", "mosaic.fff", "-o", str(output)]) == 0
    assert calls == [(source, str(output))]


def test_fff_cli_streams_large_mosaic_x5(tmp_path, monkeypatch):
    from flexcolor import scanner_fff, scanner_mosaic_stream, scanner_render

    source = _streaming_cli_stub()
    calls = []
    monkeypatch.setattr(
        scanner_fff, "read_scanner_fff",
        lambda path, load_ifd0_pixels: source,
    )
    monkeypatch.setattr(
        scanner_mosaic_stream,
        "write_x5_rgb14",
        lambda fff, destination: calls.append((fff, destination)),
    )
    monkeypatch.setattr(
        scanner_render,
        "render_x5_rgb14",
        lambda fff: pytest.fail("large CLI output assembled a full X5 array"),
    )
    output = tmp_path / "streamed-x5.tif"

    assert main(["fff", "mosaic.fff", "--x5-out", str(output)]) == 0
    assert calls == [(source, str(output))]


def test_fff_cli_streams_both_large_outputs_in_one_pass(tmp_path, monkeypatch):
    from flexcolor import scanner_fff, scanner_mosaic_stream

    source = _streaming_cli_stub()
    calls = []
    monkeypatch.setattr(
        scanner_fff, "read_scanner_fff",
        lambda path, load_ifd0_pixels: source,
    )
    monkeypatch.setattr(
        scanner_mosaic_stream,
        "write_x5_rgb14_and_rgb8",
        lambda fff, x5, rgb8: calls.append((fff, x5, rgb8)),
    )
    monkeypatch.setattr(
        scanner_mosaic_stream,
        "write_x5_rgb14",
        lambda *args: pytest.fail("dual output demosaiced X5 separately"),
    )
    monkeypatch.setattr(
        scanner_mosaic_stream,
        "write_rgb8",
        lambda *args: pytest.fail("dual output demosaiced RGB8 separately"),
    )
    x5_output = tmp_path / "streamed-x5.tif"
    rgb8_output = tmp_path / "streamed.tif"

    assert main([
        "fff", "mosaic.fff",
        "--x5-out", str(x5_output),
        "-o", str(rgb8_output),
    ]) == 0
    assert calls == [(source, str(x5_output), str(rgb8_output))]


def test_fff_cli_preserves_direct_adapter_fail_closed(monkeypatch):
    from flexcolor import scanner_direct, scanner_fff

    monkeypatch.setattr(
        scanner_fff, "read_scanner_fff",
        lambda path, load_ifd0_pixels: _direct_cli_stub(),
    )

    def reject(fff, destination):
        raise scanner_fff.UnsupportedFFF(
            "unsupported direct-RGB C519 settings; exact ApplyUSM=true is not recovered"
        )

    monkeypatch.setattr(scanner_direct, "write_rgb8", reject)
    with pytest.raises(SystemExit, match="ApplyUSM=true"):
        main(["fff", "direct.fff", "-o", "unused.tif"])


def test_fff_x5_export_roundtrips_through_shared_inversion_engine(tmp_path):
    import tifffile

    source = tmp_path / "scanner.fff"
    x5_path = tmp_path / "scanner-x5-rgb14.tif"
    exact_path = tmp_path / "scanner-exact.tif"
    alternate_path = tmp_path / "scanner-alternate.png"
    build_synthetic_fff(
        source,
        width=48,
        height=32,
        margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1,
        curve_gamma=(2, 2.2),
    )

    assert main(["fff", str(source), "--x5-out", str(x5_path)]) == 0
    x5 = tifffile.imread(x5_path)
    assert x5.shape == (24, 40, 3)
    assert x5.dtype == np.uint16
    assert hashlib.sha256(
        x5.astype("<u2", copy=False).tobytes()
    ).hexdigest() == (
        "7520d94480b0d1c5efdb6554bb91a6a9ed3647c0a8d37314a286adda0e2f1037"
    )

    assert main([
        "invert", str(x5_path), "--input-space", "scanner-x5-rgb14",
        "--gamma", "2.2", "-o", str(alternate_path),
    ]) == 0
    assert main(["fff", str(source), "-o", str(exact_path)]) == 0
    np.testing.assert_array_equal(
        np.asarray(Image.open(alternate_path).convert("RGB")),
        np.asarray(Image.open(exact_path).convert("RGB")),
    )


def test_exact_render_rejects_unsupported_geometry(tmp_path):
    source = tmp_path / "unsupported.fff"
    build_synthetic_fff(source)
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "--bits", "8", "-o", str(tmp_path / "out.tif")])


@pytest.mark.parametrize("current_ix, curve_gamma, expected_sha256", (
    (0, None, "9f57c1e95128a914af24dd24dbec5b86ef66a7a19ca73d4348a170a1720a543c"),
    (0, (0, 2.2), "9a5c49678ba8a8cfc0c91d5f981bc5a243c824ec9e940665029df6b5b30a5a88"),
    (1, None, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
    (0, (4, 2.2), "9a5c49678ba8a8cfc0c91d5f981bc5a243c824ec9e940665029df6b5b30a5a88"),
    (0, (2, 2.0), "42ee70e83aa034f4b09293c97b9bf5684585e51d7167816af39b1a4e5f463c09"),
    (1, (2, 1.0), "f14d7b85a7631aadf6a07dd913505416ce754ac865006445d4668e0622a74716"),
    (1, (2, 1.8), "d9a7678c6af75647986dfeded2861da428783a98adf8b0997b37becfd134b4a7"),
    (1, (2, 2.1), "d38e38dc4a6405c34ba4b914f599ab8b623c10e948e92c44e6ad4b57feaae46b"),
    (1, (2, 2.4), "6115c82f04025e3a20c200f62039a23ad5d6c60d0c99843d6ca3b651e658e147"),
    (1, (2, 4.0), "bb7e1f00ea9c2bf863c6941f366c4a6d3216b98b70eee0126d95f324a09a2e17"),
))
def test_exact_render_matches_native_oracle(
    tmp_path, current_ix, curve_gamma, expected_sha256,
):
    source = tmp_path / "oracle.fff"
    output = tmp_path / "actual.tif"
    mosaic = _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
    fixture = build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=current_ix, curve_gamma=curve_gamma,
    )
    if current_ix == 0:
        data = bytearray(source.read_bytes())
        offset = fixture["ifd0_strip_offset"]
        data[offset:offset + 48 * 32 * 6] = bytes(48 * 32 * 6)
        source.write_bytes(data)
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == expected_sha256


_C519_USM_DEFAULT = {
    "ApplyUSM": True,
    "USMAmount": 0,
    "USMRadius": 10,
    "USMDarkLimit": 10,
    "USMNoiseLimit": 0,
    "USMColFactor": [100, 100, 100],
}
_C519_USM_ACTIVE_OFF = {**_C519_USM_DEFAULT, "ApplyUSM": False, "USMAmount": 250}
_C519_USM_ACTIVE_ON = {**_C519_USM_DEFAULT, "USMAmount": 250}
_C519_CMYK_DEFAULT = {
    "streamableVersion": 1,
    "VRefNum": 0,
    "ParID": 0,
    "Name": ".dfC:",
    "Path": "",
    "ReadOnly": False,
    "Type": 0,
    "Creator": 0,
}
_C519_CMYK_RESOLVED = {**_C519_CMYK_DEFAULT, "Name": "Hasselblad 330Skel 30K75"}
_C519_GRAY_DEFAULT = {**_C519_CMYK_DEFAULT, "Name": ".dfG:"}
_C519_GRAY_RESOLVED = {**_C519_CMYK_DEFAULT, "Name": "Hasselblad Gray"}


def _build_c519_usm_fixture(path, bundle, *, width=48, height=32):
    build_synthetic_fff(
        path,
        width=width,
        height=height,
        margins=(4, 4, 4, 4),
        mosaic=(
            _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
            if (width, height) == (48, 32)
            else np.arange(width * height, dtype=np.uint16).reshape(height, width)
        ),
        current_ix=1,
        curve_gamma=(2, 2.2),
    )
    data = path.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update(deepcopy(bundle))
    path.write_bytes(replace_c519(data, settings))
    return read_scanner_fff(path, load_ifd0_pixels=False)


# Controlled selected-C519 sources, all with outside-C519 SHA-256
# 63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258:
#   missing  5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426
#   defaults 36391b1d731706bca17dee57f8dc17294ed50c5a38e470046ad3421b20982711
#   off      89dc34ee60fd79f0e8d0cd446dc8624f49baebc2b9603d704120531f7b6b0bbe
#   on       91864ed00d844da42416576650083403cc0d3f2d4b952dedbdc26aa51127a2ea
# Native TIFF SHA-256 is b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e
# for missing/defaults/off, and 6d52b112c60a54f8878a4ee0f10b64cbc39f98969c5e25e17a04773456ee287c
# for on.
@pytest.mark.parametrize(
    ("bundle", "expected_rgb8_sha256"),
    (
        ({}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
        (
            _C519_USM_DEFAULT,
            "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c",
        ),
        (
            _C519_USM_ACTIVE_OFF,
            "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c",
        ),
        (
            _C519_USM_ACTIVE_ON,
            "40443b50354d98819076e72af917af39056308483195b05453db258140655901",
        ),
    ),
    ids=("missing", "explicit-defaults", "active-off", "active-on"),
)
def test_exact_render_matches_native_c519_usm_cells(
    tmp_path, bundle, expected_rgb8_sha256,
):
    source = tmp_path / "usm.fff"
    output = tmp_path / "actual.tif"
    _build_c519_usm_fixture(source, bundle)

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == expected_rgb8_sha256


def test_c519_usm_replay_has_frozen_native_stage_hashes(tmp_path):
    source = tmp_path / "usm-on.fff"
    fff = _build_c519_usm_fixture(source, _C519_USM_ACTIVE_ON)
    x5 = scanner_render.render_x5_rgb14(fff)
    encoded = map_rgb14_luts(x5, c519_rgb_luts(2.2, 1))
    sharpened = _apply_usm_rgb14_rows(
        encoded,
        halo_start=0,
        output_start=0,
        output_rows=24,
        image_height=24,
    )

    assert hashlib.sha256(encoded.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "fc0a5813c184aa4a1e7b46d13b0b8bb2f095d94236d3c6e3a003c1b7f3104ece"
    )
    assert hashlib.sha256(sharpened.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "b7632500023f284e4f213142a1dca5b49c8b0b426f1ff7c89ef35bca0d5932cb"
    )


# Controlled selected-C519 sources retain outside-C519 SHA-256
# 63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258.
# Every native RGB16 TIFF is exactly the frozen missing-field baseline:
# b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e.
@pytest.mark.parametrize(
    "changes",
    (
        {"ApplyDust": True},
        {"ApplyDust": False},
        {"DustLevel": 0},
        {"DustLevel": 50},
        {"DustLevel": 50, "ApplyDust": True},
        {"DustLevel": 50, "ApplyDust": False},
        {"ApplyDust": True, "NoiseFilterBias": 0},
        {"CMYKProfile": _C519_CMYK_DEFAULT},
        {"CMYKProfile": _C519_CMYK_RESOLVED},
        {"GrayProfile": _C519_GRAY_DEFAULT},
        {"GrayProfile": _C519_GRAY_RESOLVED},
    ),
    ids=(
        "apply-dust-true",
        "apply-dust-false",
        "dust-level-zero",
        "dust-level-50",
        "dust-active-on",
        "dust-active-off",
        "dust-noise-filter-bias-zero",
        "cmyk-default",
        "cmyk-resolved",
        "gray-default",
        "gray-resolved",
    ),
)
def test_exact_render_matches_native_c519_dust_and_profile_cells(
    tmp_path, changes,
):
    source = tmp_path / "dust-profile.fff"
    output = tmp_path / "actual.tif"
    _build_c519_usm_fixture(source, changes)

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


@pytest.mark.parametrize(
    "changes",
    (
        {"ApplyDust": 1},
        {"NoiseFilterBias": 0},
        {"ApplyDust": False, "NoiseFilterBias": 0},
        {"ApplyDust": True, "NoiseFilterBias": True},
        {"ApplyDust": True, "NoiseFilterBias": 1},
        {"ApplyDust": True, "DustLevel": 50, "NoiseFilterBias": 0},
        {"DustLevel": True},
        {"DustLevel": 51},
        {"ApplyDust": True, "DustLevel": 0},
        {"CMYKProfile": {**_C519_CMYK_DEFAULT, "Name": "Other CMYK"}},
        {"GrayProfile": {**_C519_GRAY_DEFAULT, "ReadOnly": 0}},
        {"CMYKProfile": _C519_CMYK_DEFAULT, "GrayProfile": _C519_GRAY_DEFAULT},
    ),
)
def test_c519_dust_and_profile_validator_rejects_unproven_spellings(
    tmp_path, changes,
):
    fff = _build_c519_usm_fixture(tmp_path / "unsupported-dust-profile.fff", changes)

    with pytest.raises(scanner_render.UnsupportedFFF, match="C519 ImageCorrection"):
        scanner_render.validate_supported(fff)


def test_exact_render_matches_native_c519_noise_filter_bias_zero_evidence(tmp_path):
    source = tmp_path / "noise-filter-bias-zero.fff"
    evidence = (
        Path(__file__).resolve().parent
        / "research/evidence/c519_noise_filter_bias_zero_v3/dust-true-bias-0.fff.gz"
    )
    source.write_bytes(gzip.decompress(evidence.read_bytes()))

    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "11cd4f5d8a744a942ad6a2c873a64060d5272ec5ee2b7af84630af8b80c30250"
    )
    output = tmp_path / "actual.tif"
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


@pytest.mark.parametrize(
    ("changes", "width", "height"),
    (
        ({"ApplyDust": True}, 50, 34),
        ({"ApplyDust": True, "NoiseFilterBias": 0}, 50, 34),
        ({"DustLevel": 50, "ApplyDust": False, "Gamma": 2.0}, 48, 32),
        ({"CMYKProfile": _C519_CMYK_RESOLVED, "Saturation": 15}, 48, 32),
        ({"GrayProfile": _C519_GRAY_RESOLVED, **_C519_USM_DEFAULT}, 48, 32),
    ),
)
def test_c519_dust_and_profile_spellings_require_plain_40x24_cell(
    tmp_path, changes, width, height,
):
    fff = _build_c519_usm_fixture(
        tmp_path / "unsupported-dust-profile-cell.fff",
        changes,
        width=width,
        height=height,
    )

    with pytest.raises(scanner_render.UnsupportedFFF, match="dust/profile/noise spelling"):
        scanner_render.validate_supported(fff)


@pytest.mark.parametrize(
    "bundle",
    (
        {"ApplyUSM": True},
        {**_C519_USM_ACTIVE_ON, "ApplyUSM": 1},
        {**_C519_USM_ACTIVE_ON, "USMAmount": True},
        {**_C519_USM_ACTIVE_ON, "USMRadius": 10.0},
        {**_C519_USM_ACTIVE_ON, "USMDarkLimit": "10"},
        {**_C519_USM_ACTIVE_ON, "USMNoiseLimit": False},
        {**_C519_USM_ACTIVE_ON, "USMColFactor": [100, 100]},
        {**_C519_USM_ACTIVE_ON, "USMColFactor": [100, True, 100]},
        {**_C519_USM_ACTIVE_ON, "USMAmount": 251},
        {**_C519_USM_ACTIVE_ON, "USMRadius": 11},
        {**_C519_USM_ACTIVE_ON, "USMDarkLimit": 11},
        {**_C519_USM_ACTIVE_ON, "USMNoiseLimit": 1},
        {**_C519_USM_ACTIVE_ON, "USMColFactor": [100, 99, 100]},
    ),
)
def test_c519_usm_validator_rejects_partial_wrong_type_and_other_values(
    tmp_path, bundle,
):
    fff = _build_c519_usm_fixture(tmp_path / "unsupported-usm.fff", bundle)

    with pytest.raises(scanner_render.UnsupportedFFF, match="USM"):
        scanner_render.validate_supported(fff)


def test_c519_usm_validator_requires_list_factor_container(tmp_path):
    fff = _build_c519_usm_fixture(
        tmp_path / "unsupported-usm-factor-type.fff", _C519_USM_ACTIVE_ON,
    )
    fff.settings["ImageCorrection"]["USMColFactor"] = (100, 100, 100)

    with pytest.raises(scanner_render.UnsupportedFFF, match="USM"):
        scanner_render.validate_supported(fff)


@pytest.mark.parametrize(
    ("bundle", "width", "height", "change"),
    (
        (_C519_USM_ACTIVE_ON, 50, 34, {}),
        (_C519_USM_DEFAULT, 50, 34, {}),
        (_C519_USM_ACTIVE_ON, 48, 32, {"Gamma": 2.1}),
        (_C519_USM_ACTIVE_ON, 48, 32, {"Convert": True}),
        (_C519_USM_ACTIVE_ON, 48, 32, {"EndPoints": [25, 25]}),
        (_C519_USM_ACTIVE_OFF, 48, 32, {"EndPoints": [25, 25]}),
    ),
    ids=(
        "active-other-geometry",
        "defaults-other-geometry",
        "other-gamma",
        "other-output",
        "active-combined-field",
        "inactive-combined-field",
    ),
)
def test_c519_usm_validator_restricts_explicit_bundles_to_plain_40x24_baseline(
    tmp_path, bundle, width, height, change,
):
    fff = _build_c519_usm_fixture(
        tmp_path / "unsupported-usm-cell.fff",
        {**bundle, **change},
        width=width,
        height=height,
    )

    with pytest.raises(scanner_render.UnsupportedFFF, match="USM differential"):
        scanner_render.validate_supported(fff)


def test_exact_render_matches_native_film_type_2_tail(tmp_path):
    source = tmp_path / "film-type-2.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]["FilmType"] = 2
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "a083bdc989e085e330288386ee44923b8730ccb46e024c685e726a5869fdbdcd"
    )


def test_exact_render_matches_native_portra_gradations_tail(tmp_path):
    source = tmp_path / "portra-gradations.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["Gradations"] = [
        {"Points": [
            {"X": 0, "Y": 0, "DY": 1},
            {"X": 100, "Y": 45, "DY": 1},
            {"X": 197, "Y": 190, "DY": 1},
            {"X": 255, "Y": 255, "DY": 1},
        ]},
        *({"Points": [
            {"X": 0, "Y": 0, "DY": 1},
            {"X": 255, "Y": 255, "DY": 1},
        ]} for _ in range(6)),
    ]
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "43f90b4987a1ba99d1615799f31040fd2f375bad92079834b0751c89a9718665"
    )

    correction["ApplyCurves"] = False
    source.write_bytes(replace_c519(data, settings))
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )

    correction["ApplyCurves"] = True
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction["ApplyCurves"] = False
    correction["Gradations"][0]["Points"][1]["Y"] = 46
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction["Gradations"][0]["Points"][1]["Y"] = 45
    correction["Convert"] = True
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


def test_exact_render_matches_inert_native_endpoints_cell(tmp_path):
    source = tmp_path / "endpoints.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["EndPoints"] = [25, 25]
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )

    correction["EndPoints"] = [25, 24]
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction.update({"EndPoints": [25, 25], "Convert": True})
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


def test_exact_render_matches_native_genuine_endpoints_one_cell(tmp_path):
    source = tmp_path / "endpoints-one.fff"
    output = tmp_path / "actual.tif"
    evidence = (
        Path(__file__).resolve().parent
        / "research/evidence/c519_endpoints_one_v1/reference.fff.gz"
    )
    source.write_bytes(gzip.decompress(evidence.read_bytes()))
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["EndPoints"] = [1, 1]
    source.write_bytes(replace_c519(data, settings))

    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "6737586ef56cfbe5d330795cefabad8fae0a0043398e2ece96a3fb28682143ad"
    )
    assert main(["fff", str(source), "-o", str(output)]) == 0
    assert hashlib.sha256(
        np.asarray(Image.open(output).convert("RGB")).tobytes()
    ).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )

    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["Saturation"] = 15
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


@pytest.mark.parametrize(("endpoints", "dimensions"), (
    ([1, 2], (48, 32)),
    ([True, 1], (48, 32)),
    ([1, 1.0], (48, 32)),
    ([1], (48, 32)),
    (False, (48, 32)),
    ([1, 1], (50, 34)),
))
def test_exact_render_rejects_unproven_endpoints_one_cells(
    tmp_path, endpoints, dimensions,
):
    source = tmp_path / "endpoints-unproven.fff"
    width, height = dimensions
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["EndPoints"] = endpoints
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(tmp_path / "actual.tif")])


def test_exact_render_matches_native_saturation_15_cell(tmp_path):
    source = tmp_path / "saturation-15.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["Saturation"] = 15
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "498c340346846c3ef8049e620aae3fab468c00f5e532243a4c89dbbe35d67472"
    )

    correction["Saturation"] = 14
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction.update({"Saturation": 15, "Convert": True})
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


@pytest.mark.parametrize(("lightness", "pixel_sha256", "lut_sha256"), (
    (
        8,
        "115d6e176af0557b8bc3f1d86eca79d601ff4e20a5c5ec7675c70a14599f4ec3",
        "19a7f04ad319a205bc62774abf86f910fc6f6f04d7a5d8557aa01dba918c68cd",
    ),
    (
        15,
        "0ea40513f5c38ff5022bd5e85eb45db24f43dc85883fa2417cb729d003fb3735",
        "c55ef08aa7272eb53852674ffc738194b9c1414283ab49458b2badcca83adf09",
    ),
))
def test_exact_render_matches_native_lightness_cell(
    tmp_path, lightness, pixel_sha256, lut_sha256,
):
    source = tmp_path / f"lightness-{lightness}.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["Lightness"] = lightness
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == pixel_sha256
    assert (
        hashlib.sha256(c519_lightness_lut(lightness).astype("<u2").tobytes()).hexdigest()
        == lut_sha256
    )

    correction["Lightness"] = 14
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction.update({"Lightness": lightness, "Saturation": 15})
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


def test_exact_render_matches_native_apply_sliders_true_cells(tmp_path):
    source = tmp_path / "apply-sliders.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["ApplySliders"] = True
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )

    correction["Lightness"] = 15
    source.write_bytes(replace_c519(data, settings))
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "0ea40513f5c38ff5022bd5e85eb45db24f43dc85883fa2417cb729d003fb3735"
    )

    correction["ApplySliders"] = False
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction.update({"ApplySliders": True, "Saturation": 15})
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


@pytest.mark.parametrize(
    "gradation_sliders",
    ([0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]),
    ids=("neutral", "axis0-10", "axis1-10", "axis2-10"),
)
def test_exact_render_matches_native_gradation_slider_metadata_cells(
    tmp_path, gradation_sliders,
):
    source = tmp_path / "gradation-sliders.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update({
        "ApplySliders": True,
        "GradationSliders": gradation_sliders,
    })
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


@pytest.mark.parametrize(
    ("changes", "dimensions"),
    (
        ({"GradationSliders": [0, 0, 0]}, (48, 32)),
        ({"ApplySliders": False, "GradationSliders": [0, 0, 0]}, (48, 32)),
        ({"ApplySliders": True, "GradationSliders": [9, 0, 0]}, (48, 32)),
        ({"ApplySliders": True, "GradationSliders": [0, 0]}, (48, 32)),
        ({"ApplySliders": True, "GradationSliders": [True, 0, 0]}, (48, 32)),
        ({"ApplySliders": True, "GradationSliders": (0, 0, 0)}, (48, 32)),
        ({
            "ApplySliders": True,
            "GradationSliders": [0, 0, 0],
            "Lightness": 15,
        }, (48, 32)),
        ({"ApplySliders": True, "GradationSliders": [0, 0, 0]}, (50, 34)),
    ),
)
def test_exact_render_rejects_unproven_gradation_slider_metadata_cells(
    tmp_path, changes, dimensions,
):
    width, height = dimensions
    source = tmp_path / "unsupported-gradation-sliders.fff"
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    fff.settings["ImageCorrection"].update(changes)

    with pytest.raises(scanner_render.UnsupportedFFF):
        scanner_render.validate_supported(fff)


def test_exact_render_matches_native_threshold_128_metadata_cell(tmp_path):
    source = tmp_path / "threshold-128.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["Threshold"] = 128
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


@pytest.mark.parametrize(
    ("streamable_version", "color_model", "mode"),
    (
        (11, None, 1),
        (None, 0, 1),
        (11, 0, 1),
        (None, 0, 0),
    ),
    ids=("stream-11", "color-model-0", "genuine-pair", "color-model-0-mode-0"),
)
def test_exact_render_matches_native_selected_metadata_cells(
    tmp_path, streamable_version, color_model, mode,
):
    source = tmp_path / "selected-metadata.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["Mode"] = mode
    if streamable_version is not None:
        correction["streamableVersion"] = streamable_version
    if color_model is not None:
        correction["ColorModel"] = color_model
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


@pytest.mark.parametrize(
    (
        "streamable_version",
        "color_model",
        "mode",
        "extra_correction",
        "dimensions",
    ),
    (
        (0, None, 1, {}, (48, 32)),
        (10, None, 1, {}, (48, 32)),
        (12, None, 1, {}, (48, 32)),
        (True, None, 1, {}, (48, 32)),
        (11.0, None, 1, {}, (48, 32)),
        (None, 1, 1, {}, (48, 32)),
        (None, True, 1, {}, (48, 32)),
        (None, 0.0, 1, {}, (48, 32)),
        (11, None, 0, {}, (48, 32)),
        (11, 0, 0, {}, (48, 32)),
        (None, 0, 1, {"Lightness": 15}, (48, 32)),
        (11, None, 1, {}, (50, 34)),
    ),
)
def test_exact_render_rejects_unproven_selected_metadata_cells(
    tmp_path,
    streamable_version,
    color_model,
    mode,
    extra_correction,
    dimensions,
):
    width, height = dimensions
    source = tmp_path / "unsupported-selected-metadata.fff"
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["Mode"] = mode
    correction.update(extra_correction)
    if streamable_version is not None:
        correction["streamableVersion"] = streamable_version
    if color_model is not None:
        correction["ColorModel"] = color_model
    source.write_bytes(replace_c519(data, settings))
    fff = read_scanner_fff(source, load_ifd0_pixels=False)

    with pytest.raises(scanner_render.UnsupportedFFF):
        scanner_render.validate_supported(fff)


@pytest.mark.parametrize(
    ("changes", "expected_rgb8_sha256"),
    (
        ({"EnhancedShadow": False}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
        ({"EnhancedShadow": True}, "ccb60dc0a9bbf6e09127fdc87c010f8fa5c8206687427b4a1afa8beb9e0f81a3"),
        ({"SoftProof": False}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
        ({"SoftProof": True}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
        ({"VignetteAmount": 0}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
        ({"VignetteAmount": 100}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
        ({"VignetteAmount": 200}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
        (
            {"EnhancedShadow": False, "SoftProof": False, "VignetteAmount": 100},
            "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c",
        ),
        ({"Mode": 0, "SoftProof": False}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
        ({"Mode": 0, "SoftProof": True}, "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"),
    ),
    ids=(
        "enhanced-false",
        "enhanced-true",
        "soft-proof-false",
        "soft-proof-true",
        "vignette-0",
        "vignette-100",
        "vignette-200",
        "explicit-defaults",
        "mode0-soft-proof-false",
        "mode0-soft-proof-true",
    ),
)
def test_exact_render_matches_native_selected_default_field_cells(
    tmp_path, changes, expected_rgb8_sha256,
):
    source = tmp_path / "selected-default-fields.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source,
        width=48,
        height=32,
        margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1,
        curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"].update(changes)
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == expected_rgb8_sha256


def test_enhanced_shadow_rgb_lut_matches_native_capture():
    lut = c519_rgb_luts(2.2, 1, enhanced_shadow=True)
    assert hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "0ae192e76ece3c95433b4effd15ee593a3f9f98b859b22bd452a562f974c1cdc"
    )
    assert not lut.flags.writeable


@pytest.mark.parametrize(
    ("changes", "dimensions"),
    (
        ({"EnhancedShadow": 0}, (48, 32)),
        ({"EnhancedShadow": 1}, (48, 32)),
        ({"EnhancedShadow": []}, (48, 32)),
        ({"SoftProof": 0}, (48, 32)),
        ({"SoftProof": 1}, (48, 32)),
        ({"VignetteAmount": True}, (48, 32)),
        ({"VignetteAmount": 100.0}, (48, 32)),
        ({"VignetteAmount": -1}, (48, 32)),
        ({"VignetteAmount": 50}, (48, 32)),
        ({"EnhancedShadow": True, "SoftProof": False}, (48, 32)),
        ({"SoftProof": True, "VignetteAmount": 100}, (48, 32)),
        ({"EnhancedShadow": False, "VignetteAmount": 0}, (48, 32)),
        (
            {"EnhancedShadow": False, "SoftProof": False, "VignetteAmount": 0},
            (48, 32),
        ),
        ({"Mode": 0, "EnhancedShadow": False}, (48, 32)),
        ({"Mode": 0, "VignetteAmount": 100}, (48, 32)),
        ({"SoftProof": True, "Lightness": 15}, (48, 32)),
        ({"SoftProof": True}, (50, 34)),
    ),
)
def test_exact_render_rejects_unproven_selected_default_field_cells(
    tmp_path, changes, dimensions,
):
    width, height = dimensions
    source = tmp_path / "unsupported-selected-default-fields.fff"
    build_synthetic_fff(
        source,
        width=width,
        height=height,
        margins=(4, 4, 4, 4),
        current_ix=1,
        curve_gamma=(2, 2.2),
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    fff.settings["ImageCorrection"].update(changes)

    with pytest.raises(scanner_render.UnsupportedFFF):
        scanner_render.validate_supported(fff)


@pytest.mark.parametrize(
    ("changes", "dimensions"),
    (
        ({"Threshold": 0}, (48, 32)),
        ({"Threshold": 65535}, (48, 32)),
        ({"Threshold": True}, (48, 32)),
        ({"Threshold": 128.0}, (48, 32)),
        ({"Threshold": 128, "Lightness": 15}, (48, 32)),
        ({"Threshold": 128, "Mode": 0}, (48, 32)),
        ({"Threshold": 128}, (50, 34)),
    ),
)
def test_exact_render_rejects_unproven_threshold_metadata_cells(
    tmp_path, changes, dimensions,
):
    width, height = dimensions
    source = tmp_path / "unsupported-threshold.fff"
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    fff.settings["ImageCorrection"].update(changes)

    with pytest.raises(scanner_render.UnsupportedFFF):
        scanner_render.validate_supported(fff)


@pytest.mark.parametrize((
    "field", "value", "source_sha256", "wrong_order_count",
    "expected_rgb8_sha256", "expected_lut_sha256",
), (
    (
        "Contrast", 10,
        "8386c1c122cab78b68fe09b0c504cccb4ed3e01414a0b7edbf8301162407fc95", 43694,
        "7bf42638bd150fc62392140f5be089f23f576350ae3c774d8eec8042a260e7f9",
        "155ea74b0399d5b7c5d29d821105223765ff7a94b9be12379ec5c54202099b3b",
    ),
    (
        "Contrast", 20,
        "e83fb8affdf35dcb6167bc56456b1d9298abdf70ddb83e1f5a42ef892095914d", 43998,
        "478e82a0c1eefed5cb7e55037098db34ba6e4c9c431559639ed721a7a3727019",
        "f0405fefca151a05e9499e52cb44deb9565c0278dd57e9cfaa6cfb2230d6f8b1",
    ),
    (
        "Brightness", 10,
        "56ea6f180eb998826bb11ce3ed62ace822f2485a324fdd803fc40218997ec1ef", 44802,
        "22c427418e70a631598db36eb6125f8e1eeb06bde3096fc35cfd521ced0c7ad6",
        "33e15926d9d30e462d2f8c72e0d391f47210b4c23945d384ed89579cb1716ca2",
    ),
    (
        "Brightness", 20,
        "dedcee5ffa8d566bd02134311ffde6c3e6c32b893ce04c34e2a63158037b4cc2", 44802,
        "6fa7c63b927782e1001e8dafbef08ab052a1663c117620fe58fab9f83181c709",
        "7069b34fbbe4b2757f2ff55d9ab8e8741e0bb4b0bf04c5097cc21a552c6bd13d",
    ),
), ids=("contrast-10", "contrast-20", "brightness-10", "brightness-20"))
@pytest.mark.parametrize("layout", ["original", "synthetic"])
def test_exact_render_matches_native_contrast_brightness_cells(
    tmp_path, layout, field, value, source_sha256, wrong_order_count,
    expected_rgb8_sha256, expected_lut_sha256,
):
    source = tmp_path / f"{field.lower()}-{value}.fff"
    output = tmp_path / "actual.tif"
    if layout == "original":
        # The current synthetic TIFF has the same settings and mosaic but
        # different strip and directory offsets from the preserved original.
        data = gzip.decompress((Path(__file__).parent / "research/evidence/"
                                "c519_endpoints_one_v1/reference.fff.gz").read_bytes())
    else:
        build_synthetic_fff(
            source, width=48, height=32, margins=(4, 4, 4, 4),
            mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
            current_ix=1, curve_gamma=(2, 2.2),
        )
        data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction[field] = value
    source.write_bytes(replace_c519(data, settings))

    if layout == "original":
        assert hashlib.sha256(source.read_bytes()).hexdigest() == source_sha256
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == expected_rgb8_sha256
    controls = {field.lower(): value}
    lut = c519_rgb_luts(gamma=2.2, **controls)
    assert not lut.flags.writeable
    assert hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest() == (
        expected_lut_sha256
    )

    slider = scanner_render._isolated_slider_lut(
        correction.get("Contrast", 0), correction.get("Brightness", 0),
    )
    x = np.arange(16384, dtype=np.float64)
    if field == "Contrast":
        delta = ((x - 8192) * (value / 50 * 2) * np.minimum(x, 16384 - x)) / 16384
    else:
        delta = (value / 50) * np.minimum(x, 8192)
    # Full input domain against the prior piecewise expression. Captures
    # independently pin all three completed tables and the entire image.
    np.testing.assert_array_equal(slider, np.clip(np.trunc(x + delta), 0, 16383))
    before_inversion = c519_rgb_luts(gamma=2.2)[:, slider]
    assert np.count_nonzero(before_inversion != lut) == wrong_order_count

    # A previous integer lookup must never admit a float via the cache.
    with pytest.raises(ValueError, match="Contrast/Brightness"):
        c519_rgb_luts(gamma=2.2, **{field.lower(): float(value)})

    correction[field] = value + 1
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction.update({field: value, "Saturation": 15})
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


def test_exact_render_matches_native_zero_contrast_brightness_cell(tmp_path):
    source = tmp_path / "zero-contrast-brightness.fff"
    output = tmp_path / "actual.tif"
    evidence = (
        Path(__file__).resolve().parent
        / "research/evidence/c519_contrast_zero_brightness_zero_v1/reference.fff.gz"
    )
    source.write_bytes(gzip.decompress(evidence.read_bytes()))
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update({"Contrast": 0, "Brightness": 0})
    source.write_bytes(replace_c519(data, settings))

    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "27e7ce16115e8f6b66f9996baa3641df5b683529cc8a0c4e1d7b0416ea04f1fe"
    )
    assert main(["fff", str(source), "-o", str(output)]) == 0
    assert hashlib.sha256(
        np.asarray(Image.open(output).convert("RGB")).tobytes()
    ).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


@pytest.mark.parametrize(("changes", "dimensions"), (
    ({"Contrast": 10, "Brightness": 10}, (48, 32)),
    ({"Contrast": 0}, (48, 32)),
    ({"Brightness": 0}, (48, 32)),
    ({"Contrast": 0, "Brightness": False}, (48, 32)),
    ({"Contrast": 0, "Brightness": 0}, (50, 34)),
))
def test_exact_render_rejects_unproven_combined_contrast_and_brightness(
    tmp_path, changes, dimensions,
):
    source = tmp_path / "contrast-brightness.fff"
    width, height = dimensions
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update(changes)
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(tmp_path / "actual.tif")])


def test_exact_render_matches_native_color_corr_red_100_cell(tmp_path):
    source = tmp_path / "color-corr-red-100.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["ColorCorr"] = [100] + [0] * 35
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "5d14e23a609e64c65fda70d694be53ffa5f3403c5ad120d30cb312cc31d5e619"
    )

    correction["ApplyCC"] = False
    source.write_bytes(replace_c519(data, settings))
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )

    correction["ApplyCC"] = True
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction["ApplyCC"] = False
    correction["ColorCorr"][0] = 99
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction["ColorCorr"][0] = 100
    correction["Saturation"] = 15
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


def test_exact_render_matches_native_histogram_exposure_cell(tmp_path):
    source = tmp_path / "histogram-exposure.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update({
        "Shadow": [256, 256, 3328, 6784],
        "Gray": [128, 131, 142, 130],
        "Highlight": [15040, 11456, 14144, 15040],
    })
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "f152e9020af645483777821c1e8f812deceeaec43af5cea173cd7bac1a44f49c"
    )

    correction["ApplyHistogram"] = False
    source.write_bytes(replace_c519(data, settings))
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "42ee70e83aa034f4b09293c97b9bf5684585e51d7167816af39b1a4e5f463c09"
    )

    correction["Gamma"] = 2.1
    source.write_bytes(replace_c519(data, settings))
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "42ee70e83aa034f4b09293c97b9bf5684585e51d7167816af39b1a4e5f463c09"
    )

    correction["Gamma"] = 2.2
    points = tuple(correction.pop(key) for key in ("Shadow", "Gray", "Highlight"))
    source.write_bytes(replace_c519(data, settings))
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "42ee70e83aa034f4b09293c97b9bf5684585e51d7167816af39b1a4e5f463c09"
    )

    correction["Gamma"] = 2.1
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction["Gamma"] = 2.2
    for key, value in zip(("Shadow", "Gray", "Highlight"), points):
        correction[key] = value
    correction["ApplyHistogram"] = True
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction["ApplyHistogram"] = False
    correction["Gray"][0] = 127
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])

    correction["Gray"][0] = 128
    correction["Saturation"] = 15
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


@pytest.mark.parametrize(
    ("remove_cast_shadow", "remove_cast_highlight"),
    ((False, False), (False, True), (True, False), (True, True)),
)
def test_exact_render_matches_native_remove_cast_metadata_cells(
    tmp_path, remove_cast_shadow, remove_cast_highlight,
):
    source = tmp_path / "remove-cast.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update({
        "Shadow": [256, 256, 3328, 6784],
        "Gray": [128, 131, 142, 130],
        "Highlight": [15040, 11456, 14144, 15040],
        "RemoveCastShadow": remove_cast_shadow,
        "RemoveCastHighlight": remove_cast_highlight,
    })
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "f152e9020af645483777821c1e8f812deceeaec43af5cea173cd7bac1a44f49c"
    )


@pytest.mark.parametrize(
    ("changes", "dimensions"),
    (
        ({"RemoveCastShadow": True}, (48, 32)),
        ({"RemoveCastHighlight": True}, (48, 32)),
        ({"RemoveCastShadow": 1, "RemoveCastHighlight": True}, (48, 32)),
        ({"RemoveCastShadow": False, "RemoveCastHighlight": None}, (48, 32)),
        ({
            "RemoveCastShadow": True,
            "RemoveCastHighlight": True,
            "Shadow": [0, 0, 0, 0],
            "Gray": [128, 128, 128, 128],
            "Highlight": [16383, 16383, 16383, 16383],
        }, (48, 32)),
        ({
            "RemoveCastShadow": True,
            "RemoveCastHighlight": True,
            "ApplyHistogram": False,
        }, (48, 32)),
        ({
            "RemoveCastShadow": True,
            "RemoveCastHighlight": True,
            "Saturation": 15,
        }, (48, 32)),
        ({
            "RemoveCastShadow": True,
            "RemoveCastHighlight": True,
        }, (50, 34)),
    ),
)
def test_exact_render_rejects_unproven_remove_cast_metadata_cells(
    tmp_path, changes, dimensions,
):
    width, height = dimensions
    source = tmp_path / "unsupported-remove-cast.fff"
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    correction = fff.settings["ImageCorrection"]
    correction.update({
        "Shadow": [256, 256, 3328, 6784],
        "Gray": [128, 131, 142, 130],
        "Highlight": [15040, 11456, 14144, 15040],
    })
    correction.update(changes)

    with pytest.raises(scanner_render.UnsupportedFFF):
        scanner_render.validate_supported(fff)


@pytest.mark.parametrize(("name", "gamma", "histogram", "expected_sha256"), (
    (
        "identity", 2.2,
        ((0, 0, 0, 0), (128, 128, 128, 128), (16383, 16383, 16383, 16383)),
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c",
    ),
    (
        "gray", 2.2,
        ((0, 0, 0, 0), (128, 110, 140, 200), (16383, 16383, 16383, 16383)),
        "1a79dc14be3758129daf25a0e99050421b28908a9aa74a33f6fb07e95e370c34",
    ),
    (
        "highshadow", 2.2,
        ((0, 1000, 2500, 5000), (128, 128, 128, 128),
         (16383, 12000, 14500, 15500)),
        "3212d7864deaef193932fbfd7ce650f9759d0b3464d064dbc7728b2a9e42b888",
    ),
    (
        "combo-gamma-1.8", 1.8,
        ((0, 512, 4096, 7168), (128, 96, 144, 192),
         (16383, 11000, 14000, 16000)),
        "513c9647570d4b9de3bb8ef22889b7c9ea506a4008fb23fa5c8f56bb5b7f823e",
    ),
))
def test_exact_render_matches_native_controlled_histogram_cells(
    tmp_path, name, gamma, histogram, expected_sha256,
):
    source = tmp_path / f"histogram-{name}.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, gamma),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    for key, points in zip(("Shadow", "Gray", "Highlight"), histogram):
        correction[key] = list(points)
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == expected_sha256

    correction["ApplyHistogram"] = False
    source.write_bytes(replace_c519(data, settings))
    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(output)])


# Native AutoLevels-off oracle source SHA-256 values, each made from source
# 5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426
# by adding only the named key to selected C519 record 1:
#   AutoShadow=0:    7c66d2f3cccc84559abd0506d4f7bfab379a6c62a61fb11c862f761fdc89e361
#   AutoShadow=25:   1660d7bee2ea43b76899e18b22f869ee4bffad32f9daeebcf1081c2251d91985
#   AutoHighlight=0: ffb60d80d065bc8f52ccebb6ff4a870b1575716c0c79b8094a80bc2670763d57
#   AutoHighlight=25: 848b36933878dff25099cb0e05bbac23f687437ff606bac9a42b4b9639504297
# All four yielded the baseline 9f590679... RGB-LUT capture and b58cf806...
# native TIFF byte hash.
@pytest.mark.parametrize(("field", "value"), (
    ("AutoShadow", 0),
    ("AutoShadow", 25),
    ("AutoHighlight", 0),
    ("AutoHighlight", 25),
))
def test_exact_render_accepts_native_auto_levels_off_inert_spelling(
    tmp_path, field, value,
):
    source = tmp_path / f"{field}-{value}.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    original_settings = read_c519(data)
    settings = deepcopy(original_settings)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction[field] = value
    source.write_bytes(replace_c519(data, settings))
    expected_settings = deepcopy(original_settings)
    expected_settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"][
        field
    ] = value
    assert read_c519(source.read_bytes()) == expected_settings

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


@pytest.mark.parametrize(("changes", "dimensions"), (
    ({"AutoShadow": True}, (48, 32)),
    ({"AutoShadow": -2}, (48, 32)),
    ({"AutoShadow": 24}, (48, 32)),
    ({"AutoHighlight": True}, (48, 32)),
    ({"AutoHighlight": -2}, (48, 32)),
    ({"AutoHighlight": 24}, (48, 32)),
    ({"AutoShadow": 0, "AutoHighlight": 0}, (48, 32)),
    ({"AutoShadow": 25, "Gamma": 2.1}, (48, 32)),
    ({"AutoHighlight": 25, "Convert": True}, (48, 32)),
    ({"AutoShadow": 25, "Contrast": 10}, (48, 32)),
    ({
        "AutoHighlight": 25,
        "Shadow": [0, 0, 0, 0],
        "Gray": [128, 128, 128, 128],
        "Highlight": [16383, 16383, 16383, 16383],
    }, (48, 32)),
    ({"AutoShadow": 25}, (50, 34)),
))
def test_exact_render_rejects_unproven_auto_levels_cells(
    tmp_path, changes, dimensions,
):
    width, height = dimensions
    source = tmp_path / "unsupported-auto-levels.fff"
    mosaic = (
        _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
        if dimensions == (48, 32)
        else np.arange(width * height, dtype=np.uint16).reshape(height, width)
    )
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        mosaic=mosaic, current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update(changes)
    source.write_bytes(replace_c519(data, settings))

    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(tmp_path / "actual.tif")])


# Native source provenance, each made from baseline source
# 5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426
# by adding only DotColor to selected C519 record 1:
#   [0]*7+[255]*7:   f8a3937b50b3c3a94af323459b8d6d760d165f173e4a24edf979762f8a1d9e6d
#   [25]*7+[230]*7: 859f44ef4832b72670f867befdbf0ea16eea14728c1fbc05abc37c6d52e7061d
# Native LUT/TIFF/RGB8 hashes respectively were baseline 9f590679... /
# b58cf806... / 200850a8... for explicit defaults and 9dcdf2d5... /
# 82a21048... / e5241758... for the active differential.
@pytest.mark.parametrize(("dot_color", "lut_sha256", "rgb8_sha256"), (
    (
        [0] * 7 + [255] * 7,
        "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743",
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c",
    ),
    (
        [25] * 7 + [230] * 7,
        "9dcdf2d5b0881d3a649e7c30942091a0c35bb3887ff43808671f70d64660250e",
        "e5241758e2e65d5b482611e1e95196ad30be329fbe4e97a5367032608f044a49",
    ),
))
def test_exact_render_matches_native_dot_color_cells(
    tmp_path, dot_color, lut_sha256, rgb8_sha256,
):
    source = tmp_path / "dot-color.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    original_settings = read_c519(data)
    settings = deepcopy(original_settings)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["DotColor"] = dot_color
    source.write_bytes(replace_c519(data, settings))
    expected_settings = deepcopy(original_settings)
    expected_settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"][
        "DotColor"
    ] = dot_color
    assert read_c519(source.read_bytes()) == expected_settings

    tables = c519_rgb_luts(
        gamma=2.2, film_type=1, dot_color=tuple(dot_color),
    )
    assert hashlib.sha256(
        tables.astype("<u2", copy=False).tobytes()
    ).hexdigest() == lut_sha256
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == rgb8_sha256


@pytest.mark.parametrize(("changes", "dimensions"), (
    ({"DotColor": [25] * 7 + [230] * 6}, (48, 32)),
    ({"DotColor": [25] * 7 + [True] + [230] * 6}, (48, 32)),
    ({"DotColor": [25] * 7 + [229] * 7}, (48, 32)),
    ({"DotColor": [25] * 7 + [230] * 7, "Gamma": 2.1}, (48, 32)),
    ({"DotColor": [25] * 7 + [230] * 7, "ApplyHistogram": False}, (48, 32)),
    ({"DotColor": [25] * 7 + [230] * 7, "Contrast": 10}, (48, 32)),
    ({"DotColor": [0] * 7 + [255] * 7, "AutoShadow": 0}, (48, 32)),
    ({"DotColor": [25] * 7 + [230] * 7}, (50, 34)),
))
def test_exact_render_rejects_unproven_dot_color_cells(
    tmp_path, changes, dimensions,
):
    width, height = dimensions
    source = tmp_path / "unsupported-dot-color.fff"
    mosaic = (
        _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
        if dimensions == (48, 32)
        else np.arange(width * height, dtype=np.uint16).reshape(height, width)
    )
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        mosaic=mosaic, current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update(changes)
    source.write_bytes(replace_c519(data, settings))

    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(tmp_path / "actual.tif")])


# Native source provenance, each made from baseline source
# 5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426
# by adding only EV to selected C519 record 1:
#   EV=1.0: a0f2db7eb80a95eb92e657685d12fd0c9a6938cda542cc46c8aecf84e3ee6c4a
#   EV=1.5: d07b8e805b7f53beea1b735cbe3605b5b7032282b5196c97141552a06712cb15
#   EV=2.0: af4d0e3c5b42463c49748728eae7a7d15b6716e93b75e02261685ea014ca3fd0
# All retain outside-C519 SHA-256 63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258.
# EV=1.0 yielded baseline TIFF/RGB8 hashes b58cf806... / 200850a8....
# EV=1.5 yielded TIFF/RGB8 hashes 785e319c... / b82b59e7... and its
# 17,280-byte RGB chain matched the frozen pre-native prediction at 0/8,640.
# EV=2.0 yielded TIFF/RGB8 hashes ccfa4836... / f349ef2a.... Its accepted
# 17,280-byte RGB chain has SHA-256 1eb8d863..., and the unchanged complete
# 3x16,384 C519 LUT capture has SHA-256 9f590679....
@pytest.mark.parametrize(("exposure", "x5_sha256", "rgb8_sha256"), (
    (
        1.0,
        "7520d94480b0d1c5efdb6554bb91a6a9ed3647c0a8d37314a286adda0e2f1037",
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c",
    ),
    (
        1.5,
        "c1fe2a340cf63b7dc2fc7c5be0c23532c192d5e1fbdcf95d6b4c2058010b6897",
        "b82b59e7c7f1a8848ac0580f1e4259f27788ab39b9795de67da46e733c00c876",
    ),
    (
        2.0,
        "04b7ce9963d957ed07667f4d1a6f13c3882aeedb20e0da5f6525fbe1feb07b66",
        "f349ef2a2f26aa1362b535f98cd9c6abd5f1184ba54403344286cb302a919f8f",
    ),
))
def test_exact_render_matches_native_ev_cells(
    tmp_path, exposure, x5_sha256, rgb8_sha256,
):
    source = tmp_path / f"ev-{exposure}.fff"
    output = tmp_path / "actual.tif"
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4),
        mosaic=_oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48)),
        current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    original_settings = read_c519(data)
    settings = deepcopy(original_settings)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["EV"] = exposure
    source.write_bytes(replace_c519(data, settings))
    expected_settings = deepcopy(original_settings)
    expected_settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"][
        "EV"
    ] = exposure
    assert read_c519(source.read_bytes()) == expected_settings

    x5 = scanner_render.render_x5_rgb14(
        read_scanner_fff(source, load_ifd0_pixels=False),
    )
    assert hashlib.sha256(x5.astype("<u2", copy=False).tobytes()).hexdigest() == x5_sha256
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == rgb8_sha256


def test_ev_precondition_matches_native_fixed_point_edges():
    source = np.array((0, 1, 32767, 32768, 65535), dtype=np.uint16)
    expected_one_point_five = np.array((1, 1, 49150, 49152, 65535), dtype=np.uint16)
    expected_two = np.array((1, 2, 65534, 65535, 65535), dtype=np.uint16)

    np.testing.assert_array_equal(
        scanner_render._apply_c519_ev(source, 1.5), expected_one_point_five,
    )
    np.testing.assert_array_equal(scanner_render._apply_c519_ev(source, 2.0), expected_two)
    assert scanner_render._apply_c519_ev(source, 1.0) is source
    for unsupported in (True, 1, 0.0, 1.25, 2.5):
        with pytest.raises(ValueError, match="unsupported EV"):
            scanner_render._apply_c519_ev(source, unsupported)


@pytest.mark.parametrize(
    (
        "color_temperature", "tint", "x5_sha256",
        "rgb8_sha256", "post_demosaic_sha256",
    ),
    (
        (
            2000, None,
            "baaf24cacb27fe70149f1cdda533b9ec967234e2818adbd32f12c8ac30b0c519",
            "b2a4fcfa70b6c385120bbd09c4b61ea9101a3431352d330397fc77f16da4555b",
            None,
        ),
        (
            3200, None,
            "36671c46c00641dd3b5a53dfeea2893abf6909ab15f300322526541abfd1b910",
            "2335f4220d2443834df0129bdf3ab3255bc8b25c00aee081fdc2c2fab0181403",
            "4d6f8ba351b04b056b89727df300e6edcbd0a060ce71f4fe3e53d8a3c2e72fc8",
        ),
        (
            3200, 0.0,
            "36671c46c00641dd3b5a53dfeea2893abf6909ab15f300322526541abfd1b910",
            "2335f4220d2443834df0129bdf3ab3255bc8b25c00aee081fdc2c2fab0181403",
            "4d6f8ba351b04b056b89727df300e6edcbd0a060ce71f4fe3e53d8a3c2e72fc8",
        ),
        (
            3200, 0.01,
            "5c5b5e9172cff7729e71c2f25e5f196a63db004188b7fbf6a07592a1d59ecc0a",
            "54a07139be646d49eb76f2330688cb7ac7b3449f96ff83f2c49daac958cc49a6",
            "7f285095c8d4614f520aa6501bbc9a05d5525c60399b1aff131adc9a413993d2",
        ),
        (
            3200, -0.01,
            "8da81aa799d86bc68f92fe1baf619ca243344b253b53143feb7512d19383ba07",
            "7fde1d863fbd1a35565631d07266b80e4bbe8541f1b5632cb02983b3cff8342e",
            "2fd263ec52797abd47f6f91b078d08177489b5bbbee28da5c1dedca70c1ce08a",
        ),
        (
            4000, None,
            "46badaeb3f328143a42381d5342d475047fe39de4e3301cc789956a42e21d97d",
            "56a737fc6097622b274310e256bac94b638682ff288b5652d47f3f3c89d67ee2",
            None,
        ),
        (
            6500, None,
            "10ad01bd68fab8d156a97275d1e99dbfcd19151bf8e3e7ba2089e4a10385bffe",
            "ec6c9b06661e5ac1821409b127ab0c111626a2f8376e4ea1a4aa7784da1d604a",
            None,
        ),
        (
            10000, None,
            "fb3559ecfde66e0c7495a97140a57e3843ffda5c7db84a61577b81e2f4684508",
            "62fe453778b35317d610c6f8d759ceca14c7100d3efdac6740ce0ce9a2265d07",
            None,
        ),
    ),
)
def test_exact_render_matches_native_color_temperature_cells(
    tmp_path, color_temperature, tint, x5_sha256,
    rgb8_sha256, post_demosaic_sha256,
):
    source = tmp_path / f"color-temperature-{color_temperature}.fff"
    output = tmp_path / "actual.tif"
    changes = {"ColorTemperature": color_temperature}
    if tint is not None:
        changes["Tint"] = tint
    fff = _build_c519_usm_fixture(source, changes)

    geometry = scanner_render.validate_supported(fff)
    if post_demosaic_sha256 is not None:
        descriptor = scanner_render.ap_filter(scanner_render.reduce_aligned(
            scanner_render.rebuild_native_descriptor(fff.mosaic_u16, geometry)
        ))
        demosaiced = scanner_render._render_descriptor_rgb16(
            descriptor, color_temperature=color_temperature,
            tint=tint,
        )
        assert hashlib.sha256(
            demosaiced.astype("<u2", copy=False).tobytes()
        ).hexdigest() == post_demosaic_sha256

    x5 = scanner_render.render_x5_rgb14(fff)
    assert hashlib.sha256(
        x5.astype("<u2", copy=False).tobytes()
    ).hexdigest() == x5_sha256
    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == rgb8_sha256


# The controlled zero-temperature/zero-tint source is
# 2616fc7a9d948fcbc0fb2844b28f0e20c2553f0caefe548bd7d8bcb7696f0991;
# its native TIFF and all RGB-chain stages are identical to the baseline.
@pytest.mark.parametrize("changes", (
    {"Tint": 0.01},
    {"ColorTemperature": 0, "Tint": 0.0},
), ids=("tint-only-plus", "zero-temperature-zero-tint"))
def test_exact_render_matches_native_inert_color_temperature_cells(
    tmp_path, changes,
):
    source = tmp_path / "inert-color-temperature.fff"
    output = tmp_path / "actual.tif"
    fff = _build_c519_usm_fixture(source, changes)

    x5 = scanner_render.render_x5_rgb14(fff)
    assert hashlib.sha256(x5.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "7520d94480b0d1c5efdb6554bb91a6a9ed3647c0a8d37314a286adda0e2f1037"
    )
    assert main(["fff", str(source), "-o", str(output)]) == 0
    assert hashlib.sha256(
        np.asarray(Image.open(output).convert("RGB")).tobytes()
    ).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


@pytest.mark.parametrize(
    ("color_temperature", "tint", "expected"),
    (
        (0, 0.0, ((4095, 4095), (4095, 4095))),
        (2000, None, ((4095, 5217), (5217, 35947))),
        (3200, None, ((4095, 4337), (4337, 9704))),
        (3200, 0.0, ((4095, 4337), (4337, 9704))),
        (3200, 0.01, ((4095, 4530), (4530, 7689))),
        (3200, -0.01, ((4095, 4155), (4155, 13314))),
        (4000, None, ((4095, 4134), (4134, 6416))),
        (6500, None, ((4739, 4592), (4592, 4095))),
        (10000, None, ((6290, 6123), (6123, 4095))),
    ),
)
def test_color_temperature_preconditions_match_native_fixed_point_phases(
    color_temperature, tint, expected,
):
    source = np.full((2, 2), 4095, dtype=np.uint16)

    np.testing.assert_array_equal(
        scanner_render._apply_c519_color_temperature(
            source, color_temperature, tint,
        ),
        np.asarray(expected, dtype=np.uint16),
    )
    assert scanner_render._apply_c519_color_temperature(source, None) is source
    assert scanner_render._apply_c519_color_temperature(
        source, None, 0.01,
    ) is source
    assert scanner_render._apply_c519_color_temperature(source, 0, 0.0) is source
    for unsupported_temperature, unsupported_tint in (
        (True, None), (3200.0, None), (0, None), (0, -0.0), (3199, None),
        (6501, None),
        (None, 0.0), (None, -0.01), (None, 0.02), (None, True),
        (3200, -0.0), (3200, 0.02), (3200, 0), (3200, True),
        (3200, float("nan")), (3200, float("inf")),
        (2000, 0.0), (4000, 0.01), (6500, -0.01), (10000, 0.0),
    ):
        with pytest.raises(ValueError, match="unsupported"):
            scanner_render._apply_c519_color_temperature(
                source, unsupported_temperature, unsupported_tint,
            )


@pytest.mark.parametrize(("changes", "dimensions"), (
    ({"ColorTemperature": True}, (48, 32)),
    ({"ColorTemperature": 3200.0}, (48, 32)),
    ({"Tint": True}, (48, 32)),
    ({"Tint": 0.01, "ColorTemperature": 2000}, (48, 32)),
    ({"Tint": 0.0}, (48, 32)),
    ({"ColorTemperature": 0}, (48, 32)),
    ({"ColorTemperature": 0, "Tint": -0.0}, (48, 32)),
    ({"ColorTemperature": 0, "Tint": 0}, (48, 32)),
    ({"Tint": -0.01}, (48, 32)),
    ({"Tint": 0.02}, (48, 32)),
    ({"Tint": -0.0, "ColorTemperature": 3200}, (48, 32)),
    ({"Tint": 0, "ColorTemperature": 3200}, (48, 32)),
    ({"Tint": 0.01, "ColorTemperature": 4000}, (48, 32)),
    ({"Tint": 0.0, "ColorTemperature": 6500}, (48, 32)),
    ({"Tint": -0.01, "ColorTemperature": 10000}, (48, 32)),
    ({"Tint": 0.01, "Gamma": 2.1}, (48, 32)),
    ({"Tint": 0.01}, (50, 34)),
    ({"ColorTemperature": 3199}, (48, 32)),
    ({"ColorTemperature": 6501}, (48, 32)),
    ({"ColorTemperature": 3200, "Gamma": 2.1}, (48, 32)),
    ({"ColorTemperature": 3200, "Convert": True}, (48, 32)),
    ({"ColorTemperature": 3200, "FilmType": 2}, (48, 32)),
    ({"ColorTemperature": 3200, "EV": 1.0}, (48, 32)),
    ({"ColorTemperature": 3200, "ApplySliders": True}, (48, 32)),
    ({"ColorTemperature": 3200, "AutoShadow": 0}, (48, 32)),
    ({"ColorTemperature": 3200}, (50, 34)),
))
def test_exact_render_rejects_unproven_color_temperature_cells(
    tmp_path, changes, dimensions,
):
    width, height = dimensions
    source = tmp_path / "unsupported-color-temperature.fff"
    _build_c519_usm_fixture(
        source, changes, width=width, height=height,
    )

    with pytest.raises(scanner_render.UnsupportedFFF):
        scanner_render.render_rgb8(read_scanner_fff(source, load_ifd0_pixels=False))


# Controlled sources and native TIFFs from c519-color-noise-radius-v1 and
# c519-color-noise-zero-true-v1. The four admitted sources retain outside-C519 SHA-256
# 63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258,
# and every native TIFF is the baseline
# b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e.
# Their full source SHA-256 values are, respectively:
# 0727464a6c1633aa2d71bcf864957379021161d22eb264fac2ff360400e63397,
# 4bd1a71d46ac911823be3bd2de190412e7c25719c2615248a012b99a89fccc4f,
# 13f4af5b10abd0a5b2605aee7b73e246804a8507efda37b6125fe0a43dde5449,
# e02d1730e9086619906ba5259c5ca6eb14d834a48a09738e2abe7f56254e57ba.
@pytest.mark.parametrize(
    "changes",
    (
        {"ColorNoiseRadius": 0},
        {"ColorNoiseRadius": 0, "ApplyCNFilter": True},
        {"ColorNoiseRadius": 1},
        {"ColorNoiseRadius": 10, "ApplyCNFilter": False},
    ),
    ids=(
        "radius-zero",
        "radius-zero-gate-on",
        "radius-one",
        "radius-ten-gate-off",
    ),
)
def test_exact_render_matches_native_c519_color_noise_noop_cells(
    tmp_path, changes,
):
    source = tmp_path / "color-noise.fff"
    output = tmp_path / "actual.tif"
    fff = _build_c519_usm_fixture(source, changes)

    x5 = scanner_render.render_x5_rgb14(fff)
    assert hashlib.sha256(x5.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "7520d94480b0d1c5efdb6554bb91a6a9ed3647c0a8d37314a286adda0e2f1037"
    )
    assert main(["fff", str(source), "-o", str(output)]) == 0
    assert hashlib.sha256(
        np.asarray(Image.open(output).convert("RGB")).tobytes()
    ).hexdigest() == (
        "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
    )


# Native sources outside-C519 SHA-256:
# 63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258.
# Radius 2 source/TIFF/chain SHA-256:
# 943f6fff7f78b69c448ad86052adbec9848a9d34c32b30a5c4f194fcf5f1b1b6,
# 9a338df243314502eae98bf59db2057975eac1d7161ebd36dc1c14deb07e3e0a,
# 90b42c2bb075aa36d2beed7c4d90d5cc99ebb5a4cfbc72b9a9a4e20387ce1d28.
# Radius 10 source/TIFF/chain SHA-256:
# cee90750824c4e49c43c38df1d4e92fe022d7d92d632bc974c4a4e3074543c3a,
# 424590fffced221511d5ec4ee7399f6ecaadcb01d38e097e101c03d09091439c,
# 523d393916dd9dc1f842637bf033c79bdb2b468d2188c769b097407495bfef63.
@pytest.mark.parametrize((
    "radius", "post_demosaic_sha256", "post_correction_sha256",
    "x5_sha256", "rgb8_sha256",
), (
    (
        2,
        "88b89494efa4256a027c04a3729b42fa7897dad729d2cdaaf245a08a895cf3c5",
        "5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f",
        "5e940515791b1b81177afe7ee330c60f4260d9cd04b649b48f0fadf7d7fca583",
        "7021699e913f5801b718466e9519fd79a098095f132c83e136eac532488bc67c",
    ),
    (
        10,
        "e509f60a3d0fb16ad649d0795411f8164b245073f6ed2607f8d8613ba586e55f",
        "79474d037568c623a0991de8d5d1f6da370f08257db95ba88ec1bc94e4cfe549",
        "edf776d357548e71a270d79595ca646f5ce2d919ffa0d8059030913e7e95e2cf",
        "d75b14f5843a00d2429d69e769e0d26ef4882738a62480885aecbd976d2084e8",
    ),
), ids=("radius-two", "radius-ten"))
def test_exact_render_matches_native_active_c519_color_noise_radius(
    tmp_path, radius, post_demosaic_sha256, post_correction_sha256,
    x5_sha256, rgb8_sha256,
):
    source = tmp_path / "active-color-noise.fff"
    output = tmp_path / "actual.tif"
    fff = _build_c519_usm_fixture(source, {"ColorNoiseRadius": radius})

    post_demosaic = scanner_render._render_color_noise_rgb16(
        fff, (48, 32, 4, 4, 4, 4), radius,
    )
    assert hashlib.sha256(
        post_demosaic.astype("<u2", copy=False).tobytes()
    ).hexdigest() == post_demosaic_sha256
    post_correction = scanner_render.correct_rgb16(post_demosaic, 2)
    assert hashlib.sha256(
        post_correction.astype("<u2", copy=False).tobytes()
    ).hexdigest() == post_correction_sha256
    x5 = scanner_render.render_x5_rgb14(fff)
    assert hashlib.sha256(
        x5.astype("<u2", copy=False).tobytes()
    ).hexdigest() == x5_sha256
    assert main(["fff", str(source), "-o", str(output)]) == 0
    assert hashlib.sha256(
        np.asarray(Image.open(output).convert("RGB")).tobytes()
    ).hexdigest() == rgb8_sha256


@pytest.mark.parametrize(("changes", "dimensions"), (
    ({"ColorNoiseRadius": True}, (48, 32)),
    ({"ColorNoiseRadius": 0.0}, (48, 32)),
    ({"ColorNoiseRadius": "1"}, (48, 32)),
    ({"ColorNoiseRadius": -1}, (48, 32)),
    ({"ApplyCNFilter": False}, (48, 32)),
    ({"ColorNoiseRadius": 0, "ApplyCNFilter": False}, (48, 32)),
    ({"ColorNoiseRadius": 1, "ApplyCNFilter": False}, (48, 32)),
    ({"ColorNoiseRadius": 10, "ApplyCNFilter": True}, (48, 32)),
    ({"ColorNoiseRadius": 10, "ApplyCNFilter": 0}, (48, 32)),
    ({"ColorNoiseRadius": 0, "Convert": True}, (48, 32)),
    ({"ColorNoiseRadius": 0, "EV": 1.0}, (48, 32)),
    ({"ColorNoiseRadius": 1, "Tint": 0.01}, (48, 32)),
    ({**_C519_USM_DEFAULT, "ColorNoiseRadius": 1}, (48, 32)),
    (
        {"ColorNoiseRadius": 10, "ApplyCNFilter": False, "ApplyDust": True},
        (48, 32),
    ),
    (
        {"ColorNoiseRadius": 10, "ApplyCNFilter": False, "Gamma": 2.1},
        (48, 32),
    ),
    ({"ColorNoiseRadius": 0}, (50, 34)),
))
def test_exact_render_rejects_unproven_c519_color_noise_cells(
    tmp_path, changes, dimensions,
):
    width, height = dimensions
    fff = _build_c519_usm_fixture(
        tmp_path / "unsupported-color-noise.fff",
        changes,
        width=width,
        height=height,
    )

    with pytest.raises(scanner_render.UnsupportedFFF):
        scanner_render.validate_supported(fff)


@pytest.mark.parametrize(("changes", "dimensions"), (
    ({"EV": True}, (48, 32)),
    ({"EV": 1}, (48, 32)),
    ({"EV": 0.0}, (48, 32)),
    ({"EV": 1.25}, (48, 32)),
    ({"EV": 2.5}, (48, 32)),
    ({"EV": 2.0, "Gamma": 2.1}, (48, 32)),
    ({"EV": 2.0, "Convert": True}, (48, 32)),
    ({"EV": 2.0, "FilmType": 2}, (48, 32)),
    ({"EV": 2.0, "ApplySliders": True}, (48, 32)),
    ({"EV": 2.0, "AutoShadow": 0}, (48, 32)),
    ({"EV": 2.0, "DotColor": [0] * 7 + [255] * 7}, (48, 32)),
    ({"EV": 2.0}, (50, 34)),
))
def test_exact_render_rejects_unproven_ev_cells(tmp_path, changes, dimensions):
    width, height = dimensions
    source = tmp_path / "unsupported-ev.fff"
    mosaic = (
        _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
        if dimensions == (48, 32)
        else np.arange(width * height, dtype=np.uint16).reshape(height, width)
    )
    build_synthetic_fff(
        source, width=width, height=height, margins=(4, 4, 4, 4),
        mosaic=mosaic, current_ix=1, curve_gamma=(2, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction.update(changes)
    source.write_bytes(replace_c519(data, settings))

    with pytest.raises(SystemExit, match="unsupported exact scanner render"):
        main(["fff", str(source), "-o", str(tmp_path / "actual.tif")])


def test_histogram_lut_generator_matches_complete_native_capture():
    generated = scanner_render._build_c519_histogram_exposure_rgb_luts()
    captured = scanner_render.decode_rgb_luts(
        scanner_render._HISTOGRAM_EXPOSURE_GAMMA_2_2_RGB_LUTS_B85,
        scanner_render.HISTOGRAM_EXPOSURE_GAMMA_2_2_RGB_LUT_SHA256,
    )

    assert generated.shape == (3, 16384)
    assert generated.dtype == np.uint16
    assert not generated.flags.writeable
    np.testing.assert_array_equal(generated, captured)
    assert hashlib.sha256(
        generated.astype("<u2", copy=False).tobytes()
    ).hexdigest() == scanner_render.HISTOGRAM_EXPOSURE_GAMMA_2_2_RGB_LUT_SHA256
    assert c519_rgb_luts(
        gamma=2.2, film_type=1, histogram_exposure=True,
    ) is generated


@pytest.mark.parametrize(("gamma", "histogram", "expected_sha256"), (
    (
        2.2,
        ((0, 0, 0, 0), (128, 128, 128, 128), (16383, 16383, 16383, 16383)),
        "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743",
    ),
    (
        2.2,
        ((0, 0, 0, 0), (128, 110, 140, 200), (16383, 16383, 16383, 16383)),
        "354e46ecdc70b9a2da1e8b9d52b8d5a9e59629951f7bfe7c0b264a11b68853a4",
    ),
    (
        2.2,
        ((0, 1000, 2500, 5000), (128, 128, 128, 128),
         (16383, 12000, 14500, 15500)),
        "d4176045aba8bbfbd590a3bcf7b1b2f13cd11465869a330475b2800db1e4d37a",
    ),
    (
        1.8,
        ((0, 512, 4096, 7168), (128, 96, 144, 192),
         (16383, 11000, 14000, 16000)),
        "1db61f248f23715f152d884b564cec456e997cd9059237738ab8f0a98953aace",
    ),
))
def test_controlled_histogram_generators_match_complete_native_hashes(
    gamma, histogram, expected_sha256,
):
    generated = scanner_render._build_c519_histogram_rgb_luts(gamma, histogram)

    assert generated.shape == (3, 16384)
    assert generated.dtype == np.uint16
    assert not generated.flags.writeable
    assert hashlib.sha256(
        generated.astype("<u2", copy=False).tobytes()
    ).hexdigest() == expected_sha256
    assert scanner_render.HISTOGRAM_RGB_LUT_SHA256[(gamma, histogram)] == expected_sha256
    assert c519_rgb_luts(
        gamma=gamma, film_type=1, histogram_exposure=histogram,
    ) is generated


@pytest.mark.parametrize(("gamma", "expected_sha256"), (
    (1.0, "063985e9c34f85d96d98bb82a4f5f841656f621e9528ea48e1cd8c5a291aa95c"),
    (1.8, "f797ea159c534dd7802b2ea5c6c49990373a4a783a94e689e52f5d32e9549308"),
    (2.0, "ef4730daa2c9354b5651d94e30a58e849925d14a86d98a44996f0b83d1c67532"),
    (2.1, "7c54f64cf2f5759fa7e9e1d19d81fd84d65c143ad69b38368fb9ed9007cfff29"),
    (2.2, "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743"),
    (2.4, "7f86ebb69e2f16d4f70674663d196aa86cff4cc70684870b3f4cd92fcf9437a1"),
    (4.0, "3c0dbd6a41aa0d0f7ee0087244fd68b0461a63b81244ba87695141b0ee29e52c"),
))
def test_plain_gamma_generator_matches_complete_native_capture_hash(
    gamma, expected_sha256,
):
    generated = scanner_render._build_c519_plain_rgb_luts(gamma)

    assert generated.shape == (3, 16384)
    assert generated.dtype == np.uint16
    assert not generated.flags.writeable
    assert hashlib.sha256(
        generated.astype("<u2", copy=False).tobytes()
    ).hexdigest() == expected_sha256
    assert scanner_render.RGB_LUT_SHA256[gamma] == expected_sha256
    assert c519_rgb_luts(gamma=gamma, film_type=1) is generated


@pytest.mark.parametrize(("gamma", "encoded_name"), (
    (2.0, "_GAMMA_2_0_RGB_LUTS_B85"),
    (2.1, "_GAMMA_2_1_RGB_LUTS_B85"),
    (2.2, "_GAMMA_2_2_RGB_LUTS_B85"),
))
def test_plain_gamma_generator_matches_retained_captured_table(
    gamma, encoded_name,
):
    captured = scanner_render.decode_rgb_luts(
        getattr(scanner_render, encoded_name), scanner_render.RGB_LUT_SHA256[gamma],
    )
    np.testing.assert_array_equal(
        scanner_render._build_c519_plain_rgb_luts(gamma), captured,
    )


def test_plain_gamma_generator_rejects_uncaptured_value():
    with pytest.raises(ValueError, match="unsupported Gamma"):
        c519_rgb_luts(gamma=1.1, film_type=1)


def test_histogram_tail_rejects_unproven_color_control_combinations():
    source = np.zeros((1, 1, 3), dtype=np.uint16)
    for controls in (
        {"saturation": 15},
        {"color_corr": [100] + [0] * 35},
    ):
        with pytest.raises(ValueError, match="combined histogram"):
            rgb8_tail(
                source, gamma=2.2, histogram_exposure=True, **controls,
            )


def test_lightness_tail_rejects_unproven_combinations():
    source = np.zeros((1, 1, 3), dtype=np.uint16)
    for controls in (
        {"saturation": 15},
        {"color_corr": [100] + [0] * 35},
        {"histogram_exposure": True},
        {"portra_gradations": True},
    ):
        with pytest.raises(ValueError, match="combined Lightness"):
            rgb8_tail(source, gamma=2.2, lightness=15, **controls)


@pytest.mark.parametrize("missing", [False, True])
def test_exact_render_rejects_memory_dependent_gamma(tmp_path, missing):
    source = tmp_path / "missing-gamma.fff"
    output = tmp_path / "actual.tif"
    mosaic = _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1, curve_gamma=(2, 0.0),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    if missing:
        del settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]["Gamma"]
    source.write_bytes(replace_c519(data, settings))

    for option in ("-o", "--x5-out"):
        with pytest.raises(SystemExit, match="selected C519 ImageCorrection"):
            main(["fff", str(source), option, str(output)])
        assert not output.exists()
    with pytest.raises(ValueError, match="unsupported Gamma"):
        c519_rgb_luts(gamma=0.0)


def test_exact_render_missing_film_curve_uses_native_zero_table(tmp_path):
    source = tmp_path / "missing-film-curve.fff"
    output = tmp_path / "actual.tif"
    mosaic = _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=0, curve_gamma=(0, 2.2),
    )
    data = source.read_bytes()
    settings = read_c519(data)
    del settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]["FilmCurve"]
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "9a5c49678ba8a8cfc0c91d5f981bc5a243c824ec9e940665029df6b5b30a5a88"
    )


def test_exact_render_missing_current_ix_uses_native_record_zero(tmp_path):
    source = tmp_path / "missing-current-ix.fff"
    output = tmp_path / "actual.tif"
    mosaic = _oracle(_ORACLE_MOSAIC_XZ, "<u2", (32, 48))
    build_synthetic_fff(
        source, width=48, height=32, margins=(4, 4, 4, 4), mosaic=mosaic,
        current_ix=1,
    )
    data = source.read_bytes()
    settings = read_c519(data)
    del settings["CurrentIx"]
    source.write_bytes(replace_c519(data, settings))

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "9f57c1e95128a914af24dd24dbec5b86ef66a7a19ca73d4348a170a1720a543c"
    )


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
    # C519-aware native TIFF 94ae1ece5cf902e0c0c27fcd733e2d1ed6e7951dcd1c1ddb302c5b32a1a55c4c.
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
        "8a4b0749e1d1c714df44afa024dd022cab8f3269a5b18d17c795e3b0c29cdfa6"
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
        current_ix=0,
    )

    assert main(["fff", str(source), "-o", str(output)]) == 0
    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        "187d45db773ede1b4b38c5e7dc79f95873e2e5e2983998afe2688750e068b50b"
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
        "6c5c9a1e690bc78a07fbc260ab77e61455c753a96743c5c43964a7e011ba4af6"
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
        "b66fdd54939c14cfd49f7bee98f5e462866a174ca68cc270dc85baef69a4c7f0"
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
        current_ix=0,
    )

    with pytest.raises(SystemExit, match="pointer-dependent RGB8 output"):
        main(["fff", str(source), "-o", str(output)])
