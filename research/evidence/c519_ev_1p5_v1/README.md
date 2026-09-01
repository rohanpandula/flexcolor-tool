# Selected-C519 EV=1.5 exact evidence

This bundle preserves the frozen prediction and both native launch campaigns
for the selected `EV=1.5` C519 cell on the plain 40x24 B4C3 fixture.

The source differential is exactly one added strict plist real, `EV=1.5`, in
the selected `ImageCorrection` record. Bytes outside the fixed C519 allocation
are unchanged. Before any native execution, the predicted operation was frozen
as:

```text
clip((uint32(sample) * 6144) >> 12, 1, 65535)
```

It is applied to the post-repair/AP descriptor immediately before CGradient
demosaic.

The first launcher campaign is retained as discarded evidence. It staged
`C:\ev1p5-oracle.fff`, but the already-built transparent hook contains exactly
one `C:\ct-general.fff` source string. Its single reference attempt timed out
without a worker, output, RGB chain, or downstream pipeline state. Cleanup
still restored both DLL copies to the pristine hash, closed the exact prefix,
removed the staged paths, and released the lock.

The corrected launcher staged the hook's exact path and ran two serialized
cold sessions in the required order: reference, then EV=1.5. Both runner
statuses were zero. The reference reproduced its known native TIFF and chain.
The EV=1.5 native capture matched the immutable pre-native prediction with:

- 0/8,640 different chain components;
- 0/2,880 different decoded native RGB16 components;
- 0/2,880 different corrected-X5 RGB14 components;
- 0/2,880 different RGB8 components.

The hook DLL is deliberately not embedded. `session.json` and the two frozen
checksum ledgers pin its SHA-256, size, embedded source path, occurrence count,
and byte offset. The full baseline is stored once; the candidate is losslessly
represented by its 400,000-byte C519 replacement. Gzip members use level 9,
zero timestamps, and no original filenames.

Verify everything with Python's standard library only:

```sh
python3 research/evidence/c519_ev_1p5_v1/verify.py
```

The verifier does not use Wine, FlexColor, NumPy, tifffile, or production code.
