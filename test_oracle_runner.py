from research.b128_run_forced_manager_f440 import advance_output_settle

import hashlib
import subprocess

import pytest

from research import run_exact_oracle


def test_complete_oracle_output_must_settle_after_its_last_change():
    signature, since, settled = advance_output_settle(
        None, None, (100, 1), 10.0, 2.0,
    )
    assert (signature, since, settled) == ((100, 1), 10.0, False)

    signature, since, settled = advance_output_settle(
        signature, since, (572, 2), 11.0, 2.0,
    )
    assert (signature, since, settled) == ((572, 2), 11.0, False)

    signature, since, settled = advance_output_settle(
        signature, since, (572, 2), 13.0, 2.0,
    )
    assert (signature, since, settled) == ((572, 2), 11.0, True)


def test_capture_failure_restores_dll_input_and_calibration(tmp_path, monkeypatch):
    prefix = tmp_path / "prefix"
    dll = prefix / "drive_c/FlexColor/DLLS/FlexColor.dll"
    dll.parent.mkdir(parents=True)
    pristine = b"pristine test DLL"
    dll.write_bytes(pristine)
    dll.with_suffix(".dll.prehook").write_bytes(pristine)
    monkeypatch.setattr(run_exact_oracle, "EXPECTED_DLL_SHA256", hashlib.sha256(pristine).hexdigest())
    source = tmp_path / "source.fff"
    source.write_bytes(b"new source")
    prefix_input = prefix / "drive_c/oracle-input.fff"
    prefix_input.write_bytes(b"original source")
    calibration = prefix / "drive_c/LUTTableleica.xml"
    calibration.write_bytes(b"original calibration")

    def command(argv, **kwargs):
        if str(run_exact_oracle.BUILDER) in argv:
            dll.write_bytes(pristine if "--restore" in argv else b"hooked DLL")
        if str(run_exact_oracle.RUNNER) in argv:
            assert prefix_input.read_bytes() == b"new source"
            assert not calibration.exists()
            return subprocess.CompletedProcess(argv, 1)
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(run_exact_oracle.subprocess, "run", command)
    report = run_exact_oracle.run(source, tmp_path / "evidence", prefix,
                                  "--native-live-f440-rgb-luts", without_leica=True)
    assert not report["success"]
    assert report["input_restored"]
    assert dll.read_bytes() == pristine
    assert prefix_input.read_bytes() == b"original source"
    assert calibration.read_bytes() == b"original calibration"
    assert (tmp_path / "evidence/input.fff").read_bytes() == b"new source"

    dll.write_bytes(b"unrelated hook")
    with pytest.raises(ValueError, match="already modified"):
        run_exact_oracle.run(source, tmp_path / "second", prefix,
                             "--native-live-f440-rgb-luts")
    assert not (tmp_path / "second").exists()
    assert dll.read_bytes() == b"unrelated hook"
