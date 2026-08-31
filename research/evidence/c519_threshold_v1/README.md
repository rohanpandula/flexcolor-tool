# Selected-C519 Threshold Mode-1 evidence

This bundle preserves a controlled four-cell FlexColor 4.8.9 campaign for the
40x24 B4C3 path with selected `Mode=1`. The cells contain a missing `Threshold`
key and strict plist integers 0, 128, and 65535.

The native loader stored missing as 0 and preserved all three explicit values
exactly. Four distinct raw `THR1` blobs retain that evidence. Despite those
different settings states, all twelve accepted reference/state-chain/LUT runs
produced one byte-identical native TIFF, one identical three-stage RGB chain,
one identical complete 3x16,384 serializer-LUT set, and exact 0/2,880 tail
replay. The hooks were transparent.

This proves only the captured Mode-1 cell. The Mode-3 threshold/auto-endpoint
branch remains unclassified. For compatibility admission, only explicit strict
integer `Threshold=128` is intended; missing, 0, 65535, and arbitrary values
remain fail-closed even though the observed Mode-1 outputs were identical.

One cold-boot attempt in the accepted campaign produced neither worker nor
output and was discarded before attempt 2 succeeded. Two earlier campaign
launches were also rejected without accepting evidence; their artifact hashes,
reasons, and successful cleanup proofs are pinned in `session.json`.

The wrapper body status 80 was an offline assertion failure after all 12 native
capture classes completed: the superseded pre-capture verifier expected a
missing key to leave constructor default 128, while the captured native getter
actually stored 0. The corrected offline verification is pinned and passes.
Cleanup restored both DLL copies to the pristine SHA-256, closed the isolated
prefix, removed all staged artifacts including Threshold state, and released
the oracle lock.

Sources are losslessly deduplicated as one complete baseline FFF plus three
C519 replacements. Identical native TIFF, chain, and LUT blobs are stored once;
the four distinct 40-byte THR1 state blobs are retained separately. Session
metadata pins all accepted logical runs, accepted/discarded attempt logs,
hooks, scripts, corrected verification, and cleanup evidence without embedding
machine-specific raw logs.

Verify using only Python's standard library:

```sh
python3 research/evidence/c519_threshold_v1/verify.py
```

Wine/FlexColor is not used by the verifier or production code.
