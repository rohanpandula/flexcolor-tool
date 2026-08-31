# C519 ColorNoiseRadius=10 full-state evidence

This bundle preserves one successful FlexColor 4.8.9 PE32/x86 oracle session
for the active B4C3 SSE2 color-noise route. It captures the complete 88x512
working state immediately before and after H1, immediately after H2, and all
four call-boundary records. The final TIFF and three-stage RGB chain matched
their existing native references byte-for-byte.

The three snapshots are compressed with `gzip -n -9`. Their gzip headers have
zero modification time and no source filename. `manifest.json` pins both the
stored gzip bytes and the original uncompressed bytes.

CNF1 offsets `0x10` and `0x14` are runtime EBP/EDI object addresses, so neither
their values nor a full-file CNF1 hash is an invariant in this bundle. The
native writer contract proves their provenance. The remaining 32 bytes produce
the pinned pointer-masked SHA-256
`1d372ae7055282d075c4afaf1dfe516775a728767ede67d8ff796c4429e40b8e`.

Verify everything offline with:

```sh
python3 research/evidence/c519_color_noise_radius_v3/verify.py
```

`verify.py` uses only the Python standard library. Its `load_capture()` entry
point returns parsed snapshots and call records for a production replay test.
Each snapshot exposes `blocks` keyed by native object field (`0x70`, `0xf8`,
`0x100`, `0x104`, `0x108`, `0x10c`, `0x11c`, `0x120`). Consumers should decode
`0x70` as little-endian uint16 and the other blocks as little-endian float32,
with shape `(88, 512)`.

This is reference evidence only. Wine/FlexColor is not used by the verifier or
by production code.
