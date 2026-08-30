#!/usr/bin/env python3
"""Build isolated C519 setting variants without changing any other FFF byte."""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import plistlib
import struct


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def c519_allocation(data: bytes) -> tuple[int, int]:
    if data[:2] not in (b"II", b"MM"):
        raise ValueError("source is not a classic TIFF")
    order = "<" if data[:2] == b"II" else ">"
    if struct.unpack_from(order + "H", data, 2)[0] != 42:
        raise ValueError("source is not a classic TIFF")
    ifd = struct.unpack_from(order + "I", data, 4)[0]
    count = struct.unpack_from(order + "H", data, ifd)[0]
    for index in range(count):
        entry = ifd + 2 + 12 * index
        tag, kind, size, offset = struct.unpack_from(order + "HHII", data, entry)
        if tag == 0xC519:
            if kind != 1 or size <= 4 or offset + size > len(data):
                raise ValueError("C519 is not a bounded external BYTE allocation")
            return offset, size
    raise ValueError("source has no C519 tag")


def replace_c519(data: bytes, settings: dict) -> bytes:
    offset, size = c519_allocation(data)
    xml = plistlib.dumps(settings, fmt=plistlib.FMT_XML, sort_keys=False)
    payload = struct.pack(">I", len(xml)) + xml
    if len(payload) > size:
        raise ValueError(f"C519 XML needs {len(payload)} bytes, allocation has {size}")
    return data[:offset] + payload + bytes(size - len(payload)) + data[offset + size:]


def read_c519(data: bytes) -> dict:
    offset, size = c519_allocation(data)
    length = struct.unpack_from(">I", data, offset)[0]
    if length > size - 4:
        raise ValueError("C519 plist length exceeds its allocation")
    settings = plistlib.loads(data[offset + 4:offset + 4 + length])
    if not isinstance(settings, dict):
        raise ValueError("C519 root is not a dictionary")
    return settings


def _profile(path: Path) -> dict:
    document = plistlib.loads(path.read_bytes())
    setting = document.get("ImageSetting")
    if not isinstance(setting, dict) or not isinstance(setting.get("ImageCorrection"), dict):
        raise ValueError(f"{path.name} has no ImageSetting/ImageCorrection")
    return setting


def build(source: Path, profiles: Path, output: Path) -> dict:
    source = source.resolve(strict=True)
    profiles = profiles.resolve(strict=True)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    base = _profile(profiles / "Negative_RGB_standard.xml")
    portra = _profile(profiles / "Kodak_Portra_160_NC.xml_2")
    base_ic = base["ImageCorrection"]

    original = source.read_bytes()
    document = read_c519(original)
    settings = document.get("ImageSettings")
    current = document.get("CurrentIx")
    if (not isinstance(settings, list) or not settings
            or not isinstance(current, int) or not 0 <= current < len(settings)):
        raise ValueError("C519 has no valid selected ImageSettings record")
    correction = settings[current].get("ImageCorrection")
    if not isinstance(correction, dict):
        raise ValueError("selected C519 setting has no ImageCorrection")

    variants: dict[str, tuple[dict, dict]] = {"baseline": (document, {})}

    if len(settings) > 1:
        selected = deepcopy(document)
        selected["CurrentIx"] = (current + 1) % len(settings)
        variants["selected-setting"] = (selected, {"CurrentIx": selected["CurrentIx"]})
        alternate_ic = settings[selected["CurrentIx"]]["ImageCorrection"]

    def variant(name: str, changes: dict) -> None:
        changed = deepcopy(document)
        changed["ImageSettings"][current]["ImageCorrection"].update(deepcopy(changes))
        variants[name] = (changed, changes)

    gradations = portra["ImageCorrection"]["Gradations"]
    variant("curve", {"Gradations": gradations})
    variant("curve-disabled", {
        "Gradations": gradations,
        "ApplyCurves": False,
    })
    variant("endpoint", {"EndPoints": [25, 25]})
    if len(settings) > 1:
        variant("gamma", {"Gamma": alternate_ic["Gamma"]})
    color = list(base_ic["ColorCorr"])
    if len(color) != 36:
        raise ValueError("selected C519 ColorCorr is not a 36-value vector")
    color[0] = 100
    variant("color-correction", {"ColorCorr": color})
    variant("color-correction-disabled", {
        "ColorCorr": color,
        "ApplyCC": False,
    })
    variant("saturation", {"Saturation": base_ic["Saturation"]})
    variant("apply-sliders", {"ApplySliders": True})
    variant("lightness", {"Lightness": 15})
    variant("lightness-with-apply-sliders", {
        "ApplySliders": True,
        "Lightness": 15,
    })
    variant("contrast-10", {"Contrast": 10})
    variant("contrast-20", {"Contrast": 20})
    variant("brightness-10", {"Brightness": 10})
    variant("brightness-20", {"Brightness": 20})
    histogram = {
        key: portra["ImageCorrection"][key] for key in ("Shadow", "Gray", "Highlight")
    }
    variant("histogram-exposure", histogram)
    variant("histogram-exposure-disabled", {
        **histogram,
        "ApplyHistogram": False,
    })
    variant("histogram-exposure-disabled-gamma-2.1", {
        **histogram,
        "ApplyHistogram": False,
        "Gamma": 2.1,
    })
    variant("apply-histogram-false", {"ApplyHistogram": False})
    if len(settings) > 1:
        variant("film-curve", {"FilmCurve": alternate_ic["FilmCurve"]})

    offset, size = c519_allocation(original)
    outside = original[:offset] + original[offset + size:]
    records = []
    for name, (settings_document, changes) in variants.items():
        destination = output / f"{name}.fff"
        if destination.resolve() == source:
            raise ValueError("output would overwrite source")
        rendered = original if name == "baseline" else replace_c519(original, settings_document)
        if rendered[:offset] + rendered[offset + size:] != outside:
            raise AssertionError("variant changed bytes outside C519")
        destination.write_bytes(rendered)
        records.append({
            "name": name,
            "path": str(destination),
            "sha256": sha256(rendered),
            "changes": changes,
        })
    manifest = {
        "source": str(source),
        "source_sha256": sha256(original),
        "c519": {"offset": offset, "size": size},
        "outside_c519_sha256": sha256(outside),
        "variants": records,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("profiles", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    manifest = build(options.source, options.profiles, options.output)
    print(f"built {len(manifest['variants'])} variants in {options.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
