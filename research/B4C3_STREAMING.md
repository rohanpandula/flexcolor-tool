# Exact bounded-memory B4C3 replay

The nine admitted large B4C3 cells can be rendered a vertical owner band at a
time without changing their pixels. This is a local replay result; it does not
admit a new scanner geometry or replace the native-oracle requirement.

## Schedule

For each frozen native vertical request, the streaming replay:

1. rounds the processing start down and stop up to even active rows;
2. rebuilds and AP-filters that full-width descriptor, preserving Bayer phase
   and AP's left-to-right row state;
3. runs the proven horizontal CGradient windows at x=0,480,... with inputs
   clamped to 512 columns and 32-column overlap ownership;
4. selects the original, unrounded native request from the RGB16 result;
5. applies `CRawColorCorrection` with
   `ceil(native_request_height / 25)` rows per callback; and
6. emits only the request's owned rows.

The extra phase row is essential. Rebuilding odd-start 1026-high requests as
if their local row zero had the global Bayer phase changed about 20,000 samples
inside each owner input. Outward even alignment reduced that comparison to
zero while correction continued to see the exact native request.

## Local equivalence evidence

All RGB8 hashes below equal the preserved FlexColor 4.8.9 oracle and the
existing full-height Python renderer. The corrected-X5 hashes are over native
endian `uint16` RGB14 codes in row-major order.

| Active size | Corrected-X5 RGB14 SHA-256 | RGB8 SHA-256 | Seconds | Peak RSS |
| --- | --- | --- | ---: | ---: |
| 1024x1024 | `df28f1854d1ffefa3146fdc5232f3f8be42707b8adb3ae01ac0df63634a59ddf` | `68c2161ca55a23ac1fac27490a1e20929073ec251b2ed1b0a7d383c58d1abe27` | 148.764 | 107.953 MiB |
| 1024x1026 | `7b546a226eaef09011972f51504f0745810392a0644ba883ed275edb34fe53ab` | `6d8ebfceca0d263c337801e0623619d473988fb81652781b427c84ffcf6c7b64` | 151.278 | 110.562 MiB |
| 1024x1248 | `6261e930acfe0452be0d0f61aec41b25c2287362cf9ed0037295783c9813c996` | `837bc6e9c644262895b2cd1384b2c3f8e3d25552f199428771889d4abc9508ea` | — | — |
| 1024x1250 | `27a913cf2324faeef8e4510fbde0fe9e7e8d3d4b4581324e08b13df49141d728` | `b110ac394c66d89c8f697b887adf8371cf4ec46c24810756b63a786d328d8b8c` | — | — |
| 1024x2510 | `8b98d170311811fc4f7c3bed9cc1219c6dd868016e6ab01db529ecb411c1d4ad` | `54e2552b4d839cdf05df9b0f6a7c5a6ee76a83b90ae5fa799f92b51151fe5915` | — | — |
| 1026x1024 | `8c88b95f192a44f77eb4d8b2c03b418164e52789651e6fd8163c08805a7d8909` | `15e92ed573e9359bfe96d88b52bfa6b2cb99f02111b19a0c278d237291c209d2` | 148.705 | 153.031 MiB |
| 1026x1026 | `6c42d7e45d13cbd69fe982cb47a2090b047e4345e75cb7e67a5c0efe3382bbf0` | `0e8bb830a5e1b6ecd9b3ebedcbb9c8b058b06815261af84594084c0985b57d44` | 151.753 | 108.016 MiB |
| 1472x1472 | `757d0361a000de84477d53f44d8184c3cf21bd81571cd6ed3ec31da861acbe7b` | `1181a4f1e4d25857428e4865547e26f6f5617b55b6e1780b03bfbd03aa9b9de7` | 297.691 | 146.250 MiB |
| 2048x2510 | `cb1e832e6d1dc2edc68cb7836bc3732f43823dda9e1a8f1b9379f9131caa0a7c` | `277f0feff50464159c9abdb323d0b1b7cf8299d6ab47fa3824bd285a197ea629` | — | — |

The worker-count threshold is independently native-proven on two more
1024-wide charts. At height 1248, five workers own
`249,249,249,249,252` rows; at height 1250, six own
`208,208,208,208,208,210`. Their big-endian corrected-X5 hashes are
`6261e930acfe0452be0d0f61aec41b25c2287362cf9ed0037295783c9813c996`
and `27a913cf2324faeef8e4510fbde0fe9e7e8d3d4b4581324e08b13df49141d728`;
their RGB8 hashes are `837bc6e9c644262895b2cd1384b2c3f8e3d25552f199428771889d4abc9508ea`
and `b110ac394c66d89c8f697b887adf8371cf4ec46c24810756b63a786d328d8b8c`.
Both native comparisons have zero differing components.

The 2048x2510 campaign combines the same eight-band height schedule with five
horizontal tiles. Four 512-column requests own 480 columns apiece and a final
160-column request owns the remaining 128. All captured request buffers, four
seams, the tail, stitched X5, and final RGB8 output compare at zero; a separate
fresh-process timing was not recorded for the table above.

Saved full-plane pre-correction RGB16 baselines were available for 1024x1026,
1026x1026, and 1472x1472. Their band-concatenated RGB16 comparisons were zero
difference, and their corrected-X5 hashes above also match. The other two X5
hashes freeze the band result; their final RGB8 results independently match the
native oracle. No extra full-height demosaic was run solely to manufacture an
X5 baseline.

The runs overlapped in separate processes, so the elapsed values are
conservative rather than a single-process benchmark. For comparison, the old
1024x1024 full-height path took 119.410 seconds and peaked at 385,826,816 bytes
(about 368 MiB). Its `descriptor.tolist()` also scales to several gigabytes at
a 94-megapixel scanner frame. The band path recomputes overlaps and is roughly
25 percent slower on the 1024 cells, but its working set no longer scales with
image height.

The parser now exposes an out-of-line B4C3 allocation as a read-only,
big-endian file-backed array, and descriptor rebuilding keeps that byte-order
view instead of coercing the complete plane to native endian. On the
4,380,800-byte 1472x1472 test allocation, fresh-process peak-RSS growth fell
from 8,781,824 bytes for the former eager conversion to 573,440 bytes for the
file-backed parse. The complete frozen renderer matrix remains unchanged.

## Production boundary and remaining gate

`flexcolor.scanner_mosaic_stream` exposes ordered corrected-X5 and RGB8 band
iterators plus atomic, fixed-strip TIFF writers. It deliberately recognizes
only the nine sizes above and calls `scanner_render.validate_supported` before
selecting its stricter FilmCurve-2/Gamma-2.2/FilmType-1 boundary.

This solves the immediate height-dependent memory failure, but it does not yet
make a physical full-resolution B4C3 cell admissible. That still requires:

- a native capture of the effective worker cap/count and request rectangles at
  the physical height;
- zero-difference evidence for that genuine scanner-family cell and its tail
  width/correction grouping;
- optimization of the scalar-heavy selector/demosaic loops. At the measured
  throughput, a 7912x11918 B4C3 render would still take on the order of hours.
