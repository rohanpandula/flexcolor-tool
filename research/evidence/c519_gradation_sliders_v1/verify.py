#!/usr/bin/env python3
"""Standard-library verifier for selected-C519 GradationSliders evidence."""

from __future__ import annotations

import gzip
import hashlib
import json
import plistlib
import struct
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
LABELS = (
    "missing-baseline", "apply-true-control", "apply-true-zero",
    "axis0-10", "axis1-10", "axis2-10",
)
MODES = ("reference", "chain", "lut")
EXPECTED_PAYLOADS = {
    "missing-baseline": (None, None),
    "apply-true-control": (True, None),
    "apply-true-zero": (True, [0, 0, 0]),
    "axis0-10": (True, [10, 0, 0]),
    "axis1-10": (True, [0, 10, 0]),
    "axis2-10": (True, [0, 0, 10]),
}
SOURCE_SHA256 = {
    "missing-baseline": "5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426",
    "apply-true-control": "0a4bf9415dd3b962a84ca2a7676a810032d5cbb69fa42122959e6b5bf977fa8e",
    "apply-true-zero": "5c30bec21e6395340b757d43037405301317dc2bfbf22504077edc53d3a6de03",
    "axis0-10": "341d48456411699b41760c70db290565d69527c81fcc01525433f675cba8fe63",
    "axis1-10": "60e00ffaf73c4d16aefb0ad7a2c0e07e2bb005cd2bdd58b31cd68b4040f72b18",
    "axis2-10": "7ed08a58f0838002d01df164e124238029d61d6ed42255f6967e503085a5cbba",
}
OUTSIDE = "63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258"
TIFF_SHA256 = "b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e"
CHAIN_SHA256 = "798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59"
LUT_SHA256 = "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743"
PRISTINE = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"


def fail(message: str) -> None:
    raise SystemExit(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(name: str) -> dict[str, Any]:
    try:
        value = json.loads((ROOT / name).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        fail(f"cannot read {name}: {error}")
    if not isinstance(value, dict):
        fail(f"{name} must contain one object")
    return value


def load_members(manifest: dict[str, Any]) -> dict[str, bytes]:
    records = manifest.get("files")
    if not isinstance(records, dict):
        fail("manifest files must be an object")
    expected = set(records) | {"manifest.json"}
    actual = {path.name for path in ROOT.iterdir() if path.is_file()}
    if actual != expected:
        fail(f"bundle membership drift: missing={sorted(expected-actual)} extra={sorted(actual-expected)}")
    payloads: dict[str, bytes] = {}
    for name, record in records.items():
        if Path(name).name != name or name.startswith("."):
            fail(f"unsafe bundle member: {name!r}")
        stored = (ROOT / name).read_bytes()
        if len(stored) != record.get("stored_bytes") or sha256(stored) != record.get("stored_sha256"):
            fail(f"stored evidence drift: {name}")
        compression = record.get("compression")
        if compression == "none":
            original = stored
        elif compression == "gzip-9-mtime-0":
            if stored[:3] != b"\x1f\x8b\x08" or stored[4:8] != b"\0\0\0\0":
                fail(f"nondeterministic gzip header: {name}")
            try:
                original = gzip.decompress(stored)
            except (EOFError, OSError) as error:
                fail(f"invalid gzip member {name}: {error}")
        else:
            fail(f"unsupported compression: {name}")
        if len(original) != record.get("original_bytes") or sha256(original) != record.get("original_sha256"):
            fail(f"original evidence drift: {name}")
        payloads[name] = original
    return payloads


def c519_allocation(data: bytes) -> tuple[int, int]:
    order = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else ""
    if not order or struct.unpack_from(order + "H", data, 2)[0] != 42:
        fail("source is not classic TIFF")
    ifd = struct.unpack_from(order + "I", data, 4)[0]
    count = struct.unpack_from(order + "H", data, ifd)[0]
    for index in range(count):
        tag, kind, size, offset = struct.unpack_from(order + "HHII", data, ifd + 2 + 12 * index)
        if tag == 0xC519:
            if kind != 1 or size <= 4 or offset + size > len(data):
                fail("invalid C519 allocation")
            return offset, size
    fail("source has no C519 allocation")


def correction(data: bytes) -> dict[str, Any]:
    offset, size = c519_allocation(data)
    length = struct.unpack_from(">I", data, offset)[0]
    if length > size - 4:
        fail("C519 plist exceeds allocation")
    document = plistlib.loads(data[offset + 4 : offset + 4 + length])
    current, records = document.get("CurrentIx"), document.get("ImageSettings")
    if type(current) is not int or not isinstance(records, list) or not 0 <= current < len(records):
        fail("invalid selected C519 record")
    value = records[current].get("ImageCorrection")
    if not isinstance(value, dict):
        fail("selected C519 record has no ImageCorrection")
    return value


def semantic_difference(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    return {key: [baseline.get(key), current.get(key)] for key in sorted(set(baseline) | set(current)) if baseline.get(key) != current.get(key)}


def verify_sources(payloads: dict[str, bytes], session: dict[str, Any]) -> None:
    baseline = payloads["missing-baseline.fff.gz"]
    base_offset, base_size = c519_allocation(baseline)
    sources = {"missing-baseline": baseline}
    for label in LABELS[1:]:
        replacement = payloads[f"{label}.c519.gz"]
        if len(replacement) != base_size:
            fail(f"{label}: C519 replacement byte count drifted")
        sources[label] = baseline[:base_offset] + replacement + baseline[base_offset + base_size:]
    base_outside = baseline[:base_offset] + baseline[base_offset + base_size:]
    if sha256(base_outside) != OUTSIDE:
        fail("baseline bytes outside C519 drifted")
    base_correction = correction(baseline)
    if "ApplySliders" in base_correction or "GradationSliders" in base_correction:
        fail("baseline unexpectedly contains slider keys")
    for label, data in sources.items():
        if sha256(data) != SOURCE_SHA256[label]:
            fail(f"{label}: source hash drifted")
        offset, size = c519_allocation(data)
        outside = data[:offset] + data[offset + size:]
        if (offset, size) != (base_offset, base_size) or outside != base_outside:
            fail(f"{label}: differential escaped C519")
        current = correction(data)
        gate, sliders = EXPECTED_PAYLOADS[label]
        if label == "missing-baseline":
            expected_difference = {}
        else:
            if type(current.get("ApplySliders")) is not bool or current["ApplySliders"] is not gate:
                fail(f"{label}: ApplySliders type/value drifted")
            if sliders is None:
                if "GradationSliders" in current:
                    fail(f"{label}: unexpected GradationSliders")
            elif (not isinstance(current.get("GradationSliders"), list)
                  or len(current["GradationSliders"]) != 3
                  or any(type(value) is not int for value in current["GradationSliders"])
                  or current["GradationSliders"] != sliders):
                fail(f"{label}: GradationSliders type/value drifted")
            expected_difference = {"ApplySliders": [None, True]}
            if sliders is not None:
                expected_difference["GradationSliders"] = [None, sliders]
        observed = semantic_difference(base_correction, current)
        if observed != expected_difference or session["sources"][label]["semantic_difference"] != observed:
            fail(f"{label}: selected-C519 semantics drifted")


def tiff_pixels(data: bytes) -> bytes:
    order = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else ""
    if not order or struct.unpack_from(order + "H", data, 2)[0] != 42:
        fail("canonical native output is not classic TIFF")
    ifd = struct.unpack_from(order + "I", data, 4)[0]
    count = struct.unpack_from(order + "H", data, ifd)[0]
    entries: dict[int, tuple[int, int, bytes]] = {}
    widths, formats = {1: 1, 3: 2, 4: 4}, {1: "B", 3: "H", 4: "I"}
    for index in range(count):
        entry = ifd + 2 + 12 * index
        tag, kind, number = struct.unpack_from(order + "HHI", data, entry)
        if kind not in widths:
            continue
        length = widths[kind] * number
        if length <= 4:
            raw = data[entry + 8:entry + 8 + length]
        else:
            offset = struct.unpack_from(order + "I", data, entry + 8)[0]
            raw = data[offset:offset + length]
        if len(raw) != length:
            fail(f"truncated TIFF tag {tag}")
        entries[tag] = (kind, number, raw)

    def values(tag: int, default: tuple[int, ...] | None = None) -> tuple[int, ...]:
        if tag not in entries:
            if default is None:
                fail(f"native TIFF lacks tag {tag}")
            return default
        kind, number, raw = entries[tag]
        return struct.unpack(order + formats[kind] * number, raw)

    if values(256) != (40,) or values(257) != (24,) or values(258) != (16, 16, 16):
        fail("native TIFF geometry/sample depth drifted")
    if values(259) != (1,) or values(262) != (2,) or values(277) != (3,) or values(284, (1,)) != (1,):
        fail("native TIFF RGB structure drifted")
    offsets, counts = values(273), values(279)
    if len(offsets) != len(counts):
        fail("native TIFF strip table drifted")
    stored = b"".join(data[offset:offset + size] for offset, size in zip(offsets, counts))
    if len(stored) != 5760:
        fail("native TIFF pixel byte count drifted")
    return b"".join(struct.pack("<H", value[0]) for value in struct.iter_unpack(order + "H", stored))


def replay(chain: bytes, luts: bytes, pixels: bytes) -> str:
    serializer = [item[0] for item in struct.iter_unpack("<H", chain[11520:])]
    native = [item[0] for item in struct.iter_unpack("<H", pixels)]
    tables = [[item[0] for item in struct.iter_unpack("<H", luts[c * 32768:(c + 1) * 32768])] for c in range(3)]
    mapped = []
    for index, value in enumerate(serializer):
        if value >> 2 >= 16384:
            fail("serializer index exceeds LUT domain")
        mapped.append(tables[index % 3][value >> 2])
    if any(((value << 2) & 0xFFFF) != native[index] for index, value in enumerate(mapped)):
        fail("captured serializer tail replay differs from native TIFF")
    return sha256(b"".join(struct.pack("<H", value) for value in mapped))


def main() -> None:
    manifest, session = read_json("manifest.json"), read_json("session.json")
    if manifest.get("schema_version") != 1 or session.get("schema_version") != 1:
        fail("evidence schema version drift")
    payloads = load_members(manifest)
    verify_sources(payloads, session)
    tiff, chain, luts = payloads["native.tif.gz"], payloads["rgb-chain.bin.gz"], payloads["rgb-luts.bin.gz"]
    if (sha256(tiff), sha256(chain), sha256(luts)) != (TIFF_SHA256, CHAIN_SHA256, LUT_SHA256):
        fail("canonical native capture hash drift")
    if len(chain) != 17280 or len(luts) != 98304:
        fail("canonical chain/LUT byte count drift")
    pixels = tiff_pixels(tiff)
    if session["canonical"]["native_pixels_sha256"] != sha256(pixels):
        fail("native pixel hash drift")
    stage_hashes = [sha256(chain[index * 5760:(index + 1) * 5760]) for index in range(3)]
    if stage_hashes != session["canonical"]["chain_stage_sha256"]:
        fail("three-stage hash drift")
    lut_hashes = [sha256(luts[index * 32768:(index + 1) * 32768]) for index in range(3)]
    if lut_hashes != session["canonical"]["lut_channel_sha256"]:
        fail("LUT channel hash drift")
    rgb14_hash = replay(chain, luts, pixels)
    if rgb14_hash != session["canonical"]["tail_replay"]["rgb14_sha256"]:
        fail("tail replay RGB14 hash drift")

    captures = session.get("captures")
    if set(captures) != set(LABELS):
        fail("logical capture cell set drift")
    for label in LABELS:
        if set(captures[label]) != set(MODES):
            fail(f"{label}: logical capture mode set drift")
        for mode in MODES:
            record = captures[label][mode]
            if record.get("native_tiff_sha256") != TIFF_SHA256:
                fail(f"{label}/{mode}: hook transparency drift")
            if mode == "chain" and record.get("rgb_chain_sha256") != CHAIN_SHA256:
                fail(f"{label}: chain identity drift")
            if mode == "lut" and record.get("rgb_luts_sha256") != LUT_SHA256:
                fail(f"{label}: LUT identity drift")
            if type(record.get("attempt")) is not int or not 1 <= record["attempt"] <= 3:
                fail(f"{label}/{mode}: invalid successful attempt")
    proof = session.get("restore_proof")
    if proof != {"body_status": 0, "cleanup_status": 0, "live_dll_sha256": PRISTINE,
                  "prehook_dll_sha256": PRISTINE, "prefix_open": False,
                  "staged_artifacts_absent": True, "lock_absent": True}:
        fail("DLL/prefix restore proof drift")
    required_acceptance = {
        "six_isolated_selected_c519_sources", "eighteen_successful_native_runs",
        "all_hooked_tiffs_byte_identical", "all_three_stage_chains_identical",
        "all_serializer_luts_identical", "all_tail_replays_exact", "dll_restore_exact",
    }
    acceptance = session.get("acceptance")
    if set(acceptance) != required_acceptance or not all(acceptance.values()):
        fail("campaign acceptance drift")
    print(json.dumps({
        "status": "exact GradationSliders six-cell evidence verified offline",
        "cells": len(LABELS), "logical_native_runs": len(LABELS) * len(MODES),
        "canonical_tiff_sha256": TIFF_SHA256, "canonical_chain_sha256": CHAIN_SHA256,
        "canonical_luts_sha256": LUT_SHA256, "tail_replay_rgb14_sha256": rgb14_hash,
        "dll_restored": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
