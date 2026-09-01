#!/usr/bin/env python3
"""Standard-library verifier for selected-C519 default-field evidence."""

from __future__ import annotations

import copy
import gzip
import hashlib
import json
import plistlib
import re
import struct
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
LABELS = (
    "m1-missing",
    "m1-enhancedshadow-false",
    "m1-enhancedshadow-true",
    "m1-softproof-false",
    "m1-softproof-true",
    "m1-vignetteamount-100",
    "m1-vignetteamount-0",
    "m1-vignetteamount-200",
    "m1-explicit-defaults",
    "m0-softproof-false",
    "m0-softproof-true",
)
HOOKS = ("reference", "state-chain", "lut")
CHANGES: dict[str, dict[str, list[int | bool | None]]] = {
    "m1-missing": {},
    "m1-enhancedshadow-false": {"EnhancedShadow": [None, False]},
    "m1-enhancedshadow-true": {"EnhancedShadow": [None, True]},
    "m1-softproof-false": {"SoftProof": [None, False]},
    "m1-softproof-true": {"SoftProof": [None, True]},
    "m1-vignetteamount-100": {"VignetteAmount": [None, 100]},
    "m1-vignetteamount-0": {"VignetteAmount": [None, 0]},
    "m1-vignetteamount-200": {"VignetteAmount": [None, 200]},
    "m1-explicit-defaults": {
        "EnhancedShadow": [None, False],
        "SoftProof": [None, False],
        "VignetteAmount": [None, 100],
    },
    "m0-softproof-false": {"Mode": [1, 0], "SoftProof": [None, False]},
    "m0-softproof-true": {"Mode": [1, 0], "SoftProof": [None, True]},
}
SOURCE_SHA256 = {
    "m1-missing": "5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426",
    "m1-enhancedshadow-false": "1706672e0abd744796e35badb45902038a4c312539d7815d6f3146ec95049ce5",
    "m1-enhancedshadow-true": "edc8943e16c43d656d13934804db739ce6caafb525056050c3645ea46e7cb70e",
    "m1-softproof-false": "44fdbe635eeabc953b1d1d365ff3a20561a1118d33518d21a0394062d6006f68",
    "m1-softproof-true": "5006b2fc2d73fd82a6afcdbd7991d145b2bef38b2da9f25e349dff224e6e197a",
    "m1-vignetteamount-100": "deb2af4e1b7d58993d3a69a3d4e476a67f5b0dcb4e58452d4c164c8f4cf1f11b",
    "m1-vignetteamount-0": "df45d7abdac360f945ed3dd04c94d0d86dbd6f9eaf29851d6d470e6452aab86f",
    "m1-vignetteamount-200": "0c62c96268050098109ce7ccfe1f1a335c18243ea905eb30b3e132a965f008f4",
    "m1-explicit-defaults": "7b1ff6ea89b9125e52c6172870949d074ae1ce97714e2a59aa47a785ef12d6dd",
    "m0-softproof-false": "bd9c66cfc8542ef6357227cc968e92ca89993813f613c2f215fc0ecf8ccee303",
    "m0-softproof-true": "67f5a21eae89918b11c6b907fd15cc5184e70b6e994c0dbd2596902a9fd60b6f",
}
C519_SHA256 = {
    "m1-missing": "16dcdc4843ecde8d51c18e52899893fc88f609f17df31ec1f34cde6797ea78c5",
    "m1-enhancedshadow-false": "9a2ff1d924c221a86eb3f66c6c2ac29557c9d3e8657dafb0f52ef1553b18b543",
    "m1-enhancedshadow-true": "828edd376eb9c44de30fc92d47dd839e5643d2e13bf1b2ae36275ba7da5b90ef",
    "m1-softproof-false": "5186ed92e569790e56c7e9bebfbfff3755d6b7ce85d7fb6d4af2a95440debb38",
    "m1-softproof-true": "76c96205067ab681c8446b93c2889824c472a3df647f7815f987cf18808cfcc9",
    "m1-vignetteamount-100": "ea8cfd45e1dc3ec3ba36bfad0aedd22fbac294d6689bda6e693872217ccb39dd",
    "m1-vignetteamount-0": "174250b0f7c7178df2760e0a23cefc2134e8d3971d4bd550c2793fb0dd3e0d9e",
    "m1-vignetteamount-200": "a84874fd0ead2b4945d30d2e5d79b781388bbf3813196114f36682e8780a3488",
    "m1-explicit-defaults": "1e9bcc4933aa1562ef1da2668dc0a804a037a985a8f46ba9d495c9b5b53d24ef",
    "m0-softproof-false": "802758c9380bbd9423ab0d96c05246dfe55c39e1629e19c2eb51e52c45634554",
    "m0-softproof-true": "d480240d65c872617bcc5016ac3ecdc663eb03774b9eb08c05afbe77b1cba1eb",
}
CORRECTION_SHA256 = {
    "m1-missing": "62102257194bc60cc2d08ab07650a3d55804f41994ce5e9e82d1e1c49c8b956d",
    "m1-enhancedshadow-false": "19c4f86d18f3d9fa1c47c7ef9bac305d6e3734f9b0919bd8f495628d03907738",
    "m1-enhancedshadow-true": "ed73126e16c01c8b9c14f1e7c31a38c51bfd90c4fe2023ad5637f585a60bcf2f",
    "m1-softproof-false": "984504279e5b3d87f911d288f1c2d053949f669fe2847711a1d48cffd4e53138",
    "m1-softproof-true": "f5aa9630d75240894b071e03f9d825223d693a1a8ee6b4e9cddc54bba04603f7",
    "m1-vignetteamount-100": "9f33bc3fa3d0b62a6374784ea7f29223ea2212eb6749917b76f5815c0ff79705",
    "m1-vignetteamount-0": "04abae57fd5031b1931194abfe9f86e1b9ab3338bea936648f9deefcf396ddfc",
    "m1-vignetteamount-200": "71299fc7d846af2f58b8475fa3b9a0551a162bf10696d727852b101f09235cef",
    "m1-explicit-defaults": "5de0d276549b63453fa18886b238614cee443f60e1d76204d856efeae33045c0",
    "m0-softproof-false": "58146e7f9bf9654765c9a8c9c0de0a28f01c088d832f52bbaadf2a381f1dfea9",
    "m0-softproof-true": "bfea09581fc47554c919d3e5a805f7d7593b9d0985347b4d5bc73a9340754336",
}
STATE_FILE = {
    "m1-missing": "state-m1-default.bin",
    "m1-enhancedshadow-false": "state-m1-default.bin",
    "m1-enhancedshadow-true": "state-m1-enhanced.bin",
    "m1-softproof-false": "state-m1-default.bin",
    "m1-softproof-true": "state-m1-softproof.bin",
    "m1-vignetteamount-100": "state-m1-default.bin",
    "m1-vignetteamount-0": "state-m1-vignette-0.bin",
    "m1-vignetteamount-200": "state-m1-vignette-200.bin",
    "m1-explicit-defaults": "state-m1-default.bin",
    "m0-softproof-false": "state-m0-softproof-false.bin",
    "m0-softproof-true": "state-m0-softproof-true.bin",
}
STATE_VALUES = {
    "state-m1-default.bin": (False, False, 100, 1),
    "state-m1-enhanced.bin": (True, False, 100, 1),
    "state-m1-softproof.bin": (False, True, 100, 1),
    "state-m1-vignette-0.bin": (False, False, 0, 1),
    "state-m1-vignette-200.bin": (False, False, 200, 1),
    "state-m0-softproof-false.bin": (False, False, 100, 0),
    "state-m0-softproof-true.bin": (False, True, 100, 0),
}
STATE_SHA256 = {
    "state-m1-default.bin": "02158f372862cc69b7635bca02ba8a33994cce9f6a45217a07cf4162fb340ad0",
    "state-m1-enhanced.bin": "260c24e37ef7e09ab8f729f6470b05aade9926356845a62449eef24785aec931",
    "state-m1-softproof.bin": "8c40ea328cec4f4014d01c6ddc569cbf44c8d8f3561f1455d0e4a2819fa21a64",
    "state-m1-vignette-0.bin": "621c39c40f6b7364a3e6ef6e21b22f3953cdffc75afcd115398e68efd0b59c91",
    "state-m1-vignette-200.bin": "1a715cf70304d0d02df3dff765736f502a6deb21adebc9929f1de2f884783ead",
    "state-m0-softproof-false.bin": "e1ac83b532982d42d28891d650d83397767da79790701bad43c34b242b182f70",
    "state-m0-softproof-true.bin": "a10730e738d9c2d4fa48fa087ff25a22f0bab3dbdc56c4e7b3384e59bffffc18",
}
CHAIN_SHA256 = "798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59"
STAGE_SHA256 = (
    "b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5",
    "5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f",
    "5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f",
)
LUT_FILE = {
    label: (
        "rgb-luts-enhanced.bin.gz"
        if label == "m1-enhancedshadow-true"
        else "rgb-luts-default.bin.gz"
    )
    for label in LABELS
}
LUT_SHA256 = {
    "rgb-luts-default.bin.gz": "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743",
    "rgb-luts-enhanced.bin.gz": "0ae192e76ece3c95433b4effd15ee593a3f9f98b859b22bd452a562f974c1cdc",
}
LUT_CHANNEL_SHA256 = {
    "rgb-luts-default.bin.gz": (
        "719b5f9c4c6a10f2a98e3736e3f6a2a6e685b85307beea09840174f8929b8d65",
        "792ba5ae13e85a875f9411a218812c05552ce5f937e1f1a2d73a4fd43670ec91",
        "1fdfd428c16cf4c934d188486686ed0ad866a133ea99a10589f299f27a73f6a4",
    ),
    "rgb-luts-enhanced.bin.gz": (
        "4094c1d6c7c638a3059ff2bd0d4da90b5fd30ac9f0280eb26b3fac94e54f0d62",
        "9336434cd22a12d23c8c6d294aef7cb9f897244254a26a370901dbae4ecade2f",
        "067c05f4f30a6128b3aa91b132f0998c8258848b0ed92b3213d061370fb5c337",
    ),
}
NATIVE_FILE = {
    label: (
        "native-rgb8-default.bin.gz"
        if label.startswith("m0-")
        else "native-rgb16-enhanced-le.bin.gz"
        if label == "m1-enhancedshadow-true"
        else "native-rgb16-default-le.bin.gz"
    )
    for label in LABELS
}
NATIVE_SHA256 = {
    "native-rgb8-default.bin.gz": "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c",
    "native-rgb16-default-le.bin.gz": "4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265",
    "native-rgb16-enhanced-le.bin.gz": "a843a53e6e7be408e7d30d2944a5c551deca301875ca96a1617aefc5097020d6",
}
RGB8_SHA256 = {
    "default": "200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c",
    "enhanced": "ccb60dc0a9bbf6e09127fdc87c010f8fa5c8206687427b4a1afa8beb9e0f81a3",
}
RGB14_SHA256 = {
    "default": "fc0a5813c184aa4a1e7b46d13b0b8bb2f095d94236d3c6e3a003c1b7f3104ece",
    "enhanced": "0131a6c6c7f4f64f615ca6d5f2dbfe9b275ea69a4ccbf4973c80f275197ed635",
}
TIFF_SHA256 = {
    "mode0": "e6ad1f12a7dba954c0fd6a9d4460df88746bc03abf0092aac4d18f1db39330c1",
    "mode1-default": "b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e",
    "mode1-enhanced": "bd719a22801446c492aa071c2fd1455085fecf241581d26c4345823cd40f2724",
}
OUTSIDE_SHA256 = "63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258"
PRISTINE = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
RAW_SHA256 = {
    "campaign-manifest.json.gz": "f87e7dfbf8fdb36f56be2e7b8e93b5611fd87825aeea8a5dadc3e05ddceb1774",
    "source-manifest.json.gz": "6a5d6ad6b35821aef462149047f835c1dcf796bc522a4bb5f963fc33bb4ac66e",
    "preflight.json.gz": "808a8966a182462c4a645852abaef0f838a35830a07426c177562e4e356f76ac",
    "verification.json.gz": "7cdedc843b13f66244581269be696c568fc997798110a96f1a4d6a30305d742e",
    "body.log.gz": "42a410d61d26976def293f147fab6a68788f1287901c4e4a02ea86dd57a26196",
    "restore.log.gz": "38f596fd2dc176b40ae0a4860b482f1a0b7a3c8940e145b4235f85680eef1cbf",
    "cleanup-report.txt": "ac640cd28c4ad2d0eb3cac36dfc223dd6cdbd5ff417980515723bb099f5dab3e",
}
HOOK_SHA256 = {
    "reference": "14604c2db48aa8840ba0ec216d627eaab529ebaa9e933e9ee266664f6f42ee63",
    "state-chain": "996621e6db3890102f06817bb21bc8e27eb2fb0e85fe5353e45cf52024f326b6",
    "lut": "7d7a68251029c4d26fd3de73d369d22623be0e604a02171761401a76766d98f6",
}


def fail(message: str) -> None:
    raise SystemExit(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json_bytes(data: bytes, name: str) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as error:
        fail(f"cannot decode {name}: {error}")
    if not isinstance(value, dict):
        fail(f"{name} must contain one object")
    return value


def expected_files() -> dict[str, tuple[str, str]]:
    files = {
        "README.md": ("documentation", "none"),
        "verify.py": ("offline_verifier", "none"),
        "session.json": ("sanitized_session_metadata", "none"),
        "cleanup-report.txt": ("exact_pristine_cleanup_report", "none"),
        "m1-missing.fff.gz": ("source_fff", "gzip-9-mtime-0"),
        "rgb-chain.bin.gz": ("deduplicated_three_stage_rgb_chain", "gzip-9-mtime-0"),
        "rgb-luts-default.bin.gz": ("deduplicated_serializer_luts", "gzip-9-mtime-0"),
        "rgb-luts-enhanced.bin.gz": ("deduplicated_serializer_luts", "gzip-9-mtime-0"),
        "native-rgb8-default.bin.gz": ("deduplicated_native_rgb8", "gzip-9-mtime-0"),
        "native-rgb16-default-le.bin.gz": ("deduplicated_native_rgb16_le", "gzip-9-mtime-0"),
        "native-rgb16-enhanced-le.bin.gz": ("deduplicated_native_rgb16_le", "gzip-9-mtime-0"),
        "campaign-manifest.json.gz": ("exact_prepared_campaign_manifest", "gzip-9-mtime-0"),
        "source-manifest.json.gz": ("exact_source_manifest", "gzip-9-mtime-0"),
        "preflight.json.gz": ("exact_preflight_manifest", "gzip-9-mtime-0"),
        "verification.json.gz": ("exact_final_verification_manifest", "gzip-9-mtime-0"),
        "body.log.gz": ("exact_successful_campaign_body", "gzip-9-mtime-0"),
        "restore.log.gz": ("exact_successful_restore_log", "gzip-9-mtime-0"),
    }
    files.update({
        f"{label}.c519.gz": ("source_c519_replacement", "gzip-9-mtime-0")
        for label in LABELS[1:]
    })
    files.update({name: ("deduplicated_selected_state_cdf1", "none") for name in STATE_SHA256})
    return files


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


def correction_fingerprint(correction: dict[str, Any]) -> str:
    return sha256(plistlib.dumps(correction, fmt=plistlib.FMT_BINARY, sort_keys=True))


def reconstruct_sources(payloads: dict[str, bytes], source_manifest: dict[str, Any]) -> None:
    baseline = payloads["m1-missing.fff.gz"]
    offset, size = c519_allocation(baseline)
    if (offset, size) != (78, 400000):
        fail("C519 allocation drifted")
    if len(baseline) != 797004 or sha256(baseline) != SOURCE_SHA256["m1-missing"]:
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
        expected_correction = selected_correction(expected)
        for key, (_, value) in CHANGES[label].items():
            expected_correction[key] = value
        actual = c519_document(source)
        if actual != expected:
            fail(f"source has a non-isolated C519 semantic change: {label}")
        correction = selected_correction(actual)
        if correction_fingerprint(correction) != CORRECTION_SHA256[label]:
            fail(f"selected correction fingerprint drifted: {label}")
        if type(correction.get("Mode")) is not int:
            fail(f"Mode is not a strict integer: {label}")
        for key in ("EnhancedShadow", "SoftProof"):
            if key in correction and type(correction[key]) is not bool:
                fail(f"{key} is not a strict bool: {label}")
        if "VignetteAmount" in correction and type(correction["VignetteAmount"]) is not int:
            fail(f"VignetteAmount is not a strict integer: {label}")

    if source_manifest.get("campaign") != "c519-default-fields-oracle-v1":
        fail("source manifest campaign drifted")
    if source_manifest.get("c519_offset") != 78 or source_manifest.get("c519_size") != 400000:
        fail("source manifest allocation drifted")
    if source_manifest.get("outside_c519_sha256") != OUTSIDE_SHA256:
        fail("source manifest outside hash drifted")
    if source_manifest.get("source_sha256") != SOURCE_SHA256["m1-missing"]:
        fail("source manifest baseline hash drifted")
    if source_manifest.get("session_plan") != {
        "automatic_retries": False,
        "cells": 11,
        "cold_sessions": 33,
        "hooks_per_cell": 3,
        "serialized": True,
    }:
        fail("source manifest session plan drifted")
    if source_manifest.get("mode0_softproof_pair_difference") != {"SoftProof": [False, True]}:
        fail("Mode-0 SoftProof pair isolation drifted")
    variants = source_manifest.get("matrix_variants")
    if not isinstance(variants, list) or [record.get("name") for record in variants] != list(LABELS):
        fail("source manifest matrix drifted")
    for record, label in zip(variants, LABELS):
        expected_record = {
            "bytes": 797004,
            "c519_offset": 78,
            "c519_size": 400000,
            "name": label,
            "outside_c519_sha256": OUTSIDE_SHA256,
            "selected_correction_fingerprint": CORRECTION_SHA256[label],
            "semantic_difference": CHANGES[label],
            "sha256": SOURCE_SHA256[label],
        }
        if any(record.get(key) != value for key, value in expected_record.items()):
            fail(f"source manifest record drifted: {label}")


def parse_states(payloads: dict[str, bytes], verification: dict[str, Any]) -> None:
    parsed: dict[str, tuple[bool, bool, int, int]] = {}
    for name, expected in STATE_VALUES.items():
        data = payloads[name]
        if len(data) != 15 or sha256(data) != STATE_SHA256[name]:
            fail(f"selected-state blob drifted: {name}")
        magic, version, enhanced, soft, vignette, mode = struct.unpack("<4sBBBII", data)
        if (magic, version) != (b"CDF1", 1) or enhanced not in (0, 1) or soft not in (0, 1):
            fail(f"selected-state schema drifted: {name}")
        observed = (bool(enhanced), bool(soft), vignette, mode)
        if observed != expected:
            fail(f"selected-state values drifted: {name}")
        parsed[name] = observed

    cells = verification.get("cells")
    if not isinstance(cells, dict) or set(cells) != set(LABELS):
        fail("verification cell set drifted")
    for label in LABELS:
        name = STATE_FILE[label]
        if cells[label].get("default_fields_state_sha256") != STATE_SHA256[name]:
            fail(f"verification selected-state hash drifted: {label}")
        enhanced, soft, vignette, mode = parsed[name]
        expected_state = {
            "cfg_0x11ee_soft_proof": soft,
            "cfg_0x1248_vignette_amount": vignette,
            "cfg_0x518_enhanced_shadow": enhanced,
            "cfg_0x970_mode": mode,
            "contains_pointer_or_padding_bytes": False,
            "schema": "CDF1/v1/<4sBBBII/15-bytes",
        }
        if cells[label].get("selected_settings_state") != expected_state:
            fail(f"verification selected-state report drifted: {label}")


def unpack_words(data: bytes) -> tuple[int, ...]:
    if len(data) % 2:
        fail("unaligned uint16 evidence")
    return tuple(value[0] for value in struct.iter_unpack("<H", data))


def pack_words(words: tuple[int, ...] | list[int]) -> bytes:
    return b"".join(struct.pack("<H", word) for word in words)


def numeric_diff(left: tuple[int, ...] | bytes, right: tuple[int, ...] | bytes) -> dict[str, int]:
    if len(left) != len(right):
        fail("cannot compare unequal evidence lengths")
    deltas = [b - a for a, b in zip(left, right)]
    return {
        "different_components": sum(delta != 0 for delta in deltas),
        "total_components": len(deltas),
        "minimum_delta": min(deltas),
        "maximum_delta": max(deltas),
        "maximum_absolute_delta": max(abs(delta) for delta in deltas),
    }


def verify_outputs(payloads: dict[str, bytes], verification: dict[str, Any]) -> None:
    chain = payloads["rgb-chain.bin.gz"]
    if len(chain) != 17280 or sha256(chain) != CHAIN_SHA256:
        fail("three-stage RGB chain drifted")
    stages = (chain[:5760], chain[5760:11520], chain[11520:])
    if tuple(sha256(stage) for stage in stages) != STAGE_SHA256:
        fail("RGB-chain stage boundary drifted")
    serializer = unpack_words(stages[2])

    lut_words: dict[str, tuple[int, ...]] = {}
    for name, expected_hash in LUT_SHA256.items():
        data = payloads[name]
        if len(data) != 98304 or sha256(data) != expected_hash:
            fail(f"serializer LUT blob drifted: {name}")
        channels = (data[:32768], data[32768:65536], data[65536:])
        if tuple(sha256(channel) for channel in channels) != LUT_CHANNEL_SHA256[name]:
            fail(f"serializer LUT channel boundary drifted: {name}")
        lut_words[name] = unpack_words(data)

    native_words: dict[str, tuple[int, ...]] = {}
    native_bytes: dict[str, bytes] = {}
    for name, expected_hash in NATIVE_SHA256.items():
        data = payloads[name]
        expected_size = 2880 if "rgb8" in name else 5760
        if len(data) != expected_size or sha256(data) != expected_hash:
            fail(f"native raster drifted: {name}")
        native_bytes[name] = data
        if "rgb16" in name:
            native_words[name] = unpack_words(data)

    mapped_by_lut: dict[str, tuple[int, ...]] = {}
    for name, words in lut_words.items():
        mapped = tuple(
            words[(index % 3) * 16384 + (word >> 2)]
            for index, word in enumerate(serializer)
        )
        key = "enhanced" if "enhanced" in name else "default"
        if sha256(pack_words(mapped)) != RGB14_SHA256[key]:
            fail(f"captured RGB14 replay stream drifted: {name}")
        mapped_by_lut[name] = mapped

    for label in LABELS:
        lut_name = LUT_FILE[label]
        native_name = NATIVE_FILE[label]
        mapped = mapped_by_lut[lut_name]
        native = native_bytes[native_name]
        if label.startswith("m0-"):
            replay = bytes(word >> 6 for word in mapped)
            decoded = native
        else:
            replay_words = tuple((word << 2) & 0xFFFF for word in mapped)
            if replay_words != native_words[native_name]:
                fail(f"captured full-LUT replay differs from native RGB16: {label}")
            replay = pack_words(replay_words)
            decoded = bytes(word >> 8 for word in replay_words)
        if replay != native:
            fail(f"captured full-LUT replay differs from native raster: {label}")
        key = "enhanced" if label == "m1-enhancedshadow-true" else "default"
        if sha256(decoded) != RGB8_SHA256[key]:
            fail(f"decoded native RGB8 drifted: {label}")

    default_lut = lut_words["rgb-luts-default.bin.gz"]
    enhanced_lut = lut_words["rgb-luts-enhanced.bin.gz"]
    if numeric_diff(default_lut, enhanced_lut) != {
        "different_components": 48062,
        "total_components": 49152,
        "minimum_delta": 0,
        "maximum_delta": 1050,
        "maximum_absolute_delta": 1050,
    }:
        fail("EnhancedShadow serializer-LUT differential drifted")
    default_native = native_words["native-rgb16-default-le.bin.gz"]
    enhanced_native = native_words["native-rgb16-enhanced-le.bin.gz"]
    if numeric_diff(default_native, enhanced_native) != {
        "different_components": 1828,
        "total_components": 2880,
        "minimum_delta": 0,
        "maximum_delta": 4196,
        "maximum_absolute_delta": 4196,
    }:
        fail("EnhancedShadow native-RGB16 differential drifted")
    default_rgb8 = bytes(word >> 8 for word in default_native)
    enhanced_rgb8 = bytes(word >> 8 for word in enhanced_native)
    if numeric_diff(default_rgb8, enhanced_rgb8) != {
        "different_components": 803,
        "total_components": 2880,
        "minimum_delta": 0,
        "maximum_delta": 17,
        "maximum_absolute_delta": 17,
    }:
        fail("EnhancedShadow decoded-RGB8 differential drifted")

    cells = verification["cells"]
    for label in LABELS:
        cell = cells[label]
        lut_name, native_name = LUT_FILE[label], NATIVE_FILE[label]
        key = "enhanced" if label == "m1-enhancedshadow-true" else "default"
        bits = 8 if label.startswith("m0-") else 16
        tiff_key = "mode0" if bits == 8 else f"mode1-{key}"
        expected = {
            "source_sha256": SOURCE_SHA256[label],
            "outside_c519_sha256": OUTSIDE_SHA256,
            "selected_correction_fingerprint": CORRECTION_SHA256[label],
            "semantic_difference": CHANGES[label],
            "native_tiff_file_sha256": TIFF_SHA256[tiff_key],
            "native_output_bits": bits,
            "native_rgb_sha256": NATIVE_SHA256[native_name],
            "decoded_rgb8_sha256": RGB8_SHA256[key],
            "rgb_chain_sha256": CHAIN_SHA256,
            "rgb_luts_sha256": LUT_SHA256[lut_name],
            "hooked_tiffs_byte_identical": True,
        }
        if any(cell.get(field) != value for field, value in expected.items()):
            fail(f"verification cell evidence drifted: {label}")
        stage_report = cell.get("rgb_chain_stage_sha256", {})
        if tuple(stage_report.get(name) for name in (
            "post_demosaic", "post_raw_color_correction", "serializer_input"
        )) != STAGE_SHA256:
            fail(f"verification RGB-stage hashes drifted: {label}")
        if tuple(cell.get("rgb_lut_channel_sha256", ())) != LUT_CHANNEL_SHA256[lut_name]:
            fail(f"verification LUT-channel hashes drifted: {label}")
        replay = cell.get("captured_lut_replay", {})
        if replay.get("rgb14_sha256") != RGB14_SHA256[key] or replay.get("total_components") != 2880:
            fail(f"verification replay identity drifted: {label}")
        require_zero_diff(replay, f"cell.{label}.captured_lut_replay")


def require_zero_diff(value: Any, path: str) -> None:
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
            require_zero_diff(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            require_zero_diff(child, f"{path}[{index}]")


def verify_manifests(payloads: dict[str, bytes]) -> tuple[dict[str, Any], dict[str, Any]]:
    for name, expected in RAW_SHA256.items():
        if sha256(payloads[name]) != expected:
            fail(f"exact campaign artifact drifted: {name}")
    campaign = read_json_bytes(payloads["campaign-manifest.json.gz"], "campaign manifest")
    source = read_json_bytes(payloads["source-manifest.json.gz"], "source manifest")
    preflight = read_json_bytes(payloads["preflight.json.gz"], "preflight manifest")
    verification = read_json_bytes(payloads["verification.json.gz"], "verification manifest")

    expected_execution = {
        "automatic_retries": False,
        "cells": 11,
        "cold_sessions": 33,
        "hooks": list(HOOKS),
        "hooks_per_cell": 3,
        "output_settle_seconds": 3,
        "prefix": "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix",
        "runner_timeout_seconds": 240,
        "serialized": True,
    }
    if campaign.get("campaign") != "c519-default-fields-oracle-v1":
        fail("campaign manifest identity drifted")
    if campaign.get("execution") != expected_execution:
        fail("campaign execution contract drifted")
    if campaign.get("native_execution_performed_during_preparation") is not False:
        fail("campaign preparation provenance drifted")
    prepared_files = campaign.get("files", {})
    if not isinstance(prepared_files, dict):
        fail("campaign prepared-file ledger is malformed")
    prepared_pins = {
        "b127_reference_hooked.dll": HOOK_SHA256["reference"],
        "b127_rgb_pair_default_fields_state_hooked.dll": HOOK_SHA256["state-chain"],
        "b127_rgb_luts_hooked.dll": HOOK_SHA256["lut"],
        "source-manifest.json": RAW_SHA256["source-manifest.json.gz"],
    }
    if any(prepared_files.get(name) != digest for name, digest in prepared_pins.items()):
        fail("campaign prepared-file provenance drifted")
    if preflight.get("campaign_manifest_sha256") != RAW_SHA256["campaign-manifest.json.gz"]:
        fail("preflight campaign hash drifted")
    if preflight.get("execution") != expected_execution:
        fail("preflight execution contract drifted")
    if preflight.get("status") != "prepared campaign preflight exact; no native sessions executed":
        fail("preflight status drifted")
    state_hook = preflight.get("state_hook", {})
    if state_hook.get("record_format") != "<4sBBBII" or state_hook.get("record_bytes") != 15:
        fail("preflight state-hook schema drifted")
    if state_hook.get("contains_pointer_or_padding_bytes") is not False:
        fail("preflight state-hook pointer policy drifted")
    if state_hook.get("state_chain_dll_sha256") != HOOK_SHA256["state-chain"]:
        fail("preflight state-hook DLL drifted")
    expected_sources = {
        label: {
            "outside_c519_sha256": OUTSIDE_SHA256,
            "selected_correction_fingerprint": CORRECTION_SHA256[label],
            "semantic_difference": CHANGES[label],
            "source_sha256": SOURCE_SHA256[label],
        }
        for label in LABELS
    }
    if preflight.get("sources") != expected_sources:
        fail("preflight source matrix drifted")

    expected_acceptance = {
        "all_captured_lut_replays_exact": True,
        "all_hooked_tiffs_byte_identical_to_per_cell_reference": True,
        "isolated_selected_c519_sources": True,
        "selected_storage_captured_without_pointers_or_padding": True,
        "strict_plist_types": True,
    }
    if verification.get("status") != "exact selected-C519 default-field native differential evidence":
        fail("verification status drifted")
    if verification.get("acceptance") != expected_acceptance:
        fail("verification acceptance block drifted")
    scope = verification.get("scope", {})
    expected_scope = {
        "active_size": [40, 24],
        "cold_sessions": 33,
        "cross_cell_behavior_is_reported_not_prejudged": True,
        "mode0_softproof_control_cells": 2,
        "mode1_cells": 9,
        "path": "B4C3",
    }
    if any(scope.get(key) != value for key, value in expected_scope.items()):
        fail("verification scope drifted")
    if scope.get("state_hook") != state_hook:
        fail("verification state-hook provenance drifted")

    comparison_pairs = (
        ("m1-missing", "m1-enhancedshadow-false"),
        ("m1-missing", "m1-enhancedshadow-true"),
        ("m1-missing", "m1-softproof-false"),
        ("m1-missing", "m1-softproof-true"),
        ("m1-missing", "m1-vignetteamount-100"),
        ("m1-missing", "m1-vignetteamount-0"),
        ("m1-missing", "m1-vignetteamount-200"),
        ("m1-missing", "m1-explicit-defaults"),
        ("m1-enhancedshadow-false", "m1-enhancedshadow-true"),
        ("m1-softproof-false", "m1-softproof-true"),
        ("m1-vignetteamount-100", "m1-vignetteamount-0"),
        ("m1-vignetteamount-100", "m1-vignetteamount-200"),
        ("m0-softproof-false", "m0-softproof-true"),
    )
    comparisons = verification.get("comparisons", {})
    expected_names = {f"{left}_to_{right}" for left, right in comparison_pairs}
    if not isinstance(comparisons, dict) or set(comparisons) != expected_names:
        fail("verification comparison matrix drifted")
    active_names = {
        "m1-missing_to_m1-enhancedshadow-true",
        "m1-enhancedshadow-false_to_m1-enhancedshadow-true",
    }
    for name, comparison in comparisons.items():
        if comparison.get("complete_output_equivalence") is (name in active_names):
            fail(f"comparison equivalence classification drifted: {name}")
        if name not in active_names:
            for field in ("native_tiff_file", "native_rgb", "decoded_rgb8", "chain_by_stage", "serializer_luts"):
                require_zero_diff(comparison[field], f"comparison.{name}.{field}")
        else:
            if comparison["serializer_luts"].get("different_components") != 48062:
                fail(f"active comparison LUT count drifted: {name}")
            if comparison["native_rgb"].get("different_components") != 1828:
                fail(f"active comparison native count drifted: {name}")
            if comparison["decoded_rgb8"].get("different_components") != 803:
                fail(f"active comparison RGB8 count drifted: {name}")
            require_zero_diff(comparison["chain_by_stage"], f"comparison.{name}.chain")
    return source, verification


def verify_body(payloads: dict[str, bytes]) -> None:
    try:
        lines = payloads["body.log.gz"].decode("utf-8").splitlines()
    except UnicodeError as error:
        fail(f"body log is not UTF-8: {error}")
    start_pattern = re.compile(r"^SESSION_START index=(\d+) label=([^ ]+) hook=([^ ]+)$")
    complete_pattern = re.compile(
        r"^SESSION_COMPLETE index=(\d+) label=([^ ]+) hook=([^ ]+) tiff=([0-9a-f]{64})$"
    )
    starts = [match.groups() for line in lines if (match := start_pattern.match(line))]
    completes = [match.groups() for line in lines if (match := complete_pattern.match(line))]
    expected = [
        (str(index), label, hook)
        for index, (label, hook) in enumerate(
            ((label, hook) for label in LABELS for hook in HOOKS), start=1
        )
    ]
    if starts != expected:
        fail("successful campaign start sequence drifted")
    if [(index, label, hook) for index, label, hook, _ in completes] != expected:
        fail("successful campaign completion sequence drifted")
    for _, label, _, digest in completes:
        key = "mode0" if label.startswith("m0-") else (
            "mode1-enhanced" if label == "m1-enhancedshadow-true" else "mode1-default"
        )
        if digest != TIFF_SHA256[key]:
            fail(f"successful campaign TIFF marker drifted: {label}")
    if lines[-1:] != ["BODY_COMPLETE cells=11 hooks_per_cell=3 cold_sessions=33 retries=none"]:
        fail("successful campaign completion marker drifted")


def verify_cleanup(payloads: dict[str, bytes]) -> None:
    cleanup = payloads["cleanup-report.txt"].decode("ascii").splitlines()
    expected = [
        "body_status=0",
        "sessions_started=33",
        f"live_sha256={PRISTINE}",
        f"prehook_sha256={PRISTINE}",
        "prefix_open=no",
        "staged_source_absent=yes",
        "staged_output_absent=yes",
        "staged_chain_absent=yes",
        "staged_luts_absent=yes",
        "staged_default_fields_state_absent=yes",
        "lock_absent=yes",
        "cleanup_status=0",
    ]
    if cleanup != expected:
        fail("pristine cleanup report drifted")
    restore = payloads["restore.log.gz"].decode("ascii").splitlines()
    if restore != ["restored prehook DLL"] * 68:
        fail("successful campaign restore log drifted")


def verify_session(payloads: dict[str, bytes]) -> None:
    session = read_json_bytes(payloads["session.json"], "session metadata")
    if session.get("scope") != {
        "active_size": [40, 24],
        "flexcolor_version": "4.8.9",
        "path": "B4C3",
    }:
        fail("session scope drifted")
    if session.get("deduplication") != {
        "logical_cells": 11,
        "logical_native_tiffs": 33,
        "logical_rgb_chains": 11,
        "logical_rgb_lut_sets": 11,
        "logical_selected_states": 11,
        "stored_c519_replacements": 10,
        "stored_full_sources": 1,
        "stored_native_rasters": 3,
        "stored_native_tiffs": 0,
        "stored_rgb_chains": 1,
        "stored_rgb_lut_sets": 2,
        "stored_selected_states": 7,
    }:
        fail("session deduplication block drifted")
    expected_mapping = {
        label: {
            "lut": LUT_FILE[label],
            "native": NATIVE_FILE[label],
            "state": STATE_FILE[label],
        }
        for label in LABELS
    }
    if session.get("mapping") != expected_mapping:
        fail("session deduplication mapping drifted")
    if session.get("final_run") != {
        "automatic_retries": False,
        "body_log_sha256": RAW_SHA256["body.log.gz"],
        "body_status": 0,
        "cold_sessions": 33,
        "hooks": HOOK_SHA256,
        "serialized": True,
    }:
        fail("session final-run provenance drifted")
    if session.get("provenance") != {
        "campaign_manifest_sha256": RAW_SHA256["campaign-manifest.json.gz"],
        "cleanup_report_sha256": RAW_SHA256["cleanup-report.txt"],
        "preflight_manifest_sha256": RAW_SHA256["preflight.json.gz"],
        "restore_log_lines": 68,
        "restore_log_sha256": RAW_SHA256["restore.log.gz"],
        "source_manifest_sha256": RAW_SHA256["source-manifest.json.gz"],
        "verification_manifest_sha256": RAW_SHA256["verification.json.gz"],
    }:
        fail("session manifest provenance drifted")
    if session.get("restore_proof") != {
        "cleanup_status": 0,
        "live_and_prehook_sha256": PRISTINE,
        "lock_absent": True,
        "prefix_closed": True,
        "staged_artifacts_absent": True,
    }:
        fail("session restore proof drifted")
    if session.get("aborted_attempts_excluded") != [
        {
            "body_status": 12,
            "cleanup_report_sha256": "941a982b2c73bfcaa61052ad7e51daad1cbbfda1087067f906075a7df9c7ee8e",
            "cleanup_status": 0,
            "disposition": "excluded; stopped at frozen-verifier hash gate before native execution",
            "name": "aborted-preflight-20260831-162331",
            "sessions_started": 0,
        },
        {
            "body_status": 130,
            "cleanup_report_sha256": "3a4d7aec32b7ad7451a1c25966fd6532886a39bf3955c21a193d1d7a823aa2e6",
            "cleanup_status": 0,
            "disposition": "excluded; interrupted at first Mode-0 session and superseded by corrected RGB8 run",
            "name": "aborted-mode0-bitdepth-20260831",
            "sessions_started": 28,
        },
    ]:
        fail("excluded-attempt ledger drifted")


def main() -> None:
    try:
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        fail(f"cannot read manifest.json: {error}")
    if manifest.get("bundle") != "c519_default_fields_v1" or manifest.get("schema_version") != 1:
        fail("bundle identity drifted")
    if manifest.get("provenance") != {
        "capture_package": "c519-default-fields-oracle-v1",
        "compression": "gzip level 9, original filename omitted, mtime 0",
        "flexcolor_version": "4.8.9",
        "platform": "PE32 x86 under isolated Wine oracle",
        "wine_required_for_offline_verification": False,
    }:
        fail("bundle provenance drifted")
    payloads = load_members(manifest)
    source_manifest, verification = verify_manifests(payloads)
    reconstruct_sources(payloads, source_manifest)
    parse_states(payloads, verification)
    verify_outputs(payloads, verification)
    verify_body(payloads)
    verify_cleanup(payloads)
    verify_session(payloads)
    print(json.dumps({
        "accepted_native_sessions": 33,
        "bundle": "c519_default_fields_v1",
        "captured_lut_replay_differences": 0,
        "excluded_aborted_attempts": 2,
        "logical_cells": 11,
        "pristine_cleanup_verified": True,
        "status": "exact offline evidence verified",
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
