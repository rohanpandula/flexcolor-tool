# C519 radius-zero plus explicit-true evidence

This bundle preserves the two-session FlexColor 4.8.9 oracle campaign for one
selected-C519 spelling boundary on the plain 40x24 B4C3 fixture.

The reference omits both `ColorNoiseRadius` and `ApplyCNFilter`. The candidate
adds only strict integer `ColorNoiseRadius=0` and strict Boolean
`ApplyCNFilter=true`. The native TIFF, decoded RGB16/RGB8, and every component
of all three transparent RGB-chain stages are byte-identical to the reference.
This proves that explicit zero/true belongs to the same exact output cell as
the missing-both and radius-zero/missing-gate spellings for this fixture.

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
PYTHONDONTWRITEBYTECODE=1 python3 -B research/evidence/c519_color_noise_zero_true_v1/verify.py
```
