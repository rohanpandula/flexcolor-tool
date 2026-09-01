#!/usr/bin/env python3
"""Standard-library verifier for the selected-C519 EV=1.5 campaign."""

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
BASELINE = "5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426"
CANDIDATE = "d07b8e805b7f53beea1b735cbe3605b5b7032282b5196c97141552a06712cb15"
OUTSIDE_C519 = "63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258"
CANDIDATE_C519 = "e2067c2704b4cd1b3db68333f7c38580d1c6486791959f4c21a273854a907fca"
PRISTINE = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
HOOK = "f2345851d59eca65e654c1a8b36acab58668d08791e7d4522fd62464fbe134f7"
REFERENCE_TIFF = "b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e"
REFERENCE_CHAIN = "798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59"
REFERENCE_NATIVE = "4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265"
CANDIDATE_TIFF = "785e319cb4280e8184afbd20605e560e85769aea2b8cc0f1d7f50fc655e6ba5c"
FIXED_POINT = {
    "formula": "clip((uint32(sample) * 6144) >> 12, 1, 65535)",
    "multiplier": 6144,
    "placement": "post-reduce/AP descriptor immediately before CGradient demosaic",
    "shift": 12,
}
PREDICTIONS = {
    "predicted-ev1p5-native-rgb16.bin.gz": (
        5760,
        "be7f3f629f68865b3fdea2a5c3192939727ef7c35c33252bbb76f5b9a2787ce3",
    ),
    "predicted-ev1p5-rgb-chain.bin.gz": (
        17280,
        "0ee2ee685ed7cb8bf83ca00dc2e9d87c14a51fa870ba0148c5131be5ca369402",
    ),
    "predicted-ev1p5-rgb8.bin.gz": (
        2880,
        "b82b59e7c7f1a8848ac0580f1e4259f27788ab39b9795de67da46e733c00c876",
    ),
    "predicted-ev1p5-scaled-descriptor.bin.gz": (
        8064,
        "f9d5efc41d785c607bea7e492d9ad2b22d482363e98386a82c3da32034d292be",
    ),
    "predicted-ev1p5-x5-rgb14.bin.gz": (
        5760,
        "c1fe2a340cf63b7dc2fc7c5be0c23532c192d5e1fbdcf95d6b4c2058010b6897",
    ),
}
STAGE_HASHES = (
    "50511921a1074b146b192aaef7eefe7f80e7e3662a1260c47dfab601fb750388",
    "c15f58053da5471e7cf2d2d2f0b4993f8465603a1c355ddd75b62b544b8b2988",
    "c15f58053da5471e7cf2d2d2f0b4993f8465603a1c355ddd75b62b544b8b2988",
)
PREP_COMMON = {
    "b127_rgb_pair_hooked.dll": HOOK,
    "b128_run_forced_manager_f440.py": "14ee32c148cb65e57fe4658120d1533502f700f6b029ceb848b2c572521ced73",
    "baseline-source.fff": BASELINE,
    "baseline.fff": BASELINE,
    "build_sources_and_prediction.py": "caab1fca7eb72a4743b1916cca9a9f5dde963d4213bbbb4fc5374ff80fdf2d62",
    "ev-1p5.fff": CANDIDATE,
    "prediction.json": "5026594610f06e6882503056f25d5d5b96526dbb930747a2fe967b60eb1e457d",
    "predicted-ev1p5-native-rgb16.bin": PREDICTIONS["predicted-ev1p5-native-rgb16.bin.gz"][1],
    "predicted-ev1p5-rgb-chain.bin": PREDICTIONS["predicted-ev1p5-rgb-chain.bin.gz"][1],
    "predicted-ev1p5-rgb8.bin": PREDICTIONS["predicted-ev1p5-rgb8.bin.gz"][1],
    "predicted-ev1p5-scaled-descriptor.bin": PREDICTIONS["predicted-ev1p5-scaled-descriptor.bin.gz"][1],
    "predicted-ev1p5-x5-rgb14.bin": PREDICTIONS["predicted-ev1p5-x5-rgb14.bin.gz"][1],
    "run_exact_tiff.py": "3b38588a819407862e368e0cfb61fa5bc6bf04e474fa326a835a30c264976179",
    "source-manifest.json": "6a48a493f23cae7d1816a4b1cf13fda1ca77c38dc1f278884c769e501bbd4e7f",
}
PREP_VARIANTS = {
    "v1": {
        "README.md": "b3de16714dc3f4fe5d3c3f3a1eed66d2ddff0d6c76c87aa47e00258565584566",
        "run_oracle.sh": "cf6c1827e82919c3d690a4bce0f5e23c34a79d07afbb70d7631d74ae05e2d901",
        "verify_campaign.py": "1cf23c71d706c3d7059725eb95513b50693397dcc86f1a4bf188028511b82e7f",
    },
    "v2": {
        "README.md": "550a643eee9f5d656a7a9a91d3bb3405a870050977076ebc2023e6c20e740fd0",
        "run_oracle.sh": "ea0c6350f48956df7281b542ea4ace7b52e9a77c6ea64e63f29a84e0662e0b80",
        "verify_campaign.py": "d6029fa91b06a8894c28bc005e914e05a8a0a6c8e3551061ce3ca42ca1b794a6",
    },
}


def fail(message: str) -> None:
    raise SystemExit(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def expected_kinds() -> dict[str, tuple[str, str]]:
    kinds = {
        "README.md": ("documentation", "none"),
        "verify.py": ("offline_verifier", "none"),
        "session.json": ("sanitized_session_metadata", "none"),
        "source-manifest.json": ("frozen_source_manifest", "none"),
        "prediction.json": ("frozen_pre_native_prediction", "none"),
        "baseline.fff.gz": ("baseline_source_fff", "gzip-9-mtime-0"),
        "ev-1p5.c519.gz": ("candidate_c519_replacement", "gzip-9-mtime-0"),
        "v1-run-oracle.sh.gz": ("discarded_launcher", "gzip-9-mtime-0"),
        "v1-immutable-sha256.txt": ("discarded_pre_native_checksum_ledger", "none"),
        "v1-preflight.json": ("discarded_preflight", "none"),
        "v1-attempts.tsv": ("discarded_attempt_ledger", "none"),
        "v1-attempt-1-reference-run.log.gz": ("discarded_runner_log", "gzip-9-mtime-0"),
        "v1-body.log": ("discarded_wrapper_body_log", "none"),
        "v1-restore.log": ("discarded_restore_log", "none"),
        "v1-cleanup.log": ("discarded_cleanup_log", "none"),
        "v1-cleanup-report.txt": ("discarded_cleanup_proof", "none"),
        "v2-run-oracle.sh.gz": ("accepted_launcher", "gzip-9-mtime-0"),
        "v2-immutable-sha256.txt": ("accepted_pre_native_checksum_ledger", "none"),
        "v2-preflight.json": ("accepted_preflight", "none"),
        "v2-attempts.tsv": ("accepted_attempt_ledger", "none"),
        "v2-attempt-1-reference-run.log.gz": ("accepted_reference_runner_log", "gzip-9-mtime-0"),
        "v2-attempt-2-ev1p5-run.log.gz": ("accepted_ev1p5_runner_log", "gzip-9-mtime-0"),
        "v2-reference-native.tif.gz": ("accepted_reference_native_tiff", "gzip-9-mtime-0"),
        "v2-reference-rgb-chain.bin.gz": ("accepted_reference_rgb_chain", "gzip-9-mtime-0"),
        "v2-ev1p5-native.tif.gz": ("accepted_ev1p5_native_tiff", "gzip-9-mtime-0"),
        "v2-ev1p5-rgb-chain.bin.gz": ("accepted_ev1p5_rgb_chain", "gzip-9-mtime-0"),
        "v2-body.log.gz": ("accepted_wrapper_body_log", "gzip-9-mtime-0"),
        "v2-verification.json": ("accepted_campaign_verification", "none"),
        "v2-restore.log": ("accepted_restore_log", "none"),
        "v2-cleanup.log": ("accepted_cleanup_log", "none"),
        "v2-cleanup-report.txt": ("accepted_cleanup_proof", "none"),
    }
    for name in PREDICTIONS:
        kinds[name] = ("frozen_pre_native_prediction_artifact", "gzip-9-mtime-0")
    return kinds


def read_json(data: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as error:
        fail(f"cannot parse {label}: {error}")
    if not isinstance(value, dict):
        fail(f"{label} must contain one object")
    return value


def load_members() -> dict[str, bytes]:
    manifest = read_json((ROOT / "manifest.json").read_bytes(), "manifest.json")
    if set(manifest) != {"format", "files"} or manifest.get("format") != "flexcolor-native-evidence-v1":
        fail("manifest format drifted")
    records = manifest.get("files")
    kinds = expected_kinds()
    if not isinstance(records, dict) or set(records) != set(kinds):
        fail("manifest logical evidence set drifted")
    expected_files = set(records) | {"manifest.json"}
    actual_files = {path.name for path in ROOT.iterdir() if path.is_file()}
    if actual_files != expected_files:
        fail(
            f"bundle membership drift: missing={sorted(expected_files-actual_files)} "
            f"extra={sorted(actual_files-expected_files)}"
        )
    payloads: dict[str, bytes] = {}
    shape = {
        "kind",
        "compression",
        "stored_bytes",
        "stored_sha256",
        "original_bytes",
        "original_sha256",
    }
    for name, record in records.items():
        if Path(name).name != name or name.startswith("."):
            fail(f"unsafe manifest member: {name!r}")
        if not isinstance(record, dict) or set(record) != shape:
            fail(f"manifest record shape drifted: {name}")
        if (record.get("kind"), record.get("compression")) != kinds[name]:
            fail(f"manifest classification drifted: {name}")
        stored = (ROOT / name).read_bytes()
        if len(stored) != record.get("stored_bytes") or sha256(stored) != record.get("stored_sha256"):
            fail(f"stored evidence drift: {name}")
        if record["compression"] == "none":
            original = stored
        else:
            if stored[:3] != b"\x1f\x8b\x08" or stored[3] != 0 or stored[4:8] != b"\0\0\0\0":
                fail(f"non-deterministic gzip header: {name}")
            try:
                original = gzip.decompress(stored)
            except (EOFError, OSError) as error:
                fail(f"invalid gzip evidence {name}: {error}")
        if len(original) != record.get("original_bytes") or sha256(original) != record.get("original_sha256"):
            fail(f"original evidence drift: {name}")
        payloads[name] = original
    return payloads


def parse_sums(data: bytes, label: str) -> dict[str, str]:
    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeError as error:
        fail(f"{label} is not ASCII: {error}")
    result: dict[str, str] = {}
    for number, line in enumerate(lines, 1):
        fields = line.split("  ", 1)
        if len(fields) != 2 or len(fields[0]) != 64:
            fail(f"malformed {label} line {number}")
        checksum, name = fields
        try:
            int(checksum, 16)
        except ValueError:
            fail(f"non-hex {label} checksum on line {number}")
        if name in result or Path(name).name != name or name.startswith("."):
            fail(f"unsafe or duplicate {label} name: {name!r}")
        result[name] = checksum
    return result


def verify_preparation(payloads: dict[str, bytes]) -> None:
    for label in ("v1", "v2"):
        observed = parse_sums(payloads[f"{label}-immutable-sha256.txt"], f"{label} immutable ledger")
        expected = PREP_COMMON | PREP_VARIANTS[label]
        if observed != expected:
            fail(f"{label} frozen preparation checksum ledger drifted")
    direct = {
        "baseline.fff": payloads["baseline.fff.gz"],
        "prediction.json": payloads["prediction.json"],
        "source-manifest.json": payloads["source-manifest.json"],
        **{name.removesuffix(".gz"): payloads[name] for name in PREDICTIONS},
    }
    for name, data in direct.items():
        if sha256(data) != PREP_COMMON[name]:
            fail(f"preserved frozen input disagrees with pre-native ledgers: {name}")


def c519_allocation(data: bytes) -> tuple[int, int]:
    if len(data) < 8:
        fail("truncated TIFF source")
    order = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else ""
    if not order or struct.unpack_from(order + "H", data, 2)[0] != 42:
        fail("source is not classic TIFF")
    ifd = struct.unpack_from(order + "I", data, 4)[0]
    if ifd + 2 > len(data):
        fail("source IFD is out of bounds")
    count = struct.unpack_from(order + "H", data, ifd)[0]
    if ifd + 2 + count * 12 + 4 > len(data):
        fail("source IFD entries are out of bounds")
    for index in range(count):
        entry = ifd + 2 + index * 12
        tag, kind, size, offset = struct.unpack_from(order + "HHII", data, entry)
        if tag == 0xC519:
            if kind != 1 or size <= 4 or offset + size > len(data):
                fail("C519 is not a bounded external BYTE allocation")
            return offset, size
    fail("source has no C519 tag")


def c519_document(allocation: bytes) -> dict[str, Any]:
    if len(allocation) < 4:
        fail("truncated C519 allocation")
    length = struct.unpack_from(">I", allocation)[0]
    if length > len(allocation) - 4:
        fail("C519 plist length exceeds its allocation")
    try:
        document = plistlib.loads(allocation[4 : 4 + length])
    except plistlib.InvalidFileException as error:
        fail(f"invalid C519 plist: {error}")
    if not isinstance(document, dict):
        fail("C519 root is not a dictionary")
    return document


def selected_correction(document: dict[str, Any]) -> dict[str, Any]:
    records = document.get("ImageSettings")
    if document.get("CurrentIx") != 1 or not isinstance(records, list) or len(records) != 2:
        fail("selected C519 record envelope drifted")
    correction = records[1].get("ImageCorrection")
    if not isinstance(correction, dict):
        fail("selected C519 correction is missing")
    return correction


def verify_sources(payloads: dict[str, bytes], session: dict[str, Any]) -> None:
    baseline = payloads["baseline.fff.gz"]
    replacement = payloads["ev-1p5.c519.gz"]
    if len(baseline) != 797004 or sha256(baseline) != BASELINE:
        fail("baseline source drifted")
    if len(replacement) != 400000 or sha256(replacement) != CANDIDATE_C519:
        fail("candidate C519 replacement drifted")
    offset, size = c519_allocation(baseline)
    if (offset, size) != (78, 400000):
        fail("baseline C519 allocation moved")
    outside = baseline[:offset] + baseline[offset + size :]
    candidate = baseline[:offset] + replacement + baseline[offset + size :]
    if sha256(outside) != OUTSIDE_C519 or sha256(candidate) != CANDIDATE:
        fail("source hashes or outside-C519 identity drifted")
    if c519_allocation(candidate) != (offset, size):
        fail("candidate C519 TIFF entry drifted")
    before_document = c519_document(baseline[offset : offset + size])
    after_document = c519_document(replacement)
    expected_before = {
        "Convert": False,
        "EmbedProfile": True,
        "FilmCurve": 2,
        "FilmType": 1,
        "Gamma": 2.2,
        "InputProfile": "Flextight X5 & 949",
        "Mode": 1,
        "RGBProfile": "sRGB Color Space Profile.icm",
    }
    before = selected_correction(before_document)
    after = selected_correction(after_document)
    if before != expected_before or "EV" in before:
        fail("baseline selected correction drifted")
    if type(after.get("EV")) is not float or after["EV"] != 1.5:
        fail("candidate EV is not a strict plist real 1.5")
    stripped = copy.deepcopy(after_document)
    selected_correction(stripped).pop("EV")
    if stripped != before_document or set(after) != set(before) | {"EV"}:
        fail("EV is not the only semantic C519 change")
    source_manifest = read_json(payloads["source-manifest.json"], "source-manifest.json")
    expected_source = {
        "baseline_source_sha256": BASELINE,
        "baseline_sha256": BASELINE,
        "candidate_sha256": CANDIDATE,
        "bytes": 797004,
        "c519_offset": 78,
        "c519_allocation": 400000,
        "outside_c519_sha256": OUTSIDE_C519,
        "current_ix": 1,
        "strict_semantic_difference": {"added_key": "EV", "type": "float", "value": 1.5},
    }
    if source_manifest != {
        "campaign": "selected-C519 EV=1.5 boundary",
        "preparation_only": True,
        "source": expected_source,
        "native_plan": {
            "sessions": ["reference", "EV=1.5"],
            "session_count": 2,
            "automatic_retries": False,
            "same_transparent_rgb_chain_hook": True,
        },
    }:
        fail("frozen source manifest drifted")
    session_source = session.get("source")
    if not isinstance(session_source, dict) or session_source != {
        "baseline_bytes": 797004,
        "baseline_sha256": BASELINE,
        "c519_allocation_bytes": 400000,
        "c519_offset": 78,
        "candidate_c519_sha256": CANDIDATE_C519,
        "candidate_sha256": CANDIDATE,
        "outside_c519_sha256": OUTSIDE_C519,
        "strict_semantic_difference": {"added_key": "EV", "type": "float", "value": 1.5},
    }:
        fail("session source summary drifted")


def verify_predictions(payloads: dict[str, bytes], session: dict[str, Any]) -> None:
    prediction = read_json(payloads["prediction.json"], "prediction.json")
    if prediction.get("status") != "frozen before native execution" or prediction.get("source_sha256") != CANDIDATE:
        fail("pre-native prediction status or source drifted")
    if prediction.get("fixed_point") != FIXED_POINT:
        fail("fixed-point prediction drifted")
    expected_artifacts: dict[str, dict[str, Any]] = {}
    for compressed_name, (size, checksum) in PREDICTIONS.items():
        data = payloads[compressed_name]
        if len(data) != size or sha256(data) != checksum:
            fail(f"frozen prediction artifact drifted: {compressed_name}")
        expected_artifacts[compressed_name.removesuffix(".gz")] = {
            "bytes": size,
            "sha256": checksum,
        }
    if prediction.get("artifacts") != expected_artifacts:
        fail("prediction artifact metadata drifted")
    hashes = prediction.get("hashes")
    if not isinstance(hashes, dict) or (
        hashes.get("scaled_descriptor") != PREDICTIONS["predicted-ev1p5-scaled-descriptor.bin.gz"][1]
        or hashes.get("post_demosaic") != STAGE_HASHES[0]
        or hashes.get("corrected") != STAGE_HASHES[1]
        or hashes.get("rgb_chain") != PREDICTIONS["predicted-ev1p5-rgb-chain.bin.gz"][1]
        or hashes.get("x5_rgb14") != PREDICTIONS["predicted-ev1p5-x5-rgb14.bin.gz"][1]
        or hashes.get("rgb8") != PREDICTIONS["predicted-ev1p5-rgb8.bin.gz"][1]
        or hashes.get("native_rgb16") != PREDICTIONS["predicted-ev1p5-native-rgb16.bin.gz"][1]
    ):
        fail("prediction headline hashes drifted")
    chain = payloads["predicted-ev1p5-rgb-chain.bin.gz"]
    if tuple(sha256(chain[index * 5760 : (index + 1) * 5760]) for index in range(3)) != STAGE_HASHES:
        fail("predicted chain stage hashes drifted")
    session_prediction = session.get("prediction")
    if not isinstance(session_prediction, dict) or (
        session_prediction.get("status") != "frozen before native execution"
        or session_prediction.get("scaled_descriptor_sha256") != hashes["scaled_descriptor"]
        or session_prediction.get("post_demosaic_sha256") != hashes["post_demosaic"]
        or session_prediction.get("corrected_sha256") != hashes["corrected"]
        or session_prediction.get("serializer_input_sha256") != hashes["corrected"]
        or session_prediction.get("rgb_chain_sha256") != hashes["rgb_chain"]
        or session_prediction.get("x5_rgb14_sha256") != hashes["x5_rgb14"]
        or session_prediction.get("rgb8_sha256") != hashes["rgb8"]
        or session_prediction.get("native_rgb16_sha256") != hashes["native_rgb16"]
    ):
        fail("session prediction summary drifted")


def verify_session(session: dict[str, Any]) -> None:
    expected_acceptance = {
        "candidate_chain_zero_difference": True,
        "candidate_native_rgb16_zero_difference": True,
        "candidate_rgb8_zero_difference": True,
        "candidate_x5_rgb14_zero_difference": True,
        "cleanup_pristine_after_both_campaigns": True,
        "fixed_point_prediction_frozen_before_native": True,
        "hook_dll_excluded_but_pinned": True,
        "only_selected_ev_float_1_5_changed": True,
        "v1_discarded_before_pixel_pipeline": True,
        "v2_two_ordered_native_sessions": True,
    }
    if set(session) != {
        "acceptance",
        "campaign",
        "fixed_point",
        "hook",
        "prediction",
        "pristine_flexcolor_dll_sha256",
        "source",
        "v1_discarded",
        "v2_accepted",
    }:
        fail("session metadata shape drifted")
    if session.get("campaign") != "selected-C519 EV=1.5 exact boundary":
        fail("session campaign label drifted")
    if session.get("acceptance") != expected_acceptance or session.get("fixed_point") != FIXED_POINT:
        fail("session acceptance or fixed-point summary drifted")
    if session.get("pristine_flexcolor_dll_sha256") != PRISTINE:
        fail("session pristine DLL hash drifted")
    if session.get("hook") != {
        "artifact_included": False,
        "bytes": 10573312,
        "embedded_source_ascii": r"C:\ct-general.fff",
        "embedded_source_byte_offset": 10564436,
        "embedded_source_occurrences": 1,
        "same_bytes_in_v1_and_v2": True,
        "sha256": HOOK,
    }:
        fail("excluded hook provenance drifted")


def verify_launchers(payloads: dict[str, bytes], session: dict[str, Any]) -> None:
    try:
        v1 = payloads["v1-run-oracle.sh.gz"].decode("utf-8")
        v2 = payloads["v2-run-oracle.sh.gz"].decode("utf-8")
    except UnicodeError as error:
        fail(f"launcher is not UTF-8: {error}")
    if sha256(payloads["v1-run-oracle.sh.gz"]) != PREP_VARIANTS["v1"]["run_oracle.sh"]:
        fail("v1 launcher hash drifted")
    if sha256(payloads["v2-run-oracle.sh.gz"]) != PREP_VARIANTS["v2"]["run_oracle.sh"]:
        fail("v2 launcher hash drifted")
    v1_lines, v2_lines = set(v1.splitlines()), set(v2.splitlines())
    if not {
        "source_host=$drive/ev1p5-oracle.fff",
        r"source_win='C:\ev1p5-oracle.fff'",
    } <= v1_lines:
        fail("v1 launcher no longer preserves the wrong staged path")
    if not {
        "source_host=$drive/ct-general.fff",
        r"source_win='C:\ct-general.fff'",
    } <= v2_lines:
        fail("v2 launcher no longer matches the hook path")
    normalized = v2
    replacements = (
        ("work=/private/tmp/c519-ev-1p5-v2", "work=/private/tmp/c519-ev-1p5-v1"),
        ("source_host=$drive/ct-general.fff", "source_host=$drive/ev1p5-oracle.fff"),
        (r"source_win='C:\ct-general.fff'", r"source_win='C:\ev1p5-oracle.fff'"),
        ("env PYTHONDONTWRITEBYTECODE=1 WINEPREFIX=", "env WINEPREFIX="),
        ('python3 -B "$runner"', 'python3 "$runner"'),
    )
    for old, new in replacements:
        if normalized.count(old) != 1:
            fail(f"v2 launcher normalization token count drifted: {old}")
        normalized = normalized.replace(old, new)
    if normalized != v1:
        fail("launcher delta exceeds the source-path correction and bytecode hygiene")
    safety_tokens = (
        "prefix=/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix",
        f"expected_pristine={PRISTINE}",
        f"expected_hook={HOOK}",
        "WINEPREFIX=\"$prefix\" /opt/homebrew/bin/wineserver -k",
        "env FC_SOURCE_PATH='C:\\valid.fff' python3 \"$builder\" --restore",
    )
    for token in safety_tokens:
        if v1.count(token) != 1 or v2.count(token) != 1:
            fail(f"launcher safety token drifted: {token}")
    hook = session["hook"]
    if hook["embedded_source_ascii"] != r"C:\ct-general.fff" or hook["sha256"] != HOOK:
        fail("hook path/hash provenance disagrees with corrected launcher")


def read_attempts(data: bytes, label: str) -> list[dict[str, str]]:
    try:
        text = data.decode("utf-8")
    except UnicodeError as error:
        fail(f"{label} is not UTF-8: {error}")
    rows = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
    expected_fields = [
        "event",
        "attempt",
        "label",
        "fixture_sha256",
        "timestamp_utc",
        "runner_status",
        "output_bytes",
        "chain_bytes",
    ]
    if not rows or list(rows[0]) != expected_fields:
        fail(f"{label} columns drifted")
    return rows


def verify_attempts_and_logs(payloads: dict[str, bytes]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    v1 = read_attempts(payloads["v1-attempts.tsv"], "v1 attempt ledger")
    v2 = read_attempts(payloads["v2-attempts.tsv"], "v2 attempt ledger")
    expected_v1 = [
        {
            "event": "start", "attempt": "1", "label": "reference", "fixture_sha256": BASELINE,
            "timestamp_utc": "2026-09-01T01:16:59Z", "runner_status": "-", "output_bytes": "-", "chain_bytes": "-",
        },
        {
            "event": "finish", "attempt": "1", "label": "reference", "fixture_sha256": BASELINE,
            "timestamp_utc": "2026-09-01T01:21:13Z", "runner_status": "1", "output_bytes": "0", "chain_bytes": "0",
        },
    ]
    expected_v2 = [
        {
            "event": "start", "attempt": "1", "label": "reference", "fixture_sha256": BASELINE,
            "timestamp_utc": "2026-09-01T01:28:04Z", "runner_status": "-", "output_bytes": "-", "chain_bytes": "-",
        },
        {
            "event": "finish", "attempt": "1", "label": "reference", "fixture_sha256": BASELINE,
            "timestamp_utc": "2026-09-01T01:28:28Z", "runner_status": "0", "output_bytes": "6316", "chain_bytes": "17280",
        },
        {
            "event": "start", "attempt": "2", "label": "ev1p5", "fixture_sha256": CANDIDATE,
            "timestamp_utc": "2026-09-01T01:28:29Z", "runner_status": "-", "output_bytes": "-", "chain_bytes": "-",
        },
        {
            "event": "finish", "attempt": "2", "label": "ev1p5", "fixture_sha256": CANDIDATE,
            "timestamp_utc": "2026-09-01T01:28:51Z", "runner_status": "0", "output_bytes": "6316", "chain_bytes": "17280",
        },
    ]
    if v1 != expected_v1 or v2 != expected_v2:
        fail("ordered attempt ledgers drifted")
    v1_log = payloads["v1-attempt-1-reference-run.log.gz"].decode("utf-8", errors="replace")
    required_v1 = (
        "connected and held session",
        "elapsed=241s rc=None listener=True poked=True worker=False attempts=1",
        "output_seen=False output=0",
        "rgb_chains= []",
        "raw_correction_state= 0",
        "saturation_state= 0",
        "lightness_state= 0",
        "gradient_states= [0, 0]",
        "hotpix_chain= 0",
        "filter_chain= 0",
        "FlexColor did not produce a complete TIFF",
    )
    if any(token not in v1_log for token in required_v1) or "worker=True" in v1_log or "output_seen=True" in v1_log:
        fail("v1 log no longer proves failure before the pixel pipeline")
    if payloads["v1-body.log"] or payloads["v1-cleanup.log"]:
        fail("v1 empty wrapper/cleanup logs drifted")
    success_logs = (
        ("v2-attempt-1-reference-run.log.gz", "elapsed=11s"),
        ("v2-attempt-2-ev1p5-run.log.gz", "elapsed=9s"),
    )
    for name, elapsed in success_logs:
        text = payloads[name].decode("utf-8", errors="replace")
        required = (
            "connected and held session",
            elapsed,
            "worker=True",
            "output_seen=True output=6316",
            "rgb_chains= [('R",
            ", 17280)]",
        )
        if any(token not in text for token in required) or "did not produce a complete TIFF" in text:
            fail(f"accepted runner log drifted: {name}")
    return v1, v2


def parse_cleanup(data: bytes, label: str, body_status: str) -> None:
    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeError as error:
        fail(f"{label} is not ASCII: {error}")
    values: dict[str, str] = {}
    for line in lines:
        if line.count("=") != 1:
            fail(f"malformed {label} line")
        key, value = line.split("=", 1)
        if key in values:
            fail(f"duplicate {label} field: {key}")
        values[key] = value
    expected = {
        "body_status": body_status,
        "live_sha256": PRISTINE,
        "prehook_sha256": PRISTINE,
        "prefix_open": "no",
        "staged_source_absent": "yes",
        "staged_output_absent": "yes",
        "staged_chain_absent": "yes",
        "lock_absent": "yes",
        "cleanup_status": "0",
    }
    if values != expected:
        fail(f"{label} does not prove pristine cleanup")


def verify_cleanup(payloads: dict[str, bytes]) -> None:
    parse_cleanup(payloads["v1-cleanup-report.txt"], "v1 cleanup report", "49")
    parse_cleanup(payloads["v2-cleanup-report.txt"], "v2 cleanup report", "0")
    if payloads["v2-cleanup.log"]:
        fail("v2 cleanup log is no longer empty")
    for name, count in (("v1-restore.log", 4), ("v2-restore.log", 7)):
        if payloads[name].decode("ascii").splitlines() != ["restored prehook DLL"] * count:
            fail(f"{name} restore transcript drifted")


def verify_preflights(payloads: dict[str, bytes]) -> None:
    v1 = read_json(payloads["v1-preflight.json"], "v1 preflight")
    v2 = read_json(payloads["v2-preflight.json"], "v2 preflight")
    for value in (v1, v2):
        if (
            value.get("status") != "immutable preflight exact"
            or value.get("immutable_files") != 17
            or value.get("fixed_point") != FIXED_POINT
            or value.get("x5_rgb14_sha256") != PREDICTIONS["predicted-ev1p5-x5-rgb14.bin.gz"][1]
            or value.get("rgb8_sha256") != PREDICTIONS["predicted-ev1p5-rgb8.bin.gz"][1]
            or value.get("source", {}).get("candidate_sha256") != CANDIDATE
            or value.get("source", {}).get("outside_c519_sha256") != OUTSIDE_C519
        ):
            fail("campaign preflight drifted")
    if "launcher_contract" in v1:
        fail("v1 preflight unexpectedly checked the launcher path")
    expected_contract = {"embedded_source": r"C:\ct-general.fff", "staged_source": r"C:\ct-general.fff"}
    if v2.get("launcher_contract") != expected_contract:
        fail("v2 preflight launcher contract drifted")


def tiff_rgb16(data: bytes, label: str) -> bytes:
    if len(data) < 8:
        fail(f"{label}: truncated TIFF")
    order = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else ""
    if not order or struct.unpack_from(order + "H", data, 2)[0] != 42:
        fail(f"{label}: not classic TIFF")
    ifd = struct.unpack_from(order + "I", data, 4)[0]
    if ifd + 2 > len(data):
        fail(f"{label}: IFD out of bounds")
    count = struct.unpack_from(order + "H", data, ifd)[0]
    end = ifd + 2 + count * 12
    if end + 4 > len(data):
        fail(f"{label}: IFD entries out of bounds")
    tags: dict[int, tuple[int, tuple[int, ...]]] = {}
    type_sizes = {1: 1, 3: 2, 4: 4}
    type_formats = {1: "B", 3: "H", 4: "I"}
    for index in range(count):
        entry = ifd + 2 + index * 12
        tag, kind, amount = struct.unpack_from(order + "HHI", data, entry)
        if tag in tags or kind not in type_sizes:
            continue
        byte_count = type_sizes[kind] * amount
        if byte_count <= 4:
            raw = data[entry + 8 : entry + 8 + byte_count]
        else:
            offset = struct.unpack_from(order + "I", data, entry + 8)[0]
            if offset + byte_count > len(data):
                fail(f"{label}: tag {tag:#x} value out of bounds")
            raw = data[offset : offset + byte_count]
        values = struct.unpack(order + str(amount) + type_formats[kind], raw)
        tags[tag] = (kind, values)
    expected = {
        0x100: (3, (40,)),
        0x101: (3, (24,)),
        0x102: (3, (16, 16, 16)),
        0x103: (3, (1,)),
        0x106: (3, (2,)),
        0x111: (4, (192,)),
        0x115: (3, (3,)),
        0x116: (4, (24,)),
        0x117: (4, (5760,)),
    }
    if any(tags.get(tag) != value for tag, value in expected.items()):
        fail(f"{label}: RGB16 TIFF layout drifted")
    if struct.unpack_from(order + "I", data, end)[0] != 0:
        fail(f"{label}: unexpected additional IFD")
    strip = data[192 : 192 + 5760]
    if len(strip) != 5760:
        fail(f"{label}: truncated pixel strip")
    words = struct.unpack(order + "2880H", strip)
    return struct.pack("<2880H", *words)


def u16_words(data: bytes, label: str) -> tuple[int, ...]:
    if len(data) % 2:
        fail(f"{label}: odd byte count")
    return tuple(value for (value,) in struct.iter_unpack("<H", data))


def different_words(left: bytes, right: bytes, label: str) -> int:
    if len(left) != len(right):
        fail(f"{label}: unequal byte counts")
    return sum(a != b for a, b in zip(u16_words(left, label), u16_words(right, label), strict=True))


def verify_native(payloads: dict[str, bytes], attempts: list[dict[str, str]]) -> None:
    reference_tiff = payloads["v2-reference-native.tif.gz"]
    candidate_tiff = payloads["v2-ev1p5-native.tif.gz"]
    reference_chain = payloads["v2-reference-rgb-chain.bin.gz"]
    candidate_chain = payloads["v2-ev1p5-rgb-chain.bin.gz"]
    predicted_chain = payloads["predicted-ev1p5-rgb-chain.bin.gz"]
    predicted_native = payloads["predicted-ev1p5-native-rgb16.bin.gz"]
    predicted_x5 = payloads["predicted-ev1p5-x5-rgb14.bin.gz"]
    predicted_rgb8 = payloads["predicted-ev1p5-rgb8.bin.gz"]
    if len(reference_chain) != 17280 or len(candidate_chain) != 17280:
        fail("accepted RGB-chain size drifted")
    if sha256(reference_tiff) != REFERENCE_TIFF or sha256(reference_chain) != REFERENCE_CHAIN:
        fail("known reference TIFF or chain drifted")
    if sha256(candidate_tiff) != CANDIDATE_TIFF:
        fail("EV=1.5 native TIFF drifted")
    reference_native = tiff_rgb16(reference_tiff, "reference TIFF")
    candidate_native = tiff_rgb16(candidate_tiff, "EV=1.5 TIFF")
    if sha256(reference_native) != REFERENCE_NATIVE:
        fail("reference decoded RGB16 drifted")
    if different_words(candidate_chain, predicted_chain, "EV=1.5 chain") != 0:
        fail("EV=1.5 native chain differs from the frozen prediction")
    if different_words(candidate_native, predicted_native, "EV=1.5 native RGB16") != 0:
        fail("EV=1.5 decoded native RGB16 differs from the frozen prediction")
    corrected = candidate_chain[5760:11520]
    x5 = b"".join((value >> 2).to_bytes(2, "little") for value in u16_words(corrected, "corrected stage"))
    if different_words(x5, predicted_x5, "EV=1.5 X5 RGB14") != 0:
        fail("EV=1.5 X5 boundary differs from the frozen prediction")
    native_words = u16_words(candidate_native, "EV=1.5 native RGB16")
    rgb8 = bytes(value >> 8 for value in native_words)
    if rgb8 != predicted_rgb8:
        fail("EV=1.5 RGB8 differs from the frozen prediction")
    if any(value & 3 for value in native_words):
        fail("EV=1.5 native RGB16 low two bits are not all zero")
    if different_words(reference_native, candidate_native, "native EV effect") != 1192:
        fail("native EV effect count drifted")
    stage_differences = [
        different_words(
            reference_chain[index * 5760 : (index + 1) * 5760],
            candidate_chain[index * 5760 : (index + 1) * 5760],
            f"EV chain stage {index}",
        )
        for index in range(3)
    ]
    if stage_differences != [2880, 2150, 2150]:
        fail("native EV chain-effect counts drifted")
    report = read_json(payloads["v2-verification.json"], "v2 verification")
    expected_checks = {
        "baseline_chain_known": True,
        "baseline_tiff_known": True,
        "candidate_chain_byte_exact": True,
        "candidate_low_two_bits_zero": True,
        "candidate_native_pixel_exact": True,
        "candidate_rgb8_exact": True,
        "candidate_x5_exact": True,
    }
    if (
        report.get("status") != "exact pre-native prediction matched"
        or report.get("fixed_point") != FIXED_POINT
        or report.get("checks") != expected_checks
        or report.get("attempt_events") != attempts
    ):
        fail("accepted campaign verification headline drifted")
    expected_totals = {
        "decoded_native_rgb16": 2880,
        "rgb8": 2880,
        "rgb_chain": 8640,
        "x5_rgb14": 2880,
    }
    differences = report.get("prediction_differences")
    if not isinstance(differences, dict) or set(differences) != set(expected_totals):
        fail("accepted prediction-difference report shape drifted")
    for name, total in expected_totals.items():
        value = differences[name]
        if (
            value.get("equal") is not True
            or value.get("different_components") != 0
            or value.get("total_components") != total
            or value.get("minimum_delta") != 0
            or value.get("maximum_delta") != 0
            or value.get("maximum_absolute_delta") != 0
            or value.get("first_locations") != []
        ):
            fail(f"accepted zero-difference report drifted: {name}")
    artifacts = report.get("artifacts", {})
    if artifacts != {
        "ev1p5_chain_sha256": PREDICTIONS["predicted-ev1p5-rgb-chain.bin.gz"][1],
        "ev1p5_decoded_rgb16_sha256": PREDICTIONS["predicted-ev1p5-native-rgb16.bin.gz"][1],
        "ev1p5_rgb8_sha256": PREDICTIONS["predicted-ev1p5-rgb8.bin.gz"][1],
        "ev1p5_tiff_sha256": CANDIDATE_TIFF,
        "ev1p5_x5_rgb14_sha256": PREDICTIONS["predicted-ev1p5-x5-rgb14.bin.gz"][1],
        "reference_chain_sha256": REFERENCE_CHAIN,
        "reference_tiff_sha256": REFERENCE_TIFF,
    }:
        fail("accepted verification artifact hashes drifted")
    native_effect = report.get("native_effect", {})
    if native_effect.get("decoded_rgb16", {}).get("different_components") != 1192:
        fail("archived native EV effect drifted")
    if [item.get("different_components") for item in native_effect.get("rgb_chain_stages", [])] != [2880, 2150, 2150]:
        fail("archived chain EV effect drifted")
    body = payloads["v2-body.log.gz"]
    report_bytes = payloads["v2-verification.json"]
    marker = b"BODY_COMPLETE attempts=2 order=reference,ev1p5 prediction=exact\n"
    if body.count(report_bytes) != 1 or not body.endswith(marker):
        fail("accepted wrapper body completion proof drifted")


def verify_provenance(payloads: dict[str, bytes], session: dict[str, Any]) -> None:
    v1 = session.get("v1_discarded")
    v2 = session.get("v2_accepted")
    if not isinstance(v1, dict) or not isinstance(v2, dict):
        fail("campaign provenance summaries are missing")
    expected_v1 = {
        "attempt_ledger_sha256": sha256(payloads["v1-attempts.tsv"]),
        "body_log_sha256": sha256(payloads["v1-body.log"]),
        "body_status": 49,
        "cleanup_log_sha256": sha256(payloads["v1-cleanup.log"]),
        "cleanup_report_sha256": sha256(payloads["v1-cleanup-report.txt"]),
        "failure_stage": "before native pixel pipeline",
        "immutable_ledger_sha256": sha256(payloads["v1-immutable-sha256.txt"]),
        "launcher_sha256": sha256(payloads["v1-run-oracle.sh.gz"]),
        "preflight_sha256": sha256(payloads["v1-preflight.json"]),
        "reason": "launcher staged a source path different from the hook's embedded source path; no evidence accepted",
        "restore_log_sha256": sha256(payloads["v1-restore.log"]),
        "runner_log_sha256": sha256(payloads["v1-attempt-1-reference-run.log.gz"]),
    }
    expected_v2 = {
        "attempt_ledger_sha256": sha256(payloads["v2-attempts.tsv"]),
        "body_log_sha256": sha256(payloads["v2-body.log.gz"]),
        "body_status": 0,
        "cleanup_log_sha256": sha256(payloads["v2-cleanup.log"]),
        "cleanup_report_sha256": sha256(payloads["v2-cleanup-report.txt"]),
        "ev1p5_chain_sha256": sha256(payloads["v2-ev1p5-rgb-chain.bin.gz"]),
        "ev1p5_decoded_rgb16_sha256": PREDICTIONS["predicted-ev1p5-native-rgb16.bin.gz"][1],
        "ev1p5_native_tiff_sha256": sha256(payloads["v2-ev1p5-native.tif.gz"]),
        "immutable_ledger_sha256": sha256(payloads["v2-immutable-sha256.txt"]),
        "launcher_sha256": sha256(payloads["v2-run-oracle.sh.gz"]),
        "preflight_sha256": sha256(payloads["v2-preflight.json"]),
        "reference_chain_sha256": sha256(payloads["v2-reference-rgb-chain.bin.gz"]),
        "reference_decoded_rgb16_sha256": REFERENCE_NATIVE,
        "reference_native_tiff_sha256": sha256(payloads["v2-reference-native.tif.gz"]),
        "restore_log_sha256": sha256(payloads["v2-restore.log"]),
        "runner_log_sha256": {
            "ev1p5": sha256(payloads["v2-attempt-2-ev1p5-run.log.gz"]),
            "reference": sha256(payloads["v2-attempt-1-reference-run.log.gz"]),
        },
        "verification_sha256": sha256(payloads["v2-verification.json"]),
    }
    if v1 != expected_v1 or v2 != expected_v2:
        fail("session campaign provenance hashes drifted")


def main() -> None:
    payloads = load_members()
    session = read_json(payloads["session.json"], "session.json")
    verify_session(session)
    verify_preparation(payloads)
    verify_sources(payloads, session)
    verify_predictions(payloads, session)
    verify_launchers(payloads, session)
    verify_preflights(payloads)
    _, v2_attempts = verify_attempts_and_logs(payloads)
    verify_cleanup(payloads)
    verify_native(payloads, v2_attempts)
    verify_provenance(payloads, session)
    print(
        "verified: EV=1.5 selected-C519 source; v1 failed before pixel pipeline; "
        "v2 exact 0/8640 chain and 0/2880 native/X5/RGB8; pristine cleanup"
    )


if __name__ == "__main__":
    main()
