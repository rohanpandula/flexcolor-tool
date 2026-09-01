# C519 strict EndPoints [1,1] evidence

This bundle preserves the two-session FlexColor 4.8.9 oracle campaign for one
selected-C519 spelling boundary on the plain 40x24 B4C3 fixture.

The reference omits `EndPoints`. The candidate adds only a plist array
containing two strict integers, `EndPoints=[1,1]`. The native TIFF, decoded
RGB16/RGB8, and every component of all three transparent RGB-chain stages are
byte-identical to the reference. This proves that the genuine spelling resolves
to the native missing-field output for this exact fixture.

The spelling is ubiquitous in the surveyed genuine corpus: it occurs with the
same plist types and values in all 24 selected records and all 59 historical
records across 24 scanner FFFs.

The source is retained compactly as the complete reference FFF plus the
candidate's complete 400,000-byte C519 allocation. The verifier reconstructs
the candidate, proves that bytes outside C519 are unchanged, and verifies that
removing the one added plist key restores the complete reference document.

The frozen launcher and checksum ledger preserve the native protocol and hook
identity without including a FlexColor DLL. Both cold sessions, their ordered
no-retry attempt ledger, final outputs, preflight, verification report, and
cleanup proof are retained. Every gzip member uses compression level 9 and
`mtime=0`.

Offline verification uses only Python's standard library and never runs Wine:

```sh
python3 -I -S -B research/evidence/c519_endpoints_one_v1/verify.py
```

This evidence does not generalize other endpoint vectors, C519 combinations,
or geometries.
