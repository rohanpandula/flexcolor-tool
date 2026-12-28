"""Check the last Scan 3F Auto decision using only the local arithmetic image."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from research.fresh_open import factory, read_case, scan_record
from research.native_auto import NativeAuto


def verify_case(native, case, setup):
    """Vary incoming provisional limits and compare both Auto switch states."""
    cases = []
    # Purposefully unrelated valid limits make accidental reuse visible.
    changed = dict(
        setup, Shadow=[300, 600, 500, 300], Highlight=[16000, 14000, 15000, 16000]
    )
    for enabled, prior in ((False, setup), (True, setup), (True, changed)):
        measured = native.scan3f(
            case.preview, setup, enabled, crop=case.crop, frame=case.frame, prior=prior
        )
        expected = scan_record(case.meter(), prior, enabled)
        wanted = dict(
            shadow=expected["Shadow"],
            highlight=expected["Highlight"],
            meter_xywh=case.rect() if enabled else None,
            line_buffers=4 if enabled else 0,
        )
        if measured != wanted:
            raise AssertionError((measured, wanted))
        cases.append(measured)
    if cases[1] != cases[2]:
        raise AssertionError("prior levels affected spatial Auto")
    return cases


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources", nargs="+", type=Path)
    p.add_argument(
        "--profiles", type=Path, default=Path(os.environ.get("FLEXCOLOR_RE", "."))
    )
    args = p.parse_args()
    setup = factory(args.profiles / "Negative_RGB_standard.xml")
    native = NativeAuto(args.profiles / "FlexColor.dll")
    rows = []
    for path in args.sources:
        case = read_case(path)
        rows.append(dict(name=path.name, runs=verify_case(native, case, setup)))
    print(
        json.dumps(
            dict(
                checked_cases=len(rows) * 3,
                checked_endpoint_words=len(rows) * 24,
                assumed="prepared RGB14, selected crop, equal resolutions, standard negative table",
                order=["off", "on", "on with changed prior limits"],
                rows=rows,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
