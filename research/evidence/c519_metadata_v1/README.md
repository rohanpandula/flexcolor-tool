# Selected-C519 metadata evidence

This bundle preserves a controlled eleven-cell FlexColor 4.8.9 campaign for
the 40x24 B4C3 path. It isolates the selected top-level C519
`streamableVersion` and `ColorModel` keys in both `Mode=1` and the relevant
`Mode=0` controls.

The native selected-settings capture shows that missing and explicit
`streamableVersion` values 0, 10, 11, and 12 all converge to byte value 11 at
the render hook. Explicit strict-integer `ColorModel` values load exactly as
0 or 1. All eleven cells produced the same three-stage RGB chain, the same
complete channel-specific 3x16,384 serializer LUTs, the same decoded RGB8,
and exact 0/2,880 full-LUT replay. All nine controlled cross-cell comparisons
were zero at the TIFF file, native pixels, decoded RGB8, every RGB-chain stage,
and all 49,152 LUT entries.

That equality does **not** admit `ColorModel=1`: static analysis found a
material CRawColorCorrection consumer branch outside this captured cell.
Alternate streamable versions likewise remain fail-closed. The only intended
admission candidate from this evidence is the genuine strict-integer pair
`streamableVersion=11`, `ColorModel=0`.

Sources are losslessly deduplicated as one complete baseline FFF plus ten C519
replacements. Eleven logical state captures collapse to four distinct 40-byte
`MTD1` blobs. The eleven chains, eleven LUT sets, and eleven decoded RGB8
outputs each collapse to one stored blob. No TIFF container is retained: the
native/decoded 40x24 RGB8 raster is stored directly and is reproduced exactly
from the captured serializer input and full LUTs.

`source-manifest.json`, `capture-manifest.json`, and `verification.json` are
the original campaign manifests, preserved byte-for-byte. Their absolute
temporary paths are historical provenance, not verifier dependencies. The
capture manifest pins every accepted attempt plus excluded logs, hooks, DLLs,
and cleanup artifacts by hash; those bulky or unsafe files are intentionally
not embedded here. `session.json` maps all 33 accepted logical runs to the
deduplicated evidence and records the exclusion and restore policy.

The campaign wrapper ended with status 80 only because its frozen provisional
offline assertion expected a missing streamable field to retain constructor
zero. All 33 native sessions had already completed at attempt 1; the native
capture showed selected byte 11. The corrected verifier passed. Cleanup and an
independent final restore both pinned the pristine live/prehook DLL SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`,
with the isolated prefix closed, lock absent, and staged artifacts absent.

Verify with Python's standard library only:

```sh
python3 research/evidence/c519_metadata_v1/verify.py
```

Wine and FlexColor are not used by the verifier or production code.
