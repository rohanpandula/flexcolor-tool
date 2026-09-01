# Selected-C519 default-field evidence

This bundle preserves the successful eleven-cell FlexColor 4.8.9 campaign
for the 40x24 B4C3 path. Each source was rendered in three serialized cold
sessions: the reference hook, a transparent three-stage RGB-chain plus
selected-state hook, and the complete 3x16,384 serializer-LUT hook. All 33
sessions completed once, without retries, and all three native TIFFs were
byte-identical within each cell.

The selected-settings hook captured only 15 deterministic bytes
(`CDF1/v1/<4sBBBII`): `EnhancedShadow`, `SoftProof`, `VignetteAmount`, and
`Mode`. It contains no pointer, neighboring word, or padding byte.

In this controlled cell:

- missing fields, explicit `EnhancedShadow=false`, explicit
  `SoftProof=false`, explicit `VignetteAmount=100`, and the combined explicit
  defaults all converge to the same selected state and output;
- `EnhancedShadow=true` is active after the common RGB chain: it changes
  48,062 of 49,152 serializer-LUT values, 1,828 of 2,880 native RGB16
  components, and 803 of 2,880 decoded RGB8 components (maximum RGB8 delta
  17); its captured LUT replay is still exact at 0/2,880;
- `SoftProof=true` changes the stored selected state but is an output no-op in
  both the Mode-1 cell and its isolated Mode-0 control;
- `VignetteAmount` values 0, 100, and 200 change the stored selected state but
  are output no-ops under this fixture's inactive lens-correction gate.

These are captured-cell facts, not permission to generalize active branches
or remove fail-closed guards. In particular, the Vignette result does not
describe a cell where its lens-correction consumer is enabled.

The eleven exact sources are losslessly deduplicated as one complete baseline
FFF plus ten complete 400,000-byte C519 allocation replacements. Eleven state
records collapse to seven blobs, eleven RGB chains to one blob, and eleven LUT
sets to two blobs. Native evidence is retained as two little-endian RGB16
rasters and one RGB8 raster; redundant TIFF containers are omitted while their
exact hashes remain pinned in the original verification manifest.

`campaign-manifest.json.gz`, `source-manifest.json.gz`, `preflight.json.gz`,
`verification.json.gz`, and `body.log.gz` preserve the successful campaign
records byte-for-byte. `cleanup-report.txt` and `restore.log.gz` prove that the
successful wrapper ended with the exact live and prehook DLL SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`,
the prefix closed, every staged artifact absent, and the lock absent.

Two earlier attempts are deliberately excluded from the evidence population:

1. `aborted-preflight-20260831-162331` stopped at the frozen-verifier hash gate
   (`body_status=12`) before any native session started.
2. `aborted-mode0-bitdepth-20260831` was interrupted at the first Mode-0
   session (`body_status=130`, 28 sessions started) after the Mode-0 boundary
   was identified as RGB8. Its partial files were superseded by the corrected
   33-session run.

Both aborted wrappers reported successful pristine cleanup, but none of their
partial captures is used here. Their cleanup-report hashes and disposition are
recorded in `session.json`.

Verify with Python's standard library only:

```sh
python3 research/evidence/c519_default_fields_v1/verify.py
```

The verifier neither uses Wine nor reads the historical temporary campaign.
