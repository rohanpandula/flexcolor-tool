#!/usr/bin/env python3
"""Verify the preserved NoiseFilterBias-zero native evidence offline."""

from __future__ import annotations

from io import BytesIO
import gzip
import hashlib
import json
from pathlib import Path
import plistlib
import re
import struct

from PIL import Image


ROOT = Path(__file__).resolve().parent
PRISTINE = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
TIFF_SHA256 = "b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def key_values(data: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in data.decode("ascii").splitlines():
        key, separator, value = line.partition("=")
        assert separator and key and key not in result
        result[key] = value
    return result


def c519(data: bytes) -> tuple[dict, int, int]:
    order = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else ""
    assert order and struct.unpack_from(order + "H", data, 2)[0] == 42
    ifd = struct.unpack_from(order + "I", data, 4)[0]
    count = struct.unpack_from(order + "H", data, ifd)[0]
    for index in range(count):
        tag, kind, size, offset = struct.unpack_from(
            order + "HHII", data, ifd + 2 + 12 * index
        )
        if tag == 0xC519:
            assert kind == 1 and size > 4 and offset + size <= len(data)
            length = struct.unpack_from(">I", data, offset)[0]
            assert length <= size - 4
            document = plistlib.loads(data[offset + 4 : offset + 4 + length])
            return document, offset, size
    raise AssertionError("C519 is absent")


def selected_correction(document: dict) -> dict:
    index = document["CurrentIx"]
    assert type(index) is int
    correction = document["ImageSettings"][index]["ImageCorrection"]
    assert type(correction) is dict
    return correction


def main() -> None:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    session = json.loads((ROOT / "session.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "flexcolor-c519-noise-filter-bias-zero-evidence-v1"
    assert session["schema"] == "flexcolor-c519-noise-filter-bias-zero-session-v1"
    expected_names = set(manifest["artifacts"]) | {
        "README.md", "manifest.json", "session.json", "verify.py"
    }
    assert {path.name for path in ROOT.iterdir()} == expected_names

    raw: dict[str, bytes] = {}
    for name, expected in manifest["artifacts"].items():
        compressed = (ROOT / name).read_bytes()
        assert len(compressed) == expected["gzip_bytes"]
        assert sha256(compressed) == expected["gzip_sha256"]
        payload = gzip.decompress(compressed)
        assert len(payload) == expected["raw_bytes"]
        assert sha256(payload) == expected["raw_sha256"]
        raw[name] = payload

    baseline = raw["baseline.fff.gz"]
    source = raw["dust-true-bias-0.fff.gz"]
    baseline_doc, baseline_offset, baseline_size = c519(baseline)
    source_doc, source_offset, source_size = c519(source)
    assert (baseline_offset, baseline_size) == (source_offset, source_size) == (78, 400000)
    assert baseline[:baseline_offset] + baseline[baseline_offset + baseline_size :] == (
        source[:source_offset] + source[source_offset + source_size :]
    )
    before = selected_correction(baseline_doc)
    after = dict(selected_correction(source_doc))
    assert "ApplyDust" not in before and "NoiseFilterBias" not in before
    assert type(after.pop("ApplyDust")) is bool
    bias = after.pop("NoiseFilterBias")
    assert type(bias) is int and bias == 0
    assert after == before

    reference = raw["reference-native.tif.gz"]
    hooked = raw["hook-native.tif.gz"]
    assert reference == hooked
    assert sha256(reference) == TIFF_SHA256 and len(reference) == 6316
    assert reference == raw["attempt-1-reference-output.tif.gz"]
    assert hooked == raw["attempt-2-hook-output.tif.gz"]
    with Image.open(BytesIO(reference)) as image:
        image.load()
        assert image.format == "TIFF" and image.size == (40, 24) and image.mode == "RGB"
        assert tuple(image.tag_v2[258]) == (16, 16, 16)

    stdout = raw["nfb-cave-v3.stdout.gz"]
    match = re.fullmatch(
        rb"schema=nfb-cave-reader-v3 pid=([0-9]+) module_base=70000000 "
        rb"rva=00aec800 bytes=256 data=([0-9a-f]{512})\r\n",
        stdout,
    )
    assert match and int(match.group(1)) > 0
    record = bytes.fromhex(match.group(2).decode("ascii"))
    assert sha256(record) == session["record_sha256"]
    u32 = lambda offset: struct.unpack_from("<I", record, offset)[0]
    s32 = lambda offset: struct.unpack_from("<i", record, offset)[0]
    assert record[:4] == b"NFB3" and (u32(4), u32(8), u32(12)) == (3, 256, 4)
    assert tuple(u32(offset) for offset in (0x14, 0x18, 0x1C, 0x20)) == (0, 1, 0, 0)
    assert u32(0x44) != 0
    assert (u32(0x48), s32(0x4C), u32(0x50), u32(0x54)) == (1, 0, 0, 0)
    assert tuple(u32(offset) for offset in range(0x58, 0x64, 4)) == (0, 0, 0)
    assert tuple(u32(offset) for offset in range(0xC0, 0xDC, 4)) == (
        0x7002CAD0, 0x70338732, 0x70339450, 0x70616A30,
        0x70339459, 0x7070FEC0, 0x00AEC800,
    )

    status = key_values(raw["nfb-cave-v3.status.gz"])
    assert status["requested"] == status["invoked"] == "yes"
    assert status["result"] == "complete" and status["returncode"] == "0"
    assert status["stdout_bytes"] == str(len(stdout))
    assert status["stdout_sha256"] == sha256(stdout)
    reference_status = key_values(raw["attempt-1-reference-nfb-cave-v3.status.gz"])
    assert reference_status["requested"] == reference_status["invoked"] == "no"
    assert reference_status["result"] == "not-requested"
    assert raw["attempt-1-reference-nfb-cave-v3.stdout.gz"] == b""

    events = []
    for line in raw["attempts.tsv.gz"].decode("utf-8").splitlines():
        if line and not line.startswith("#"):
            events.append(dict(field.split("=", 1) for field in line.split()))
    assert [(row["event"], row["n"], row["mode"]) for row in events] == [
        ("START", "1", "reference"), ("END", "1", "reference"),
        ("START", "2", "hook"), ("END", "2", "hook"),
    ]
    assert events[1]["runner_status"] == events[3]["runner_status"] == "0"

    cleanup = key_values(raw["cleanup-report.txt.gz"])
    required_cleanup = {
        "body_status": "0", "physical_attempts": "2", "successful_sessions": "2",
        "live_sha256": PRISTINE, "prehook_sha256": PRISTINE,
        "prefix_open": "no", "staged_source_absent": "yes",
        "staged_output_absent": "yes", "staged_reader_helper_absent": "yes",
        "staged_reader_stdout_absent": "yes", "staged_reader_status_absent": "yes",
        "lock_absent": "yes", "cleanup_status": "0",
    }
    assert cleanup == required_cleanup

    preflight = json.loads(raw["preflight.json.gz"])
    assert preflight["prepared_tree_sha256"] == (
        "9941f9086e06bc6938d67862e027a60b7e59c42a3fa86164db088ab001cb0eec"
    )
    assert preflight["hook"]["sha256"] == (
        "48e58be4d0c56ba44676ac72bc8baabe0db2d5e7e08c69e1ad26f5e893cc941c"
    )
    assert preflight["hook"]["target_side_winapi_calls"] == 0
    assert preflight["external_reader"]["process_access"] == [
        "PROCESS_QUERY_INFORMATION", "PROCESS_VM_READ"
    ]
    assert preflight["external_reader"]["mutating_imports"] == []

    body = raw["body.log.gz"].decode("utf-8")
    assert body.count("SESSION_SUCCESS") == 2 and "BODY_READY" in body
    assert "FINAL_VERIFICATION_FAILED status=98" in body
    assert session["record"]["classification"] == "request-94-alternate-arm-no-vcall"
    print(
        "verified: 2/2 sessions, byte-identical TIFF, NFB3 flags=0x04 "
        "(request+0x94 alternate arm; no CRGB VCALL), pristine cleanup"
    )


if __name__ == "__main__":
    main()
