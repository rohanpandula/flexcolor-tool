# C519 `NoiseFilterBias=0` evidence

This bundle preserves the 2026-08-31 two-session native differential for the
plain 40x24 X5/949 cell with selected C519 `ApplyDust=true` and strict integer
`NoiseFilterBias=0`.

The unhooked reference and memory-only-hook sessions both completed once. All
four START/END records are present, and the two 6,316-byte RGB16 TIFFs are
byte-identical with SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`.
The dedicated helper read exactly 256 bytes from FlexColor.dll RVA
`0x00aec800` with query/read-only process rights. The captured `NFB3` record
has flags `0x04` and counts `accessor=0, gate=1, vcall_pre=0, vcall_post=0`.
At the gate, request `+0x94` is `1`, signed request `+0xB0` is `0`, the global
word is `0`, and the caller word is `0`. This identifies the
`request+0x94 == 1` alternate arm and proves that this exact cell never enters
the probed CRGB noise-reduction VCALL.

The original campaign verifier exited 98 after both successful native
sessions because it required an LF terminator while the Windows helper emitted
CRLF, then lacked the observed gate-only `0x04` state. The original scripts,
preflight, logs, and exact CRLF record are retained here. The bundle verifier
classifies only the preserved bytes; no Wine rerun is needed.

V2 independently produced the same reference and hook TIFF hash for this
source but could not preserve its target-side file capture. V3 replaces that
capture with the read-only external helper. Together they support admitting
only this exact C519 spelling on the existing plain 40x24 baseline. Positive
or negative bias, other dust combinations, active noise VCALLs, and other
geometries remain unsupported.

Verify offline with:

```sh
python3 research/evidence/c519_noise_filter_bias_zero_v3/verify.py
```

