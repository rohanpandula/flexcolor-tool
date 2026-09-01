#!/usr/bin/env python3
"""Standard-library verifier for strict EndPoints=[1,1] evidence."""

from __future__ import annotations

import copy
import csv
import gzip
import hashlib
import io
import json
import plistlib
import struct
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
PRISTINE = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
REFERENCE_SOURCE = "5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426"
CANDIDATE_SOURCE = "6737586ef56cfbe5d330795cefabad8fae0a0043398e2ece96a3fb28682143ad"
OUTSIDE_C519 = "63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258"
TIFF_SHA256 = "b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e"
CHAIN_SHA256 = "798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59"
STAGE_SHA256 = (
    "b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5",
    "5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f",
    "5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f",
)
DECODED_RGB16_SHA256 = "4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265"
RGB8_SHA256 = "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c"
HOOK_SHA256 = "f2345851d59eca65e654c1a8b36acab58668d08791e7d4522fd62464fbe134f7"
STAGE_BYTES = 24 * 40 * 3 * 2
GENUINE_TYPE_SURVEY = {
    "all_observed": True,
    "corpus": "current 24-file genuine scanner-FFF corpus",
    "files": 24,
    "historical_records": 59,
    "selected_records": 24,
    "signature": {
        "EndPoints": {"python_type": "list[int,int]", "value": [1, 1]},
    },
    "subcorpora": {
        "local_superia800": {
            "files": 21,
            "historical_records": 21,
            "selected_records": 21,
        },
        "public_samples": {
            "files": 3,
            "historical_records": 38,
            "selected_records": 3,
            "source_sha256": {
                "black_and_white": "c1d8c860377587e538d9dc1ab73fa1bce0bf52bc5467f13dae12dbf491c1af39",
                "color_negative": "e15fbef9a35c8647860ef0fdbfb63a7cca27669cfd3377e397d32ddc99f7a976",
                "color_positive": "17ad0258bf6f3da2d8e821b60b79d2f9b0957c29ab6c7e454566d3b1fc3517bb",
            },
        },
    },
}
ARCHIVED_CONTROLS = {
    "missing": {
        "source_sha256": REFERENCE_SOURCE,
        "native_tiff_sha256": TIFF_SHA256,
        "rgb_chain_sha256": CHAIN_SHA256,
        "stage_sha256": list(STAGE_SHA256),
    },
    "EndPoints=[25,25]": {
        "source_sha256": "d80dc02f8b9f1174bff6fbab0ddf49eb0a7d8c97b101c80268e4be6d39205e0a",
        "native_tiff_sha256": TIFF_SHA256,
        "rgb8_sha256": RGB8_SHA256,
        "rgb_chain_sha256": CHAIN_SHA256,
    },
}

KINDS = {
    "README.md": ("documentation", "none"),
    "session.json": ("sanitized_session_metadata", "none"),
    "verify.py": ("offline_verifier", "none"),
    "reference.fff.gz": ("reference_source_fff", "gzip-9-mtime-0"),
    "endpoints-one.c519.gz": ("candidate_c519_allocation", "gzip-9-mtime-0"),
    "reference-native.tif.gz": ("reference_native_tiff", "gzip-9-mtime-0"),
    "endpoints-one-native.tif.gz": ("candidate_native_tiff", "gzip-9-mtime-0"),
    "reference-rgb-chain.bin.gz": ("reference_rgb_chain", "gzip-9-mtime-0"),
    "endpoints-one-rgb-chain.bin.gz": ("candidate_rgb_chain", "gzip-9-mtime-0"),
    "attempts.tsv.gz": ("ordered_attempt_ledger", "gzip-9-mtime-0"),
    "verification.json.gz": ("native_verification", "gzip-9-mtime-0"),
    "preflight.json.gz": ("frozen_preflight", "gzip-9-mtime-0"),
    "cleanup-report.txt.gz": ("pristine_cleanup_proof", "gzip-9-mtime-0"),
    "restore.log.gz": ("restore_log", "gzip-9-mtime-0"),
    "run_oracle.sh.gz": ("frozen_launcher", "gzip-9-mtime-0"),
    "immutable-sha256.txt.gz": ("frozen_checksum_ledger", "gzip-9-mtime-0"),
    "source-manifest.json.gz": ("frozen_source_manifest", "gzip-9-mtime-0"),
}

ORIGINAL_SHA256 = {
    "attempts.tsv.gz": "b4df4d3ad986cde337297b47be435ff356452b3ef7906e6403ee23b756b01086",
    "verification.json.gz": "5a96b6148d1d49df392913aac4e6b5adae1d10bd1dd28b9783ead833dc6c6241",
    "preflight.json.gz": "0f389a42419016fa8db553097cad9439169fa1bb371e1fef220f8edc1ee9010c",
    "cleanup-report.txt.gz": "d01fa48d4cf3c24fad52b4e7e130c3d515e7f2aca1dd7ffe190d0032961dca02",
    "restore.log.gz": "b0a0ac16304c9478e066cd1d895a3cc906d8495e681db7a49ff444ebc78c1518",
    "run_oracle.sh.gz": "a8f1eabc7ba084905a5ebddff20f9b554cf6d86bcc63f2f8a74bd58be1f3d3f8",
    "immutable-sha256.txt.gz": "04ca264b40ee87b6768f0e6cb98d4fdd4ac07d7d7ba202009112c382d7ac3708",
    "source-manifest.json.gz": "a788296e42c818e86502f3e20006510903a53c081b2eedbf7cca4e869ec0f40e",
}

FROZEN_LEDGER = {
    "README.md": "f8949724f30aee028f13e41ce86ac47b5f9ca45a3395b86dcdb9d6a73dc188fc",
    "b127_build_forced_manager_f440.py": "76f43ed7771b17054c94ced1229d71db0f399b7c6e3a59cb77e53a88001f4a5c",
    "b127_rgb_pair_hooked.dll": HOOK_SHA256,
    "b128_run_forced_manager_f440.py": "14ee32c148cb65e57fe4658120d1533502f700f6b029ceb848b2c572521ced73",
    "baseline-source.fff": REFERENCE_SOURCE,
    "baseline.fff": REFERENCE_SOURCE,
    "build_sources.py": "ea69ec3d56e9167028c8cfd8ef24258199912b93f816076a885cfa203268cf51",
    "endpoints-one.fff": CANDIDATE_SOURCE,
    "run_exact_tiff.py": "3b38588a819407862e368e0cfb61fa5bc6bf04e474fa326a835a30c264976179",
    "run_oracle.sh": "a8f1eabc7ba084905a5ebddff20f9b554cf6d86bcc63f2f8a74bd58be1f3d3f8",
    "source-manifest.json": "a788296e42c818e86502f3e20006510903a53c081b2eedbf7cca4e869ec0f40e",
    "verify_campaign.py": "19b961430b7720ca863acf526ca03cf3826dbcee05678aa1fa5bfbd55a8d5730",
}


def fail(message: str) -> None:
    raise SystemExit(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(data: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as error:
        fail(f"cannot parse {label}: {error}")
    if not isinstance(value, dict):
        fail(f"{label} must contain one JSON object")
    return value


def load_members() -> tuple[dict[str, bytes], dict[str, Any]]:
    manifest = read_json((ROOT / "manifest.json").read_bytes(), "manifest.json")
    if set(manifest) != {"format", "files"} or manifest.get("format") != "flexcolor-native-evidence-v1":
        fail("manifest format drift")
    records = manifest.get("files")
    if not isinstance(records, dict) or set(records) != set(KINDS):
        fail("manifest logical evidence set drift")
    expected_names = set(records) | {"manifest.json"}
    actual_names = {item.name for item in ROOT.iterdir() if item.is_file()}
    if actual_names != expected_names:
        fail(f"membership drift: missing={sorted(expected_names-actual_names)} extra={sorted(actual_names-expected_names)}")
    if any(name.lower().endswith(".dll") for name in actual_names):
        fail("native DLL binaries are forbidden in this bundle")

    payloads: dict[str, bytes] = {}
    shape = {
        "kind", "compression", "stored_bytes", "stored_sha256",
        "original_bytes", "original_sha256",
    }
    for name, record in records.items():
        if Path(name).name != name or name.startswith("."):
            fail(f"unsafe manifest member: {name!r}")
        if not isinstance(record, dict) or set(record) != shape:
            fail(f"manifest record shape drift: {name}")
        if (record.get("kind"), record.get("compression")) != KINDS[name]:
            fail(f"manifest classification drift: {name}")
        stored = (ROOT / name).read_bytes()
        if len(stored) != record["stored_bytes"] or sha256(stored) != record["stored_sha256"]:
            fail(f"stored evidence drift: {name}")
        if record["compression"] == "none":
            original = stored
        else:
            if len(stored) < 10 or stored[:4] != b"\x1f\x8b\x08\x00" or stored[4:8] != b"\0\0\0\0":
                fail(f"non-deterministic gzip header: {name}")
            try:
                original = gzip.decompress(stored)
            except (EOFError, OSError) as error:
                fail(f"invalid gzip evidence {name}: {error}")
        if len(original) != record["original_bytes"] or sha256(original) != record["original_sha256"]:
            fail(f"original evidence drift: {name}")
        payloads[name] = original
    for name, expected in ORIGINAL_SHA256.items():
        if sha256(payloads[name]) != expected:
            fail(f"frozen original hash drift: {name}")
    return payloads, manifest


def parse_sums(data: bytes) -> dict[str, str]:
    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeError as error:
        fail(f"checksum ledger is not ASCII: {error}")
    result: dict[str, str] = {}
    for number, line in enumerate(lines, 1):
        fields = line.split("  ", 1)
        if len(fields) != 2 or len(fields[0]) != 64:
            fail(f"malformed checksum line {number}")
        digest, name = fields
        try:
            int(digest, 16)
        except ValueError:
            fail(f"non-hex checksum line {number}")
        if name in result or Path(name).name != name or name.startswith("."):
            fail(f"unsafe checksum member: {name!r}")
        result[name] = digest
    return result


def c519_allocation(data: bytes) -> tuple[int, int]:
    if len(data) < 8:
        fail("truncated source TIFF")
    order = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else ""
    if not order or struct.unpack_from(order + "H", data, 2)[0] != 42:
        fail("source is not classic TIFF")
    ifd = struct.unpack_from(order + "I", data, 4)[0]
    if ifd + 2 > len(data):
        fail("source IFD is out of bounds")
    count = struct.unpack_from(order + "H", data, ifd)[0]
    if ifd + 2 + 12 * count > len(data):
        fail("source IFD entries are out of bounds")
    for index in range(count):
        tag, kind, size, offset = struct.unpack_from(order + "HHII", data, ifd + 2 + 12 * index)
        if tag == 0xC519:
            if kind != 1 or size <= 4 or offset + size > len(data):
                fail("invalid C519 allocation")
            return offset, size
    fail("source has no C519 allocation")


def c519_document(allocation: bytes) -> dict[str, Any]:
    if len(allocation) < 4:
        fail("truncated C519 allocation")
    used = struct.unpack_from(">I", allocation)[0]
    if used > len(allocation) - 4:
        fail("C519 plist length overflow")
    try:
        value = plistlib.loads(allocation[4:4 + used])
    except Exception as error:
        fail(f"invalid C519 plist: {error}")
    if not isinstance(value, dict):
        fail("C519 root must be a dictionary")
    return value


def selected_correction(document: dict[str, Any]) -> dict[str, Any]:
    records = document.get("ImageSettings")
    if document.get("CurrentIx") != 1 or not isinstance(records, list) or len(records) != 2:
        fail("selected C519 envelope drift")
    correction = records[1].get("ImageCorrection")
    if not isinstance(correction, dict):
        fail("selected ImageCorrection is missing")
    return correction


def verify_sources(payloads: dict[str, bytes], session: dict[str, Any]) -> dict[str, bytes]:
    reference = payloads["reference.fff.gz"]
    offset, count = c519_allocation(reference)
    candidate_c519 = payloads["endpoints-one.c519.gz"]
    if (offset, count) != (78, 400000) or len(candidate_c519) != count:
        fail("C519 allocation geometry drift")
    candidate = reference[:offset] + candidate_c519 + reference[offset + count:]
    if sha256(reference) != REFERENCE_SOURCE or sha256(candidate) != CANDIDATE_SOURCE:
        fail("source fixture hash drift")
    outside = reference[:offset] + reference[offset + count:]
    if sha256(outside) != OUTSIDE_C519:
        fail("bytes outside C519 drift")

    before_document = c519_document(reference[offset:offset + count])
    after_document = c519_document(candidate_c519)
    before = selected_correction(before_document)
    after = selected_correction(after_document)
    if "EndPoints" in before:
        fail("reference target field must be absent")
    endpoints = after.get("EndPoints")
    if (
        type(endpoints) is not list
        or len(endpoints) != 2
        or any(type(value) is not int for value in endpoints)
        or endpoints != [1, 1]
    ):
        fail("candidate EndPoints is not strict integer [1,1]")
    stripped = copy.deepcopy(after_document)
    stripped_correction = selected_correction(stripped)
    stripped_correction.pop("EndPoints")
    if stripped != before_document or set(after) != set(before) | {"EndPoints"}:
        fail("EndPoints is not the only C519 semantic change")

    expected_fixture = {
        "active_size": [40, 24],
        "candidate_c519_allocation_bytes": 400000,
        "candidate_sha256": CANDIDATE_SOURCE,
        "c519_offset": 78,
        "outside_c519_sha256": OUTSIDE_C519,
        "reference_sha256": REFERENCE_SOURCE,
        "semantic_additions": [
            {"key": "EndPoints", "type": "list[integer,integer]", "value": [1, 1]},
        ],
    }
    if session.get("fixture") != expected_fixture:
        fail("session source semantics drift")
    if session.get("genuine_type_survey") != GENUINE_TYPE_SURVEY:
        fail("session genuine type survey drift")
    return {"reference": reference, "candidate": candidate}


def verify_frozen_preparation(payloads: dict[str, bytes]) -> None:
    if parse_sums(payloads["immutable-sha256.txt.gz"]) != FROZEN_LEDGER:
        fail("frozen checksum ledger drift")
    source_manifest = read_json(payloads["source-manifest.json.gz"], "source manifest")
    source = source_manifest.get("source")
    expected_source = {
        "active_size": [40, 24],
        "baseline_sha256": REFERENCE_SOURCE,
        "candidate_sha256": CANDIDATE_SOURCE,
        "c519_allocation": [78, 400000],
        "outside_c519_sha256": OUTSIDE_C519,
        "strict_semantic_differences": [
            {"added_key": "EndPoints", "type": "list[integer,integer]", "value": [1, 1]},
        ],
    }
    expected_plan = {
        "automatic_retries": False,
        "same_transparent_rgb_chain_hook": True,
        "session_count": 2,
        "sessions": ["reference", "EndPoints=[1,1]"],
    }
    if (
        source_manifest.get("status") != "frozen before native execution"
        or source != expected_source
        or source_manifest.get("native_plan") != expected_plan
        or source_manifest.get("archived_controls") != ARCHIVED_CONTROLS
    ):
        fail("frozen source manifest or two-session plan drift")

    preflight = read_json(payloads["preflight.json.gz"], "preflight")
    if (
        preflight.get("status") != "immutable strict EndPoints=[1,1] preflight exact"
        or preflight.get("source") != expected_source
        or preflight.get("native_plan") != expected_plan
        or preflight.get("archived_controls") != ARCHIVED_CONTROLS
    ):
        fail("frozen preflight source/plan drift")
    if preflight.get("immutable_files") != 12 or preflight.get("launcher_contract") != {
        "embedded_source": r"C:\ct-general.fff",
        "embedded_source_occurrences": 1,
        "hook_sha256": HOOK_SHA256,
        "staged_source": r"C:\ct-general.fff",
    }:
        fail("frozen preflight hook contract drift")

    launcher = payloads["run_oracle.sh.gz"].decode("utf-8")
    lines = set(launcher.splitlines())
    if {"source_host=$drive/ct-general.fff", r"source_win='C:\ct-general.fff'"} - lines:
        fail("frozen launcher source-path mismatch")
    first = launcher.find('run_case 1 reference')
    second = launcher.find('run_case 2 endpoints-one')
    if first < 0 or second <= first or "automatic_retries=no" not in launcher:
        fail("frozen launcher does not enforce reference then candidate without retry")
    if "env FC_SOURCE_PATH='C:\\valid.fff' python3 \"$builder\" --restore" not in launcher:
        fail("frozen launcher mandatory restore command drift")
    if 'WINEPREFIX="$prefix" /opt/homebrew/bin/wineserver -k' not in launcher:
        fail("frozen launcher is not scoped to its exact prefix")
    if "FC_C519_ENDPOINTS_ONE_PREFIX_GRANTED" not in launcher:
        fail("frozen launcher campaign-specific prefix grant drift")

    if source_manifest.get("genuine_type_survey") != GENUINE_TYPE_SURVEY:
        fail("frozen genuine type survey drift")


def parse_attempts(data: bytes) -> list[dict[str, str]]:
    try:
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8")), delimiter="\t"))
    except UnicodeError as error:
        fail(f"attempt ledger is not UTF-8: {error}")
    expected = (
        ("start", "1", "reference", REFERENCE_SOURCE, "-", "-", "-"),
        ("finish", "1", "reference", REFERENCE_SOURCE, "0", "6316", "17280"),
        ("start", "2", "endpoints-one", CANDIDATE_SOURCE, "-", "-", "-"),
        ("finish", "2", "endpoints-one", CANDIDATE_SOURCE, "0", "6316", "17280"),
    )
    keys = ("event", "attempt", "label", "fixture_sha256", "runner_status", "output_bytes", "chain_bytes")
    if len(rows) != len(expected):
        fail(f"expected four attempt events, got {len(rows)}")
    for row, wanted in zip(rows, expected, strict=True):
        observed = tuple(row.get(key, "") for key in keys)
        if observed != wanted or not row.get("timestamp_utc", "").endswith("Z"):
            fail(f"attempt ledger drift: {observed!r}")
    timestamps = [row["timestamp_utc"] for row in rows]
    if timestamps != sorted(set(timestamps)):
        fail("attempt timestamps are not unique and increasing")
    return rows


def decode_native_tiff(data: bytes) -> tuple[bytes, bytes]:
    """Validate and decode the campaign's uncompressed big-endian RGB16 TIFF."""
    if len(data) < 8 or data[:4] != b"MM\0*":
        fail("native output is not a big-endian classic TIFF")
    ifd = struct.unpack_from(">I", data, 4)[0]
    if ifd + 2 > len(data):
        fail("native TIFF IFD is out of bounds")
    count = struct.unpack_from(">H", data, ifd)[0]
    if ifd + 2 + 12 * count + 4 > len(data):
        fail("native TIFF entries are out of bounds")
    tags: dict[int, tuple[int, int, bytes]] = {}
    for index in range(count):
        entry = ifd + 2 + 12 * index
        tag, kind, size = struct.unpack_from(">HHI", data, entry)
        tags[tag] = (kind, size, data[entry + 8:entry + 12])

    widths = {1: 1, 2: 1, 3: 2, 4: 4}

    def values(tag: int) -> tuple[int, ...]:
        if tag not in tags:
            fail(f"native TIFF tag 0x{tag:04x} is missing")
        kind, size, raw = tags[tag]
        unit = widths.get(kind)
        if unit is None:
            fail(f"unsupported native TIFF field type {kind}")
        byte_count = unit * size
        if byte_count <= 4:
            payload = raw[:byte_count]
        else:
            offset = struct.unpack(">I", raw)[0]
            if offset + byte_count > len(data):
                fail(f"native TIFF tag 0x{tag:04x} payload is out of bounds")
            payload = data[offset:offset + byte_count]
        formats = {1: "B", 2: "B", 3: "H", 4: "I"}
        return tuple(struct.unpack(">" + formats[kind] * size, payload))

    if (
        values(0x0100) != (40,)
        or values(0x0101) != (24,)
        or values(0x0102) != (16, 16, 16)
        or values(0x0103) != (1,)
        or values(0x0106) != (2,)
        or values(0x0115) != (3,)
        or values(0x0116) != (24,)
        or values(0x0117) != (5760,)
    ):
        fail("native TIFF RGB16 geometry/encoding drift")
    if 0x011C in tags and values(0x011C) != (1,):
        fail("native TIFF is not chunky RGB")
    strip_offset = values(0x0111)
    if len(strip_offset) != 1 or strip_offset[0] + 5760 > len(data):
        fail("native TIFF strip is out of bounds")
    stored = data[strip_offset[0]:strip_offset[0] + 5760]
    if any(value & 3 for value in stored[1::2]):
        fail("native TIFF contains non-zero serializer low bits")
    decoded_rgb16_le = b"".join(
        stored[index:index + 2][::-1] for index in range(0, len(stored), 2)
    )
    decoded_rgb8 = stored[0::2]
    return decoded_rgb16_le, decoded_rgb8


def verify_boundaries(payloads: dict[str, bytes], session: dict[str, Any]) -> dict[str, bytes]:
    reference_tiff = payloads["reference-native.tif.gz"]
    candidate_tiff = payloads["endpoints-one-native.tif.gz"]
    reference_chain = payloads["reference-rgb-chain.bin.gz"]
    candidate_chain = payloads["endpoints-one-rgb-chain.bin.gz"]
    if len(reference_tiff) != 6316 or sha256(reference_tiff) != TIFF_SHA256:
        fail("reference TIFF identity drift")
    if candidate_tiff != reference_tiff:
        fail("candidate TIFF differs from reference")
    decoded_rgb16, decoded_rgb8 = decode_native_tiff(reference_tiff)
    if sha256(decoded_rgb16) != DECODED_RGB16_SHA256:
        fail("decoded native RGB16 identity drift")
    if sha256(decoded_rgb8) != RGB8_SHA256:
        fail("decoded native RGB8 identity drift")
    if len(reference_chain) != 3 * STAGE_BYTES or sha256(reference_chain) != CHAIN_SHA256:
        fail("reference RGB-chain identity drift")
    if candidate_chain != reference_chain:
        fail("candidate RGB chain differs from reference")
    stages = [sha256(reference_chain[offset:offset + STAGE_BYTES]) for offset in range(0, len(reference_chain), STAGE_BYTES)]
    if stages != list(STAGE_SHA256):
        fail("RGB-chain stage hashes drift")
    expected_final = {
        "decoded_rgb16_sha256": DECODED_RGB16_SHA256,
        "native_tiff_sha256": TIFF_SHA256,
        "rgb8_sha256": RGB8_SHA256,
        "rgb_chain_sha256": CHAIN_SHA256,
        "stage_sha256": list(STAGE_SHA256),
    }
    if session.get("final_boundaries") != expected_final:
        fail("session final-boundary metadata drift")
    return {
        "reference_tiff": reference_tiff,
        "candidate_tiff": candidate_tiff,
        "reference_chain": reference_chain,
        "candidate_chain": candidate_chain,
    }


def verify_native_report(payloads: dict[str, bytes], attempts: list[dict[str, str]]) -> dict[str, Any]:
    report = read_json(payloads["verification.json.gz"], "native verification")
    expected_hashes = {
        "decoded_rgb16_sha256": DECODED_RGB16_SHA256,
        "native_tiff_sha256": TIFF_SHA256,
        "rgb8_sha256": RGB8_SHA256,
        "rgb_chain_sha256": CHAIN_SHA256,
        "stage_sha256": list(STAGE_SHA256),
    }
    if report.get("status") != "exact native strict EndPoints=[1,1] evidence captured" or report.get("classification") != "exact missing-field/EndPoints=[1,1] default cell":
        fail("native classification drift")
    if report.get("attempt_events") != attempts or report.get("candidate_hashes") != expected_hashes:
        fail("native attempt or candidate-hash report drift")
    if report.get("matches") != {"reference": True} or report.get("first_changed_rgb_stage") is not None:
        fail("native output-equivalence classification drift")
    checks = report.get("checks")
    if not isinstance(checks, dict) or not checks or not all(checks.values()):
        fail("native verification checks did not all pass")
    comparison = report.get("reference_to_candidate")
    if not isinstance(comparison, dict):
        fail("native comparison report missing")
    diffs = [comparison.get("decoded_native_rgb16")]
    stages = comparison.get("rgb_chain_stages")
    if not isinstance(stages, dict) or set(stages) != {"post_demosaic", "post_raw_color_correction", "serializer_input"}:
        fail("native stage comparison report drift")
    diffs.extend(stages.values())
    for record in diffs:
        if not isinstance(record, dict) or record.get("equal") is not True or record.get("different_components") != 0 or record.get("maximum_absolute_delta") != 0:
            fail("native zero-difference report drift")
    return report


def parse_report(data: bytes) -> dict[str, str]:
    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeError as error:
        fail(f"cleanup report is not ASCII: {error}")
    result: dict[str, str] = {}
    for line in lines:
        fields = line.split("=", 1)
        if len(fields) != 2 or fields[0] in result:
            fail("malformed cleanup report")
        result[fields[0]] = fields[1]
    return result


def verify_cleanup(payloads: dict[str, bytes], session: dict[str, Any]) -> None:
    expected = {
        "body_status": "0",
        "live_sha256": PRISTINE,
        "prehook_sha256": PRISTINE,
        "prefix_open": "no",
        "staged_source_absent": "yes",
        "staged_output_absent": "yes",
        "staged_chain_absent": "yes",
        "lock_absent": "yes",
        "cleanup_status": "0",
    }
    if parse_report(payloads["cleanup-report.txt.gz"]) != expected:
        fail("pristine cleanup proof drift")
    if payloads["restore.log.gz"] != b"restored prehook DLL\n" * 7:
        fail("restore invocation log drift")
    expected_session = {
        "body_status": 0,
        "cleanup_status": 0,
        "live_dll_sha256": PRISTINE,
        "lock_absent": True,
        "prefix_open": False,
        "prehook_dll_sha256": PRISTINE,
        "restore_invocations": 7,
        "staged_artifacts_absent": True,
    }
    if session.get("restore_proof") != expected_session:
        fail("session cleanup metadata drift")


def load_evidence() -> dict[str, Any]:
    """Validate and return the exact source/output evidence in memory."""
    payloads, manifest = load_members()
    session = read_json(payloads["session.json"], "session.json")
    if set(session) != {
        "acceptance", "final_boundaries", "fixture", "genuine_type_survey",
        "native", "provenance", "restore_proof", "schema_version", "status",
    }:
        fail("session field set drift")
    if session.get("schema_version") != 1 or session.get("status") != "exact strict EndPoints=[1,1] output-equivalence evidence":
        fail("session schema/status drift")
    acceptance = {
        "candidate_native_tiff_identical_to_reference": True,
        "candidate_rgb_chain_identical_to_reference": True,
        "cleanup_restored_pristine_dll": True,
        "outside_c519_identical": True,
        "reference_then_candidate_without_retry": True,
        "strict_integer_endpoints_one_only": True,
    }
    if session.get("acceptance") != acceptance:
        fail("session acceptance drift")
    if session.get("native") != {
        "flexcolor_version": "4.8.9",
        "platform": "PE32 x86 under isolated Wine reference oracle",
        "pristine_dll_sha256": PRISTINE,
        "transparent_rgb_chain_hook_sha256": HOOK_SHA256,
    }:
        fail("session native identity drift")
    if session.get("provenance") != {
        "campaign": "c519-endpoints-one-v1",
        "frozen_checksum_ledger_sha256": "04ca264b40ee87b6768f0e6cb98d4fdd4ac07d7d7ba202009112c382d7ac3708",
        "frozen_launcher_sha256": "a8f1eabc7ba084905a5ebddff20f9b554cf6d86bcc63f2f8a74bd58be1f3d3f8",
        "frozen_source_manifest_sha256": "a788296e42c818e86502f3e20006510903a53c081b2eedbf7cca4e869ec0f40e",
        "native_verification_sha256": "5a96b6148d1d49df392913aac4e6b5adae1d10bd1dd28b9783ead833dc6c6241",
    }:
        fail("session provenance drift")
    sources = verify_sources(payloads, session)
    verify_frozen_preparation(payloads)
    attempts = parse_attempts(payloads["attempts.tsv.gz"])
    boundaries = verify_boundaries(payloads, session)
    report = verify_native_report(payloads, attempts)
    verify_cleanup(payloads, session)
    return {
        "status": session["status"],
        "manifest": manifest,
        "session": session,
        "sources": sources,
        "attempts": attempts,
        "boundaries": boundaries,
        "native_report": report,
    }


def main() -> None:
    evidence = load_evidence()
    print(
        "verified: strict int EndPoints=[1,1]; "
        "0/2880 native, decoded RGB8, and each RGB-chain stage; pristine cleanup"
    )
    print(
        f"reference={sha256(evidence['sources']['reference'])} "
        f"candidate={sha256(evidence['sources']['candidate'])}"
    )


if __name__ == "__main__":
    main()
