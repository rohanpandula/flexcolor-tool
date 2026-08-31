#!/usr/bin/env python3
"""Offline verifier and loader for the radius-10 native full-state capture."""

from __future__ import annotations

import gzip
import hashlib
import json
import struct
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "manifest.json"
SESSION = ROOT / "session.json"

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
GZIP_HEADER = bytes.fromhex("1f8b0800000000000203")
CNF1_MASKED_SHA256 = "1d372ae7055282d075c4afaf1dfe516775a728767ede67d8ff796c4429e40b8e"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fail(message: str) -> None:
    raise SystemExit(message)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        _fail(f"cannot read {path.name}: {error}")
    if not isinstance(value, dict):
        _fail(f"{path.name} must contain one JSON object")
    return value


def _validate_file(name: str, record: dict[str, Any]) -> bytes:
    if Path(name).name != name or name.startswith("."):
        _fail(f"unsafe manifest member: {name!r}")
    path = ROOT / name
    if not path.is_file():
        _fail(f"missing evidence member: {name}")
    stored = path.read_bytes()
    if len(stored) != record.get("stored_bytes"):
        _fail(f"stored byte count drift: {name}")
    if sha256(stored) != record.get("stored_sha256"):
        _fail(f"stored SHA-256 drift: {name}")
    compression = record.get("compression", "none")
    if compression == "none":
        original = stored
    elif compression == "gzip-n-9":
        if stored[:10] != GZIP_HEADER:
            _fail(f"nondeterministic gzip header: {name}")
        try:
            original = gzip.decompress(stored)
        except (EOFError, OSError) as error:
            _fail(f"invalid gzip member {name}: {error}")
    else:
        _fail(f"unsupported compression for {name}: {compression!r}")
    if len(original) != record.get("original_bytes"):
        _fail(f"original byte count drift: {name}")
    if sha256(original) != record.get("original_sha256"):
        _fail(f"original SHA-256 drift: {name}")
    return original


def _parse_snapshot(name: str, data: bytes, expected: dict[str, Any]) -> dict[str, Any]:
    if len(data) != SNAPSHOT_BYTES:
        _fail(f"{name}: expected {SNAPSHOT_BYTES} bytes, got {len(data)}")
    fxsave = data[:FXSAVE_BYTES]
    obj = data[FXSAVE_BYTES:FXSAVE_BYTES + OBJECT_BYTES]
    if struct.unpack_from("<I", obj, 0)[0] != VTABLE:
        _fail(f"{name}: vtable drift")
    if struct.unpack_from("<III", obj, 0x2C) != (0, 10, 10):
        _fail(f"{name}: radius route drift")
    if struct.unpack_from("<II", obj, 0x3C) != (512, 512):
        _fail(f"{name}: stride/rows drift")
    if struct.unpack_from("<H", fxsave, 0)[0] != FPCW:
        _fail(f"{name}: x87 control-word drift")
    if struct.unpack_from("<I", fxsave, 0x18)[0] != MXCSR:
        _fail(f"{name}: MXCSR drift")

    pointers = {field: struct.unpack_from("<I", obj, field)[0] for field in CAPTURE_FIELDS}
    if not all(pointers.values()) or len(set(pointers.values())) != len(pointers):
        _fail(f"{name}: invalid plane pointers")

    cursor = FXSAVE_BYTES + OBJECT_BYTES
    blocks = {DIRECTION_FIELD: data[cursor:cursor + DIRECTION_BYTES]}
    cursor += DIRECTION_BYTES
    for field in FLOAT_FIELDS:
        blocks[field] = data[cursor:cursor + FLOAT_PLANE_BYTES]
        cursor += FLOAT_PLANE_BYTES
    if cursor != len(data):
        _fail(f"{name}: layout did not consume the snapshot")
    observed_hashes = {hex(field): sha256(block) for field, block in blocks.items()}
    if observed_hashes != expected.get("block_sha256"):
        _fail(f"{name}: plane-block SHA-256 drift")
    return {
        "fxsave": fxsave,
        "object": obj,
        "pointers": pointers,
        "blocks": blocks,
        "sha256": sha256(data),
    }


def _parse_call_records(data: bytes) -> list[dict[str, Any]]:
    if len(data) != 4 * 128:
        _fail(f"call record byte count drift: {len(data)}")
    records = []
    for offset in range(0, len(data), 128):
        chunk = data[offset:offset + 128]
        try:
            magic = chunk[:4].decode("ascii")
        except UnicodeDecodeError:
            _fail("non-ASCII call-record magic")
        version, callsite, target, obj, vptr, argc, mxcsr, fpcw = struct.unpack_from("<8I", chunk, 4)
        radius_2c, radius_30, radius_34, stride, rows, flags, direction = struct.unpack_from("<7I", chunk, 0x24)
        args = list(struct.unpack_from("<12I", chunk, 0x40)[:argc])
        tile_index, entry_eax, entry_edx, record_bytes = struct.unpack_from("<4I", chunk, 0x70)
        if version != 3 or record_bytes != 128:
            _fail(f"{magic}: call-record schema drift")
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
            "flags": flags,
            "direction": direction,
            "args": args,
            "tile_index": tile_index,
            "entry_eax": entry_eax,
            "entry_edx": entry_edx,
            "sha256": sha256(chunk),
        })
    return records


def _changed(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, int] = {}
    total = 0
    for field in CAPTURE_FIELDS:
        count = sum(a != b for a, b in zip(left["blocks"][field], right["blocks"][field]))
        if count:
            fields[hex(field)] = count
            total += count
    return {"changed_fields": fields, "different_bytes": total}


def _validate_cnf1_metadata(session: dict[str, Any]) -> None:
    cnf1 = session.get("cnf1")
    if not isinstance(cnf1, dict) or cnf1.get("process_pointer_values_omitted") is not True:
        _fail("CNF1 process-pointer omission is not explicit")
    if cnf1.get("masked_pointer_offsets") != ["0x10", "0x14"]:
        _fail("CNF1 pointer mask drift")
    canonical = struct.pack(
        "<10I",
        0x31464E43,
        1,
        0x705142F0,
        0x705142F6,
        0,
        0,
        10,
        1,
        0,
        1,
    )
    if sha256(canonical) != CNF1_MASKED_SHA256:
        _fail("internal CNF1 canonical hash drift")
    if cnf1.get("masked_semantic_sha256") != CNF1_MASKED_SHA256:
        _fail("CNF1 masked semantic SHA-256 drift")
    forbidden = {"pointer_values", "actual_sha256", "reference_sha256", "full_sha256"}
    if forbidden.intersection(cnf1):
        _fail("CNF1 metadata contains a process-specific invariant")


def load_capture() -> dict[str, Any]:
    """Validate and return the parsed native capture for offline replay tests."""
    manifest = _read_json(MANIFEST)
    session = _read_json(SESSION)
    if manifest.get("schema_version") != 1 or session.get("schema_version") != 1:
        _fail("evidence schema version drift")
    files = manifest.get("files")
    if not isinstance(files, dict):
        _fail("manifest files must be an object")
    expected_names = set(files) | {"manifest.json"}
    actual_names = {path.name for path in ROOT.iterdir() if path.is_file()}
    if actual_names != expected_names:
        _fail(f"evidence membership drift: missing={sorted(expected_names-actual_names)} extra={sorted(actual_names-expected_names)}")

    payloads = {name: _validate_file(name, record) for name, record in files.items()}
    snapshots = {
        label: _parse_snapshot(label, payloads[f"{label}.bin.gz"], session["snapshots"][label])
        for label in ("h1_pre", "h1_mid", "h2_post")
    }
    if any(snapshot["pointers"] != snapshots["h1_pre"]["pointers"] for snapshot in snapshots.values()):
        _fail("plane identities changed between native boundaries")

    transitions = {
        "h1_pre_to_h1_mid": _changed(snapshots["h1_pre"], snapshots["h1_mid"]),
        "h1_mid_to_h2_post": _changed(snapshots["h1_mid"], snapshots["h2_post"]),
    }
    if transitions != session.get("transitions"):
        _fail(f"native transition drift: {transitions}")

    records = _parse_call_records(payloads["call_records.bin"])
    expected_order = (
        ("H1P3", 0x70579B21, 0x70573180, 11),
        ("H1O3", 0x70579B21, 0x70573180, 11),
        ("H2P3", 0x70579B65, 0x70572B10, 12),
        ("H2O3", 0x70579B65, 0x70572B10, 12),
    )
    observed_order = tuple((r["magic"], r["callsite"], r["target"], r["argc"]) for r in records)
    if observed_order != expected_order:
        _fail(f"native call order drift: {observed_order}")
    if len({record["object"] for record in records}) != 1:
        _fail("call records do not share one native object")
    pointers = snapshots["h1_pre"]["pointers"]
    h1_args = [pointers[field] for field in (0x70, 0xF8, 0x100, 0x104, 0x11C, 0x120)] + [12, 104, 88, 512, 512]
    h2_args = [10] + [pointers[field] for field in (0x100, 0x104, 0x108, 0x10C, 0x11C, 0x120)] + [12, 104, 88, 512, 512]
    if records[0]["args"] != h1_args or records[1]["args"] != h1_args:
        _fail("H1 argument mapping drift")
    if records[2]["args"] != h2_args or records[3]["args"] != h2_args:
        _fail("H2 argument mapping drift")
    for record in records:
        if record["vptr"] != VTABLE or record["radius_fields"] != [0, 10, 10]:
            _fail(f"{record['magic']}: selected route drift")
        if (record["stride"], record["rows"], record["tile_index"]) != (512, 512, 0):
            _fail(f"{record['magic']}: geometry/tile drift")
        if record["direction"] != pointers[DIRECTION_FIELD]:
            _fail(f"{record['magic']}: direction identity drift")
        if (record["fpcw"], record["mxcsr"]) != (FPCW, MXCSR):
            _fail(f"{record['magic']}: floating-point state drift")

    _validate_cnf1_metadata(session)
    if session.get("final_boundaries") != {
        "rgb_chain_sha256": "523d393916dd9dc1f842637bf033c79bdb2b468d2188c769b097407495bfef63",
        "tiff_sha256": "424590fffced221511d5ec4ee7399f6ecaadcb01d38e097e101c03d09091439c",
    }:
        _fail("final exact boundary metadata drift")
    return {
        "manifest": manifest,
        "session": session,
        "snapshots": snapshots,
        "call_records": records,
        "transitions": transitions,
    }


def main() -> None:
    capture = load_capture()
    print(json.dumps({
        "status": "exact C519 ColorNoiseRadius=10 evidence verified offline",
        "files": len(capture["manifest"]["files"]),
        "call_records": len(capture["call_records"]),
        "snapshots": {label: value["sha256"] for label, value in capture["snapshots"].items()},
        "transitions": capture["transitions"],
        "cnf1_masked_semantic_sha256": CNF1_MASKED_SHA256,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
