from copy import deepcopy
from pathlib import Path
import plistlib

from research.build_c519_variants import build, c519_allocation
from flexcolor.scanner_fff import read_scanner_fff
from test_scanner_fff import build_synthetic_fff


def test_variants_change_only_c519_and_select_requested_values(tmp_path: Path) -> None:
    source = tmp_path / "source.fff"
    build_synthetic_fff(source)
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    base = {
        "Name": "test",
        "ImageCorrection": read_scanner_fff(
            source, load_ifd0_pixels=False,
        ).settings["ImageCorrection"],
    }
    portra = plistlib.loads(plistlib.dumps({"ImageSetting": base}))["ImageSetting"]
    portra["ImageCorrection"].update({
        "Gradations": [{"Points": [{"X": 0, "Y": 0, "DY": 1}, {"X": 128, "Y": 96, "DY": 1}, {"X": 255, "Y": 255, "DY": 1}]}] * 7,
        "Shadow": [1, 2, 3, 4], "Gray": [5, 6, 7, 8], "Highlight": [9, 10, 11, 12],
    })
    bw = plistlib.loads(plistlib.dumps({"ImageSetting": base}))["ImageSetting"]
    base["ImageCorrection"].update({"ColorCorr": [0] * 36, "EndPoints": [1, 1], "Saturation": 15})
    bw["ImageCorrection"].update({"FilmType": 2, "Mode": 2, "Saturation": 0})
    for name, setting in (
        ("Negative_RGB_standard.xml", base),
        ("Kodak_Portra_160_NC.xml_2", portra),
        ("B_W_negative_standard.xml", bw),
    ):
        (profiles / name).write_bytes(plistlib.dumps({"ImageSetting": setting}))

    source_plist = read_scanner_fff(source, load_ifd0_pixels=False).settings_plist
    selected_index = source_plist["CurrentIx"]
    alternate_index = (selected_index + 1) % len(source_plist["ImageSettings"])
    manifest = build(source, profiles, tmp_path / "out")
    portra_ic = portra["ImageCorrection"]
    bw_ic = bw["ImageCorrection"]
    expected = {
        "baseline": {},
        "selected-setting": {"CurrentIx": alternate_index},
        "gamma": {"Gamma": source_plist["ImageSettings"][alternate_index]["ImageCorrection"]["Gamma"]},
        "curve": {"Gradations": portra_ic["Gradations"]},
        "curve-disabled": {
            "Gradations": portra_ic["Gradations"],
            "ApplyCurves": False,
        },
        "endpoint": {"EndPoints": [25, 25]},
        "color-correction": {"ColorCorr": [100] + [0] * 35},
        "color-correction-disabled": {
            "ColorCorr": [100] + [0] * 35,
            "ApplyCC": False,
        },
        "saturation": {"Saturation": base["ImageCorrection"]["Saturation"]},
        "apply-sliders": {"ApplySliders": True},
        "lightness": {"Lightness": 15},
        "lightness-with-apply-sliders": {
            "ApplySliders": True,
            "Lightness": 15,
        },
        "contrast-10": {"Contrast": 10},
        "contrast-20": {"Contrast": 20},
        "brightness-10": {"Brightness": 10},
        "brightness-20": {"Brightness": 20},
        "histogram-exposure": {
            key: portra_ic[key] for key in ("Shadow", "Gray", "Highlight")
        },
        "histogram-exposure-disabled": {
            **{
                key: portra_ic[key]
                for key in ("Shadow", "Gray", "Highlight")
            },
            "ApplyHistogram": False,
        },
        "histogram-exposure-disabled-gamma-2.1": {
            **{
                key: portra_ic[key]
                for key in ("Shadow", "Gray", "Highlight")
            },
            "ApplyHistogram": False,
            "Gamma": 2.1,
        },
        "apply-histogram-false": {"ApplyHistogram": False},
        "film-curve": {"FilmCurve": source_plist["ImageSettings"][alternate_index]["ImageCorrection"]["FilmCurve"]},
    }
    offset, size = c519_allocation(source.read_bytes())
    outside = source.read_bytes()[:offset] + source.read_bytes()[offset + size:]
    baseline = read_scanner_fff(
        tmp_path / "out/baseline.fff", load_ifd0_pixels=False,
    ).settings_plist
    baseline_ic = baseline["ImageSettings"][selected_index]["ImageCorrection"]
    assert baseline == source_plist
    assert len(manifest["variants"]) == 21
    for record in manifest["variants"]:
        data = Path(record["path"]).read_bytes()
        assert data[:offset] + data[offset + size:] == outside
        parsed = read_scanner_fff(record["path"], load_ifd0_pixels=False).settings_plist
        changes = expected[record["name"]]
        assert record["changes"] == changes
        if record["name"] == "selected-setting":
            expected_plist = deepcopy(baseline)
            expected_plist["CurrentIx"] = alternate_index
            assert parsed == expected_plist
            continue
        assert {
            key: value
            for key, value in parsed["ImageSettings"][selected_index]["ImageCorrection"].items()
            if baseline_ic.get(key) != value
        } == changes
        expected_plist = deepcopy(baseline)
        expected_plist["ImageSettings"][selected_index]["ImageCorrection"].update(changes)
        assert parsed == expected_plist
