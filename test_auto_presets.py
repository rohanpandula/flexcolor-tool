"""Auto controls, endpoint independence and archive regression."""

import json
import os
from pathlib import Path
import plistlib

import numpy as np
import pytest

from flexcolor.auto_levels import auto_levels
from research import auto_presets


CORRECTION = {
    "RemoveCastShadow": False,
    "RemoveCastHighlight": True,
    "AutoShadow": -2,
    "AutoHighlight": 3,
    "Gray": [0, 0, 0, 0],
    "Shadow": [9999] * 4,
    "Highlight": [1] * 4,
}
EXPECTED = {
    "remove_cast_shadow": False,
    "remove_cast_highlight": True,
    "auto_shadow": -2,
    "auto_highlight": 3,
}


def test_controls_omit_endpoint_gray_and_other_tone_fields(tmp_path):
    xml = tmp_path / "example.xml_2"
    xml.write_bytes(plistlib.dumps({"ImageSetting": {"ImageCorrection": CORRECTION}}))
    result = auto_presets.read_controls(xml)
    assert result == EXPECTED
    ramp = np.arange(3 * 24 * 30, dtype=np.uint16).reshape(24, 30, 3) * 5 + [
        800,
        2000,
        2900,
    ]
    measured = auto_levels(ramp, method="histogram", **result)
    assert len(set(measured.shadow)) == 1
    assert len(set(measured.highlight)) > 1
    assert measured == auto_levels(ramp, method="histogram", **EXPECTED)
    xml.write_bytes(b"not a valid setup")
    with pytest.raises(ValueError):
        auto_presets.read_controls(xml)


@pytest.mark.parametrize(
    "key,bad",
    [
        ("AutoShadow", -101),
        ("AutoShadow", False),
        ("AutoHighlight", 100),
        ("AutoHighlight", 1.0),
        ("RemoveCastShadow", 0),
        ("RemoveCastHighlight", 1),
    ],
)
def test_controls_reject_malformed_or_absent_key(key, bad):
    with pytest.raises(ValueError, match=key):
        auto_presets.controls(dict(CORRECTION, **{key: bad}))
    with pytest.raises(ValueError, match=key):
        auto_presets.controls({k: v for k, v in CORRECTION.items() if k != key})
    assert auto_presets.controls(
        dict(CORRECTION, AutoShadow=-100, AutoHighlight=99)
    ) == dict(EXPECTED, auto_shadow=-100, auto_highlight=99)


def test_holdout_deduplicates_and_checks_association():
    rng = np.random.default_rng(834)
    rows = [
        dict(
            Shadow=[0, *map(int, v[:3])],
            Highlight=[0, *map(int, v[3:])],
            Gray=[128, i + 70, i + 50, i + 60],
        )
        for i, v in enumerate(rng.integers(1000, 5000, (12, 6)))
    ]
    result = auto_presets._predictability(rows, {})
    assert result["unique_tuples"] == len(rows)
    assert result["scores"]["nearest"]["exact_triplets"] == 0
    assert result == auto_presets._predictability(rows + rows[:3], {})
    with pytest.raises(ValueError, match="unambiguous"):
        auto_presets._predictability(rows + [dict(rows[0], Gray=[128] * 4)], {})


def test_archive_report_and_selected_controls():
    names = ("FLEXCOLOR_RE", "FC_PUBLIC_SAMPLES", "FC_SUPERIA_SAMPLE")
    if not all(os.getenv(key) for key in names):
        pytest.skip("requires the extracted profiles and four scanner files")
    profiles, samples, genuine = (Path(os.environ[key]) for key in names)
    report = auto_presets.report(profiles, samples, genuine)
    saved = Path(auto_presets.__file__).with_suffix(".json")
    assert report == json.loads(saved.read_text())
    assert report["color_negative_xml"]["words_divisible_by_64"] == 540
    assert report["scanner_histories"]["records"] == 39
    assert report["gray_from_saved_endpoints"]["unique_tuples"] == 86
    for name, file in report["files"].items():
        path = samples / name if name in auto_presets.PUBLIC else genuine
        assert auto_presets.read_controls(path) == file["selected_controls"]
    assert auto_presets.read_controls(genuine)["auto_shadow"] == -2
    assert (
        auto_presets.read_controls(profiles / "Negative_RGB_standard.xml")[
            "auto_shadow"
        ]
        == 0
    )
