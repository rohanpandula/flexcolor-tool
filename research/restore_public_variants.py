#!/usr/bin/env python3
"""Rebuild seven historical source fixtures; require their existing full hashes.

Only public source C519 bytes are edited. No expected image or native output is
created. Keep the photographs and reconstructed variants outside the repository.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from research.build_c519_variants import c519_allocation


SOURCES = {
    "color_positive.fff": "17ad0258bf6f3da2d8e821b60b79d2f9b0957c29ab6c7e454566d3b1fc3517bb",
    "black&white.fff": "c1d8c860377587e538d9dc1ab73fa1bce0bf52bc5467f13dae12dbf491c1af39",
}
VARIANTS = (
    ("color_positive.fff", 9, {},
     "public-3f-positive-history-index9/color-positive-history-index9.fff",
     "ae5eb27d01e8d0f4f928f3f77999893df3bdefc7f5d279c1f5968b9f2b4d3dce"),
    ("black&white.fff", 18, {},
     "public-3f-bw-history-index18-v2/black-and-white-history-index18.fff",
     "2758eba3c58c8e33d312c85d9c7e8436f4bd8c2f53368c01b475414f6b240ce0"),
    ("black&white.fff", 17, {},
     "public-3f-bw-shadow-boundary-v1/black-and-white-history-index17-shadow0.fff",
     "a662ce82eee5865778a94c44346c494cfa7d4c25d08e9f8f5b73d9fc494ed835"),
    ("black&white.fff", 17, {"Gray": (128, 127, 128, 128)},
     "public-3f-c519-next-gray127-v1/black-and-white-index17-shadow0-gray-r127.fff",
     "9e975200eb3e24395a063e75aa506cf9f9a933902d381cadb5e175e82bbf9d83"),
    ("black&white.fff", 17, {"Gray": (128, 128, 127, 128)},
     "public-3f-c519-next-gray2-127-v1/black-and-white-index17-shadow0-gray-g127.fff",
     "bc5b0cbfcffb642d8c2c8abe9f0834586df78b9be5df018b2aec7ca0e507e615"),
    ("black&white.fff", 17, {"Highlight": (15040, 15104, 15040, 15040)},
     "public-3f-c519-next-highlight15104-v1/black-and-white-index17-shadow0-gray128-highlight-r15104.fff",
     "74f3646f4acbddcb49f8a60f1fafac68db962d4a0387bdfa947537bcd43d008b"),
    ("black&white.fff", 17, {"Shadow": (0, 0, 0, 9),
                           "Gray": (128, 128, 127, 128),
                           "Highlight": (15040, 15104, 15040, 15040)},
     "public-3f-c519-mixed-anchors-v1/black-and-white-index17-mixed-anchors.fff",
     "5ab0a70e3642edd515dc822b5d56077ad220b5813661fd78b9b44b36b1b06f20"),
)


def rebuild(original, current, changes):
    offset, size = c519_allocation(original)
    length = struct.unpack_from(">I", original, offset)[0]
    xml = original[offset + 4:offset + 4 + length]
    xml, count = re.subn(
        rb"(<key>CurrentIx</key>\s*<integer>)\d+(</integer>)",
        lambda match: match[1] + str(current).encode() + match[2], xml,
    )
    assert count == 1
    records = list(re.finditer(rb"^\t\t<dict>\n.*?^\t\t</dict>", xml, re.M | re.S))
    selected = records[current]
    correction = selected[0]
    for field, values in changes.items():
        pattern = rb"(<key>" + field.encode() + rb"</key>\s*<array>)(.*?)(</array>)"
        match = re.search(pattern, correction, re.S)
        assert match is not None
        numbers = iter(values)
        payload, count = re.subn(
            rb"<integer>\d+</integer>",
            lambda _: f"<integer>{next(numbers)}</integer>".encode(), match[2],
        )
        assert count == len(values)
        correction = correction[:match.start(2)] + payload + correction[match.end(2):]
    xml = xml[:selected.start()] + correction + xml[selected.end():]
    payload = struct.pack(">I", len(xml)) + xml
    assert len(payload) <= size
    return original[:offset] + payload + bytes(size - len(payload)) + original[offset + size:]


def restore(samples, output):
    rows = []
    for name, current, changes, relative, expected in VARIANTS:
        original = (samples / name).read_bytes()
        assert hashlib.sha256(original).hexdigest() == SOURCES[name], name
        reconstructed = rebuild(original, current, changes)
        digest = hashlib.sha256(reconstructed).hexdigest()
        assert digest == expected, (relative, digest, expected)
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            assert hashlib.sha256(target.read_bytes()).hexdigest() == expected, target
        else:
            target.write_bytes(reconstructed)
        rows.append({"source": name, "source_sha256": SOURCES[name],
                     "current_ix": current, "changes": changes,
                     "path": relative, "sha256": digest})
    result = {"scope": "Byte-identical source restoration only; no native outputs generated.",
              "variants": rows}
    (output / "restored-variants.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    print(json.dumps(restore(options.samples, options.output), indent=2))
