# C519 explicit zero-temperature plus zero-tint evidence

This bundle preserves the two-session FlexColor 4.8.9 oracle campaign for one
selected-C519 spelling boundary on the plain 40x24 B4C3 fixture.

The reference omits both `ColorTemperature` and `Tint`. The candidate adds only
strict integer `ColorTemperature=0` and strict positive floating
`Tint=0.0` (`float.hex() == "0x0.0p+0"`). The native TIFF, decoded RGB16/RGB8,
and every component of all three transparent RGB-chain stages are
byte-identical to the reference. This proves that the explicit genuine
zero/zero spelling takes the same native ColorTemperature-zero bypass as the
missing-both spelling for this fixture.

The source is compactly retained as the complete reference FFF plus the
candidate's complete 400,000-byte C519 allocation. The verifier reconstructs
the candidate, proves that bytes outside C519 are unchanged, and verifies that
removing those two added plist keys restores the complete reference document.

The frozen launcher and checksum ledger retain the native protocol and hook
identity without including a FlexColor DLL. Both cold sessions, their ordered
attempt ledger, final outputs, preflight, verification report, and cleanup
proof are preserved. Every gzip member is deterministic with `mtime=0`.

Offline verification needs only Python's standard library and no Wine:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B research/evidence/c519_color_temperature_zero_tint_zero_v1/verify.py
```
