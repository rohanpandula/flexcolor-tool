#!/usr/bin/env python3
"""Standard-library verifier for selected-C519 metadata evidence."""

from __future__ import annotations

import copy
import gzip
import hashlib
import json
import plistlib
import struct
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
LABELS = (
    "m1-missing",
    "m1-stream-0",
    "m1-stream-10",
    "m1-stream-11",
    "m1-stream-12",
    "m1-colormodel-0",
    "m1-colormodel-1",
    "m1-genuine-both",
    "m0-missing",
    "m0-colormodel-0",
    "m0-colormodel-1",
)
MODES = ("reference", "state-chain", "lut")
CHANGES = {
    "m1-missing": {},
    "m1-stream-0": {"streamableVersion": [None, 0]},
    "m1-stream-10": {"streamableVersion": [None, 10]},
    "m1-stream-11": {"streamableVersion": [None, 11]},
    "m1-stream-12": {"streamableVersion": [None, 12]},
    "m1-colormodel-0": {"ColorModel": [None, 0]},
    "m1-colormodel-1": {"ColorModel": [None, 1]},
    "m1-genuine-both": {
        "ColorModel": [None, 0],
        "streamableVersion": [None, 11],
    },
    "m0-missing": {"Mode": [1, 0]},
    "m0-colormodel-0": {"ColorModel": [None, 0], "Mode": [1, 0]},
    "m0-colormodel-1": {"ColorModel": [None, 1], "Mode": [1, 0]},
}
SOURCE_SHA256 = {
    "m1-missing": "5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426",
    "m1-stream-0": "c66aef52da10d00e3a4435f72dab840c4558354a6a3d395c4b35bdc54e041abb",
    "m1-stream-10": "d7927c085b4f5ec1638662646c7195edae888b4cf3bfbb026eb0a67225900683",
    "m1-stream-11": "92e5cdcba97e50cf0b48bd2a33d17f4c3530f11ff7bf429f87b57ee307970692",
    "m1-stream-12": "d9dfd0be8749c9baef161122fe9c02421e13e972bff8c18b5d50ab5186ac4b39",
    "m1-colormodel-0": "25a8dd3bd9a75c4255d38e93ab35394452c0525b472237e53d0dc3c2088d6b75",
    "m1-colormodel-1": "1a50d84c409ca3fa32abbe9a73a56f23b1e367ec955d8561406ab98a5da422a4",
    "m1-genuine-both": "84961dffef10314624d3ee55ff13ce78ffca731e8cdcf2add46bfc7c724efa4a",
    "m0-missing": "9bdb5024ac7084a7734176db4cf1e4b4e3e6ebff8ca80d204eba0b788e0dfb0e",
    "m0-colormodel-0": "8bf214b986a5b4bb42fff47cbd4a120ab6b85793af7309aaacb1dea9194f2afb",
    "m0-colormodel-1": "8490f9641a7b730fa7b0c426669e3af94d53be167ef0219925b941c679e7ea67",
}
C519_SHA256 = {
    "m1-missing": "16dcdc4843ecde8d51c18e52899893fc88f609f17df31ec1f34cde6797ea78c5",
    "m1-stream-0": "8a53bff8a1db035e2980d768ae004825f370f528341e98be6ee351201cb4a0c1",
    "m1-stream-10": "79c7b9c08fdf82bbb07de71c22f7c2de2d08609261f86c90b30622e11aa1c362",
    "m1-stream-11": "7b4cb7ee5748ef673cf42d55f7bddbe44182161147110b394149f2aee613dfd4",
    "m1-stream-12": "db7e029b42b34b930f1a4b25066b6fc9ec1e45f071ba1c07c81ddefcef4ebd40",
    "m1-colormodel-0": "49bbe7473ba7f811b33e59e42d231b88841f3b968f7dceae2a459bd1e928bd34",
    "m1-colormodel-1": "d63d5f56171b3d545bbae2768260c20e9a8e10d07e3750130eb425ef2449e17a",
    "m1-genuine-both": "1d97795fa0685506f312a409780051be85888973c76b651009f435fc0b58cba7",
    "m0-missing": "e2fe86245cf992cd88a8ab20eb375b3e5830fdd186152a056513ef96702effc9",
    "m0-colormodel-0": "a032c99d357ae816098f0b17e6ddf96bcb7108c5935a3f9fcf1bd99453f06a39",
    "m0-colormodel-1": "5307418366ff542f794cff009d00b49a5f5766cff542e7c7e6ac12bf21007658",
}
STATE_FILE = {
    "m1-missing": "state-m1-cm0.bin",
    "m1-stream-0": "state-m1-cm0.bin",
    "m1-stream-10": "state-m1-cm0.bin",
    "m1-stream-11": "state-m1-cm0.bin",
    "m1-stream-12": "state-m1-cm0.bin",
    "m1-colormodel-0": "state-m1-cm0.bin",
    "m1-colormodel-1": "state-m1-cm1.bin",
    "m1-genuine-both": "state-m1-cm0.bin",
    "m0-missing": "state-m0-cm0.bin",
    "m0-colormodel-0": "state-m0-cm0.bin",
    "m0-colormodel-1": "state-m0-cm1.bin",
}
STATE_SHA256 = {
    "state-m1-cm0.bin": "6d54b7673b12e40ef14ce6728fb4de36cf09908541a6b5fe43da9bd304431dce",
    "state-m1-cm1.bin": "62da56030741a56aa40163397bfc99446a1b43af95bef4e3cdf32518c8968aa1",
    "state-m0-cm0.bin": "12d3ab491e6aae5af1134c0530830128c4cfba38687059de5bd1be6c67ecb3b0",
    "state-m0-cm1.bin": "5f3b506d9303fd21acb0572b7bf0c9d24216a97b7a775f0ee8df6f9a548adc16",
}
RAW_MANIFEST_SHA256 = {
    "source-manifest.json": "47300a78cc9106f8003089f9165056c38322713f8f4a576532e787b2a735b0ef",
    "capture-manifest.json": "fe0b9137d97ddb8592f30e28d496355f933f287f2119327821602f8e85d3d8dc",
    "verification.json": "f0598ec9e0ba081624e6edb3554dee99585029291e042f8e8b2d8b8321718a22",
}
OUTSIDE_SHA256 = "63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258"
CHAIN_SHA256 = "798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59"
STAGE_SHA256 = (
    "b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5",
    "5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f",
    "5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f",
)
LUT_SHA256 = "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743"
LUT_CHANNEL_SHA256 = (
    "719b5f9c4c6a10f2a98e3736e3f6a2a6e685b85307beea09840174f8929b8d65",
    "792ba5ae13e85a875f9411a218812c05552ce5f937e1f1a2d73a4fd43670ec91",
    "1fdfd428c16cf4c934d188486686ed0ad866a133ea99a10589f299f27a73f6a4",
)
RGB8_SHA256 = "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
RGB14_SHA256 = "fc0a5813c184aa4a1e7b46d13b0b8bb2f095d94236d3c6e3a003c1b7f3104ece"
TIFF_SHA256 = {
    0: "e6ad1f12a7dba954c0fd6a9d4460df88746bc03abf0092aac4d18f1db39330c1",
    1: "b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e",
}
NATIVE_PIXELS_SHA256 = {
    0: RGB8_SHA256,
    1: "4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265",
}
PRISTINE = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
HOOK_SHA256 = {
    "reference": "14604c2db48aa8840ba0ec216d627eaab529ebaa9e933e9ee266664f6f42ee63",
    "state-chain": "c11fc8fd672624cc5cc7ab1d7539c578a80c4c495f57f6233904e3146ac87959",
    "lut": "7d7a68251029c4d26fd3de73d369d22623be0e604a02171761401a76766d98f6",
}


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


def expected_files() -> dict[str, tuple[str, str]]:
    fixed = {
        "README.md": ("documentation", "none"),
        "verify.py": ("offline_verifier", "none"),
        "session.json": ("sanitized_session_metadata", "none"),
        "source-manifest.json": ("exact_source_manifest", "none"),
        "capture-manifest.json": ("exact_capture_manifest", "none"),
        "verification.json": ("exact_verification_manifest", "none"),
        "m1-missing.fff.gz": ("source_fff", "gzip-9-mtime-0"),
        "rgb-chain.bin.gz": ("deduplicated_three_stage_rgb_chain", "gzip-9-mtime-0"),
        "rgb-luts.bin.gz": ("deduplicated_serializer_luts", "gzip-9-mtime-0"),
        "native-rgb8.bin.gz": ("deduplicated_native_decoded_rgb8", "gzip-9-mtime-0"),
    }
    fixed.update({
        f"{label}.c519.gz": ("source_c519_replacement", "gzip-9-mtime-0")
        for label in LABELS if label != "m1-missing"
    })
    fixed.update({name: ("deduplicated_selected_metadata_state_mtd1", "none") for name in STATE_SHA256})
    return fixed


def load_members(manifest: dict[str, Any]) -> dict[str, bytes]:
    records = manifest.get("files")
    kinds = expected_files()
    if not isinstance(records, dict) or set(records) != set(kinds):
        fail("manifest logical evidence set drifted")
    fields = {
        "kind", "compression", "stored_bytes", "stored_sha256",
        "original_bytes", "original_sha256",
    }
    for name, record in records.items():
        if not isinstance(record, dict) or set(record) != fields:
            fail(f"manifest record shape drifted: {name}")
        if (record["kind"], record["compression"]) != kinds[name]:
            fail(f"manifest evidence kind drifted: {name}")
    expected = set(records) | {"manifest.json"}
    actual = {path.name for path in ROOT.iterdir() if path.is_file()}
    if actual != expected:
        fail(f"bundle membership drift: missing={sorted(expected-actual)} extra={sorted(actual-expected)}")
    if any(path.is_dir() for path in ROOT.iterdir()):
        fail("bundle contains an unexpected directory")

    payloads: dict[str, bytes] = {}
    for name, record in records.items():
        if Path(name).name != name or name.startswith("."):
            fail(f"unsafe bundle member: {name!r}")
        stored = (ROOT / name).read_bytes()
        if len(stored) != record["stored_bytes"] or sha256(stored) != record["stored_sha256"]:
            fail(f"stored evidence drift: {name}")
        if record["compression"] == "none":
            original = stored
        else:
            if stored[:3] != b"\x1f\x8b\x08" or stored[4:8] != b"\0\0\0\0":
                fail(f"nondeterministic gzip header: {name}")
            try:
                original = gzip.decompress(stored)
            except (EOFError, OSError) as error:
                fail(f"invalid gzip member {name}: {error}")
        if len(original) != record["original_bytes"] or sha256(original) != record["original_sha256"]:
            fail(f"original evidence drift: {name}")
        payloads[name] = original
    return payloads


def c519_allocation(data: bytes) -> tuple[int, int]:
    order = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else ""
    if not order or len(data) < 8 or struct.unpack_from(order + "H", data, 2)[0] != 42:
        fail("source is not classic TIFF")
    ifd = struct.unpack_from(order + "I", data, 4)[0]
    if ifd + 2 > len(data):
        fail("invalid TIFF IFD")
    count = struct.unpack_from(order + "H", data, ifd)[0]
    for index in range(count):
        pos = ifd + 2 + 12 * index
        if pos + 12 > len(data):
            fail("truncated TIFF IFD")
        tag, kind, size, offset = struct.unpack_from(order + "HHII", data, pos)
        if tag == 0xC519:
            if kind != 1 or size <= 4 or offset + size > len(data):
                fail("invalid C519 allocation")
            return offset, size
    fail("source has no C519 allocation")


def c519_document(data: bytes) -> dict[str, Any]:
    offset, size = c519_allocation(data)
    length = struct.unpack_from(">I", data, offset)[0]
    if length > size - 4:
        fail("C519 plist exceeds allocation")
    try:
        value = plistlib.loads(data[offset + 4:offset + 4 + length])
    except Exception as error:
        fail(f"invalid C519 plist: {error}")
    if not isinstance(value, dict):
        fail("C519 plist must be a dictionary")
    return value


def selected_correction(document: dict[str, Any]) -> dict[str, Any]:
    current, records = document.get("CurrentIx"), document.get("ImageSettings")
    if type(current) is not int or not isinstance(records, list) or not 0 <= current < len(records):
        fail("invalid selected C519 record")
    correction = records[current].get("ImageCorrection")
    if not isinstance(correction, dict):
        fail("selected C519 record has no ImageCorrection")
    return correction


def reconstruct_sources(payloads: dict[str, bytes], source_manifest: dict[str, Any]) -> dict[str, bytes]:
    baseline = payloads["m1-missing.fff.gz"]
    offset, size = c519_allocation(baseline)
    if (offset, size) != (78, 400000):
        fail("C519 allocation drifted")
    if sha256(baseline) != SOURCE_SHA256["m1-missing"]:
        fail("baseline source drifted")
    sources = {"m1-missing": baseline}
    for label in LABELS[1:]:
        replacement = payloads[f"{label}.c519.gz"]
        if len(replacement) != size or sha256(replacement) != C519_SHA256[label]:
            fail(f"C519 replacement drifted: {label}")
        sources[label] = baseline[:offset] + replacement + baseline[offset + size:]

    baseline_document = c519_document(baseline)
    for label, source in sources.items():
        if len(source) != 797004 or sha256(source) != SOURCE_SHA256[label]:
            fail(f"reconstructed source drifted: {label}")
        if sha256(source[:offset] + source[offset + size:]) != OUTSIDE_SHA256:
            fail(f"bytes outside C519 drifted: {label}")
        if sha256(source[offset:offset + size]) != C519_SHA256[label]:
            fail(f"C519 hash drifted: {label}")
        expected = copy.deepcopy(baseline_document)
        correction = selected_correction(expected)
        for key, (_, value) in CHANGES[label].items():
            correction[key] = value
        actual = c519_document(source)
        if actual != expected:
            fail(f"source has a non-isolated C519 semantic change: {label}")
        actual_correction = selected_correction(actual)
        for key in ("Mode", "ColorModel", "streamableVersion"):
            if key in actual_correction and type(actual_correction[key]) is not int:
                fail(f"selected {key} is not a strict integer: {label}")

    if source_manifest.get("c519_offset") != offset or source_manifest.get("c519_size") != size:
        fail("exact source manifest allocation drifted")
    if source_manifest.get("outside_c519_sha256") != OUTSIDE_SHA256:
        fail("exact source manifest outside hash drifted")
    if source_manifest.get("source_sha256") != SOURCE_SHA256["m1-missing"]:
        fail("exact source manifest baseline hash drifted")
    variants = source_manifest.get("matrix_variants")
    if not isinstance(variants, list) or [record.get("name") for record in variants] != list(LABELS):
        fail("exact source manifest matrix drifted")
    for record, label in zip(variants, LABELS):
        expected_record = {
            "bytes": 797004,
            "c519_offset": 78,
            "c519_size": 400000,
            "name": label,
            "outside_c519_sha256": OUTSIDE_SHA256,
            "semantic_difference": CHANGES[label],
            "sha256": SOURCE_SHA256[label],
        }
        if any(record.get(key) != value for key, value in expected_record.items()):
            fail(f"exact source manifest record drifted: {label}")
    return sources


def verify_state(payloads: dict[str, bytes], verification: dict[str, Any]) -> None:
    parsed: dict[str, tuple[int, int]] = {}
    for name, expected_hash in STATE_SHA256.items():
        data = payloads[name]
        if len(data) != 40 or sha256(data) != expected_hash:
            fail(f"metadata state blob drifted: {name}")
        magic, version, hook, cont, raw, stream, mode, color, threshold, reserved = struct.unpack("<4s9I", data)
        if (magic, version, hook, cont) != (b"MTD1", 1, 0x705142F0, 0x705142F6):
            fail(f"metadata state header drifted: {name}")
        if raw & 0xFF != 11 or stream != 11 or threshold != 0 or reserved != 0:
            fail(f"metadata state values drifted: {name}")
        if (mode, color) not in {(0, 0), (0, 1), (1, 0), (1, 1)}:
            fail(f"metadata state mode/ColorModel invalid: {name}")
        parsed[name] = (mode, color)

    cells = verification.get("cells")
    if not isinstance(cells, dict) or set(cells) != set(LABELS):
        fail("verification cell set drifted")
    for label in LABELS:
        expected_mode = 0 if label.startswith("m0-") else 1
        expected_color = 1 if label.endswith("colormodel-1") else 0
        if parsed[STATE_FILE[label]] != (expected_mode, expected_color):
            fail(f"deduplicated state mapping drifted: {label}")
        cell = cells[label]
        if cell.get("metadata_state_sha256") != STATE_SHA256[STATE_FILE[label]]:
            fail(f"verification state hash drifted: {label}")
        state = cell.get("selected_settings_state", {})
        expected_state = {
            "capture_magic": "MTD1",
            "capture_version": 1,
            "color_model_i32": expected_color,
            "continue": "0x705142f6",
            "hook": "0x705142f0",
            "mode": expected_mode,
            "raw_cfg_0x0004_masked_u8": "0x0b",
            "raw_cfg_0x0004_upper_bytes_ignored": True,
            "streamable_version_u8": 11,
            "threshold_u16_context": 0,
        }
        if state != expected_state:
            fail(f"verification selected state drifted: {label}")


def verify_output_blobs(payloads: dict[str, bytes]) -> None:
    chain = payloads["rgb-chain.bin.gz"]
    luts = payloads["rgb-luts.bin.gz"]
    rgb8 = payloads["native-rgb8.bin.gz"]
    if len(chain) != 17280 or sha256(chain) != CHAIN_SHA256:
        fail("three-stage RGB chain drifted")
    stages = (chain[:5760], chain[5760:11520], chain[11520:])
    if tuple(sha256(stage) for stage in stages) != STAGE_SHA256:
        fail("RGB chain stage boundary drifted")
    if len(luts) != 98304 or sha256(luts) != LUT_SHA256:
        fail("complete serializer LUT blob drifted")
    channels = (luts[:32768], luts[32768:65536], luts[65536:])
    if tuple(sha256(channel) for channel in channels) != LUT_CHANNEL_SHA256:
        fail("serializer LUT channel boundary drifted")
    if len(rgb8) != 2880 or sha256(rgb8) != RGB8_SHA256:
        fail("native decoded RGB8 blob drifted")

    serializer = tuple(value[0] for value in struct.iter_unpack("<H", stages[2]))
    lut_words = tuple(value[0] for value in struct.iter_unpack("<H", luts))
    mapped = tuple(
        lut_words[(index % 3) * 16384 + (word >> 2)]
        for index, word in enumerate(serializer)
    )
    replay = bytes(word >> 6 for word in mapped)
    if replay != rgb8:
        fail("captured full-LUT replay differs from native RGB8")
    rgb14 = b"".join(struct.pack("<H", word) for word in mapped)
    if sha256(rgb14) != RGB14_SHA256:
        fail("serializer RGB14 index stream drifted")


def all_zero_comparison(value: Any, path: str = "comparison") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "equal" and child is not True:
                fail(f"{path}.equal is not true")
            if key.startswith("different_") and child != 0:
                fail(f"{path}.{key} is not zero")
            if key in {"maximum_absolute_delta", "maximum_delta", "minimum_delta"} and child != 0:
                fail(f"{path}.{key} is not zero")
            if key == "first_locations" and child != []:
                fail(f"{path}.first_locations is not empty")
            all_zero_comparison(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            all_zero_comparison(child, f"{path}[{index}]")


def verify_campaign_manifests(
    payloads: dict[str, bytes],
    source_manifest: dict[str, Any],
    capture_manifest: dict[str, Any],
    verification: dict[str, Any],
) -> None:
    for name, expected in RAW_MANIFEST_SHA256.items():
        if sha256(payloads[name]) != expected:
            fail(f"exact raw manifest hash drifted: {name}")

    if capture_manifest.get("accepted_final_attempts") != 33 or capture_manifest.get("accepted_final_sessions") != 33:
        fail("capture manifest accepted-session count drifted")
    if capture_manifest.get("pristine_dll_sha256") != PRISTINE:
        fail("capture manifest pristine DLL hash drifted")
    if capture_manifest.get("verification_sha256") != RAW_MANIFEST_SHA256["verification.json"]:
        fail("capture manifest verification hash drifted")
    records = capture_manifest.get("files")
    if not isinstance(records, list) or len(records) != 235:
        fail("capture manifest file ledger drifted")
    ledger = {record.get("path"): record for record in records if isinstance(record, dict)}
    if len(ledger) != len(records):
        fail("capture manifest contains duplicate or malformed paths")
    for label in LABELS:
        for mode in MODES:
            log_name = f"{label}-{mode}-attempt1-run.log"
            tiff_name = f"{label}-{mode}-attempt1-native.tif"
            if log_name not in ledger or tiff_name not in ledger:
                fail(f"capture manifest lacks accepted attempt: {label}/{mode}")
            expected_tiff = TIFF_SHA256[0 if label.startswith("m0-") else 1]
            if ledger[tiff_name].get("sha256") != expected_tiff:
                fail(f"capture manifest accepted TIFF drifted: {label}/{mode}")
    pinned = {
        "cleanup-report.txt": "df6d14ac36a823115ee8a4b50c291f0f6c63761a242b81f9c461a5c01e5f1ee0",
        "independent-final-restore.txt": "1a54f0e36c233bcd1c32a9f9efcc1fad6448096d75d44e60e937f672fe09c43e",
        "verify_campaign.py": "482607f7e342f4c165122d0229a4f2059151dc8056e5ff524c3385d26c928691",
        "source-manifest.json": RAW_MANIFEST_SHA256["source-manifest.json"],
        "verification.json": RAW_MANIFEST_SHA256["verification.json"],
    }
    for name, expected in pinned.items():
        if ledger.get(name, {}).get("sha256") != expected:
            fail(f"capture provenance hash drifted: {name}")

    expected_acceptance = {
        "all_captured_lut_replays_exact": True,
        "all_hooked_tiffs_byte_identical": True,
        "all_streamable_inputs_normalized_to_selected_value_11": True,
        "color_model_0_identical_to_missing_in_modes_0_and_1": True,
        "color_model_1_mode0_exactly_equal_to_missing": True,
        "color_model_1_mode1_exactly_equal_to_missing": True,
        "isolated_selected_c519_sources": True,
        "selected_storage_report_pointer_masked": True,
        "streamable_0_10_11_12_identical_to_missing_at_all_native_boundaries": True,
    }
    if verification.get("acceptance") != expected_acceptance:
        fail("verification acceptance block drifted")
    expected_scope = {
        "active_size": [40, 24],
        "admit_only_color_model_0": True,
        "admit_only_streamable_version_11": True,
        "alternate_streamable_versions_admitted": False,
        "color_model_1_admitted": False,
        "path": "B4C3",
    }
    if verification.get("scope") != expected_scope:
        fail("verification scope drifted")
    if set(verification.get("comparisons", {})) != {
        "m0-missing_to_m0-colormodel-0",
        "m0-missing_to_m0-colormodel-1",
        "m1-missing_to_m1-colormodel-0",
        "m1-missing_to_m1-colormodel-1",
        "m1-missing_to_m1-genuine-both",
        "m1-missing_to_m1-stream-0",
        "m1-missing_to_m1-stream-10",
        "m1-missing_to_m1-stream-11",
        "m1-missing_to_m1-stream-12",
    }:
        fail("verification comparison matrix drifted")
    all_zero_comparison(verification["comparisons"])
    for label, cell in verification["cells"].items():
        mode = 0 if label.startswith("m0-") else 1
        expected = {
            "source_sha256": SOURCE_SHA256[label],
            "outside_c519_sha256": OUTSIDE_SHA256,
            "semantic_difference": CHANGES[label],
            "native_bits_per_sample": 8 if mode == 0 else 16,
            "native_tiff_file_sha256": TIFF_SHA256[mode],
            "native_pixels_sha256": NATIVE_PIXELS_SHA256[mode],
            "decoded_rgb8_sha256": RGB8_SHA256,
            "rgb_chain_sha256": CHAIN_SHA256,
            "rgb_luts_sha256": LUT_SHA256,
            "hooked_tiffs_byte_identical": True,
        }
        if any(cell.get(key) != value for key, value in expected.items()):
            fail(f"verification cell evidence drifted: {label}")
        if tuple(cell.get("rgb_chain_stage_sha256", {}).values()) != STAGE_SHA256:
            fail(f"verification stage hashes drifted: {label}")
        if tuple(cell.get("rgb_lut_channel_sha256", ())) != LUT_CHANNEL_SHA256:
            fail(f"verification LUT channel hashes drifted: {label}")
        replay = cell.get("captured_lut_replay", {})
        if replay.get("rgb14_sha256") != RGB14_SHA256 or replay.get("total_components") != 2880:
            fail(f"verification replay metadata drifted: {label}")
        all_zero_comparison(replay, f"cell.{label}.captured_lut_replay")


def verify_session(session: dict[str, Any], capture_manifest: dict[str, Any]) -> None:
    expected_top = {
        "acceptance", "canonical", "captures", "deduplication", "excluded_artifacts",
        "native_provenance", "restore_proof", "scope", "source_matrix",
    }
    if set(session) != expected_top:
        fail("session metadata shape drifted")
    if session.get("scope") != {
        "active_size": [40, 24],
        "admitted_candidate": {"ColorModel": 0, "streamableVersion": 11},
        "alternate_streamable_versions_admitted": False,
        "color_model_1_admitted": False,
        "path": "B4C3",
    }:
        fail("session scope drifted")
    expected_dedup = {
        "logical_native_decoded_rgb8": 11,
        "logical_native_tiffs": 33,
        "logical_rgb_chains": 11,
        "logical_rgb_lut_sets": 11,
        "logical_selected_states": 11,
        "stored_native_decoded_rgb8_blobs": 1,
        "stored_native_tiff_blobs": 0,
        "stored_rgb_chain_blobs": 1,
        "stored_rgb_lut_blobs": 1,
        "stored_selected_state_blobs": 4,
    }
    if session.get("deduplication") != expected_dedup:
        fail("session deduplication block drifted")
    if session.get("source_matrix") != {
        label: {
            "c519_sha256": C519_SHA256[label],
            "semantic_difference": CHANGES[label],
            "source_sha256": SOURCE_SHA256[label],
        }
        for label in LABELS
    }:
        fail("session source matrix drifted")
    canonical = session.get("canonical", {})
    if canonical != {
        "decoded_rgb8_sha256": RGB8_SHA256,
        "rgb_chain_sha256": CHAIN_SHA256,
        "rgb_chain_stage_sha256": list(STAGE_SHA256),
        "rgb_luts_sha256": LUT_SHA256,
        "rgb_lut_channel_sha256": list(LUT_CHANNEL_SHA256),
        "tail_replay_different_components": 0,
        "tail_replay_rgb14_sha256": RGB14_SHA256,
    }:
        fail("session canonical evidence drifted")
    captures = session.get("captures")
    if not isinstance(captures, dict) or set(captures) != set(LABELS):
        fail("session capture matrix drifted")
    ledger = {record["path"]: record for record in capture_manifest["files"]}
    for label in LABELS:
        cell = captures[label]
        if cell.get("state_blob") != STATE_FILE[label] or cell.get("state_sha256") != STATE_SHA256[STATE_FILE[label]]:
            fail(f"session state mapping drifted: {label}")
        logical = cell.get("logical_runs")
        if not isinstance(logical, dict) or set(logical) != set(MODES):
            fail(f"session logical runs drifted: {label}")
        for mode in MODES:
            run = logical[mode]
            log_name = f"{label}-{mode}-attempt1-run.log"
            if run != {
                "attempt": 1,
                "hook_dll_sha256": HOOK_SHA256[mode],
                "native_tiff_sha256": TIFF_SHA256[0 if label.startswith("m0-") else 1],
                "run_log_sha256": ledger[log_name]["sha256"],
            }:
                fail(f"session accepted-run provenance drifted: {label}/{mode}")
    provenance = session.get("native_provenance", {})
    required_provenance = {
        "capture_manifest_sha256": RAW_MANIFEST_SHA256["capture-manifest.json"],
        "cleanup_report_sha256": "df6d14ac36a823115ee8a4b50c291f0f6c63761a242b81f9c461a5c01e5f1ee0",
        "corrected_campaign_verifier_sha256": "482607f7e342f4c165122d0229a4f2059151dc8056e5ff524c3385d26c928691",
        "independent_final_restore_sha256": "1a54f0e36c233bcd1c32a9f9efcc1fad6448096d75d44e60e937f672fe09c43e",
        "pre_capture_verifier_sha256": "5cbfbab50bb960de1c7f20e28f741d2ec4c3560961078ea5d46295bce290da9f",
        "pristine_flexcolor_dll_sha256": PRISTINE,
        "source_manifest_sha256": RAW_MANIFEST_SHA256["source-manifest.json"],
        "verification_manifest_sha256": RAW_MANIFEST_SHA256["verification.json"],
    }
    if any(provenance.get(key) != value for key, value in required_provenance.items()):
        fail("session native provenance drifted")
    restore = session.get("restore_proof", {})
    if restore.get("body_status") != 80 or restore.get("cleanup_status") != 0:
        fail("session wrapper/cleanup status drifted")
    for key in (
        "dll_restored", "independent_restore_exact", "lock_absent", "prefix_open_false",
        "staged_artifacts_absent",
    ):
        if restore.get(key) is not True:
            fail(f"session restore proof drifted: {key}")
    if session.get("excluded_artifacts") != {
        "dlls": True,
        "logs": True,
        "partial_or_failed_passes": True,
        "pycache": True,
        "redundant_tiff_containers": True,
        "wine_prefix": True,
    }:
        fail("session exclusion policy drifted")
    if not all(value is True for value in session.get("acceptance", {}).values()):
        fail("session acceptance block is not all true")


def main() -> None:
    manifest = read_json("manifest.json")
    if manifest.get("bundle") != "c519_metadata_v1" or manifest.get("schema_version") != 1:
        fail("bundle identity drifted")
    provenance = manifest.get("provenance")
    if provenance != {
        "capture_package": "c519-metadata-oracle-v1",
        "compression": "Python gzip level 9, filename empty, mtime 0",
        "flexcolor_version": "4.8.9",
        "platform": "PE32 x86 under isolated Wine oracle",
        "wine_required_for_offline_verification": False,
    }:
        fail("bundle provenance drifted")
    payloads = load_members(manifest)
    source_manifest = read_json("source-manifest.json")
    capture_manifest = read_json("capture-manifest.json")
    verification = read_json("verification.json")
    session = read_json("session.json")
    reconstruct_sources(payloads, source_manifest)
    verify_state(payloads, verification)
    verify_output_blobs(payloads)
    verify_campaign_manifests(payloads, source_manifest, capture_manifest, verification)
    verify_session(session, capture_manifest)
    print(json.dumps({
        "accepted_native_sessions": 33,
        "bundle": "c519_metadata_v1",
        "logical_cells": 11,
        "native_rgb8_differences": 0,
        "serializer_lut_differences": 0,
        "status": "exact offline evidence verified",
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
