"""Offline evidence checks for the scanner Gray and Gradations comparison."""

import copy
import hashlib
import json
import os
from pathlib import Path
import plistlib

import pytest
import tifffile

from research import gray_provenance as audit


RESEARCH = Path(__file__).parent / "research"
SAVED = json.loads((RESEARCH / "gray_provenance.json").read_text())


def test_gray_inventory_has_the_same_sources_as_the_endpoint_audit():
    reference = json.loads((RESEARCH / "auto_level_histories.json").read_text())
    profiles = SAVED["profiles"]
    assert profiles["sha256_of_sorted_hex_digests"] == reference["profiles"]["sha256_of_sorted_hex_digests"]
    assert (profiles["files"], profiles["distinct_files"]) == (114, 113)
    color = profiles["by_film_type"]["1"]
    assert color["files"] == color["gray_master_128"] == 90
    assert color["distinct_files"] == 89
    assert color["distinct_rgb_triplets"] == 86 and color["equal_rgb"] == 0
    assert profiles["generic_negative_distinct_gray"] == [[128, 94, 92, 90]]
    files = SAVED["files"]
    assert files.keys() == reference["files"].keys()
    assert len({s["ifd0_sha256"] for s in files.values()}) == 4
    assert sum(s["records"] for s in files.values()) == SAVED["history_records"] == 39
    for name, item in files.items():
        assert item["sha256"] == reference["files"][name]["sha256"]
        indexes = [i for group in item["groups"] for i in group["indexes"]]
        assert sorted(indexes) == list(range(reference["files"][name]["records"]))
    legacy = files["color_negative.fff"]["groups"]
    assert [g["changed_curve_slots"] for g in legacy] == [[], [6], [0, 6], [0, 5, 6]]
    assert [g["matches"]["gray_curves_and_endpoints"] for g in legacy] == [1, 0, 0, 0]
    assert all(g["gray"] == [128, 133, 143, 124] for g in legacy)
    modern, = files["genuine-base-mode0.fff"]["groups"]
    assert modern["gray"] == [128] * 4 and modern["matches"]["gray"] == 0


def test_duplicate_profiles_master_gray_and_separate_curve_edits(tmp_path):
    original = dict(
        FilmType=1, Gray=[128, 130, 131, 132], Shadow=[0] * 4, Highlight=[16383] * 4,
        RemoveCastShadow=True, RemoveCastHighlight=True, AutoShadow=0, AutoHighlight=0,
        Gradations=[{"Points": [{"X": 0, "Y": 0, "DY": 1}, {"X": 255, "Y": 255, "DY": 1}]}
                    for _ in range(7)],
    )
    for i, film in enumerate((1, 1, 2)):
        document = {"ImageSetting": {"ImageCorrection": dict(original, FilmType=film)}}
        (tmp_path / f"setup{i}.xml").write_bytes(plistlib.dumps(document))
    inventory, profiles = audit._profiles(tmp_path)
    assert (inventory["files"], inventory["distinct_files"]) == (3, 2)
    master, channel, endpoint = (copy.deepcopy(original) for _ in range(3))
    master["Gradations"][0]["Points"][1]["Y"] = 200
    channel["Gradations"][5]["Points"][0]["DY"] = 0
    endpoint["Shadow"][0] = 1
    wrong_gray = dict(original, Gray=[127, 130, 131, 132])
    groups = audit._history(
        [original, master, channel, endpoint, wrong_gray, original], profiles,
    )["groups"]
    assert groups[0]["indexes"] == [0, 5]
    a, b, c, d, e = (row["matches"] for row in groups)
    assert a["gray_curves_and_endpoints"] == 1
    assert (b["gray_and_master_curve"], b["gray_and_channel_curves"]) == (0, 1)
    assert (c["gray_and_master_curve"], c["gray_and_channel_curves"]) == (1, 0)
    assert d["gray_and_all_curves"] == 1 and d["gray_curves_and_endpoints"] == 0
    assert e["rgb_only"] == 1 and e["gray"] == 0


@pytest.mark.slow
def test_local_history_against_direct_tiff_and_plist_reads():
    if not os.getenv("FLEXCOLOR_RE") or not os.getenv("FC_ORACLE_ROOT"):
        pytest.skip("local scanner histories and installed profiles unavailable")
    root = Path(os.environ["FC_ORACLE_ROOT"])
    profiles = Path(os.environ["FLEXCOLOR_RE"])
    public = Path(os.getenv("FC_PUBLIC_SAMPLES", root / "public-samples"))
    genuine = root / "rgb-fff-fixtures/genuine-base-mode0.fff"
    if not genuine.is_file() or not profiles.is_dir() or not public.is_dir():
        pytest.skip("local scanner histories and installed profiles unavailable")
    assert audit.report(profiles, public, genuine) == SAVED
    settings = {}
    for path in profiles.glob("*.xml*"):
        data = path.read_bytes()
        c = plistlib.loads(data).get("ImageSetting", {}).get("ImageCorrection")
        if c:
            settings[hashlib.sha256(data).digest()] = c
    for name, evidence in SAVED["files"].items():
        with tifffile.TiffFile(genuine if name == genuine.name else public / name) as tif:
            raw = tif.pages[0].tags[0xC519].value
        records = plistlib.loads(raw[4:4 + int.from_bytes(raw[:4], "big")])["ImageSettings"]
        for group in evidence["groups"]:
            for index in group["indexes"]:
                row = records[index]["ImageCorrection"]
                assert row["Gray"] == group["gray"]
                candidates = [c for c in settings.values() if c["FilmType"] == row["FilmType"]]
                for field, metric in (("Gray", "gray"), ("Gradations", "gray_and_all_curves"),
                                      ("Shadow", None), ("Highlight", "gray_curves_and_endpoints")):
                    candidates = [c for c in candidates if c[field] == row[field]]
                    if metric:
                        assert len(candidates) == group["matches"][metric]
