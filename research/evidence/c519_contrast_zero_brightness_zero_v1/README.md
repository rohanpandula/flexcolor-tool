# C519 explicit zero-contrast plus zero-brightness evidence

This bundle preserves the two-session FlexColor 4.8.9 oracle campaign for one
selected-C519 spelling boundary on the plain 40x24 B4C3 fixture.

The reference omits both `Contrast` and `Brightness`. The candidate adds only
strict integer `Contrast=0` and strict integer `Brightness=0`. The native TIFF,
decoded RGB16/RGB8, and every component of all three transparent RGB-chain
stages are byte-identical to the reference. This proves that the explicit
genuine zero/zero spelling resolves to the same native slider-default output
cell as the missing-both spelling for this fixture.

The spelling is ubiquitous in the surveyed genuine corpus: both fields are
strict integer zero in all 24 selected records and all 59 historical records
across 24 scanner-FFF files.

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
PYTHONDONTWRITEBYTECODE=1 python3 -B research/evidence/c519_contrast_zero_brightness_zero_v1/verify.py
```
