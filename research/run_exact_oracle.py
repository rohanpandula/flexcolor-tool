#!/usr/bin/env python3
"""Capture one native run under a prefix lock, restore the DLL, retain evidence.

Example: python -m research.run_exact_oracle input.fff evidence/run-001 \
    --prefix /absolute/wineprefix --mode=--native-live-f440-rgb-luts
Only a fresh output directory is accepted. Successful capture is not an
exactness claim: compare the native TIFF against the Python CLI separately.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

EXPECTED_DLL_SHA256 = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "research/b127_build_forced_manager_f440.py"
RUNNER = ROOT / "research/b128_run_forced_manager_f440.py"
CAPTURES = (
    "ox_oracle.tif", "rgb-chain.bin", "rgb-luts.bin", "raw-correction-state.bin",
    "hotpix-chain.bin", "filter-chain.bin", "gradient-slot0.bin", "gradient-slot1.bin",
    "gradient-7e60-check.bin", "raw-chain.bin", "load-chain.bin", "outer-chain.bin",
    "mid-chain.bin", "ap-chain.bin", "defect-chain.bin", "row-pre-lut.bin",
    "row-post-lut.bin",
)
REQUIRED_STAGE = {
    "--native-live-f440-rgb-luts": "rgb-luts.bin",
    "--native-live-f440-raw-correction": "raw-correction-state.bin",
    "--native-live-f440-filter-call": "filter-chain.bin",
    "--native-live-f440-hotpix-call": "hotpix-chain.bin",
    "--native-live-f440-gradient-state": "gradient-slot0.bin",
}


def pointer_captures(drive: Path):
    return sorted(drive.glob("R[0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F].bin"))


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def run(source: Path, output: Path, prefix: Path, mode: str, timeout: int = 90,
        without_leica: bool = False) -> dict:
    source, output, prefix = source.resolve(strict=True), output.resolve(), prefix.resolve(strict=True)
    if not source.is_file() or not prefix.is_dir() or timeout <= 0:
        raise ValueError("require an existing source, prefix directory and positive timeout")
    if output == prefix or prefix in output.parents:
        raise ValueError("evidence directory must be outside the Wine prefix")
    if not mode.startswith("--native-live-f440"):
        raise ValueError("only native pipeline capture modes are permitted")
    drive = prefix / "drive_c"
    live = drive / "FlexColor/DLLS/FlexColor.dll"
    backup = live.with_suffix(".dll.prehook")
    if digest(backup) != EXPECTED_DLL_SHA256:
        raise ValueError("prehook DLL does not match the proven oracle baseline")
    if digest(live) != EXPECTED_DLL_SHA256:
        raise ValueError("live DLL is already modified; refusing to replace it")
    env = dict(os.environ, FC_WINEPREFIX=str(prefix), WINEPREFIX=str(prefix),
               FC_SOURCE_PATH="C:\\oracle-input.fff", FC_C519_RENDER_SETTINGS="1",
               FC_RUN_TIMEOUT=str(timeout), FC_HOOK_OUTPUT=str(output / "hooked.dll"),
               FC_PROCESS_LOG=str(output / "wine.log"))
    report = {"started_at": datetime.now(timezone.utc).isoformat(), "success": False,
              "source": {"path": str(source), "sha256": digest(source)},
              "prefix": str(prefix), "mode": mode,
              "environment": {k: v for k, v in env.items() if k.startswith("FC_")},
              "phases": [], "artifacts": {}}

    def command(name, argv, seconds):
        with (output / (name + ".log")).open("w") as log:
            result = subprocess.run(argv, env=env, cwd=ROOT, stdout=log,
                                    stderr=subprocess.STDOUT, timeout=seconds)
        report["phases"].append({"name": name, "argv": argv, "returncode": result.returncode})
        if result.returncode:
            raise RuntimeError(f"{name} returned {result.returncode}")

    with (prefix / ".serialized-oracle.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        output.mkdir(parents=True, exist_ok=False)
        # Preserve exact input bytes independently of the mutable prefix copy.
        shutil.copyfile(source, output / "input.fff")
        source = output / "input.fff"
        report["source"]["sha256"] = digest(source)
        input_path = drive / "oracle-input.fff"
        previous_input = input_path.read_bytes() if input_path.exists() else None
        calibration_backups = []
        if without_leica:
            for path in drive.rglob("*"):
                if path.is_file() and path.name.lower() == "luttableleica.xml":
                    calibration_backups.append((path, path.read_bytes()))
            if not calibration_backups:
                raise ValueError("no prefix Leica calibration found")
        report["disabled_calibrations"] = {
            str(path): hashlib.sha256(data).hexdigest()
            for path, data in calibration_backups
        }
        attempted = False
        try:
            command("cleanup-before", [sys.executable, "-c",
                    "from research.b128_run_forced_manager_f440 import kill_all; kill_all()"], 30)
            for index, (path, data) in enumerate(calibration_backups):
                (output / f"calibration-{index}.backup.xml").write_bytes(data)
                path.unlink()
            shutil.copyfile(source, input_path)
            for name in CAPTURES:
                (drive / name).unlink(missing_ok=True)
            for path in pointer_captures(drive):
                path.unlink()
            attempted = True
            command("build", [sys.executable, str(BUILDER), mode], 60)
            command("capture", [sys.executable, str(RUNNER)], timeout + 60)
            if not (drive / "ox_oracle.tif").is_file():
                raise RuntimeError("native TIFF is missing")
            if mode in REQUIRED_STAGE and not (drive / REQUIRED_STAGE[mode]).is_file():
                raise RuntimeError(f"requested stage capture is missing: {REQUIRED_STAGE[mode]}")
            if mode == "--native-live-f440-rgb-pair" and not pointer_captures(drive):
                raise RuntimeError("requested pointer-qualified RGB capture is missing")
            report["success"] = True
        except BaseException as error:
            report["error"] = f"{type(error).__name__}: {error}"
        finally:
            if attempted:
                for name, argv in (
                    ("cleanup-after", [sys.executable, "-c",
                     "from research.b128_run_forced_manager_f440 import kill_all; kill_all()"]),
                    ("restore", [sys.executable, str(BUILDER), "--restore"]),
                ):
                    try:
                        command(name, argv, 30)
                    except BaseException as error:
                        report["success"] = False
                        report[name + "_error"] = f"{type(error).__name__}: {error}"
                try:
                    report["restored_dll_sha256"] = digest(live)
                    if report["restored_dll_sha256"] != EXPECTED_DLL_SHA256:
                        raise RuntimeError("restored DLL hash mismatch")
                except BaseException as error:
                    report["success"] = False
                    report["restore_hash_error"] = str(error)
                for name in (*CAPTURES, *(p.name for p in pointer_captures(drive))):
                    path = drive / name
                    if path.is_file():
                        try:
                            shutil.copyfile(path, output / name)
                            report["artifacts"][name] = {"sha256": digest(output / name), "bytes": path.stat().st_size}
                        except OSError as error:
                            report["success"] = False
                            report["artifact_error"] = str(error)
            for path, data in calibration_backups:
                path.write_bytes(data)
                if digest(path) != hashlib.sha256(data).hexdigest():
                    raise RuntimeError(f"calibration restoration failed: {path}")
            if previous_input is None:
                input_path.unlink(missing_ok=True)
            else:
                input_path.write_bytes(previous_input)
            report["input_restored"] = (
                input_path.read_bytes() == previous_input
                if previous_input is not None else not input_path.exists()
            )
            report["finished_at"] = datetime.now(timezone.utc).isoformat()
            temp = output / "manifest.json.tmp"
            temp.write_text(json.dumps(report, indent=2) + "\n")
            temp.replace(output / "manifest.json")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--prefix", required=True, type=Path)
    parser.add_argument("--mode", default="--native-live-f440-rgb-luts")
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--without-leica", action="store_true")
    args = parser.parse_args()
    def interrupted(signum, frame):
        raise KeyboardInterrupt(f"signal {signum}")
    signal.signal(signal.SIGTERM, interrupted)
    report = run(args.source, args.output, args.prefix, args.mode, args.timeout,
                 args.without_leica)
    print(args.output.resolve() / "manifest.json", "success" if report["success"] else "failure")
    raise SystemExit(0 if report["success"] else 1)


if __name__ == "__main__":
    main()
