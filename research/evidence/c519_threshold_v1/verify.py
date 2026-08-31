#!/usr/bin/env python3
"""Standard-library verifier for selected-C519 Threshold Mode-1 evidence."""

from __future__ import annotations

import gzip
import hashlib
import json
import plistlib
import struct
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
LABELS = ("missing-baseline", "threshold-128", "threshold-0", "threshold-65535")
MODES = ("reference", "state-chain", "lut")
EXPECTED_PLIST = {
    "missing-baseline": None,
    "threshold-128": 128,
    "threshold-0": 0,
    "threshold-65535": 65535,
}
EXPECTED_STORAGE = {
    "missing-baseline": 0,
    "threshold-128": 128,
    "threshold-0": 0,
    "threshold-65535": 65535,
}
EXPECTED_ATTEMPTS = {
    (label, mode): 2 if (label, mode) == ("threshold-128", "lut") else 1
    for label in LABELS for mode in MODES
}
SOURCE_SHA256 = {
    "missing-baseline": "5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426",
    "threshold-128": "d7807f1f6900fcebabef9d715504c396da3a78650b1f7ee9115d8e632ebf7fec",
    "threshold-0": "fe6ca42123e5937741be5c6a48856d0d1c2ae498d0ffc83b0bcc741f259f54df",
    "threshold-65535": "f5d9e3e048fe14a0ed716ddfbbaf58edf469a4154ea47da6160c9c95225b5f14",
}
STATE_SHA256 = {
    "missing-baseline": "0f89ea5db85ff0cf7022093205dba3a2213462b255d48e88ab4615d170a53453",
    "threshold-128": "3d2a430d06739ffefb09f9c9d34b98e375b42eb311dd5574be6b1f0766f26add",
    "threshold-0": "4117006bd4c7250fb87f8627c05a069beb662d3f4a3c928f25a8d06c133e57ee",
    "threshold-65535": "d66be48ad91e015a06063d82dfc503942611510a5272bc4c259d469622824e95",
}
ACCEPTED_LOG_SHA256 = {
    "missing-baseline": {
        "reference": "2e38de71e965711d8303c237fee49017e25928c704cd5298e895048c0369fd13",
        "state-chain": "cb3ba02b6c400da05471fd6dcac5b31bb45c796595d91a476d7fbd31f6de5c62",
        "lut": "1ba3d5536f58b13eba728fcb15f88022c6476d24142ece1dfe65c171f22b584b",
    },
    "threshold-128": {
        "reference": "3ea3c2b368a6a542e9aa2dd7a10548d1ab6588358231c6c43c16781d566a85c9",
        "state-chain": "7b1ba94ba0ab3927de60683c811258447fd694a0d1155cd8de9ae97e5a591a27",
        "lut": "584559fa7fe2194d5ec690aea329212125a9897c837392c79efe0f83c1122d53",
    },
    "threshold-0": {
        "reference": "5c02cbc4ab7bde59fdae35a201d6bd3fca917391d00a2590a412b7eb91b4760f",
        "state-chain": "2c95f012d723c94aeeea2b4465427476f537a002f267da7e8f95268c7d93caf5",
        "lut": "e259e612f263e62dfbdf530eef505a12bf37de42ce28dac1b91fd9f9d163dcd3",
    },
    "threshold-65535": {
        "reference": "d57fcb62bd757607156c30ac58689ae416ccf80d292328f46610dc07748e96b3",
        "state-chain": "f114fcd96192ce2fd326bc8fce875448429fd08beab1cfc97b903b0208f28792",
        "lut": "95b33c74766108b5f81813afeb5df30763d47bfee52db72429de3af85ef68b50",
    },
}
OUTSIDE = "63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258"
TIFF_SHA256 = "b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e"
CHAIN_SHA256 = "798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59"
LUT_SHA256 = "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743"
PRISTINE = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
HOOK_SHA256 = {
    "reference": "14604c2db48aa8840ba0ec216d627eaab529ebaa9e933e9ee266664f6f42ee63",
    "state-chain": "263b53b834cb795b7a229a81ee2a81b2c4ad5f96afe1b05fa2b288ec7a715e59",
    "lut": "7d7a68251029c4d26fd3de73d369d22623be0e604a02171761401a76766d98f6",
}
BODY_STATUS_CONTEXT = (
    "all 12 native capture classes completed; wrapper status 80 came only from the "
    "superseded pre-capture assertion that missing Threshold storage stayed at constructor default 128"
)
EXPECTED_PROVENANCE = {
    "body_log_sha256": "fe88d411ecec925d54f038f403f0223de13388bab296911afbcfa0b2258b8113",
    "build_sources_sha256": "b1217a0e3fd62466812de590a2b01f16492203ec246006ed70a1401e0169d4d9",
    "build_threshold_state_hook_sha256": "98a5dde6523fbcf612657d6aaf8008880363805159867a98c0c60ba645018aa1",
    "campaign_verification_sha256": "314070fb7ec9b38f13d660e0c795fd6bfd5cdf3fdb13fcaf628170a7b27fd8df",
    "cleanup_log_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "cleanup_report_sha256": "d88e885661226a7431a59ba1caebdffeae026678acf9e0cd6a7c58ff6f1719c6",
    "corrected_campaign_verifier_sha256": "49d85a7cc1160dd8057ccc0aac81e69c46243197c403d5e00c52ee1c2fef730e",
    "forced_manager_builder_sha256": "76f43ed7771b17054c94ced1229d71db0f399b7c6e3a59cb77e53a88001f4a5c",
    "forced_manager_runner_sha256": "14ee32c148cb65e57fe4658120d1533502f700f6b029ceb848b2c572521ced73",
    "lut_hook_dll_sha256": "7d7a68251029c4d26fd3de73d369d22623be0e604a02171761401a76766d98f6",
    "offline_verification_log_sha256": "314070fb7ec9b38f13d660e0c795fd6bfd5cdf3fdb13fcaf628170a7b27fd8df",
    "pre_capture_verifier_sha256": "8bfcb38f95dfe7156cc0ecb9456f42e54d87ed2df20c3d5800f67b2fa0857ca3",
    "preflight_sha256": "78320bc7eca8cea89130098c3dc07351b487fb75410356627ba0d4c2acfbb470",
    "pristine_flexcolor_dll_sha256": PRISTINE,
    "reference_hook_dll_sha256": "14604c2db48aa8840ba0ec216d627eaab529ebaa9e933e9ee266664f6f42ee63",
    "restore_log_sha256": "7c86c8b4cd905429d15fd47a102f21a8fb220b0e08eecbd4fa483e22a124a817",
    "rgb_pair_base_hook_dll_sha256": "f2345851d59eca65e654c1a8b36acab58668d08791e7d4522fd62464fbe134f7",
    "run_exact_tiff_sha256": "3b38588a819407862e368e0cfb61fa5bc6bf04e474fa326a835a30c264976179",
    "run_oracle_sha256": "790ef9d1a261420af5cbbbdbb104b892472029994eb584fbce07306a9c56868b",
    "source_manifest_sha256": "885f498081d334cd9996ca772f2de4cc5ec8c9208d2f7a3ae8d04da6a90ab1fd",
    "state_chain_hook_dll_sha256": "263b53b834cb795b7a229a81ee2a81b2c4ad5f96afe1b05fa2b288ec7a715e59",
}
EXPECTED_DISCARDED_CAMPAIGNS = {
    "failed-campaign-1": {
        "reason": "no worker or output on the first reference attempt; no evidence accepted",
        "cleanup": {"body_status": 47, "cleanup_status": 0, "dll_restored": True, "prefix_open": False, "staged_artifacts_absent": True, "lock_absent": True},
        "files": {
            "body.log": "45b3f66ebf88a2f012dba45effab938cd819bfa1da3344f68350828156273f8c",
            "cleanup-report.txt": "18a371afb25e7fb9219cb895860900418453e82e0fe9c971bac2bb46b34f8086",
            "cleanup.log": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "missing-baseline-reference-attempt1-run.log": "a959085502f3ac440cbb70c342c1634dd1fafa752120bb230e3bc2acada64d9f",
            "preflight.json": "78320bc7eca8cea89130098c3dc07351b487fb75410356627ba0d4c2acfbb470",
            "restore.log": "88065376623ae73c6ef0cc988dcd054481f403d14102d9216e371f9b536b0dea",
            "run_oracle.sh": "bf304eb9d2fdc2db6c5bf706c293a1fb980801abb87442d4b8759168049ee7cc",
        },
    },
    "failed-campaign-2-wrong-staged-path": {
        "reason": "frozen-hook staged source path was wrong; no evidence accepted",
        "cleanup": {"body_status": 130, "cleanup_status": 0, "dll_restored": True, "prefix_open": False, "staged_artifacts_absent": True, "lock_absent": True},
        "files": {
            "body.log": "b40f06a8ca5ec6cd25d95c9741ebc3cdcfbd1c75acc426c5e91636a296b9c2ff",
            "cleanup-report.txt": "3951d3c3038430b3f0197b7a3629431d54f47a4b7ab242e030a1283f590b7be3",
            "cleanup.log": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "missing-baseline-reference-attempt1-run.log": "bc9afd3e55b9e1032fac1cba3dc4ca95edaa2cfde35ff82429a4fe2e299257b3",
            "missing-baseline-reference-attempt2-run.log": "5b4e7a59990d68ea921cada806c8bbff4733116b8928e433cb9c645f1923cacd",
            "preflight.json": "78320bc7eca8cea89130098c3dc07351b487fb75410356627ba0d4c2acfbb470",
            "restore.log": "f5962f9404ea23fc09842136864260b23a1a26e42d314852da1b05b0f48f57f1",
            "run_oracle.sh": "290b63fd9c12a3ac212bdc49bf9b12b5445e7096b2b78609cb64e686a4072fa5",
        },
    },
}


def fail(message: str) -> None:
    raise SystemExit(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def different_words(left: bytes, right: bytes) -> int:
    if len(left) != len(right) or len(left) % 2:
        fail("cannot compare unequal word buffers")
    return sum(
        a != b
        for (a,), (b,) in zip(
            struct.iter_unpack("<H", left), struct.iter_unpack("<H", right)
        )
    )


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
    expected_kinds = {
        "README.md": ("documentation", "none"),
        "verify.py": ("offline_verifier", "none"),
        "session.json": ("sanitized_session_metadata", "none"),
        "missing-baseline.fff.gz": ("source_fff", "gzip-9-mtime-0"),
        "threshold-128.c519.gz": ("source_c519_replacement", "gzip-9-mtime-0"),
        "threshold-0.c519.gz": ("source_c519_replacement", "gzip-9-mtime-0"),
        "threshold-65535.c519.gz": ("source_c519_replacement", "gzip-9-mtime-0"),
        "native.tif.gz": ("deduplicated_native_rgb16_tiff", "gzip-9-mtime-0"),
        "rgb-chain.bin.gz": ("deduplicated_three_stage_rgb_chain", "gzip-9-mtime-0"),
        "rgb-luts.bin.gz": ("deduplicated_serializer_luts", "gzip-9-mtime-0"),
        **{
            f"{label}-thr1.bin": ("selected_threshold_state_thr1", "none")
            for label in LABELS
        },
    }
    if set(records) != set(expected_kinds):
        fail("manifest logical evidence set drifted")
    for name, record in records.items():
        if not isinstance(record, dict) or set(record) != {
            "kind", "compression", "stored_bytes", "stored_sha256",
            "original_bytes", "original_sha256",
        }:
            fail(f"manifest record shape drifted: {name}")
        if (record.get("kind"), record.get("compression")) != expected_kinds[name]:
            fail(f"manifest evidence kind drifted: {name}")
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
    document = plistlib.loads(data[offset + 4:offset + 4 + length])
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
    baseline_correction = correction(baseline)
    if baseline_correction.get("Mode") != 1 or type(baseline_correction.get("Mode")) is not int:
        fail("baseline is not strict integer Mode=1")
    if "Threshold" in baseline_correction:
        fail("baseline unexpectedly contains Threshold")
    source_records = session.get("sources")
    if not isinstance(source_records, dict) or set(source_records) != set(LABELS):
        fail("session source cell set drifted")
    for label, data in sources.items():
        if sha256(data) != SOURCE_SHA256[label]:
            fail(f"{label}: reconstructed source hash drifted")
        offset, size = c519_allocation(data)
        outside = data[:offset] + data[offset + size:]
        if (offset, size) != (base_offset, base_size) or outside != base_outside:
            fail(f"{label}: differential escaped C519")
        current = correction(data)
        if current.get("Mode") != 1 or type(current.get("Mode")) is not int:
            fail(f"{label}: Mode drifted")
        value = EXPECTED_PLIST[label]
        if value is None:
            if "Threshold" in current:
                fail("missing baseline acquired Threshold")
            expected_difference: dict[str, Any] = {}
        else:
            if type(current.get("Threshold")) is not int or current["Threshold"] != value:
                fail(f"{label}: Threshold is not the exact strict integer")
            expected_difference = {"Threshold": [None, value]}
        observed = semantic_difference(baseline_correction, current)
        expected_record = {
            "source_sha256": SOURCE_SHA256[label],
            "outside_c519_sha256": OUTSIDE,
            "c519_allocation": {"offset": base_offset, "bytes": base_size},
            "selected_mode": 1,
            "plist_threshold": value,
            "semantic_difference": observed,
        }
        if observed != expected_difference or source_records[label] != expected_record:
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
    tables = [[item[0] for item in struct.iter_unpack("<H", luts[c * 32768:(c + 1) * 32768])] for c in range(3)]
    mapped = []
    for index, value in enumerate(serializer):
        if value >> 2 >= 16384:
            fail("serializer index exceeds LUT domain")
        mapped.append(tables[index % 3][value >> 2])
    differences = sum(((value << 2) & 0xFFFF) != native[index] for index, value in enumerate(mapped))
    if differences:
        fail(f"captured serializer tail replay differs in {differences}/2880 components")
    return sha256(b"".join(struct.pack("<H", value) for value in mapped))


def parse_state(label: str, payload: bytes) -> dict[str, Any]:
    if len(payload) != 40 or sha256(payload) != STATE_SHA256[label]:
        fail(f"{label}: THR1 blob hash/length drift")
    magic, version, hook, continuation, pointer, mode, raw_11ec, raw_11f0, threshold, soft_proof = struct.unpack("<4s9I", payload)
    expected = EXPECTED_STORAGE[label]
    if (magic, version, hook, continuation) != (b"THR1", 1, 0x705142F0, 0x705142F6):
        fail(f"{label}: THR1 capture identity drift")
    if not pointer or mode != 1 or raw_11ec != 0 or raw_11f0 != expected or threshold != expected or soft_proof != 0:
        fail(f"{label}: selected Threshold storage/context drift")
    return {
        "capture_magic": "THR1", "capture_version": 1,
        "hook": "0x705142f0", "continue": "0x705142f6",
        "settings_pointer": f"0x{pointer:08x}", "mode": mode,
        "raw_cfg_0x11ec": f"0x{raw_11ec:08x}",
        "raw_cfg_0x11f0": f"0x{raw_11f0:08x}",
        "threshold_u16": threshold, "soft_proof": False,
    }


def main() -> None:
    manifest, session = read_json("manifest.json"), read_json("session.json")
    if manifest.get("schema_version") != 1 or session.get("schema_version") != 1:
        fail("evidence schema version drift")
    if set(manifest) != {"schema_version", "bundle", "files", "provenance"}:
        fail("manifest shape drift")
    if manifest.get("bundle") != "c519_threshold_v1" or manifest.get("provenance") != {
        "capture_package": "c519-threshold-oracle-v1",
        "flexcolor_version": "4.8.9",
        "platform": "PE32 x86 under isolated Wine oracle",
        "wine_required_for_offline_verification": False,
        "compression": "Python gzip level 9, filename empty, mtime 0",
    }:
        fail("manifest provenance drift")
    if set(session) != {
        "schema_version", "status", "acceptance", "scope", "sources", "states",
        "captures", "retry_provenance", "discarded_campaigns", "canonical",
        "native_provenance", "restore_proof", "deduplication",
    }:
        fail("sanitized session shape drift")
    if session.get("status") != "exact selected-C519 Threshold Mode-1 four-cell evidence":
        fail("session status drift")
    payloads = load_members(manifest)
    verify_sources(payloads, session)
    tiff, chain, luts = payloads["native.tif.gz"], payloads["rgb-chain.bin.gz"], payloads["rgb-luts.bin.gz"]
    if (sha256(tiff), sha256(chain), sha256(luts)) != (TIFF_SHA256, CHAIN_SHA256, LUT_SHA256):
        fail("canonical native capture hash drift")
    if len(chain) != 17280 or len(luts) != 98304:
        fail("canonical chain/LUT byte count drift")
    pixels = tiff_pixels(tiff)
    canonical = session.get("canonical")
    if not isinstance(canonical, dict):
        fail("canonical metadata is not an object")
    decoded = bytes(item[0] >> 8 for item in struct.iter_unpack("<H", pixels))
    stage_hashes = [sha256(chain[index * 5760:(index + 1) * 5760]) for index in range(3)]
    lut_hashes = [sha256(luts[index * 32768:(index + 1) * 32768]) for index in range(3)]
    rgb14_hash = replay(chain, luts, pixels)
    stages = [chain[index * 5760:(index + 1) * 5760] for index in range(3)]
    expected_canonical = {
        "native_tiff_sha256": TIFF_SHA256,
        "native_pixels_sha256": sha256(pixels),
        "decoded_rgb8_sha256": sha256(decoded),
        "rgb_chain_sha256": CHAIN_SHA256,
        "chain_stage_names": ["post_demosaic", "post_raw_color_correction", "serializer_input"],
        "chain_stage_sha256": stage_hashes,
        "chain_stage_different_components": [
            different_words(stages[0], stages[1]),
            different_words(stages[1], stages[2]),
        ],
        "rgb_luts_sha256": LUT_SHA256,
        "lut_channel_sha256": lut_hashes,
        "tail_replay": {
            "different_components": 0,
            "total_components": 2880,
            "rgb14_sha256": rgb14_hash,
        },
    }
    if canonical != expected_canonical:
        fail("canonical TIFF/pixel/stage/LUT/tail metadata drift")

    states = {}
    for label in LABELS:
        state = parse_state(label, payloads[f"{label}-thr1.bin"])
        if session.get("states", {}).get(label) != {
            "threshold_state_sha256": STATE_SHA256[label],
            "selected_settings_state": state,
        }:
            fail(f"{label}: THR1 parsed metadata drift")
        states[label] = state
    if set(session.get("states", {})) != set(LABELS):
        fail("THR1 state cell set drift")
    if len({STATE_SHA256[label] for label in LABELS}) != 4:
        fail("THR1 evidence blobs are not distinct")

    captures = session.get("captures")
    if not isinstance(captures, dict) or set(captures) != set(LABELS):
        fail("logical capture cell set drift")
    for label in LABELS:
        if set(captures[label]) != set(MODES):
            fail(f"{label}: logical capture mode set drift")
        for mode in MODES:
            record = captures[label][mode]
            expected_record = {
                "attempt": EXPECTED_ATTEMPTS[(label, mode)],
                "run_log_sha256": ACCEPTED_LOG_SHA256[label][mode],
                "hook_dll_sha256": HOOK_SHA256[mode],
                "native_tiff_sha256": TIFF_SHA256,
            }
            if mode == "state-chain":
                expected_record.update({
                    "rgb_chain_sha256": CHAIN_SHA256,
                    "threshold_state_sha256": STATE_SHA256[label],
                })
            if mode == "lut":
                expected_record["rgb_luts_sha256"] = LUT_SHA256
            if record != expected_record:
                fail(f"{label}/{mode}: capture/hook/run identity drift")

    if session.get("retry_provenance") != [{
        "label": "threshold-128", "mode": "lut", "discarded_attempt": 1,
        "discarded_run_log_sha256": "909b3f7f77f2ee4181601ca86c5244be9db2dbbd951ff7a1d98e8c39751c835f",
        "status": 47, "reason": "cold-boot run returned rc=1 with no worker and no output",
        "native_tiff_present": False, "accepted_attempt": 2,
    }]:
        fail("accepted-campaign retry provenance drift")
    if session.get("discarded_campaigns") != EXPECTED_DISCARDED_CAMPAIGNS:
        fail("discarded-launch provenance drift")
    if session.get("native_provenance") != EXPECTED_PROVENANCE:
        fail("native-session provenance drift")
    expected_scope = {
        "active_size": [40, 24], "path": "B4C3", "mode": 1,
        "mode_3_threshold_branch_classified": False,
        "admit_only_explicit_threshold_128": True,
        "missing_and_other_explicit_values_admitted": False,
        "arbitrary_threshold_values_admitted": False,
    }
    if session.get("scope") != expected_scope:
        fail("Mode/admission scope drift")
    expected_proof = {
        "campaign_body_status": 80, "body_status_context": BODY_STATUS_CONTEXT,
        "cleanup_status": 0, "live_dll_sha256": PRISTINE,
        "prehook_dll_sha256": PRISTINE, "prefix_open": False,
        "staged_artifacts_absent": True, "lock_absent": True,
    }
    if session.get("restore_proof") != expected_proof:
        fail("DLL/prefix cleanup proof drift")
    if session.get("deduplication") != {
        "logical_native_tiffs": 12,
        "stored_native_tiff_blobs": 1,
        "logical_rgb_chains": 4,
        "stored_rgb_chain_blobs": 1,
        "logical_rgb_lut_sets": 4,
        "stored_rgb_lut_blobs": 1,
        "logical_threshold_states": 4,
        "stored_threshold_state_blobs": 4,
    }:
        fail("deduplication map drift")
    required_acceptance = {
        "four_isolated_selected_c519_sources", "twelve_accepted_native_captures",
        "corrected_offline_verification_exact", "four_distinct_thr1_states_exact",
        "missing_storage_zero_exact", "explicit_storage_values_exact",
        "all_hooked_tiffs_byte_identical", "all_three_stage_chains_identical",
        "all_serializer_luts_identical", "all_tail_replays_exact",
        "discarded_and_retry_provenance_pinned", "dll_restore_exact",
        "mode_3_explicitly_unclassified", "only_explicit_128_marked_for_admission",
    }
    acceptance = session.get("acceptance")
    if not isinstance(acceptance, dict) or set(acceptance) != required_acceptance or not all(acceptance.values()):
        fail("campaign acceptance drift")
    print(json.dumps({
        "status": "exact Threshold Mode-1 four-cell evidence verified offline",
        "cells": 4, "accepted_native_captures": 12,
        "selected_storage": {label: states[label]["threshold_u16"] for label in LABELS},
        "canonical_tiff_sha256": TIFF_SHA256,
        "canonical_chain_sha256": CHAIN_SHA256,
        "canonical_luts_sha256": LUT_SHA256,
        "tail_replay_differences": "0/2880",
        "tail_replay_rgb14_sha256": rgb14_hash,
        "mode": 1, "mode_3_classified": False,
        "admit_only": "explicit strict integer Threshold=128",
        "dll_restored": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
