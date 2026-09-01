# Selected C519 ColorNoiseRadius=2 evidence

This bundle preserves two ordered FlexColor 4.8.9 oracle campaigns for the
plain 40x24 B4C3 fixture. The first classified the selected C519
`ColorNoiseRadius=2` cell. The second captured the CGradient radius route and
all relevant native state immediately before H1, after H1, and after H2.

The reference omits both `ColorNoiseRadius` and `ApplyCNFilter`. The candidate
adds only the strict integer `ColorNoiseRadius=2`; the filter gate remains
absent and therefore uses FlexColor's captured missing-key default of true.
Both campaigns ran exactly two cold sessions, reference first and candidate
second, with no retry. Their TIFF and three-stage RGB-chain outputs agree
byte-for-byte across campaigns.

The full-state capture proves route `[+0x2c,+0x30,+0x34] = [0,2,2]`, one H1
call followed by one H2 call, x87 control word `0x027f`, MXCSR `0x1fa0`, and
exact agreement with the independent pre-native per-plane prediction. CNF1
records preserve the native bytes; only their two process-specific object
pointers are masked when evaluating the selected settings semantics.

No FlexColor DLL is included. The frozen checksum ledgers retain the hashes
of the exact native hooks and scripts used. Large sources and snapshots use
deterministic gzip (`mtime=0`). `radius2.c519.gz` is the candidate's complete
400,000-byte C519 allocation; `verify.py` reconstructs the source from the
preserved reference and proves that bytes outside C519 are identical.

Offline verification requires only Python's standard library and no Wine:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B research/evidence/c519_color_noise_radius2_v1/verify.py
```

`verify.py` also exposes `load_capture()`. It validates the entire bundle and
returns the decompressed snapshots, including each plane block keyed by its
integer CGradient object-field offset, for exact replay regression tests.
