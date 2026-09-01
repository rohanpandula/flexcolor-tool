#!/usr/bin/env python3
"""Standard-library verifier/loader for selected C519 ColorNoiseRadius=2."""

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
RADIUS2_SOURCE = "943f6fff7f78b69c448ad86052adbec9848a9d34c32b30a5c4f194fcf5f1b1b6"
OUTSIDE_C519 = "63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258"
REFERENCE_TIFF = "b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e"
REFERENCE_CHAIN = "798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59"
RADIUS2_TIFF = "9a338df243314502eae98bf59db2057975eac1d7161ebd36dc1c14deb07e3e0a"
RADIUS2_CHAIN = "90b42c2bb075aa36d2beed7c4d90d5cc99ebb5a4cfbc72b9a9a4e20387ce1d28"
REFERENCE_STAGES = (
    "b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5",
    "5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f",
    "5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f",
)
RADIUS2_STAGES = (
    "88b89494efa4256a027c04a3729b42fa7897dad729d2cdaaf245a08a895cf3c5",
    "5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f",
    "5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f",
)

TIFF_BYTES = 6316
STAGE_BYTES = 40 * 24 * 3 * 2
CHAIN_BYTES = 3 * STAGE_BYTES
SNAPSHOT_BYTES = 1_352_492
FXSAVE_BYTES = 0x200
OBJECT_BYTES = 0x12C
DIRECTION_FIELD = 0x70
FLOAT_FIELDS = (0xF8, 0x100, 0x104, 0x108, 0x10C, 0x11C, 0x120)
CAPTURE_FIELDS = (DIRECTION_FIELD, *FLOAT_FIELDS)
DIRECTION_BYTES = 88 * 512 * 2
FLOAT_PLANE_BYTES = 88 * 512 * 4
VTABLE = 0x7071A774
FPCW = 0x027F
MXCSR = 0x1FA0
FLEXCOLOR_START = 0x70000000
FLEXCOLOR_STOP = 0x70AEE000

KINDS = {
    "README.md": ("documentation", "none"),
    "session.json": ("sanitized_session_metadata", "none"),
    "verify.py": ("offline_verifier_and_loader", "none"),
    "reference.fff.gz": ("reference_source_fff", "gzip-9-mtime-0"),
    "radius2.c519.gz": ("candidate_c519_allocation", "gzip-9-mtime-0"),
    "differential-source-manifest.json.gz": ("differential_frozen_source_manifest", "gzip-9-mtime-0"),
    "differential-preflight.json.gz": ("differential_frozen_preflight", "gzip-9-mtime-0"),
    "differential-immutable-sha256.txt.gz": ("differential_frozen_checksum_ledger", "gzip-9-mtime-0"),
    "differential-run_oracle.sh.gz": ("differential_frozen_launcher", "gzip-9-mtime-0"),
    "differential-attempts.tsv.gz": ("differential_ordered_attempt_ledger", "gzip-9-mtime-0"),
    "differential-verification.json.gz": ("differential_native_verification", "gzip-9-mtime-0"),
    "differential-restore.log.gz": ("differential_restore_log", "gzip-9-mtime-0"),
    "differential-cleanup-report.txt.gz": ("differential_cleanup_proof", "gzip-9-mtime-0"),
    "differential-reference-native.tif.gz": ("differential_reference_native_tiff", "gzip-9-mtime-0"),
    "differential-reference-rgb-chain.bin.gz": ("differential_reference_rgb_chain", "gzip-9-mtime-0"),
    "differential-radius2-native.tif.gz": ("differential_radius2_native_tiff", "gzip-9-mtime-0"),
    "differential-radius2-rgb-chain.bin.gz": ("differential_radius2_rgb_chain", "gzip-9-mtime-0"),
    "full-state-campaign.json.gz": ("full_state_frozen_campaign_manifest", "gzip-9-mtime-0"),
    "full-state-preflight.json.gz": ("full_state_frozen_preflight", "gzip-9-mtime-0"),
    "full-state-immutable-sha256.txt.gz": ("full_state_frozen_checksum_ledger", "gzip-9-mtime-0"),
    "full-state-run_oracle.sh.gz": ("full_state_frozen_launcher", "gzip-9-mtime-0"),
    "full-state-attempts.tsv.gz": ("full_state_ordered_attempt_ledger", "gzip-9-mtime-0"),
    "full-state-verification.json.gz": ("full_state_native_verification", "gzip-9-mtime-0"),
    "independent-verification.json.gz": ("independent_full_state_verification", "gzip-9-mtime-0"),
    "full-state-restore.log.gz": ("full_state_restore_log", "gzip-9-mtime-0"),
    "full-state-cleanup-report.txt.gz": ("full_state_cleanup_proof", "gzip-9-mtime-0"),
    "full-state-reference-native.tif.gz": ("full_state_reference_native_tiff", "gzip-9-mtime-0"),
    "full-state-reference-rgb-chain.bin.gz": ("full_state_reference_rgb_chain", "gzip-9-mtime-0"),
    "full-state-radius2-native.tif.gz": ("full_state_radius2_native_tiff", "gzip-9-mtime-0"),
    "full-state-radius2-rgb-chain.bin.gz": ("full_state_radius2_rgb_chain", "gzip-9-mtime-0"),
    "reference-cnf1.bin": ("reference_cnf1_record", "none"),
    "radius2-cnf1.bin": ("radius2_cnf1_record", "none"),
    "call-records.bin": ("radius2_native_call_records", "none"),
    "h1-pre.bin.gz": ("radius2_h1_pre_full_state", "gzip-9-mtime-0"),
    "h1-post.bin.gz": ("radius2_h1_post_full_state", "gzip-9-mtime-0"),
    "h2-post.bin.gz": ("radius2_h2_post_full_state", "gzip-9-mtime-0"),
}

ORIGINAL_SHA256 = {
    "differential-source-manifest.json.gz": "236d36712d43dabe47ac07cbab561da89f4efde02f8057ca7d1a57af1de3d96d",
    "differential-preflight.json.gz": "39dd28f4d1fe525687447338bf407dbcc918b5f95e5389fb3acfe2f0c9fc0a53",
    "differential-immutable-sha256.txt.gz": "c2de89660e65da8af900f6db457f2fd536451bbcb092b3e73962c8ca490c9c90",
    "differential-run_oracle.sh.gz": "05d511b4a51c185f8d57cf3457f2c21b616be27c8b97cf12b82db40958aa1f0b",
    "differential-attempts.tsv.gz": "fad13b8712f39c395cf2feab084632a181b101a3d32dc47d5c43db24d6a6e58d",
    "differential-verification.json.gz": "ed99a45913d6a61ad9338a4dc3bf12a4221ad2e091364b57eeab463a1ca4ca53",
    "differential-restore.log.gz": "b0a0ac16304c9478e066cd1d895a3cc906d8495e681db7a49ff444ebc78c1518",
    "differential-cleanup-report.txt.gz": "d01fa48d4cf3c24fad52b4e7e130c3d515e7f2aca1dd7ffe190d0032961dca02",
    "full-state-campaign.json.gz": "68e8802b3b0db5f285144e51a5c02c38a83b785fdcc469f3ef29f4e0332937a1",
    "full-state-preflight.json.gz": "822f9c94a4115d601f8e90f73b66b2110ade6e65e7bd85a7a31860af606da379",
    "full-state-immutable-sha256.txt.gz": "45cebdc79ffde8fa6444b765a098c63c4dc13fbb4f70970d5949e7f628d55abb",
    "full-state-run_oracle.sh.gz": "ee43a3ff27cd1ca7bdf3f05d329de26ff92a74cf1ad6c452a5a3537c6fd2f040",
    "full-state-attempts.tsv.gz": "50493495ff723752b0dc1b4493b146bbf3dc0ecaaa1ee8b52cd2e003823083ca",
    "full-state-verification.json.gz": "d7397949e269e3d9278c421a1baa9b62ed9496084faf7f914e5debc61518f31c",
    "independent-verification.json.gz": "d7397949e269e3d9278c421a1baa9b62ed9496084faf7f914e5debc61518f31c",
    "full-state-restore.log.gz": "b0a0ac16304c9478e066cd1d895a3cc906d8495e681db7a49ff444ebc78c1518",
    "full-state-cleanup-report.txt.gz": "9bcae642566d2ef525b7c54ab80384b2604567ec0c694dbfa5d841afed29429d",
}

DIFFERENTIAL_LEDGER = {
    "README.md": "f79d82edd49000ebb7365ce7ce46400f32b782d162aa3a10ba56cd6500397fd0",
    "b127_build_forced_manager_f440.py": "76f43ed7771b17054c94ced1229d71db0f399b7c6e3a59cb77e53a88001f4a5c",
    "b127_rgb_pair_hooked.dll": "f2345851d59eca65e654c1a8b36acab58668d08791e7d4522fd62464fbe134f7",
    "b128_run_forced_manager_f440.py": "14ee32c148cb65e57fe4658120d1533502f700f6b029ceb848b2c572521ced73",
    "baseline-source.fff": REFERENCE_SOURCE,
    "baseline.fff": REFERENCE_SOURCE,
    "build_sources.py": "8b166473dab610f450ed7fb9685f68a9363f2b4a8e537738dc1fcc7cf8598832",
    "radius-two.fff": RADIUS2_SOURCE,
    "run_exact_tiff.py": "3b38588a819407862e368e0cfb61fa5bc6bf04e474fa326a835a30c264976179",
    "run_oracle.sh": "05d511b4a51c185f8d57cf3457f2c21b616be27c8b97cf12b82db40958aa1f0b",
    "source-manifest.json": "236d36712d43dabe47ac07cbab561da89f4efde02f8057ca7d1a57af1de3d96d",
    "verify_campaign.py": "473da6bbd6db5d5224a6437c2b05e9f0fedaeb0c696ea7ebec43c20e8a6bb12e",
}

FULL_STATE_LEDGER = {
    "README.md": "8619e2a706ba8bbc752098198678fad1e0a15d5278b7ac5454657c52cafbc904",
    "STATIC_EVIDENCE.md": "7c98234ca296872c9a406512c6c8f53c7b1903f1ed971b90d70c8f2f3bbfc058",
    "b127_rgb_pair_cn_state_hooked.dll": "5fcbe45fa4ea9251512c110c42b470aff51c415b26a72147500a66e7ab6a67d4",
    "b127_radius2_full_state_hooked.dll": "90eaa5659fbd741b9e95407e7aeae39e9a33c1e6781b43af89cdfe8621e4dcfc",
    "b127_build_forced_manager_f440.py": "76f43ed7771b17054c94ced1229d71db0f399b7c6e3a59cb77e53a88001f4a5c",
    "b128_run_forced_manager_f440.py": "14ee32c148cb65e57fe4658120d1533502f700f6b029ceb848b2c572521ced73",
    "build_radius2_full_state.py": "e363cb2e514508f1d27008515795fbf603016e40ec8f20706e98df6f9d66589d",
    "campaign.json": "68e8802b3b0db5f285144e51a5c02c38a83b785fdcc469f3ef29f4e0332937a1",
    "radius-two.fff": RADIUS2_SOURCE,
    "radius-two-expected-native.tif": RADIUS2_TIFF,
    "radius-two-expected-rgb-chain.bin": RADIUS2_CHAIN,
    "reference.fff": REFERENCE_SOURCE,
    "reference-expected-native.tif": REFERENCE_TIFF,
    "reference-expected-rgb-chain.bin": REFERENCE_CHAIN,
    "run_exact_tiff.py": "3b38588a819407862e368e0cfb61fa5bc6bf04e474fa326a835a30c264976179",
    "run_oracle.sh": "ee43a3ff27cd1ca7bdf3f05d329de26ff92a74cf1ad6c452a5a3537c6fd2f040",
    "verify_capture.py": "f37d24fd4b9e5cfa341fbc913190d50a910af18c61fcae6591e9f31a796dc5bd",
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
        fail(f"bundle membership drift: missing={sorted(expected_names-actual_names)} extra={sorted(actual_names-expected_names)}")
    if any(name.lower().endswith(".dll") for name in actual_names):
        fail("native DLL binaries are forbidden in this bundle")

    payloads: dict[str, bytes] = {}
    record_shape = {
        "kind", "compression", "stored_bytes", "stored_sha256",
        "original_bytes", "original_sha256",
    }
    for name, record in records.items():
        if Path(name).name != name or name.startswith("."):
            fail(f"unsafe manifest member: {name!r}")
        if not isinstance(record, dict) or set(record) != record_shape:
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
            fail(f"frozen original SHA-256 drift: {name}")
    return payloads, manifest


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
        digest, name = fields
        try:
            int(digest, 16)
        except ValueError:
            fail(f"non-hex digest in {label} line {number}")
        if name in result or Path(name).name != name or name.startswith("."):
            fail(f"unsafe or duplicate {label} member: {name!r}")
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
    entries = struct.unpack_from(order + "H", data, ifd)[0]
    if ifd + 2 + 12 * entries > len(data):
        fail("source IFD entries are out of bounds")
    for index in range(entries):
        tag, kind, count, value = struct.unpack_from(order + "HHII", data, ifd + 2 + 12 * index)
        if tag == 0xC519:
            if kind != 1 or count <= 4 or value + count > len(data):
                fail("invalid C519 allocation")
            return value, count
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
        fail("C519 plist root must be a dictionary")
    return value


def selected_correction(document: dict[str, Any]) -> dict[str, Any]:
    records = document.get("ImageSettings")
    if document.get("CurrentIx") != 1 or not isinstance(records, list) or len(records) != 2:
        fail("selected C519 envelope drift")
    correction = records[1].get("ImageCorrection")
    if not isinstance(correction, dict):
        fail("selected C519 ImageCorrection is missing")
    return correction


def verify_sources(payloads: dict[str, bytes], session: dict[str, Any]) -> dict[str, bytes]:
    reference = payloads["reference.fff.gz"]
    offset, count = c519_allocation(reference)
    candidate_c519 = payloads["radius2.c519.gz"]
    if (offset, count) != (78, 400000) or len(candidate_c519) != count:
        fail("C519 allocation geometry drift")
    candidate = reference[:offset] + candidate_c519 + reference[offset + count:]
    if sha256(reference) != REFERENCE_SOURCE or sha256(candidate) != RADIUS2_SOURCE:
        fail("source fixture SHA-256 drift")
    outside = reference[:offset] + reference[offset + count:]
    if sha256(outside) != OUTSIDE_C519:
        fail("bytes outside reference C519 drift")

    before_document = c519_document(reference[offset:offset + count])
    after_document = c519_document(candidate_c519)
    before = selected_correction(before_document)
    after = selected_correction(after_document)
    if "ColorNoiseRadius" in before or "ApplyCNFilter" in before:
        fail("reference radius and gate must both be absent")
    if type(after.get("ColorNoiseRadius")) is not int or after["ColorNoiseRadius"] != 2:
        fail("candidate radius must be strict integer 2")
    if "ApplyCNFilter" in after:
        fail("candidate ApplyCNFilter must remain absent")
    stripped = copy.deepcopy(after_document)
    selected_correction(stripped).pop("ColorNoiseRadius")
    if stripped != before_document or set(after) != set(before) | {"ColorNoiseRadius"}:
        fail("ColorNoiseRadius is not the only semantic C519 change")

    expected_session = {
        "active_size": [40, 24],
        "apply_cn_filter": "absent in reference and candidate; native missing-key default true",
        "candidate_c519_allocation_bytes": 400000,
        "candidate_sha256": RADIUS2_SOURCE,
        "c519_offset": 78,
        "only_semantic_change": "add strict integer ColorNoiseRadius=2 to selected ImageCorrection",
        "outside_c519_sha256": OUTSIDE_C519,
        "reference_sha256": REFERENCE_SOURCE,
    }
    if session.get("fixture") != expected_session:
        fail("session fixture contract drift")
    return {"reference": reference, "candidate": candidate}


def verify_frozen_preparation(payloads: dict[str, bytes], session: dict[str, Any]) -> None:
    if parse_sums(payloads["differential-immutable-sha256.txt.gz"], "differential ledger") != DIFFERENTIAL_LEDGER:
        fail("differential frozen checksum ledger drift")
    if parse_sums(payloads["full-state-immutable-sha256.txt.gz"], "full-state ledger") != FULL_STATE_LEDGER:
        fail("full-state frozen checksum ledger drift")

    source_manifest = read_json(payloads["differential-source-manifest.json.gz"], "differential source manifest")
    source = source_manifest.get("source")
    if source_manifest.get("status") != "frozen before native execution" or not isinstance(source, dict):
        fail("differential source manifest was not frozen pre-native")
    if source.get("baseline_sha256") != REFERENCE_SOURCE or source.get("candidate_sha256") != RADIUS2_SOURCE:
        fail("differential manifest source hashes drift")
    if source.get("outside_c519_sha256") != OUTSIDE_C519 or source.get("strict_semantic_difference") != {
        "added_key": "ColorNoiseRadius", "type": "integer", "value": 2,
    } or source.get("apply_cn_filter") != "absent; native missing-key default true":
        fail("differential frozen source semantics drift")
    if source_manifest.get("native_plan") != {
        "automatic_retries": False,
        "same_transparent_rgb_chain_hook": True,
        "session_count": 2,
        "sessions": ["reference", "ColorNoiseRadius=2"],
    }:
        fail("differential frozen native plan drift")

    differential_preflight = read_json(payloads["differential-preflight.json.gz"], "differential preflight")
    launcher_contract = differential_preflight.get("launcher_contract")
    if differential_preflight.get("status") != "immutable ColorNoiseRadius=2 preflight exact" or launcher_contract != {
        "embedded_source": r"C:\ct-general.fff",
        "embedded_source_occurrences": 1,
        "hook_sha256": "f2345851d59eca65e654c1a8b36acab58668d08791e7d4522fd62464fbe134f7",
        "staged_source": r"C:\ct-general.fff",
    }:
        fail("differential frozen preflight drift")

    campaign = read_json(payloads["full-state-campaign.json.gz"], "full-state campaign")
    if campaign.get("status") != "sealed before full-state native execution" or campaign.get("native_plan") != {
        "session_count": 2,
        "sessions": ["reference", "ColorNoiseRadius=2 full-state"],
        "automatic_retries": False,
        "reference_first": True,
        "source_path": r"C:\cnradius-v1.fff",
        "exact_prefix": "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix",
    }:
        fail("full-state campaign was not sealed with the exact two-session plan")
    campaign_source = campaign.get("source")
    if not isinstance(campaign_source, dict) or campaign_source.get("reference_sha256") != REFERENCE_SOURCE or campaign_source.get("candidate_sha256") != RADIUS2_SOURCE or campaign_source.get("outside_c519_sha256") != OUTSIDE_C519 or campaign_source.get("semantic_difference") != {
        "added_key": "ColorNoiseRadius", "type": "integer", "value": 2,
    } or campaign_source.get("apply_cn_filter") != "absent; native missing-key default true":
        fail("full-state frozen source semantics drift")

    full_preflight = read_json(payloads["full-state-preflight.json.gz"], "full-state preflight")
    static = full_preflight.get("static")
    if full_preflight.get("status") != "immutable ColorNoiseRadius=2 full-state preflight exact" or not isinstance(static, dict):
        fail("full-state preflight status drift")
    if static.get("pristine_sha256") != PRISTINE or static.get("hooked_dll_sha256") != FULL_STATE_LEDGER["b127_radius2_full_state_hooked.dll"] or static.get("source_path") != r"C:\cnradius-v1.fff":
        fail("full-state preflight native identity drift")
    route = static.get("selected_route")
    if not isinstance(route, dict) or route.get("vtable") != hex(VTABLE) or route.get("radius_fields") != [0, 2, 2] or route.get("suffix") != [12, 104, 88, 512, 512]:
        fail("full-state preflight route drift")

    differential_launcher = payloads["differential-run_oracle.sh.gz"].decode("utf-8")
    full_launcher = payloads["full-state-run_oracle.sh.gz"].decode("utf-8")
    launcher_checks = (
        (differential_launcher, "source_host=$drive/ct-general.fff", "source_win='C:\\ct-general.fff'"),
        (full_launcher, "source_host=$drive/cnradius-v1.fff", "source_win='C:\\cnradius-v1.fff'"),
    )
    for launcher, host_line, win_line in launcher_checks:
        lines = set(launcher.splitlines())
        if host_line not in lines or win_line not in lines:
            fail("frozen launcher source-path contract drift")
        first = launcher.find("run_case 1 reference")
        second = launcher.find("run_case 2 radius2")
        if first < 0 or second <= first or "automatic_retries=no" not in launcher:
            fail("frozen launcher does not enforce reference then radius2 without retry")

    predictions = campaign.get("frozen_independent_replay_prediction")
    expected_predictions = {
        f"{label}_block_sha256": session["snapshots"][label]["block_sha256"]
        for label in ("h1_pre", "h1_post", "h2_post")
    }
    if predictions != expected_predictions:
        fail("frozen per-plane replay prediction drift")


def parse_attempts(data: bytes, full_state: bool) -> list[dict[str, str]]:
    try:
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8")), delimiter="\t"))
    except UnicodeError as error:
        fail(f"attempt ledger is not UTF-8: {error}")
    expected_order = (
        ("start", "1", "reference"),
        ("finish", "1", "reference"),
        ("start", "2", "radius2"),
        ("finish", "2", "radius2"),
    )
    if tuple((row.get("event"), row.get("attempt"), row.get("label")) for row in rows) != expected_order:
        fail("attempt ledger is not exactly reference then radius2")
    if [row.get("fixture_sha256") for row in rows] != [REFERENCE_SOURCE, REFERENCE_SOURCE, RADIUS2_SOURCE, RADIUS2_SOURCE]:
        fail("attempt source identity drift")
    timestamps = [row.get("timestamp_utc", "") for row in rows]
    if any(not value.endswith("Z") for value in timestamps) or timestamps != sorted(set(timestamps)):
        fail("attempt timestamps are not unique and increasing")
    if full_state:
        fields = (
            "runner_status", "output_bytes", "chain_bytes", "state_bytes",
            "h1_pre_bytes", "h1_post_bytes", "h2_post_bytes", "call_bytes",
        )
        expected = {
            "reference": [0, TIFF_BYTES, CHAIN_BYTES, 40, 0, 0, 0, 0],
            "radius2": [0, TIFF_BYTES, CHAIN_BYTES, 40, SNAPSHOT_BYTES, SNAPSHOT_BYTES, SNAPSHOT_BYTES, 512],
        }
    else:
        fields = ("runner_status", "output_bytes", "chain_bytes")
        expected = {"reference": [0, TIFF_BYTES, CHAIN_BYTES], "radius2": [0, TIFF_BYTES, CHAIN_BYTES]}
    for row in (rows[1], rows[3]):
        try:
            values = [int(row[field]) for field in fields]
        except (KeyError, ValueError) as error:
            fail(f"malformed attempt finish row: {error}")
        if values != expected[row["label"]]:
            fail(f"attempt finish status/size drift for {row['label']}")
    return rows


def verify_attempts(payloads: dict[str, bytes]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    differential = parse_attempts(payloads["differential-attempts.tsv.gz"], False)
    full_state = parse_attempts(payloads["full-state-attempts.tsv.gz"], True)
    return differential, full_state


def exact_blob(payloads: dict[str, bytes], name: str, size: int, digest: str) -> bytes:
    data = payloads[name]
    if len(data) != size or sha256(data) != digest:
        fail(f"exact native boundary drift: {name}")
    return data


def stage_hashes(chain: bytes) -> list[str]:
    return [sha256(chain[offset:offset + STAGE_BYTES]) for offset in range(0, len(chain), STAGE_BYTES)]


def verify_final_boundaries(payloads: dict[str, bytes], session: dict[str, Any]) -> dict[str, bytes]:
    results: dict[str, bytes] = {}
    expected = {
        "reference-native.tif.gz": (TIFF_BYTES, REFERENCE_TIFF),
        "reference-rgb-chain.bin.gz": (CHAIN_BYTES, REFERENCE_CHAIN),
        "radius2-native.tif.gz": (TIFF_BYTES, RADIUS2_TIFF),
        "radius2-rgb-chain.bin.gz": (CHAIN_BYTES, RADIUS2_CHAIN),
    }
    for suffix, (size, digest) in expected.items():
        left = exact_blob(payloads, f"differential-{suffix}", size, digest)
        right = exact_blob(payloads, f"full-state-{suffix}", size, digest)
        if left != right:
            fail(f"cross-campaign final boundary drift: {suffix}")
        results[suffix] = left
    if results["reference-native.tif.gz"] == results["radius2-native.tif.gz"] or results["reference-rgb-chain.bin.gz"] == results["radius2-rgb-chain.bin.gz"]:
        fail("radius2 unexpectedly equals the reference boundary")
    if stage_hashes(results["reference-rgb-chain.bin.gz"]) != list(REFERENCE_STAGES) or stage_hashes(results["radius2-rgb-chain.bin.gz"]) != list(RADIUS2_STAGES):
        fail("RGB-chain stage hash drift")
    expected_session = {
        "reference": {"tiff_sha256": REFERENCE_TIFF, "rgb_chain_sha256": REFERENCE_CHAIN, "stage_sha256": list(REFERENCE_STAGES)},
        "radius2": {"tiff_sha256": RADIUS2_TIFF, "rgb_chain_sha256": RADIUS2_CHAIN, "stage_sha256": list(RADIUS2_STAGES)},
    }
    if session.get("final_boundaries") != expected_session:
        fail("session final-boundary metadata drift")
    return results


def parse_cnf1(data: bytes, radius: int, label: str) -> dict[str, Any]:
    if len(data) != 40:
        fail(f"{label}: CNF1 byte count drift")
    words = struct.unpack("<10I", data)
    canonical = struct.pack(
        "<10I", 0x31464E43, 1, 0x705142F0, 0x705142F6,
        0, 0, radius, 1, 0, 1,
    )
    masked = bytearray(data)
    for offset in (0x10, 0x14):
        masked[offset:offset + 4] = b"\0" * 4
    if bytes(masked) != canonical:
        fail(f"{label}: only process-pointer CNF1 fields may vary")
    pointers = {
        "settings_object_ebp": words[4],
        "secondary_object_edi": words[5],
    }
    spans = {
        "settings_object_ebp": (pointers["settings_object_ebp"], pointers["settings_object_ebp"] + 0x1221),
        "secondary_object_edi": (pointers["secondary_object_edi"], pointers["secondary_object_edi"] + 0xCC),
    }
    for name, pointer in pointers.items():
        stop = spans[name][1]
        if pointer < 0x10000 or stop > 0xFFFFFFFF or pointer & 3 or FLEXCOLOR_START <= pointer < FLEXCOLOR_STOP:
            fail(f"{label}: unsafe captured {name} pointer")
    first, second = spans.values()
    if max(first[0], second[0]) < min(first[1], second[1]):
        fail(f"{label}: captured CNF1 object spans overlap")
    return {
        "raw_sha256": sha256(data),
        "masked_semantic_sha256": sha256(bytes(masked)),
        "masked_pointer_offsets": ["0x10", "0x14"],
        "pointers": pointers,
        "selected_state": {
            "settings_plus_0x121c": words[6],
            "settings_plus_0x1220": words[7],
            "secondary_plus_0xc8": words[8],
            "global_word_0x707b6b90": words[9],
        },
    }


def verify_cnf1(payloads: dict[str, bytes], session: dict[str, Any]) -> dict[str, dict[str, Any]]:
    parsed = {
        "reference": parse_cnf1(payloads["reference-cnf1.bin"], 0, "reference"),
        "radius2": parse_cnf1(payloads["radius2-cnf1.bin"], 2, "radius2"),
    }
    metadata = session.get("cnf1")
    if not isinstance(metadata, dict) or metadata.get("process_pointer_values_omitted") is not True or metadata.get("masked_pointer_offsets") != ["0x10", "0x14"]:
        fail("session CNF1 pointer-mask policy drift")
    if "pointers" in metadata or "pointer_values" in metadata:
        fail("session contains process-specific CNF1 pointers")
    for label, record in parsed.items():
        sanitized = {key: value for key, value in record.items() if key not in {"pointers", "masked_pointer_offsets"}}
        if metadata.get(label) != sanitized:
            fail(f"session {label} CNF1 semantics drift")
    return parsed


def parse_snapshot(data: bytes, label: str, expected: dict[str, Any]) -> dict[str, Any]:
    if len(data) != SNAPSHOT_BYTES:
        fail(f"{label}: snapshot byte count drift")
    fxsave = data[:FXSAVE_BYTES]
    obj = data[FXSAVE_BYTES:FXSAVE_BYTES + OBJECT_BYTES]
    if struct.unpack_from("<I", obj)[0] != VTABLE:
        fail(f"{label}: CGradient vtable drift")
    if struct.unpack_from("<III", obj, 0x2C) != (0, 2, 2) or struct.unpack_from("<II", obj, 0x3C) != (512, 512):
        fail(f"{label}: radius route or geometry drift")
    if struct.unpack_from("<H", fxsave)[0] != FPCW or struct.unpack_from("<I", fxsave, 0x18)[0] != MXCSR:
        fail(f"{label}: floating-point state drift")
    pointers = {field: struct.unpack_from("<I", obj, field)[0] for field in CAPTURE_FIELDS}
    if not all(pointers.values()) or len(set(pointers.values())) != len(pointers) or any(pointer & 3 for pointer in pointers.values()):
        fail(f"{label}: invalid relevant-plane pointers")

    cursor = FXSAVE_BYTES + OBJECT_BYTES
    blocks = {DIRECTION_FIELD: data[cursor:cursor + DIRECTION_BYTES]}
    cursor += DIRECTION_BYTES
    for field in FLOAT_FIELDS:
        blocks[field] = data[cursor:cursor + FLOAT_PLANE_BYTES]
        cursor += FLOAT_PLANE_BYTES
    if cursor != len(data):
        fail(f"{label}: snapshot layout did not consume all bytes")
    hashes = {hex(field): sha256(blob) for field, blob in blocks.items()}
    if sha256(data) != expected.get("sha256") or sha256(obj) != expected.get("object_sha256") or hashes != expected.get("block_sha256"):
        fail(f"{label}: full-state or per-plane prediction hash drift")
    return {
        "fxsave": fxsave,
        "object": obj,
        "pointers": pointers,
        "blocks": blocks,
        "sha256": sha256(data),
        "object_sha256": sha256(obj),
        "block_sha256": hashes,
    }


def changed(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, int] = {}
    total = 0
    for field in CAPTURE_FIELDS:
        count = sum(a != b for a, b in zip(left["blocks"][field], right["blocks"][field]))
        if count:
            fields[hex(field)] = count
            total += count
    return {"different_bytes": total, "changed_fields": fields}


def verify_snapshots(payloads: dict[str, bytes], session: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    metadata = session.get("snapshots")
    if not isinstance(metadata, dict) or set(metadata) != {"h1_pre", "h1_post", "h2_post"}:
        fail("session snapshot set drift")
    snapshots = {
        label: parse_snapshot(payloads[f"{label.replace('_', '-')}.bin.gz"], label, metadata[label])
        for label in ("h1_pre", "h1_post", "h2_post")
    }
    first_pointers = snapshots["h1_pre"]["pointers"]
    if any(snapshot["pointers"] != first_pointers for snapshot in snapshots.values()):
        fail("plane identities changed between native boundaries")
    transitions = {
        "h1_pre_to_h1_post": changed(snapshots["h1_pre"], snapshots["h1_post"]),
        "h1_post_to_h2_post": changed(snapshots["h1_post"], snapshots["h2_post"]),
    }
    if transitions != session.get("transitions"):
        fail("H1/H2 transition metadata drift")
    return snapshots, transitions


def parse_calls(data: bytes) -> list[dict[str, Any]]:
    if len(data) != 4 * 128:
        fail("call-record byte count drift")
    records = []
    for offset in range(0, len(data), 128):
        chunk = data[offset:offset + 128]
        try:
            magic = chunk[:4].decode("ascii")
        except UnicodeDecodeError:
            fail("non-ASCII call-record magic")
        version, callsite, target, obj, vptr, argc, mxcsr, fpcw = struct.unpack_from("<8I", chunk, 4)
        radius_2c, radius_30, radius_34, stride, rows, flags, direction = struct.unpack_from("<7I", chunk, 0x24)
        args = list(struct.unpack_from("<12I", chunk, 0x40)[:argc])
        tile, entry_eax, entry_edx, record_bytes = struct.unpack_from("<4I", chunk, 0x70)
        if version != 3 or record_bytes != 128:
            fail(f"{magic}: call-record schema drift")
        records.append({
            "magic": magic,
            "callsite": callsite,
            "target": target,
            "object": obj,
            "vptr": vptr,
            "argc": argc,
            "mxcsr": mxcsr,
            "fpcw": fpcw,
            "radius_fields": [radius_2c, radius_30, radius_34],
            "stride": stride,
            "rows": rows,
            "flags_dword": flags,
            "direction_pointer": direction,
            "args": args,
            "tile_index": tile,
            "entry_eax": entry_eax,
            "entry_edx": entry_edx,
            "sha256": sha256(chunk),
        })
    return records


def verify_calls(payloads: dict[str, bytes], session: dict[str, Any], snapshots: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    records = parse_calls(payloads["call-records.bin"])
    expected_order = (
        ("H1P2", 0x70579B21, 0x70573180, 11),
        ("H1O2", 0x70579B21, 0x70573180, 11),
        ("H2P2", 0x70579B65, 0x70572B10, 12),
        ("H2O2", 0x70579B65, 0x70572B10, 12),
    )
    observed_order = tuple((r["magic"], r["callsite"], r["target"], r["argc"]) for r in records)
    if observed_order != expected_order or len({record["object"] for record in records}) != 1:
        fail("native H1/H2 call count, order, or object identity drift")
    pointers = snapshots["h1_pre"]["pointers"]
    h1_args = [pointers[field] for field in (0x70, 0xF8, 0x100, 0x104, 0x11C, 0x120)] + [12, 104, 88, 512, 512]
    h2_args = [2] + [pointers[field] for field in (0x100, 0x104, 0x108, 0x10C, 0x11C, 0x120)] + [12, 104, 88, 512, 512]
    if records[0]["args"] != h1_args or records[1]["args"] != h1_args:
        fail("H1 argument-to-plane mapping drift")
    if records[2]["args"] != h2_args or records[3]["args"] != h2_args:
        fail("H2 argument-to-plane mapping drift")
    for record in records:
        if record["vptr"] != VTABLE or record["radius_fields"] != [0, 2, 2]:
            fail(f"{record['magic']}: selected radius route drift")
        if (record["stride"], record["rows"], record["tile_index"]) != (512, 512, 0):
            fail(f"{record['magic']}: native geometry/tile drift")
        if record["direction_pointer"] != pointers[DIRECTION_FIELD]:
            fail(f"{record['magic']}: direction-plane identity drift")
        if (record["fpcw"], record["mxcsr"]) != (FPCW, MXCSR):
            fail(f"{record['magic']}: floating-point state drift")
        if record["flags_dword"] != 0xFF800000:
            fail(f"{record['magic']}: captured flags drift")
    contract = session.get("call_contract")
    if not isinstance(contract, dict) or contract.get("record_count") != 4 or contract.get("record_bytes") != 128 or contract.get("object_vtable") != hex(VTABLE) or contract.get("radius_fields") != [0, 2, 2] or contract.get("floating_point") != {"fpcw": FPCW, "mxcsr": MXCSR}:
        fail("session call contract drift")
    return records


def parse_report(data: bytes, label: str) -> dict[str, str]:
    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeError as error:
        fail(f"{label} is not ASCII: {error}")
    result: dict[str, str] = {}
    for line in lines:
        fields = line.split("=", 1)
        if len(fields) != 2 or fields[0] in result:
            fail(f"malformed {label}")
        result[fields[0]] = fields[1]
    return result


def verify_cleanup(payloads: dict[str, bytes], session: dict[str, Any]) -> None:
    common = {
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
    differential = parse_report(payloads["differential-cleanup-report.txt.gz"], "differential cleanup report")
    full_state = parse_report(payloads["full-state-cleanup-report.txt.gz"], "full-state cleanup report")
    if differential != common:
        fail("differential pristine cleanup proof drift")
    full_expected = common | {
        "staged_cnf1_absent": "yes",
        "staged_h1_pre_absent": "yes",
        "staged_h1_post_absent": "yes",
        "staged_h2_post_absent": "yes",
        "staged_calls_absent": "yes",
    }
    if full_state != full_expected:
        fail("full-state pristine cleanup proof drift")
    restore_line = b"restored prehook DLL\n"
    for label in ("differential", "full-state"):
        if payloads[f"{label}-restore.log.gz"] != restore_line * 7:
            fail(f"{label} restore invocation log drift")
    expected_restore = {
        "body_status": 0,
        "cleanup_status": 0,
        "live_dll_sha256": PRISTINE,
        "lock_absent": True,
        "prefix_open": False,
        "prehook_dll_sha256": PRISTINE,
        "restore_invocations": 7,
        "staged_artifacts_absent": True,
    }
    if session.get("restore_proof") != {"differential": expected_restore, "full_state": expected_restore}:
        fail("session pristine cleanup metadata drift")


def external_record(record: dict[str, Any]) -> dict[str, Any]:
    """Match the process-specific JSON representation emitted by the campaign."""
    return {
        "magic": record["magic"],
        "callsite": hex(record["callsite"]),
        "target": hex(record["target"]),
        "object": hex(record["object"]),
        "vptr": hex(record["vptr"]),
        "argc": record["argc"],
        "mxcsr": hex(record["mxcsr"]),
        "fpcw": hex(record["fpcw"]),
        "radius_fields": record["radius_fields"],
        "stride": record["stride"],
        "rows": record["rows"],
        "flags_dword": record["flags_dword"],
        "direction_pointer": hex(record["direction_pointer"]),
        "args_raw": record["args"],
        "tile_index": record["tile_index"],
        "entry_eax": hex(record["entry_eax"]),
        "entry_edx": hex(record["entry_edx"]),
        "sha256": record["sha256"],
    }


def verify_recorded_reports(
    payloads: dict[str, bytes],
    differential_attempts: list[dict[str, str]],
    full_attempts: list[dict[str, str]],
    cnf1: dict[str, dict[str, Any]],
    records: list[dict[str, Any]],
    snapshots: dict[str, dict[str, Any]],
    transitions: dict[str, Any],
) -> None:
    differential = read_json(payloads["differential-verification.json.gz"], "differential verification")
    if differential.get("status") != "exact native ColorNoiseRadius=2 evidence captured" or differential.get("classification") != "distinct exact native cell" or differential.get("first_changed_rgb_stage") != "post_demosaic":
        fail("differential result classification drift")
    candidate = differential.get("candidate_hashes")
    if not isinstance(candidate, dict) or candidate.get("native_tiff_sha256") != RADIUS2_TIFF or candidate.get("rgb_chain_sha256") != RADIUS2_CHAIN or candidate.get("stage_sha256") != list(RADIUS2_STAGES):
        fail("differential recorded final hashes drift")
    if differential.get("attempt_events") != differential_attempts or differential.get("checks") != {
        "candidate_low_two_bits_zero": True,
        "hook_source_equals_staged_source": True,
        "reference_reproduced_archived_baseline": True,
        "two_sessions_exact_order_no_retry": True,
    }:
        fail("differential recorded attempt/check evidence drift")

    full_bytes = payloads["full-state-verification.json.gz"]
    independent_bytes = payloads["independent-verification.json.gz"]
    if full_bytes != independent_bytes:
        fail("full-state verifier and independent verifier reports differ")
    report = read_json(independent_bytes, "independent full-state verification")
    if report.get("attempts") != full_attempts or not all(report.get("acceptance", {}).values()):
        fail("independent acceptance or attempt evidence drift")
    expected_final = {
        "reference_tiff_sha256": REFERENCE_TIFF,
        "reference_rgb_chain_sha256": REFERENCE_CHAIN,
        "reference_stage_sha256": list(REFERENCE_STAGES),
        "radius2_tiff_sha256": RADIUS2_TIFF,
        "radius2_rgb_chain_sha256": RADIUS2_CHAIN,
        "radius2_stage_sha256": list(RADIUS2_STAGES),
    }
    if report.get("final_boundaries") != expected_final:
        fail("independent final-boundary report drift")
    expected_cnf1 = {}
    for label, record in cnf1.items():
        expected_cnf1[label] = {
            "sha256": record["raw_sha256"],
            "masked_sha256": record["masked_semantic_sha256"],
            "masked_pointer_offsets": record["masked_pointer_offsets"],
            "pointers": {key: hex(value) for key, value in record["pointers"].items()},
            "selected_state": record["selected_state"],
        }
    if report.get("cnf1") != expected_cnf1 or report.get("call_records") != [external_record(record) for record in records]:
        fail("independent CNF1 or call-record report drift")
    snapshot_metadata = {
        label: {
            "sha256": snapshot["sha256"],
            "object_sha256": snapshot["object_sha256"],
            "radii": [0, 2, 2],
            "block_sha256": snapshot["block_sha256"],
        }
        for label, snapshot in snapshots.items()
    }
    if report.get("snapshots") != snapshot_metadata or report.get("transitions") != transitions:
        fail("independent full-state prediction/transition report drift")


def load_capture() -> dict[str, Any]:
    """Validate the entire bundle and return decompressed native replay state."""
    payloads, manifest = load_members()
    session = read_json(payloads["session.json"], "session.json")
    if session.get("schema_version") != 1 or session.get("status") != "exact selected C519 ColorNoiseRadius=2 classification and full-state evidence":
        fail("session schema/status drift")
    acceptance = session.get("acceptance")
    if not isinstance(acceptance, dict) or not acceptance or not all(acceptance.values()):
        fail("session acceptance drift")
    sources = verify_sources(payloads, session)
    verify_frozen_preparation(payloads, session)
    differential_attempts, full_attempts = verify_attempts(payloads)
    boundaries = verify_final_boundaries(payloads, session)
    cnf1 = verify_cnf1(payloads, session)
    snapshots, transitions = verify_snapshots(payloads, session)
    records = verify_calls(payloads, session, snapshots)
    verify_cleanup(payloads, session)
    verify_recorded_reports(
        payloads, differential_attempts, full_attempts, cnf1,
        records, snapshots, transitions,
    )
    return {
        "status": session["status"],
        "manifest": manifest,
        "session": session,
        "sources": sources,
        "final_boundaries": boundaries,
        "cnf1": cnf1,
        "call_records": records,
        "snapshots": snapshots,
        "transitions": transitions,
    }


def main() -> None:
    capture = load_capture()
    print(
        "verified: ColorNoiseRadius=2; two campaigns; strict C519-only change; "
        "4 calls; 3 full-state snapshots; pristine cleanup; offline replay ready"
    )
    print(
        f"reference={sha256(capture['sources']['reference'])} "
        f"candidate={sha256(capture['sources']['candidate'])}"
    )


if __name__ == "__main__":
    main()
