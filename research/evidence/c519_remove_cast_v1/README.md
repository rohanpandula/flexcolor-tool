# Selected-C519 RemoveCast stored-histogram evidence

This bundle preserves a controlled five-cell FlexColor 4.8.9 campaign for the
40x24 B4C3 stored-histogram replay path. The cells cover missing
`RemoveCastShadow`/`RemoveCastHighlight` keys plus all four strict-boolean
combinations.

All five sources produced the same native RGB16 pixels, the same three captured
RGB stages, and the same complete channel-specific 3x16,384 serializer LUTs.
The reference, chain, and LUT hooks produced byte-identical TIFFs for every
cell. Therefore these flags are inert for this exact stored-histogram replay
cell. The automatic shadow/highlight endpoint branch was not exercised and is
explicitly not classified by this evidence.

The oracle wrapper recorded body status 61 only because its original verifier
pinned an older whole-file TIFF before current Make/Model/Exif metadata was
added. All 15 native captures had already succeeded on their first attempts;
the corrected metadata-aware verification is pinned here and proves identical
pixels, stages, LUTs, and 0/2,880 serializer-tail replay. Cleanup independently
restored both DLL copies, closed the exact prefix, removed staged artifacts, and
released the oracle lock.

The sources are losslessly deduplicated as one complete baseline FFF plus four
C519 allocation replacements. The 15 identical TIFFs, five identical chains,
and five identical LUT sets are represented by one canonical blob each, while
`session.json` pins every logical capture, source, run-log, hook, script, and
cleanup hash.

Verify the complete bundle using only Python's standard library:

```sh
python3 research/evidence/c519_remove_cast_v1/verify.py
```

Wine/FlexColor is not used by the verifier or production code.
