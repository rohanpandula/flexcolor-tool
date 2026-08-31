#!/usr/bin/env python3
"""Standard-library verifier for selected-C519 RemoveCast evidence."""

from __future__ import annotations

import gzip
import hashlib
import json
import plistlib
import struct
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
LABELS = ("missing-baseline", "s0-h1", "s1-h0", "s1-h1", "s0-h0")
MODES = ("reference", "chain", "lut")
EXPECTED_PAYLOADS = {
    "missing-baseline": (None, None),
    "s0-h1": (False, True),
    "s1-h0": (True, False),
    "s1-h1": (True, True),
    "s0-h0": (False, False),
}
SOURCE_SHA256 = {
    "missing-baseline": "4f4754e9fca0721e5b2b6a6f1d2d4dca72e9c816668aa81611f4b9dca1a0580e",
    "s0-h1": "504ca88795e3fc4f10f1f03259a234a2d3dbc9309be41ca40e433a98e4dd2cbc",
    "s1-h0": "5f850d1f1e7dbbc6671acddbf6cf5a9fae0d3c74232020d1e71d20abcf8857cb",
    "s1-h1": "1d612c0f942aeada60f0d35748d0a6b56e43b02febb3919784a4f4e0104b8fa5",
    "s0-h0": "e3b4fe369e665c79e29c922b4dd260146a5ed33094697fda860fc57ce3506b9a",
}
OUTSIDE = "63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258"
TIFF_SHA256 = "2f5f7f26dcfd32804aef02f051da355b3c7d3af0af02271f65747628120c87c7"
CHAIN_SHA256 = "798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59"
LUT_SHA256 = "0f5664218795c6215447f07554e77375431b5a09c4dd814fc16e395a4c669ee6"
PRISTINE = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
HOOK_SHA256 = {
    "reference": "14604c2db48aa8840ba0ec216d627eaab529ebaa9e933e9ee266664f6f42ee63",
    "chain": "f2345851d59eca65e654c1a8b36acab58668d08791e7d4522fd62464fbe134f7",
    "lut": "7d7a68251029c4d26fd3de73d369d22623be0e604a02171761401a76766d98f6",
}
EXPECTED_PROVENANCE = {
    "body_log_sha256": "da29d32642255fdb6238e5c6a359aaefcdbc00430ac4cc9b8fb022b2a281a6c7",
    "build_sources_sha256": "9824cc10355ae9da4ac592b932894a7de923658bdeb054d5bfddc4ae286b5274",
    "campaign_verification_sha256": "ec759598a000c71ac03edb75281bfabe4468375066eb680657e7e0cd528dc0b9",
    "chain_hook_dll_sha256": "f2345851d59eca65e654c1a8b36acab58668d08791e7d4522fd62464fbe134f7",
    "cleanup_log_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "cleanup_report_sha256": "7185d2fae0845d5f81562282bb828f1bb3698f338ae01ec90dbd696cc29fdedc",
    "corrected_campaign_verifier_sha256": "ed7fbbbc5924ddf064efc7b339a50cb1221adaad4cc113c7e25bed6d7478bbf3",
    "deep_trace_source_sha256": "3c6f56fff35c9e38747d30c0e855d10049f6d76b6a529c7dd9ec7e5114822974",
    "forced_manager_builder_sha256": "76f43ed7771b17054c94ced1229d71db0f399b7c6e3a59cb77e53a88001f4a5c",
    "forced_manager_runner_sha256": "14ee32c148cb65e57fe4658120d1533502f700f6b029ceb848b2c572521ced73",
    "lut_hook_dll_sha256": "7d7a68251029c4d26fd3de73d369d22623be0e604a02171761401a76766d98f6",
    "oracle_wrapper_verifier_sha256": "ca7a9db1fb705c4834a0de86113971e26a20225720cd8b2cf16d5432af160844",
    "preflight_sha256": "37e4b0c52ea1b820fc2810d50306170222fd37d9217b9e63aae3fa0f23682a46",
    "pristine_flexcolor_dll_sha256": PRISTINE,
    "reference_hook_dll_sha256": "14604c2db48aa8840ba0ec216d627eaab529ebaa9e933e9ee266664f6f42ee63",
    "restore_log_sha256": "28ab1afddd744e747d9a53370dc80ebcece7e274a6d595a992e3d4703305ae76",
    "run_exact_tiff_sha256": "3b38588a819407862e368e0cfb61fa5bc6bf04e474fa326a835a30c264976179",
    "run_oracle_sha256": "668ec33aff1b153a3e10481bb4454d8d228f7545611e8804d50761f532cda6ed",
    "source_manifest_sha256": "e3576fc4ef1bd45d03466ebe13b0e95102920553de265232650e9c0910d4beb7",
}
BODY_STATUS_CONTEXT = (
    "all native captures completed; wrapper status 61 came only from the superseded "
    "whole-file TIFF expectation before metadata-aware offline verification"
)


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
    try:
        document = plistlib.loads(data[offset + 4 : offset + 4 + length])
    except plistlib.InvalidFileException as error:
        fail(f"invalid C519 plist: {error}")
    current, records = document.get("CurrentIx"), document.get("ImageSettings")
    if type(current) is not int or not isinstance(records, list) or not 0 <= current < len(records):
        fail("invalid selected C519 record")
    value = records[current].get("ImageCorrection")
    if not isinstance(value, dict):
        fail("selected C519 record has no ImageCorrection")
    return value


def semantic_difference(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    return {
        key: [baseline.get(key), current.get(key)]
        for key in sorted(set(baseline) | set(current))
        if baseline.get(key) != current.get(key)
    }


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
    baseline_correction = correction(baseline)
    for key in ("RemoveCastShadow", "RemoveCastHighlight"):
        if key in baseline_correction:
            fail(f"baseline unexpectedly contains {key}")
    for label, data in sources.items():
        if sha256(data) != SOURCE_SHA256[label]:
            fail(f"{label}: reconstructed source hash drifted")
        offset, size = c519_allocation(data)
        outside = data[:offset] + data[offset + size:]
        if (offset, size) != (base_offset, base_size) or outside != base_outside:
            fail(f"{label}: differential escaped C519")
        current = correction(data)
        shadow, highlight = EXPECTED_PAYLOADS[label]
        if label == "missing-baseline":
            expected_difference: dict[str, Any] = {}
        else:
            if (type(current.get("RemoveCastShadow")) is not bool
                    or current["RemoveCastShadow"] is not shadow
                    or type(current.get("RemoveCastHighlight")) is not bool
                    or current["RemoveCastHighlight"] is not highlight):
                fail(f"{label}: RemoveCast type/value drifted")
            expected_difference = {
                "RemoveCastHighlight": [None, highlight],
                "RemoveCastShadow": [None, shadow],
            }
        observed = semantic_difference(baseline_correction, current)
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
    return b"".join(struct.pack("<H", item[0]) for item in struct.iter_unpack(order + "H", stored))


def replay(chain: bytes, luts: bytes, pixels: bytes) -> str:
    serializer = [item[0] for item in struct.iter_unpack("<H", chain[11520:])]
    native = [item[0] for item in struct.iter_unpack("<H", pixels)]
    tables = [
        [item[0] for item in struct.iter_unpack("<H", luts[channel * 32768:(channel + 1) * 32768])]
        for channel in range(3)
    ]
    mapped = []
    for index, value in enumerate(serializer):
        if value >> 2 >= 16384:
            fail("serializer index exceeds LUT domain")
        mapped.append(tables[index % 3][value >> 2])
    differences = sum(((value << 2) & 0xFFFF) != native[index] for index, value in enumerate(mapped))
    if differences:
        fail(f"captured serializer tail replay differs in {differences}/2880 components")
    return sha256(b"".join(struct.pack("<H", value) for value in mapped))


def main() -> None:
    manifest, session = read_json("manifest.json"), read_json("session.json")
    if manifest.get("schema_version") != 1 or session.get("schema_version") != 1:
        fail("evidence schema version drift")
    payloads = load_members(manifest)
    verify_sources(payloads, session)
    tiff = payloads["native.tif.gz"]
    chain = payloads["rgb-chain.bin.gz"]
    luts = payloads["rgb-luts.bin.gz"]
    if (sha256(tiff), sha256(chain), sha256(luts)) != (TIFF_SHA256, CHAIN_SHA256, LUT_SHA256):
        fail("canonical native capture hash drift")
    if len(chain) != 17280 or len(luts) != 98304:
        fail("canonical chain/LUT byte count drift")
    pixels = tiff_pixels(tiff)
    canonical = session.get("canonical")
    if canonical.get("native_pixels_sha256") != sha256(pixels):
        fail("native pixel hash drift")
    decoded_rgb8 = bytes(item[0] >> 8 for item in struct.iter_unpack("<H", pixels))
    if canonical.get("decoded_rgb8_sha256") != sha256(decoded_rgb8):
        fail("decoded RGB8 hash drift")
    stage_hashes = [sha256(chain[index * 5760:(index + 1) * 5760]) for index in range(3)]
    if stage_hashes != canonical.get("chain_stage_sha256"):
        fail("three-stage hash drift")
    lut_hashes = [sha256(luts[index * 32768:(index + 1) * 32768]) for index in range(3)]
    if lut_hashes != canonical.get("lut_channel_sha256"):
        fail("complete LUT channel hash drift")
    rgb14_hash = replay(chain, luts, pixels)
    tail = canonical.get("tail_replay")
    if tail != {"different_components": 0, "total_components": 2880, "rgb14_sha256": rgb14_hash}:
        fail("tail replay metadata drift")

    captures = session.get("captures")
    if not isinstance(captures, dict) or set(captures) != set(LABELS):
        fail("logical capture cell set drift")
    for label in LABELS:
        if set(captures[label]) != set(MODES):
            fail(f"{label}: logical capture mode set drift")
        for mode in MODES:
            record = captures[label][mode]
            if record.get("native_tiff_sha256") != TIFF_SHA256:
                fail(f"{label}/{mode}: hook transparency drift")
            if record.get("hook_dll_sha256") != HOOK_SHA256[mode]:
                fail(f"{label}/{mode}: hook DLL identity drift")
            run_log_hash = record.get("run_log_sha256")
            if not isinstance(run_log_hash, str) or len(run_log_hash) != 64:
                fail(f"{label}/{mode}: run-log hash missing")
            if mode == "chain" and record.get("rgb_chain_sha256") != CHAIN_SHA256:
                fail(f"{label}: stage-chain identity drift")
            if mode == "lut" and record.get("rgb_luts_sha256") != LUT_SHA256:
                fail(f"{label}: complete-LUT identity drift")
            if record.get("attempt") != 1:
                fail(f"{label}/{mode}: expected exactly one successful first attempt")

    expected_scope = {
        "active_size": [40, 24],
        "path": "B4C3",
        "stored_histogram_replay": True,
        "remove_cast_flags_inert_for_stored_histogram_replay": True,
        "automatic_endpoint_branch_classified": False,
        "automatic_endpoint_branch_note": (
            "unexercised; these captures do not classify automatic shadow/highlight endpoint derivation"
        ),
    }
    if session.get("scope") != expected_scope:
        fail("stored-histogram/automatic-endpoint scope drift")
    expected_proof = {
        "campaign_body_status": 61,
        "body_status_context": BODY_STATUS_CONTEXT,
        "cleanup_status": 0,
        "live_dll_sha256": PRISTINE,
        "prehook_dll_sha256": PRISTINE,
        "prefix_open": False,
        "staged_artifacts_absent": True,
        "lock_absent": True,
    }
    if session.get("restore_proof") != expected_proof:
        fail("DLL/prefix cleanup proof drift")
    if session.get("native_provenance") != EXPECTED_PROVENANCE:
        fail("native-session provenance drift")
    required_acceptance = {
        "five_isolated_selected_c519_sources",
        "fifteen_successful_native_runs",
        "corrected_offline_verification_exact",
        "all_hooked_tiffs_byte_identical",
        "all_three_stage_chains_identical",
        "all_serializer_luts_identical",
        "all_tail_replays_exact",
        "dll_restore_exact",
        "auto_endpoint_branch_explicitly_unclassified",
    }
    acceptance = session.get("acceptance")
    if not isinstance(acceptance, dict) or set(acceptance) != required_acceptance or not all(acceptance.values()):
        fail("campaign acceptance drift")
    print(json.dumps({
        "status": "exact RemoveCast stored-histogram five-cell evidence verified offline",
        "cells": len(LABELS),
        "logical_native_runs": len(LABELS) * len(MODES),
        "canonical_tiff_sha256": TIFF_SHA256,
        "canonical_chain_sha256": CHAIN_SHA256,
        "canonical_luts_sha256": LUT_SHA256,
        "tail_replay_differences": "0/2880",
        "tail_replay_rgb14_sha256": rgb14_hash,
        "dll_restored": True,
        "automatic_endpoint_branch_classified": False,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
