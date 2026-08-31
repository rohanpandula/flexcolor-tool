# Selected-C519 B4C3 large-geometry schedule

These conclusions compare preserved native TIFF oracles with local Python
replay. The 1024×1248, 1024×1250, 1024×2510, and 2048×2510 oracles were
produced under the isolated Wine reference; Wine is not part of the Python
runtime.

## Static schedule

- The outer vertical splitter is at `0x701D5418..0x701D55EA`.
  - For active height `H > 250`, its candidate worker count is
    `floor(H / 250) + 1` (`0x701D544C..0x701D5465`), capped by the available
    worker count (`0x701D546E..0x701D547F`). The captured host cap is eight.
  - `q = floor(H / n)` is computed at `0x701D54A5..0x701D54AF`.
  - The halo helper called at `0x701D549D` returns
    `2 * max(graph radii) + 2`. It is 20 for this controlled B4C3 graph.
  - The top request is `[0, q + 20)`. Worker `k` starts at `k*q - 20`;
    non-last requests stop at `(k+1)*q + 20`, and the last stops at `H`.
- The stitcher is at `0x701D5E09..0x701D6163`.
  - The top worker owns `[0, q)`.
  - Later workers discard the top halo and, except for the last worker, the
    bottom halo. Their owners are `[k*q, (k+1)*q)`; the last owns the remainder.
- The correction callback scheduler is at `0x70339B22..0x70339BFB`.
  Callback height is `floor((request_height + 24) / 25)`; its final call is
  shortened.
- The horizontal splitter is at `0x702EDE60`.
  - The logical step is `2 * (256 - 16) = 480` (`0x702EE2C1..0x702EE2F0`).
  - Input width is clamped to 512 and forced even before the CGradient call at
    `0x702EE697`.
  - A 98-pixel logical tail is internally rounded to 104, then its six excess
    output pixels are discarded by the stitcher.

## Exact comparisons

| Active size | Logical horizontal tiles `(start,input,owned)` | Result |
|---|---|---|
| 1024×1026 | `(0,512,480)`, `(480,512,480)`, `(960,96,64)` | 0/3,151,872 |
| 1024×1248 | `(0,512,480)`, `(480,512,480)`, `(960,96,64)` | 0/3,833,856 |
| 1024×1250 | `(0,512,480)`, `(480,512,480)`, `(960,96,64)` | 0/3,840,000 |
| 1024×2510 | `(0,512,480)`, `(480,512,480)`, `(960,96,64)` | 0/7,710,720 |
| 1026×1024 | `(0,512,480)`, `(480,512,480)`, `(960,98,66)` | 0/3,151,872 |
| 1026×1026 | `(0,512,480)`, `(480,512,480)`, `(960,98,66)` | 0/3,158,028 |
| 1472×1472 | `(0,512,480)`, `(480,512,480)`, `(960,512,480)`, `(1440,64,32)` | 0/6,500,352 |
| 2048×2510 | `(0,512,480)`, `(480,512,480)`, `(960,512,480)`, `(1440,512,480)`, `(1920,160,128)` | 0/15,421,440 |

For `H=1024`, `n=5` and `q=204`. For `H=1026`, `n=5` and `q=205`.
For `H=1248`, `n=5` and `q=249`; for `H=1250`, the formula crosses to
`n=6` and `q=208`.
For `H=1472`, `n=6` and `q=245`.
For `H=2510`, the uncapped count would be 11, but native uses its eight-worker
cap and `q=313`. The eight process intervals start at rows 0, 292, 604, 916,
1232, 1544, 1856, and 2168: each request origin is aligned down to four rows.

The 1026-wide top request uses nine-row correction calls. A 66×9 call has
594 pixels, leaving two scalar pixels after its SIMD groups of four. Whole
correction consequently differs from native once, at `(y=62, x=1024, R)`:
18 instead of 17. Preserving the top ownership and nine-row call boundaries
removes that difference. Later requests use ten-row calls, whose 660 pixels
are divisible by four. Widths 1024 and 1472 are themselves divisible by four,
so their callback partitions cannot change SIMD/scalar membership.

Native decoded RGB8 SHA-256 values:

- 1024×1026: `6d8ebfceca0d263c337801e0623619d473988fb81652781b427c84ffcf6c7b64`
- 1024×1248: `837bc6e9c644262895b2cd1384b2c3f8e3d25552f199428771889d4abc9508ea`
- 1024×1250: `b110ac394c66d89c8f697b887adf8371cf4ec46c24810756b63a786d328d8b8c`
- 1024×2510: `54e2552b4d839cdf05df9b0f6a7c5a6ee76a83b90ae5fa799f92b51151fe5915`
- 1026×1024: `15e92ed573e9359bfe96d88b52bfa6b2cb99f02111b19a0c278d237291c209d2`
- 1026×1026: `0e8bb830a5e1b6ecd9b3ebedcbb9c8b058b06815261af84594084c0985b57d44`
- 1472×1472: `1181a4f1e4d25857428e4865547e26f6f5617b55b6e1780b03bfbd03aa9b9de7`
- 2048×2510: `277f0feff50464159c9abdb323d0b1b7cf8299d6ab47fa3824bd285a197ea629`

The 2048×2510 chart combines the eight-worker vertical cap with a fifth
horizontal tile. Four 512-pixel requests own 480 columns each; the final
160-pixel request owns columns 1920:2048. All eight pre-repair descriptors,
forty raw-RGB tiles, forty corrected-X5 tiles, four seam neighborhoods, and
the 128-column tail match native exactly. The source FFF, native TIFF,
stitched X5 RGB14, and decoded RGB8 SHA-256 values are respectively
`b13917ac68597db6737ae1afb67937d66234f92433fe3e6938d1bb57c241801f`,
`e0206ae8366e4aebf396aaa978f223c047b721d01b7ac2fa52373e3b47c9efc4`,
`cb1e832e6d1dc2edc68cb7836bc3732f43823dda9e1a8f1b9379f9131caa0a7c`,
and `277f0feff50464159c9abdb323d0b1b7cf8299d6ab47fa3824bd285a197ea629`;
the final comparison is 0/15,421,440 components.

The renderer remains fail-closed outside the individually proven geometry and
selected-C519 cells. In particular, an arbitrary odd or non-four-aligned width
cannot reuse only the 1026-wide first-owner shortcut: every callback partition
must first be proven equivalent or replayed.
