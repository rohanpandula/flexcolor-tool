# C519 settings boundary

September 21 audit: Gamma 0 and omitted Gamma admission described below is
**revoked**. Native's unchecked child-table access depends on memory outside
the allocation (`evidence/gamma_zero_memory.json`). The historical captures
remain evidence of those sessions only. Direct-RGB color and positive USM
tables are now generated from recovered constructors, and historical
FilmCurve 1/3 sources have narrow exact admission. See
[the current ledger](REVERSE_ENGINEERING_STATUS.md) for the superseding status.

Constructor update (2026-09-16): FilmCurve 2/4 raw correction, the Portra
master-Gradations tail, the FilmType-2 monochrome tail, and EnhancedShadow
now regenerate their complete native tables exactly. The older capture
descriptions below remain provenance; those runtime paths no longer decode
captured output LUTs. See [color inversion recovery](COLOR_INVERSION_RECOVERY.md)
for composition, verification, and remaining limitations. Admission is unchanged.

The scanner-FFF render path has three distinct inputs:

- B4C3 supplies the raw scanner pixels.
- B4C7 supplies active geometry.
- The selected C519 `ImageSetting -> ImageCorrection` record controls the
  setting-specific color-correction and serializer-tail lookup tables.

Genuine direct-RGB scanner FFFs take a separate path. The first admitted file
is the 1859x1400, 2000 PPI Superia base frame from scanner `FX04096013`, source
SHA-256 `8963af3399320524acf9e49db330b3d652d8f3c96babbb6e51699b0217a6922d`.
Its IFD0 RGB16 words enter a captured three-channel 16,384-entry table directly;
that table has SHA-256
`24bc416c50a954398bc41db178ea8f61e67e38a8e2d39d97857098eb44a71599`.
With only `ApplyUSM` changed to false, this mapping matches native at
0/7,807,800 RGB8 components.

The original `ApplyUSM=true` cell is exact too. FlexColor computes luma and a
separable blur in the 14-bit post-table domain:

```text
Y = (298*R + 587*G + 114*B) // 1000
kernel = [3678, 10000, 3678], sum = 17356
H = Y - vertical_floor(horizontal_floor(Y))
delta = trunc_toward_zero(H * reversed_tone_lut[Y] / 100)
RGB' = clamp14(RGB + delta)
```

Both axes replicate the image edge and floor after their own pass. The exact
16,384-entry signed tone table has SHA-256
`54ce96e113f1483bbf53a4df544034f5bb57aa68a1eb5d6654df9ed57c5f6e9e`.
`USMDarkLimit=10` supplies its 640-code pivot; `USMNoiseLimit=0` leaves the
gate fully open. The pure-Python streamed replay matches the unchanged native
TIFF at 0/7,807,800 components, maximum delta zero; its decoded RGB8 SHA-256 is
`78eb01ea24a7d439d4013a40172d23e88278707e29db253813fbeac6b98e07fc`.
Unlisted USM fields, dimensions, and acquisition cells remain rejected.

One controlled base-frame variant changes only `LensCorrection` from 7 to
integer 0. Its source SHA-256 is
`cb1ded71a447dcb52e8f7736e4e89df688306c462556288c68a008e3b42b5ba4`,
selected-correction fingerprint is
`f5aed345dc43c22def0f33c09a0fdbe4a665aa3bb993c8a921b11d9da5c251a4`,
and outside-C519 SHA-256 remains
`e1ba4147cea186d273f7bb6254fec8fb32a450579d137d55acce4175b8d2094a`.
Its native TIFF and Python output differ in 0/7,807,800 decoded RGB8
components, maximum delta zero, with shared pixel SHA-256
`78eb01ea24a7d439d4013a40172d23e88278707e29db253813fbeac6b98e07fc`.
The direct adapter admits that complete fingerprint only at the original
1859x1400, 2000-PPI, holder-59 acquisition. No other LensCorrection value,
geometry, or record is inferred from this cell.

Four further controlled variants change exactly one strict Boolean gate from
true to false. All preserve the outside-C519 SHA-256 above and independently
produce the original native pixel SHA-256 with 0/7,807,800 differing RGB8
components, maximum delta zero:

| key set false | source SHA-256 | selected-correction fingerprint |
|---|---|---|
| `ApplyCNFilter` | `e27fc2364ce9dc8556c06e152abf6ff288e5e7b1f5227b2239bfa7e8a401cdbb` | `bbed2e5796333d113a15e2e422500fd4b32b272111eaf3e17186ca4261fd4b22` |
| `ApplyCC` | `37168b5c47f7b0d7bedf737bd2ca63ea89668ae2d44c455b374f72c5034fac80` | `5a403df50a795ffc0bef575d2f8f8c7606cdf84facf3b3accb97b719cce09f97` |
| `ApplySliders` | `2e6c670f28e05def080a756f2e40b3bf0e5b0963d6ea2c09703a42569c5baf23` | `e671aa7e6242ceee439888b47b92ddb73412ab600038ed0f9cc1e8ab8ee73305` |
| `ApplyCurves` | `c382b5d36d44304caad5dc508227d40a8f9d528b9ef16aeb4798c3140cbc1310` | `70fd7593e0c3925ca0149f0184a3c262b64372fda4bb5fa3575c841750d1a808` |

These are whole-record admissions, not claims that the gates are generally
inactive. `ApplyHistogram=false` does select a different table: replay with the
original captured table differs in 6,641,225/7,807,800 components, maximum
delta 44. The selected table is the already native-proven plain Gamma-2.0 C519
table, generated in the shared color engine with SHA-256
`ef4730daa2c9354b5651d94e30a58e849925d14a86d98a44996f0b83d1c67532`.
Using that table makes both preserved Histogram-off records exact:

| ApplyUSM | source SHA-256 | selected-correction fingerprint | native RGB8 SHA-256 |
|---|---|---|---|
| true | `96848d1545cef7bfe4d46db0cd98a5f9f1e8630117261f31d03c92e06c59c8a5` | `533352cb9bcdf6bbcf6bfd6fd7c3fb01bf12e093fea300f6c31c9d19a90768d1` | `0ec851d6951240cc9ec9e9528b10ccb50a45e8fa7d593c3a62c57532a6e992f3` |
| false | `24ed74e7467add6a45ed112d205ece8074be429c171ad4c4a173373accc53b8d` | `a1da0312fabd9bd64c120f9514c130438e6318df6580d16590ef987f4d20110e` | `fe72f29543d0b960a1650d7e1bb82b6e70838c1959f93487b84ef19a36cb1011` |

Each Python/native comparison is 0/7,807,800, maximum delta zero. Admission is
again limited to the two complete base-record fingerprints and does not extend
Histogram-off support to unverified direct-RGB settings or acquisitions.

## Legacy 3.9.3 Mac direct-RGB cell

The public `color_negative.fff` provides an independent older scanner family:
FlexColor `3.9.3 Mac`, scanner `FX02111002`, 4877x4916 at 2198 PPI in holder
101. Its source SHA-256 is
`e15fbef9a35c8647860ef0fdbfb63a7cca27669cfd3377e397d32ddc99f7a976`;
the exact selected `ImageCorrection` fingerprint is
`a3a5a2206a7e6dce40ffd72a655434c5303a752aa8d28ba8c87cd7274efd1a22`.
The IFD0 payload is big-endian chunky RGB16 with all low two bits zero, so its
scanner codes are `word >> 2`.

A fixture-guarded tap at the normal pre-USM call captured the three complete
16,384-entry RGB14 tables. The combined payload SHA-256 is
`f0e501cfbd89cf96816070a1042152948f5d96db4202190d0df8030ac37791ca`;
the R/G/B table hashes are respectively
`7fd99453f249524a6ae819b3c1719c3f430158137a6a65cf98801063c0b04c0f`,
`6c25d3616d8148c87e8323f7fcfc72ab38f5e1454e8cf570ff060ebe032641c0`,
and `4005740cd4eaa20ba48657658a80ca6c6c1b7a3ffbd0bfa594bba8cebc2ffbc1`.
The exact pointwise boundary is:

```text
source RGB14 -> captured channel LUTs -> Saturation 15 -> Lightness 8
```

Streaming that pipeline in 64-row blocks reproduces the full captured pre-USM
buffer at 0/71,925,996 components, maximum difference zero. Both its RGB14
SHA-256 and the capture SHA-256 are
`8de4368f7d65616c05af10396be6b247de8a086db4958992b63a3eaff2263dd6`;
the downshifted RGB8 SHA-256 is
`8baac2041fe3e3a247d57639dda2964eb9645e478275d3c5bfdbdbe662c5b56b`.

This file reaches the optimized sharpen/blur path with a constant signed tone
table of -60. It uses the same two-pass `[3678, 10000, 3678] / 17356` blur,
replicated image edges, and truncation-toward-zero delta described above. The
full pure-Python replay including USM matches native RGB8 exactly; both have
pixel SHA-256
`c2fcdd746e460c7f384769643bfc9860c9d540131fae7d6a41a678aaf2bd673e`.
Admission remains limited to this exact acquisition, geometry, and correction
fingerprint. The oracle was used only to recover and verify immutable tables;
the runtime is pure Python.

### Public 3.5.1 Mode-5 B&W cell

The public `black&white.fff` is exact at 3356x5035, 3279 PPI, holder 138, on
scanner `FX02111002`. Its source SHA-256 is
`c1d8c860377587e538d9dc1ab73fa1bce0bf52bc5467f13dae12dbf491c1af39`;
the selected correction and description fingerprints are
`e2be9c48847d51fe57347b8c19c829b77bdce2c1d48fb68f8a6d221d36d414d6`
and
`84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11`.

Four isolated native sessions established the boundaries. Source RGB14 and
pre-LUT RGB14 are byte-identical, SHA-256
`913b1e09c0b03704816407c91c821827a2ace5dc269aade39d87cc93460b188e`.
Replacing every zero low pair with binary `10` changes 0/16,897,460 native
gray pixels, maximum difference zero. The three constructor-captured LUTs are
identical; their channel SHA-256 is
`33649f9777f739754f754e9aa322906b76b577495963a55d01f4210a65a21e44`
and their combined SHA-256 is
`d63d2f13f99728e13adcdb5d6ea71b32bba46338d6c4c3a2abc5aa4da471dfab`.
Production regenerates those words exactly. The recovered composition is
CGammaNeg → per-channel high/shadow normalization → identity Gamma 2.0 → the
four-point `Gradations` curve `(0,0),(93,124),(216,187),(255,255)` → the
per-channel Gray single-point curve, followed by the native one-sided rising-
slope limiter. The Gray output anchor is the truncating mean of the three RGB
Gray inputs. The generated Gradations LUT SHA-256 is
`e8c0b674e3b1bc6370b4119c68dbadacf3f01dfda1342727c02934e019d127cd`;
the constructor captures remain immutable oracle evidence.

The complete exact tail is:

```text
source word >> 2
-> generated Mode-5 channel LUT
-> native Lightness 13 curve
-> trunc((G * 0.7154 + R * 0.2125) + B * 0.0721)
-> Gray14 << 2 in the native TIFF
```

The generated Lightness-13 LUT SHA-256 is
`b21ab4ec8fa860e1e2082c671323f9d4d3ebbcc26a8201893b66639b292826b0`.
Sequential binary64 operations are required: an integer 2125/7154/721
shortcut differs by one at 38 fixture pixels. The computed pre-ICC Gray14 and
native final Gray14 share SHA-256
`16456c1ca92839355abb10c2a8d4a1a395139726d667a4414adf599965093afb`,
with 0/16,897,460 differences. Thus the Gray-to-Gray ICC stage is identity for
all 16,325 exercised input codes. The history-index-18 differential below
extends coverage to every reachable Gray14 code from 16 through 16,383. Codes
0 through 15 cannot be produced after the generated channel LUT and
Lightness-13 stage. Admission therefore pins the complete non-pixel envelope
rather than the pixel strip: its SHA-256 is
`c8198fddab9e562914676e6688df9c6c736442bfaa45a06c884002f9034f00be`.
Layout, acquisition, selected correction, description, and source low-pair
rules remain independently fail-closed.

The final pure-Python/native decoded RGB8 comparison is 0/50,692,380
components with maximum delta zero. The successful oracle cleanup restored
both live and prehook DLLs to
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`,
left zero prefix processes, removed all staged files, and released the lock.
The first split run failed closed at status 44 because the old runner killed
FlexColor as soon as Pillow could load the pixel strip, before a 472-byte
resource/IFD tail was appended. A preserved rerun proved the raster and capture
boundaries, and the shared oracle runner now requires a complete TIFF's size
and modification time to remain stable for two seconds before shutdown.

Zero-based history index 17 is a separate exact Shadow-0 cell. Its surgical
source has SHA-256
`a662ce82eee5865778a94c44346c494cfa7d4c25d08e9f8f5b73d9fc494ed835`,
non-pixel-envelope SHA-256
`dce0d8d5c6c809be0ed386617edbd7c3be4ec41278deac969937d1cdaa1189af`,
and selected-correction fingerprint
`713bad6fca54c43d27fd472bb6e3f77215a7ad10864b484d7ef4117cb500c714`.
It selects `Shadow=[0,0,0,0]`, Lightness 13, and the same enabled RGB
USM-60 tuple used by index 18.

The complete constructor capture proves a distinct Mode-5 table: it differs from
the Shadow-960 table in 39,066/49,152 words and from the FilmType-1 histogram
candidate in 39,082/49,152 words. All three channels are identical. One
captured channel has SHA-256
`233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124`;
repeating it across RGB gives
`f563ef3f9f5ddfe4f6f4d5ed7e937f6b90baf6d6f4830eae355762a6e57dd1ed`.
The runtime regenerates all three channels from the recovered composition and
validates the component and combined hashes.

The exact pipeline is source >> 2 → generated Shadow-0 table → Lightness 13 →
RGB USM -60 → sequential binary64 RGB-to-gray. The resulting Gray14 SHA-256 is
`b7b1191bb92c4cc6bfb0e5ea0a6e0b2d76b58fa5b0632f83d9ce18608d49e89f`;
the native Gray16 words have SHA-256
`0773b89aa6da4eb1453fb1b946580592153e3d2ff90a3ab601747e2dffb41cb5`.
Replay differs in 0/16,897,460 gray pixels, maximum delta zero. Constructor-
hooked and unhooked TIFFs are byte-identical at SHA-256
`351883c0158b8b214720d3fff5db1bf2d5b65eae22f3c62c5b68f1c2472ca43e`;
their direct comparison is also 0/16,897,460. The final repeated RGB8 stream
has SHA-256
`799539364f5dc2a1e89b0ef1e16aa379479a0204e4d5c0037cd41bbfcfc2fea7`
and differs from native in 0/50,692,380 components. Admission requires the
correction and description fingerprints, `CurrentIx == 17`, and the exact
non-pixel envelope; the identical-correction history index 16 remains
unadvertised because it has no independent native full-output oracle.

The surgically isolated index-17 `Gray=[128,127,128,128]` variant is a third
exact Mode-5 B&W cell. Its source SHA-256 is
`9e975200eb3e24395a063e75aa506cf9f9a933902d381cadb5e175e82bbf9d83`,
its correction fingerprint is
`2d844ffc62117f74f94feeb8611d62fb359f2cbf7101cd1d0be7e64f75ed9acd`,
and its unchanged description fingerprint is
`84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11`.
The independently pinned non-pixel-envelope SHA-256 is
`b8fac0fc1c7cf50185737b9a357d01f39e12e17bd88fcd54e262417acf4ff885`.

The constructor capture classifies the edit exactly: red retains the Shadow-0
channel SHA-256 `233eb0f7...`, while green and blue share channel SHA-256
`63177d9e...`; the expanded 3x16,384-word LUT SHA-256 is `9af94154...`.
Production regenerates all three channels and validates every component plus
the combined payload; the captured words remain oracle evidence. The unchanged
pipeline produces Gray14 SHA-256
`0bc35ec43920cc389c1e297b63ef5f46fdf6320138714dae272386d0b9c27822`
and native-word SHA-256
`85eaa1257e2b94c6a2cecb046be29105e1b5dc90037b15e4ac9f78e6ca4cb4a4`.
Constructor-hooked and unhooked native TIFFs are byte-identical at SHA-256
`6989793d3867eb072848004471f4ea252767918657f752b0d49b6b54628549b1`;
replay differs in 0/16,897,460 Gray14 pixels, maximum delta zero, and every
native low pair is zero. Admission additionally requires `CurrentIx == 17`;
the non-pixel envelope prevents cross-pairing this correction with either the
original Shadow-0 source or another history record while allowing the proven
pixel strip to vary under the existing low-bit policy.

The complementary index-17 `Gray=[128,128,127,128]` variant is a fourth exact
Mode-5 B&W cell. Its source, correction, unchanged description, and independent
non-pixel-envelope SHA-256 values are
`bc5b0cbfcffb642d8c2c8abe9f0834586df78b9be5df018b2aec7ca0e507e615`,
`5d61cf21b07d59e831aba4d0e6b1707036fa4af7c716047ee714852f266d62bb`,
`84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11`,
and `6a0b8856295fa3e58334444dcad1b633dd33d7f2c7aa6a7a1e3e58deea736e5e`.
Production regenerates its red/green/blue tables with channel hashes
`63177d9e...`, `233eb0f7...`, and `63177d9e...`; the combined 3x16,384-word
hash is `43982da66499a17c76bbb3580c10cf30e575973e7d27dee477d5d1d9d191cb4c`.

Constructor-hooked and unhooked native TIFFs are byte-identical at SHA-256
`22b888f84821f3f9aad1c2d6d6bb7a39c8a795e8f1a0ae5f9066f46a557ccad2`.
Their canonical words and Gray14 hashes are
`e9b5291cd04a405f15a585a876ea4a21a71c2374b7d4d86cc9e3186d108b3294`
and `84888f0d1716be69972ace869ac26f5ddcf6b22c80c80850aa0188b5e7ad59a3`;
production differs in 0/16,897,460 Gray14 pixels, maximum delta zero, and all
native low pairs are zero. The exact correction, description,
`CurrentIx == 17`, and envelope reject cross-pairs with every other index-17
cell while allowing an alternate image strip under the established policy.

The same index-17 source with only selected
`Highlight=[15040,15104,15040,15040]` is a fifth independently exact cell.
Its source SHA-256 is
`74f3646f4acbddcb49f8a60f1fafac68db962d4a0387bdfa947537bcd43d008b`,
its correction fingerprint is
`a97eda402bc75cd71b21d8dd5cc1c541fe4960032b934325b8e3177f19583af5`,
and its shared description fingerprint remains
`84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11`.
Its independent non-pixel-envelope SHA-256 is
`49ad77e43b3d33a1af1ed584e82444b3c8307ab8bd0245636f05c8f441f985b0`.

The generated red constructor table has SHA-256
`de378467cdeae1f91e12148fe0433c6ca59636148e556272fb455daffabb8af1`;
green and blue retain the Shadow-0 hash
`233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124`.
The combined 3x16,384-word LUT SHA-256
is `519f37fbaf2b38232b31594572a207d86563907a9fb70b66bfa67b63dc6b739e`
and matches the constructor capture word for word. Hooked and unhooked native
TIFFs are byte-identical at SHA-256
`b56009e10656c90fdf7e188939007da0848013e91722b3098cddf7e8c383d3cf`.
Their canonical words, Gray14, Gray8, and repeated RGB8 SHA-256 values are
`e4076a135301421ce504118d67c42a6b08e25b4a996debf88e6cca914828e3ed`,
`e314a6c19eb1b43026ed9b4df7a7dded99281a015d112852e1049169eba72a0d`,
`88502fc017d1973f0a7902840abb35d71bb8c8e3e997c765f9c13f20a697ee18`,
and `b2758fb68c91f2783515f6c29f4f0abdfbd0545fdf86eef3c202894fbadc5dce`.
Production differs from native in
0/16,897,460 pre-quantization Gray14 pixels, maximum delta zero, and every
native low pair is zero. The exact correction, description, `CurrentIx == 17`,
and envelope guards reject every cross-pair with the baseline and Gray-127
cells while permitting alternate pixel strips under the proven low-bit policy.

The mixed index-17 anchor variant is a sixth independently exact Mode-5 B&W
cell. It changes only five fixed-width C519 bytes to select
`Shadow=[0,0,0,9]`, `Gray=[128,128,127,128]`, and
`Highlight=[15040,15104,15040,15040]`. Its source, correction, unchanged
description, and independent non-pixel-envelope SHA-256 values are
`5ab0a70e3642edd515dc822b5d56077ad220b5813661fd78b9b44b36b1b06f20`,
`76c2bbc11c49940cb90a88fe5f38b240edcab8e5ba885832f890508b7ecaae3c`,
`84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11`,
and `c02e8e040c07e5b9351ea86d15ad8c8fc54cddb8bfc2450c6f844a1159f53b0b`.

This is a composition proof rather than another isolated axis: red combines
the Gray common-output shift with Highlight, blue combines that shift with
Shadow, and green remains the predicted identity route. The generated channel
hashes are
`89ece370622555bf433b5505527c395fb057d9d36b68ac97cc721349f2125593`,
`233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124`,
and `3ee0c5ddc3dfd03940dc21a5c16e678af5cf44f3a677a1420cb3160359f62847`;
the combined 3x16,384-word hash is
`b4f1eb8ebad77bac57798e38a5fa60df1813757d86af8bb6c7df0138fa3ab915`.
Every word matches the independent constructor capture.

Constructor-hooked and unhooked native TIFFs are byte-identical at SHA-256
`5e348580bd1074d785fd026db849ec47e18401386fb5617f0f24026340e3145c`.
Their canonical words and Gray14 hashes are
`3a9fe3b4d152a235ba15f84a9680b26eb6d1df69d019b7bed6dcfe34c802d193`
and `42746199d79eabeaca5c8d3acde3878e8915e449d9bc606ef8f8ad7154aeb2f9`;
production differs in 0/16,897,460 Gray14 pixels, maximum delta zero, and every
native low pair is zero. Its Gray8 and repeated RGB8 hashes are `bb887944...`
and `3a8f1907...`. Exact correction, description, `CurrentIx == 17`, and
envelope guards reject all cross-pairs with the other admitted index-17 cells
while permitting alternate pixel strips under the established policy.

Zero-based history index 18 is a seventh independently exact cell. A surgical
source changes only the root `CurrentIx` bytes from `20` to `18`; its SHA-256 is
`2758eba3c58c8e33d312c85d9c7e8436f4bd8c2f53368c01b475414f6b240ce0`.
Its non-pixel-envelope SHA-256 is
`089b3e7eac1e29019ea4fac08d42ffa3ef3293026e431e363b5a6f9a07a8d499`.
The selected correction fingerprint is
`5a740d7df1c502a5b734b84c61b6f0aa4b635f8f2512680ccf0ce5743a051460`;
relative to the admitted record, only `ApplyUSM=false -> true` and
`USMAmount=250 -> -60` affect rendering. The complete USM tuple matches the
proven public color-negative tuple: radius 10, dark limit 10, noise limit 0,
and channel factors `[100,100,100]`.

Native control flow applies USM to the three-channel buffer before the
RGB-to-gray transform. The predicted pre-USM RGB14, post-USM RGB14, and Gray14
hashes are respectively
`a43150fe38fe2c6404376179624fef56c4a3a582c1e69b44b1703fd9b1aa7912`,
`5e31615f178dd9f32d5d402283b3983c2837b5f21b03906e9fabee69aead02ce`,
and `f77435d7a4b40b41f96db4032ee468b3869067c599bf65bfd60547989bf8294f`.
The native Gray16 TIFF SHA-256 is
`97e43a60b9f8642ecb661f9b353377cbe3d853917b8223d9234a2ace05276d94`;
its canonical words hash is
`ff0058d0bbbbe8e96eb594f4e8f164e640911619e050402de83a1c8138319c3e`.
All 50,692,380 decoded RGB8 components match at maximum delta zero. This cell
exercises every Gray14 code from 16 through 16,383, leaving only 0 through 15
unproven; exact source and `CurrentIx == 18` therefore remain admission guards.

### Public 3.9.3 positive cell

The public `color_positive.fff` is independently exact at 4233x5269, 1097
PPI, holder 114, on scanner `FX02111002`. Its source SHA-256 is
`17ad0258bf6f3da2d8e821b60b79d2f9b0957c29ab6c7e454566d3b1fc3517bb`;
the selected `ImageCorrection` fingerprint is
`5d3d26ffb8e705c8b9cc36c52682a8a722de2421b93711e0c401a5954a4b5f01`
and the separately bound `ImageDescription` fingerprint is
`71647172750737c544f822cdf8305d06aa72458e0469a4391798d8f474693ff0`.
The latter prevents the output `Rotation=270` from being changed outside the
selected correction record.

Its stored RGB16 payload contains 66,845,329 low-pair-zero components and
65,702 low-pair-`10` components, with no `01` or `11` residues. Native evidence
proves the input operation is still `word >> 2`; the adapter therefore admits
only zero and binary `10` for this cell and continues to reject the other two
residues. The resulting corrected-X5 RGB14 stream has SHA-256
`6dac3fc71f4a97e860bf617a6b81cbf621a0b138231dfb3b02e670fd28340854`.

A guarded normal-call capture proves the next exact boundary:

```text
source >> 2 -> captured RGB LUTs -> Saturation 6 -> pre-USM RGB14
```

The three-table payload SHA-256 is
`3b8eb3547107bd438261c69a6d524c75adf9ff65fdd52e508d0ebbba1ffa3b33`;
the R/G/B table hashes are respectively
`decabcf88806765921896d1538175685ef9b3c76a74d25d7ce89260757e7e716`,
`b4a9ac54e7a309b591b4219aea7c723a09e660d4f9440c7282be403056cca922`,
and `5013359a549630a28da7cab5627a8e0fd4bf54dd78e3a0daf0888d190758a99b`.
That replay matches the 133,822,062-byte pre-USM capture in 0/66,911,031
components; both have SHA-256
`aec51e042a55a1a2f32bd9c6863baa421e22eea482d1f0f69cd9a23f900c95a7`.

The optimized USM process uses amount 50, dark pivot 640, noise threshold 192,
and the same separable `[3678, 10000, 3678] / 17356` blur. Its captured signed
tone table has SHA-256
`0bfd64fc07111dc583462da3b5a32be0532a892cd6f3055af12d0e33c507d513`;
the noise gate has SHA-256
`ce0a37f660c1bb6ed8740765595f9eb1575179ee2a9b54372f1d8138db49fee7`.
The exact delta is:

```text
delta = trunc_toward_zero(
    highpass * tone[Y] * gate[abs(highpass)] / 25500
)
```

Replaying those tables and physically rotating source-oriented output 90° CCW
matches native in 0/66,911,031 RGB8 components, maximum delta zero. The
source-oriented post-USM hash is
`5397710ef36d21864acf775299cd1d994183ec2cad0f6ea9c864e80ab58da2a0`;
the final 5269x4233 native/Python pixel hash is
`cc191ebccdd77b2a361a6c7d5b71e88a0d6e483354cd9039b09c0b81f26fb717`.
No TIFF Orientation tag is used. The pure-Python CLI comparison reports exact
yes with zero differing components.

### Public positive linear-master history cell

Selecting zero-based C519 history index 9 (`1462_43 #4`) produces a second
exact cell from the same public positive source. The selected-source fixture
has SHA-256
`ae5eb27d01e8d0f4f928f3f77999893df3bdefc7f5d279c1f5968b9f2b4d3dce`.
Relative to selected index 12, the only `ImageCorrection` change is
`Gradations[0].Points`, now the identity endpoints `(0,0,DY=1)` and
`(255,255,DY=1)`. Its correction fingerprint is
`af3d3f131c50d4e5bfcde1f1f00751ef5ad84d4eb814b9fe3f5a6fd0c6215bc6`;
the description fingerprint remains
`71647172750737c544f822cdf8305d06aa72458e0469a4391798d8f474693ff0`.

The captured 3x16,384 `<u2` LUT payload has combined SHA-256
`2fa0cb110776a37357fa9ccb0e676733d100dfc38aca2d82afa7d354599ca703`.
Its R/G/B channel hashes are
`98145c70b1fda70a4ad5dace258c6664454dacdca03a2775741de252d6e3a5c2`,
`fdb50bf47bd96f16ef26cbcab64db86e43a02dcc7ceaa4ccac99d18c47c68d05`,
and `0200c416d6e69b77709123404ac081b31a1235232a66808c4f77bc120a660ac3`.
Applying `source >> 2`, those tables, and Saturation 6 matches all 66,911,031
captured pre-USM components with maximum delta zero; both streams have SHA-256
`9a10b85b1aac5be8da39463cbd1073aa09a64c542c24a68d2909eaa453a6bf2c`.

The amount-50/noise-3 USM state and physical 90-degree CCW rotation are the
same as the selected positive cell. Replay again differs in 0/66,911,031
native RGB8 components, maximum delta zero. The source-oriented output SHA-256
is `54369654afeece028ae702271033d07aee4d3d82c1e9407e0258ebe85cab8f50`;
the native file SHA-256 is
`706feb57488f87d12d63c60ea419f01f3b052e4c76c76c0ab13be41594185b82`
and its decoded pixel SHA-256 is
`7bd61dfc59b136dded2dd0155c937f1ca11e625975d7461145aa53a0d6a3b918`.
The verification manifest SHA-256 is
`e699671e7d92c86906efb46b541583188ae600872e1461c2dc17bf9e3ed693cf`.

Records 10 and 11 share the index-9 correction and description fingerprints,
so those hashes alone are not an admission boundary. The implementation also
requires `CurrentIx == 9`, alongside the exact geometry and acquisition tuple;
no neighboring history record is admitted by inference. Oracle cleanup left
zero prefix processes and restored the live DLL SHA-256 to
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.

### Modern 4.8.9 direct corpus expansion

The same fixed LUT and streamed USM replay also matches the genuine F06
2000-PPI frame (1961x2963, holder 59), source SHA-256
`17bd0ee2f46ae3c36a3df93d13b4ccb7d7bad9cbf6d9fe06094d7021f63a09e3`.
Its corrected native output is 16-bit RGB14 stored left-aligned; comparing the
decoded RGB8 high bytes gives 0/17,431,329 differing components, maximum delta
zero, and decoded SHA-256
`54d339ca7ef0f57a560d7f8c73da55d83a78a162ebf3ee8fd9808f6e1e0c0b6a`.

This larger cell exposed an oracle ownership rule. `SaveFrom3F` retains the
parsed source/settings owner after returning. Destroying it immediately made
the forced oracle silently emit the generic gamma-2.2 scalar tail instead; that
invalid 8-bit output was exactly classifiable but did not consume C519 or USM.
The forced oracle now keeps the owner alive for the isolated process lifetime,
and direct full-size runs can require 16-bit output so the fallback fails
closed.

The genuine holder-60 F04 2000-PPI frame is admitted independently at
1905x2930. Source SHA-256 is
`1ebbbc98f0621049ac7eef9355154ecbe0879d3ff6cc09c80dfcc9193e1346cb`;
decoded native/Python RGB8 SHA-256 is
`8a019719f6f5469f7c26fa75046906d93023fd8338ba47ac57a1958b67be949b`.
The comparison reports 0/16,744,950 differing components, maximum delta zero.

The genuine combined F04-F05-F06 2000-PPI strip is admitted at 1871x8919,
holder 59. Source SHA-256 is
`170cf242f55915848c25bcfdac5efc277cfdcdf51de0f36251aebe140daa6901`;
decoded native/Python RGB8 SHA-256 is
`1f3d6ddef8118874d190f44685cd36fd0bd83e8c2c774a697f6d9c176ab0840a`.
The comparison reports 0/50,062,347 differing components, maximum delta zero,
and 64- and 257-row Python streams have identical hashes across the full
8919-row image.

Resolution scaling is independently proven by the F06 4000-PPI frame at
3889x5892, holder 59. Source SHA-256 is
`89f6a9cca953d2924e9dce8e43aa844901dc07421d7416d95e1e174ab51568f8`;
decoded native/Python RGB8 SHA-256 is
`b36e1ed694169451201839fe36dd6301191f3312cb6a0eacb73eb98629152be1`.
The comparison reports 0/68,741,964 differing components, maximum delta zero,
and the Python stream is invariant across 17-, 64-, and 257-row blocks.

Holder 60 scales independently too: the genuine F04 4000-PPI frame is
3816x5940. Source SHA-256 is
`061172ceadd8816c6d16a5d121644598c002d779a3304b1457c5d224341849c8`;
decoded native/Python RGB8 SHA-256 is
`6f84395dbeae530edcbb064371af3e6af3ddcd003f420bd8b8ca69b7e90642bc`.
The comparison reports 0/68,001,120 differing components, maximum delta zero,
and 64- and 257-row Python streams have identical hashes.

Three more holder-60 4000-PPI cells independently match native output:

| Frame | Geometry | Source SHA-256 | Decoded RGB8 SHA-256 | Differences |
| --- | --- | --- | --- | --- |
| F01 | 3889x5807 | `cc62a7c854d2d7010236465cd0d6f9373f77ea15eec79722814a3cc6d72b04b2` | `bbe1515316467ced70a5652c70c7c3b5b31b788a7609ae79bacf6b21790ab45f` | 0/67,750,269 |
| F02 | 3856x5900 | `45dc82a28753f18f2d62d51058f14707e48cd907df2ef4bdb16f370a41855666` | `f6e5a0109c6f828fbeafd7e553ebbbdae979cd7deeea0f7623a35bfe08efcea9` | 0/68,251,200 |
| F05 | 3823x6027 | `41cf29e35c10541d64376d2d76c820f69cc51d8e991d62e7f84250327dd72bf6` | `4be5d343aab43fe530f86ad5e4b37b7d5f17fa66faad7b603f5ba23fc4cfec7d` | 0/69,123,663 |

Each comparison has maximum delta zero, and each Python stream is identical at
64- and 257-row block sizes.

The F06 8000-PPI cell proves the same path at 7912x11918 (94,295,216 pixels).
Source SHA-256 is
`6dc0b0b0ebd881e62ebbe87cecc2223441d1fcbbc097e68d6b8771264c53b560`;
decoded native/Python RGB8 SHA-256 is
`5dac85ff2fddf551dde6817e82ceb2ff8a89239007c740f861a8f7e263abbd86`.
The comparison reports 0/282,885,648 differing components, maximum delta zero,
and 64- and 257-row Python streams have identical hashes. The 64-row render
takes about 2.8 seconds on the development M4 and peaks at about 624 MiB RSS,
including file-backed source pages.

The holder-60 F04 8000-PPI cell is independently exact at 7725x11867. Source
SHA-256 is
`2fe66e3835802b58db8b635aec294c6f82a216a601ccb08046b1c5c15badaede`;
decoded native/Python RGB8 SHA-256 is
`743ddb98b353af3b6d1fd046a17881ced685db279f5a248f259de7a992f3d2c4`.
The comparison reports 0/275,017,725 differing components, maximum delta zero,
and 64- and 257-row Python streams have identical hashes.

The remaining prepared holder-60 8000-PPI cells also match exactly:

| Frame | Geometry | Source SHA-256 | Decoded RGB8 SHA-256 | Differences |
| --- | --- | --- | --- | --- |
| F01 | 7845x11681 | `842672945a6a998107cd15c8b38fad09d7adcfabcc92d18888248010846f1ce9` | `9f2acf6281c2847206874dfe80df112a5c863b6f07ca4d8a0ced6e139554781f` | 0/274,912,335 |
| F02 | 7739x11801 | `ed6b1c58e6e3fa9756f51474c935cd8028e227107d29a1f04f6c2cdb8547e689` | `953656ecd9b49c3c70868b8b665a03ab16ce5fea6cac988d8284b8dd4439d03c` | 0/273,983,817 |
| F05 | 7652x12078 | `57dff8faf66a1ac4be8fe8f2a1598a3afaf805eaf38364cbd698ead6d73b6f67` | `0688b922f6d37a26c8af8a804b7496bbcae17d35a6ea6e271d6314d6cce7f3c2` | 0/277,262,568 |

Each comparison has maximum delta zero, and each Python stream is identical at
64- and 257-row block sizes.

The final seven admissions complete all 21 genuine files in the available
Superia direct-RGB corpus:

| Cell | Geometry | Source SHA-256 | Decoded RGB8 SHA-256 | Differences |
| --- | --- | --- | --- | --- |
| F01-F02-F03 strip 2000 | 1865x8905 | `e9b2be8ca9ad91f1e40f45d97ab38095713a7dcc431c88a7ae2a8f1a0871254e` | `ae00f92bbe05ddb46afc3162f651d405f853d26bb106aea921e7553f7cf98619` | 0/49,823,475 |
| F01 2000 | 1951x2927 | `ca09c6d299f1b974b47424a2bc7a8f41d15c7c644c969c6b085281c26f3d44a8` | `4fb294d0aea8c4b8ac628c146ad7fbb534c5442472903b02de7f6cf6ca6516b4` | 0/17,131,731 |
| F02 2000 | 1911x2950 | `844dbe950dc87f9fb698c76d244bd6fc39b90fa3c9b8fcb041dfcdd7a558e0f5` | `d5a2daa89a6d51a8e8c1fc7d1c43e88b209e80283ee08fb32447308acf07d1dd` | 0/16,912,350 |
| F03 2000 | 1945x3007 | `b68e0156fb8f76d4ad171ef8f02e4d040b8d7d69b2aedef247bc15af4df64ae2` | `66645347bd0596988c8d74ad77de4f40e45d26ce1bd469a083042f03a0ab0c03` | 0/17,545,845 |
| F05 2000 | 1905x3000 | `173dd4421359902686406b91939935b30d2b64bdc4b3733114d9c9396b451b6e` | `59f185b84b7c730399d1e3f90c720334081d724cf8325f6ea6a8b8fd92dd84b6` | 0/17,145,000 |
| F03 4000 | 3876x6014 | `e8d0d71865d1319642d72784542381a48b6baa4cffa38a912b3d4bef0bc76252` | `b27915c28a01b69bb8ca3f26296e88245263dd52f599d8cb3c1562b387c2a40d` | 0/69,930,792 |
| F03 8000 | 7805x11974 | `82a528ef7b60123bc812def1ed55d6c25fcd9fb8cb9536870f702172996c1633` | `b4b17c8a45bcb84f1d805169c713d5b874dee476cbd8114ec2311e2063f82be0` | 0/280,371,210 |

Every comparison has maximum delta zero. The settings gate remains fail-closed:
these admissions do not generalize to another scanner ID, C519 fingerprint,
geometry, holder, or acquisition layout without independent native evidence.

Zeroing IFD0 RGB and preview payloads does not change the native output. That
proves those payloads are not render inputs; it does not prove that B4C3 alone
determines the rendered color.

For the captured original and selected settings, let S1 be the RGB16 buffer
immediately after demosaic and S2 the buffer after `CRawColorCorrection`. The
existing Python float32 correction algebra produces a rounded, clamped index
`I` for each component. The captured setting-specific 65,536-entry LUT `C`
then gives:

```text
S2[c] = C[I[c]]
```

This matches 0/2,880 components for both settings. The original captured `C`
is byte-for-byte equal to the currently bundled X5/949 LUT; the selected
setting uses a different LUT. The serializer-entry buffer equals S2, and each
channel's captured 16,384-entry tail LUT `G[c]` produces RGB8 as:

```text
RGB8[c] = G[c][S2[c] >> 2] >> 6
```

That also matches 0/2,880 components for both settings. The 16,384-entry tail
LUTs are downstream of color correction and cannot substitute for `C`.

These captures establish the stage boundary, not universal settings support.
The exact CLI admits the four oracle-proven X5/949 combinations formed by
FilmCurve 2/4 and Gamma 2.0/2.2; both cross-pairs also match 0/2,880 components.
A controlled C519-only Gamma 2.1 variant captures a distinct exact tail LUT
(`7c54f64cf2f5759fa7e9e1d19d81fd84d65c143ad69b38368fb9ed9007cfff29`)
and matches 0/2,880 at FilmCurve 2. It does not establish FilmCurve 4/Gamma 2.1
or a general LUT generator. Generating either LUT family from arbitrary C519
`ImageCorrection` values remains unresolved, so arbitrary negatives or settings
must continue to fail closed.

A one-field Gamma omission has the same native RGB8 output and complete captured
tail table as explicit Gamma 0.0 at FilmCurve 2. Its full table hash is
`ea3b3341939865b74a3b25ca0f1cb20b937809fa0179eb3bc03ecd99e8814a0f`;
both source spellings match 0/2,880. The table is non-monotone, so it is stored
as an exact raw capture rather than treated as a generated gamma curve. This
does not establish Gamma 0.0 with FilmCurve 4. Separately, an explicit
FilmCurve 0 / Gamma 2.2 raw-correction capture has the 65,536-word LUT at state
offset `0x6f0` with SHA-256
`7fcc155dd18bac34dc0ccaa1298282e568cfa14c1aec1f9dd9624bcafe42f8b4`.
It is byte-for-byte the existing FilmCurve-4 correction table, and the pure
Python CLI matches both explicit and omitted FilmCurve native TIFFs at 0/2,880.
This admits only Curve 0 / Gamma 2.2 (including omitted FilmCurve), not other
Curve-0 Gamma values.

An omitted root `CurrentIx` selects record 0, exactly as the parser's existing
fallback does. The C519-only native differential and pure-Python CLI both match
the record-0 native RGB8 reference at 0/2,880; this is a spelling/default proof,
not a claim that `CurrentIx` is semantically inert.

The full-source forced-manager oracle must pass the selected C519 setting to
`SaveFrom3f`. Omitting that handoff renders the manager's default Curve-4 path
and is not a reference for the selected record. With record 1 (FilmCurve 2,
Gamma 2.2) passed for the 1024×1024 color chart, native emits RGB16 values that
equal the captured channel tail-LUT words shifted left by two. Quantizing those
samples to RGB8 matches the Python renderer at 0/3,145,728 components.

`Convert` and `EmbedProfile` are inert at this recovered rendering boundary.
Correct-handoff, same-mode C519-only differentials used the selected-record
control (`Convert=False`, `EmbedProfile=True`; source SHA-256
`5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`),
`Convert=True` (source SHA-256
`e4c1df60c8a8987a3fe8f45b55bed17f6ac80cc00a85a491ad311410f2f07466`),
and `EmbedProfile=False` (source SHA-256
`1c878d0ff5990ad7058a2ed3c17d66111b142ad863fc6837fc7b1f81c2596c74`).
All three native TIFFs are byte-for-byte identical, SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`.
The 40×24 FilmCurve-2/Gamma-2.2 cell therefore admits the baseline plus either
one-field boolean differential and rejects non-boolean spellings. Untested
cross-combinations and other cells remain rejected. The 640×480, 1024×1024,
1024×1026, 1024×1248, 1024×1250, 1024×2510, 1026×1024, 1026×1026,
1472×1472, and 2048×2510
cells remain restricted to their separately proven `Convert=False`,
`EmbedProfile=True` configuration. This does not establish that other C519
fields are inert.

`Mode=0` changes the native container from 16-bit to 8-bit but not decoded
RGB8: the Mode-0 TIFF (SHA-256
`e6ad1f12a7dba954c0fd6a9d4460df88746bc03abf0092aac4d18f1db39330c1`)
matches the same-mode Mode-1 control at 0/2,880 components. The same 40×24 cell
admits the one-field Mode-0 differential; cross-combinations, other cells and
values, and full-source Mode 0 remain rejected. `FilmType` is pixel-effective:
changing only 1 to 2 produces TIFF
SHA-256
`acdc5ed88af240e8df94f789320085cbc599d82d487ba40269078dc7178260a4`
and differs from the FilmType-1 control in 879/2,880 components with maximum
delta 111. Its semantic raw-correction state is nevertheless identical to the
FilmType-1 control: correction block SHA-256
`c702abb314045d470d0cf11b25a410fdb298f27c8d247aebec517db522d8e605`,
FilmCurve-2 LUT SHA-256
`3a240ab6ed68539119cf1712028d21efa7ce81070faef5eb1dda935ff5734b2d`,
and grid SHA-256
`e56ae9990ada0b0153b62584e2cc65e6e81cd7bd76bbad612a08afb25b6971e9`.
The difference is its captured grayscale serializer table: all three channels
are identical and the complete table SHA-256 is
`92d443c1030d298f672d4fc07b87ded000e1921d5e7c243723addc2893d10c15`.
Applying that table after the existing FilmCurve-2 correction matches native
at 0/2,880. The CLI therefore admits only the proven 40×24 FilmType-2,
FilmCurve-2, Gamma-2.2 cell; other FilmType-2 cells remain rejected.

`Gradations` is pixel-effective. A controlled variant copied only the shipped
Kodak Portra 160 NC `Gradations` payload into the selected FilmType-1,
FilmCurve-2, Gamma-2.2 record. The baseline source SHA-256 is
`5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`,
the variant source SHA-256 is
`77524a7f96fc2adad151a58057599613575a65c6c84a2a4bc41d934147fc3387`,
and their bytes outside C519 have SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The baseline native TIFF and decoded RGB8 hashes are
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`;
the Portra hashes are
`c85a26dc1c1d4642365e50768afc2f4453444a1a91331aa82568c970a1f229cd`
and `43f90b4987a1ba99d1615799f31040fd2f375bad92079834b0751c89a9718665`.
They differ in 618/2,880 RGB8 components with maximum delta 26.

The correction and demosaic stages are unchanged. Native instead selects a
different three-channel serializer-tail table with SHA-256
`54989d3be2676138031b31e53b1096823e71dd2250d3415487929fee27af2b7e`;
applying only that captured table to the existing corrected RGB16 buffer
matches native at 0/2,880. This proves the exact 40×24 Portra payload with
FilmType 1, FilmCurve 2, Gamma 2.2, baseline output controls, and absent
`ApplyCurves` (the native default). A paired variant changes only the selected
record by adding `ApplyCurves=false`; its source SHA-256 is
`2f82918b93eb0f739d889533fd95a977fff53f3d4fa8eebfef6f76e72665fa33`.
Native then returns the baseline TIFF and decoded RGB8 hashes above. The
pure-Python renderer suppresses the stored Gradations payload and compares at
0/2,880. Other Gradations payloads, settings combinations, geometries, and
explicit `ApplyCurves` values fail closed.

`EndPoints=[25, 25]` is pixel-inert on the same baseline 40×24 FilmType-1,
FilmCurve-2, Gamma-2.2 cell. The controlled variant source SHA-256 is
`d80dc02f8b9f1174bff6fbab0ddf49eb0a7d8c97b101c80268e4be6d39205e0a`;
its bytes outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Native produces the same TIFF SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
decoded RGB8 SHA-256
`200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`,
and serializer-tail SHA-256
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`
as the field-absent baseline. The complete S1/S2/S3 chain is also identical
(SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`),
with 0/2,880 differences at every boundary. After volatile pointers and
padding are excluded, the complete replay-semantic correction state is
identical too (SHA-256
`fca957ebfba93a3bcc9a0b2ff6e2ed583883087ccababa058ae4b821c04cbcb5`),
including both 65,536-entry correction LUTs and the color grid. The CLI
therefore admits this exact one-field differential on that cell.

A separate sealed two-session campaign adds only the genuine strict-integer
`EndPoints=[1, 1]` spelling. The reference and candidate source SHA-256 values
are `5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`
and `6737586ef56cfbe5d330795cefabad8fae0a0043398e2ece96a3fb28682143ad`;
outside-C519 SHA-256 remains
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The native TIFF, decoded RGB16/RGB8, and complete RGB chain are byte-identical
to the missing-field reference, with 0/2,880 differences at each of the three
captured stages and the final output. Both cold sessions succeeded without
retry, and the live and prehook DLLs were restored to SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
This exact field type and value occurs in 24/24 selected and 59/59 historical
records across the 24-file genuine scanner-FFF survey. The durable evidence is
in `research/evidence/c519_endpoints_one_v1/`.

Admission remains limited to isolated strict-integer `[1, 1]` or `[25, 25]`
on the proven baseline cell. Other values, types, cross-combinations, and
geometries fail closed.

`Saturation=15` is pixel-effective on the same baseline cell, but it does not
select either captured LUT family. The controlled variant source SHA-256 is
`d98b34fe34f21d826b5f158f492a6bbcc6db52cb1a666f40722645797f5ddc3f`;
its bytes outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Its native TIFF SHA-256 is
`f8965c67f0698ab6ec8eb01ebf3fee7a2008ddf933a36f29970d46fb209bdeb1`,
and decoded RGB8 SHA-256 is
`498c340346846c3ef8049e620aae3fab468c00f5e532243a4c89dbbe35d67472`.
It differs from the field-absent baseline in 269/2,880 components with maximum
delta 34. The three tail tables remain byte-identical to baseline (SHA-256
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`),
as do the upstream S1/S2/S3 buffers.

Static disassembly places the effective stage after the three channel tail
LUTs: `0x702F4351` calls `0x702D4B50` in place on the 14-bit RGB row. With the
36 `ColorCorr` words all zero and `Saturation=15`, the 18 compiled signed
coefficients at settings offset `0x976` are:

```text
(0,15,15,15,0,0,
 15,0,15,0,15,0,
 15,15,0,0,0,15)
```

The routine's six-term hue basis, double-precision denominator 100.0, and
MSVC truncation reduce exactly to:

```text
M = max(R, G, B)
out[c] = max(0, trunc((115*c - 15*M) / 100))
```

The `--native-live-f440-saturation-state` oracle hook captures the post-call
boundary at `0x702F4356`. Its all-row artifact has 24 records and SHA-256
`fb035e6819bd22ee02d833df454b5991b05f8cad34d47a7c2e6553df99ce2f58`.
The 2,880 captured post-stage words, the native TIFF words shifted right by
two, and the formula replay are identical; their canonical uint16 SHA-256 is
`c21c2dd80158cdf32787803f444ec4479bee2fb2ad1e23e9c8ab12c7c2116bf2`.
The pure-Python CLI therefore matches native at 0/2,880 and admits only this
exact one-field value with FilmType 1, FilmCurve 2, Gamma 2.2, baseline output
controls, absent `Gradations`, and absent `EndPoints`. Other values and
cross-combinations fail closed.

The controlled `ColorCorr=[100, 0, ..., 0]` differential exercises the same
native post-LUT routine with `Saturation=0`. Its source SHA-256 is
`f6f414c434545618168f8d130383214eb1a8a319e93b0c2c15419cf79f6c37f6c`;
its bytes outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Native produces TIFF SHA-256
`f7a1389ddf3c4165a11769fb6e409706af759175f15b586567014d2088d0d662`
and decoded RGB8 SHA-256
`5d14e23a609e64c65fda70d694be53ffa5f3403c5ad120d30cb312cc31d5e619`.
The result differs from the field-absent baseline in 107/2,880 decoded RGB8
components with maximum delta 69.

Native compiles that 36-word vector to these three six-term coefficient rows:

```text
(0,0,0,0,0,0,
 100,0,0,0,0,0,
 100,0,0,0,0,0)
```

For this vector, let `h=max(0,R-max(G,B))`. The general six-basis routine
reduces exactly to `out=(R, max(0,G-h), max(0,B-h))`. The all-row post-call
capture contains 24 records, totals 8,784 bytes, and has SHA-256
`e7574447d8b42155762a8431ca381e8c9cb6cdd3da1b1cd22c3add4f301f55ad`.
Its 2,880 post-stage words, the native TIFF shifted right by two, and the
integer replay are identical; their canonical uint16 SHA-256 is
`2c860e289cda0b00e0e7d4110b20c706b9e283c650fe7465e096798d18482a18`.
The pure-Python CLI comparison is therefore 0/2,880. It admits only this exact
one-field vector on the same baseline cell. A paired variant adds only
`ApplyCC=false`; its source SHA-256 is
`17ea4bbc6ccafc78cd5759120821374b566b4a103ae3f9e5cf194fab018c92b2`.
Native returns the baseline TIFF and RGB8 hashes, and the pure-Python renderer
suppresses the stored vector at 0/2,880. Other vectors and combinations,
including simultaneous `Saturation` or other explicit `ApplyCC` values, fail
closed.

The controlled histogram differential adds exactly these three four-word
fields to the selected baseline record:

```text
Shadow    = [256, 256, 3328, 6784]
Gray      = [128, 131, 142, 130]
Highlight = [15040, 11456, 14144, 15040]
```

Its source SHA-256 is
`4f4754e9fca0721e5b2b6a6f1d2d4dca72e9c816668aa81611f4b9dca1a0580e`;
its bytes outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
With the selected C519 record passed to `SaveFrom3f`, native produces TIFF
SHA-256
`a20bcb60fce6ff28a24088a8584384eeb1ae03f1d68f7caaca4ac7498113eaec`
and decoded RGB8 SHA-256
`f152e9020af645483777821c1e8f812deceeaec43af5cea173cd7bac1a44f49c`.
It differs from the selected baseline in 610/2,880 components with maximum
delta 81.

The complete S1/S2/S3 capture is byte-identical to baseline, SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`.
Only the three-channel serializer table changes; its 98,304 captured bytes
have SHA-256
`0f5664218795c6215447f07554e77375431b5a09c4dd814fc16e395a4c669ee6`.
Applying that table to the unchanged serializer-entry buffer reproduces the
native RGB8 at 0/2,880, and the pure-Python CLI comparison is also 0/2,880.
Static analysis places the `Gray` single-point setup at `0x702D4840`, the
shadow/highlight curve update at `0x70268080`, and final per-channel table
assembly at `0x702D4A20`. The recovered exact generator reproduces this table
and the identity, isolated-Gray, isolated-Shadow/Highlight, and combined
Gamma-1.8 captures word-for-word.
The later row call at `0x702F4364 -> 0x702D4720` is instead the separate
`Lightness` slider stage. It requires positive signed `cfg+0x96C` and
`ApplySliders` at `cfg+0x1218`; `Lightness` remains zero here, so this
controlled histogram cell takes the no-op path.
The CLI therefore admits only this exact three-field payload on the baseline
40×24 FilmType-1, FilmCurve-2, Gamma-2.2 cell. Partial payloads, changed values,
other cells, and cross-combinations fail closed.

### RemoveCastShadow and RemoveCastHighlight

The selected loader stores `RemoveCastShadow` at `cfg+0x975` and
`RemoveCastHighlight` at `cfg+0x974`; their load sites are `0x702D7A87` and
`0x702D7A9B`, and the matching save sites are `0x702D7967` and `0x702D797D`.
Both are strict booleans. Static consumers at `0x702D87A0` and `0x702DBE30`
belong to automatic endpoint calculation: false broadcasts the lowest RGB
shadow endpoint or highest RGB highlight endpoint, while true retains
per-channel endpoints. That path is distinct from replaying endpoints already
stored in the selected C519 record.

A controlled five-cell campaign used the exact unequal Portra-derived stored
histogram above. It compared missing keys with all four explicit boolean pairs.
All 15 reference, RGB-chain, and serializer-LUT sessions succeeded on their
first attempt. Every native TIFF is byte-identical with SHA-256
`2f5f7f26dcfd32804aef02f051da355b3c7d3af0af02271f65747628120c87c7`;
this current 6,316-byte container adds Make/Model/Exif metadata relative to the
older 5,952-byte `a20bcb60...` capture above, while their RGB16 pixels are
identical with SHA-256 `ed00a89620c6de229cbbde4cb04c348dbfd6f1b82e5b668d259a6aaa48c07d47`.
All complete chains have SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`;
and all complete 3×16,384 tables have SHA-256
`0f5664218795c6215447f07554e77375431b5a09c4dd814fc16e395a4c669ee6`.
Native RGB16, decoded RGB8, every chain stage, every LUT word, and captured-tail
replay all compare at zero differences. The durable deduplicated evidence and
standard-library verifier are in `research/evidence/c519_remove_cast_v1/`.

This proves only that the two flags are inert metadata after the selected C519
record already contains its histogram endpoints. The CLI therefore admits all
four strict-boolean pairs only on this exact 40×24 stored-histogram cell.
One-sided keys, other types, other histogram/settings pairs, and automatic
endpoint calculation remain fail-closed.

A paired variant adds only `ApplyHistogram=false`; its source SHA-256 is
`a2fd62596e6aabc38124155713e1145cd96cbcc88beb86b96cb072522c497ea2`.
It does not produce either the baseline or active-histogram output. Native TIFF
SHA-256 is
`0f27bab5b642b5ee4d4c59a27f7194aa34615c37d502ccb66b7b5101dbc3cd51`
and decoded RGB8 SHA-256 is
`42ee70e83aa034f4b09293c97b9bf5684585e51d7167816af39b1a4e5f463c09`.
The complete captured 3×16,384 table has SHA-256
`ef4730daa2c9354b5651d94e30a58e849925d14a86d98a44996f0b83d1c67532`,
byte-identical to the already proven Gamma-2.0 serializer table. Applying it
to the unchanged baseline serializer-entry buffer reproduces all 2,880 native
RGB8 components exactly. Two follow-up differentials prove that this is the
false-switch default rather than an accidental Gamma-2.2 match. Retaining the
payload while changing only stored Gamma to 2.1 gives source SHA-256
`403f34a402eae71a41faf7e982fc5f37c6effd15c648e9186754130096997219`;
removing the three histogram fields while retaining stored Gamma 2.2 gives
source SHA-256
`a0a771595a129a02c4be06251b0cd44bd79ecdd38a61155be32037b87b6c4b43`.
Both produce the identical native TIFF and decoded RGB8 hashes above, and both
pure-Python comparisons are 0/2,880. The CLI admits exactly these three proven
false-switch cells and treats their stored Gamma as native's captured Gamma-2.0
default. Other cross-pairs, explicit toggle values, and cells remain
fail-closed.

The C519 loader reads `DotColor` as 14 integers, copies their low bytes into
`cfg+0x4FF`, and writes the same fixed-length shape. Constructor/reset flow
establishes the effective missing-key default as
`[0, 0, 0, 0, 0, 0, 0, 255, 255, 255, 255, 255, 255, 255]`. The controlled
explicit-default source has SHA-256
`f8a3937b50b3c3a94af323459b8d6d760d165f173e4a24edf979762f8a1d9e6d`;
native returns the field-absent table, TIFF, and decoded RGB8 SHA-256 values
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`,
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
Its decoded comparison against the missing-field baseline is 0/2,880.

The controlled non-default source changes only the selected record to
`DotColor=[25, 25, 25, 25, 25, 25, 25, 230, 230, 230, 230, 230, 230, 230]`.
Its source SHA-256 is
`859f44ef4832b72670f867befdbf0ea16eea14728c1fbc05abc37c6d52e7061d`;
both DotColor sources retain outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Native produces complete 3×16,384 table, TIFF, and decoded RGB8 SHA-256 values
`9dcdf2d5b0881d3a649e7c30942091a0c35bb3887ff43808671f70d64660250e`,
`82a21048678762e5e31906eb518a3b4b76abc1fc7c601911a3fa8b7ee19820c4`,
and `e5241758e2e65d5b482611e1e95196ad30be329fbe4e97a5367032608f044a49`.
It differs from baseline in 2,877/2,880 decoded components with maximum delta
25; the Python table generator matches all 98,304 captured bytes, and the CLI
matches native at 0/2,880.

Static control flow explains the effect. `0x70268080`, gated by
`ApplyHistogram` at `cfg+0x121A`, converts each selected low/high byte to
`floor(value*16383/255)` and installs it as a `CHighShadowCurve` output
endpoint. The uniform 25/230 vector therefore selects low 1606, high 14776,
and interior float32 scale `13170/16383`; the exact high endpoint takes the
separate branch at `0x70267772`. A missing `ApplyHistogram` key defaults true,
so no second activating field is required. The CLI admits only the explicit
default and uniform 25/230 vectors as isolated fields on the baseline 40×24
FilmType-1, FilmCurve-2, Gamma-2.2 cell. Other vectors, combinations, geometry,
and either vector paired with explicit `ApplyHistogram=false` remain
fail-closed.

## EV

Four controlled sources isolate the exposure field. The field-absent baseline
has SHA-256
`5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`.
Adding only `EV=1.0`, `EV=1.5`, or `EV=2.0` to selected C519 record 1 gives
SHA-256 values
`a0f2db7eb80a95eb92e657685d12fd0c9a6938cda542cc46c8aecf84e3ee6c4a`,
`d07b8e805b7f53beea1b735cbe3605b5b7032282b5196c97141552a06712cb15`,
and
`af4d0e3c5b42463c49748728eae7a7d15b6716e93b75e02261685ea014ca3fd0`.
All four retain outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The explicit 1.0 source is native-identical to the missing-field baseline.

The loader at `0x702D8021` reads `EV` through the virtual double getter at
`+0x24` and stores it at `settings+0x1230`; a loaded zero is normalized to
1.0. `0x7003480B` copies it to `render+0x5D8`, and the live path
`0x7003630B -> 0x701D6580 -> 0x702FD950` installs the scalar in the CGradient
input descriptor. The raw source buffer is byte-identical across the captured
EV values, SHA-256
`566211ec3ea5a0d98e78870b903855101d89bbd1561df774ec325c3d333d4972`.
The post-reduce/AP descriptor is also identical before exposure is applied,
SHA-256
`7501c9ed66ffd8a3f960cff624c9256aa68af995ef640ecef7df6dfbd7893c66`.

At EV 1.5 and 2.0 the maximum descriptor gain remains below the next shift
threshold, so native retains shift 12 and uses equal-gain multipliers 6144 and
8192 respectively. The pixel loop at `0x702EE580..0x702EE63A` performs
unsigned sample load, integer multiplication, right shift, and clamping:

```text
multiplier = 6144  # EV 1.5; 8192 for EV 2.0
scaled = (uint32(sample) * multiplier) >> 12
out = clip(scaled, 1, 65535)
```

Placement is exact: it operates on the reduced, AP-filtered descriptor
immediately before `_render_descriptor_rgb16` enters CGradient demosaic.
Applying the same scale to the full descriptor before reduction leaves 358
word differences and is not equivalent.

The accepted EV-1, EV-1.5, and EV-2 RGB-chain captures each contain three
40×24 RGB16 stages. Their artifact SHA-256 values are
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
`0ee2ee685ed7cb8bf83ca00dc2e9d87c14a51fa870ba0148c5131be5ca369402`,
and
`1eb8d8637f93de62c34552a39f78df5d586505c4e390029208081f540a7e89b1`.
For EV 1.5, the frozen pre-native Python prediction matches all three native
stages at 0/8,640 words. Its post-demosaic and corrected-stage SHA-256 values
are
`50511921a1074b146b192aaef7eefe7f80e7e3662a1260c47dfab601fb750388`
and
`c15f58053da5471e7cf2d2d2f0b4993f8465603a1c355ddd75b62b544b8b2988`;
the serializer-input stage is byte-identical to the corrected stage. The
complete 3×16,384 C519 serializer LUT remains unchanged, SHA-256
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`.

The EV-1.5 decoded native RGB16, corrected X5 RGB14, and final RGB8 SHA-256
values are respectively
`be7f3f629f68865b3fdea2a5c3192939727ef7c35c33252bbb76f5b9a2787ce3`,
`c1fe2a340cf63b7dc2fc7c5be0c23532c192d5e1fbdcf95d6b4c2058010b6897`,
and `b82b59e7c7f1a8848ac0580f1e4259f27788ab39b9795de67da46e733c00c876`.
The native TIFF SHA-256 is
`785e319cb4280e8184afbd20605e560e85769aea2b8cc0f1d7f50fc655e6ba5c`.
For EV 2.0, corrected X5, native TIFF, and decoded RGB8 SHA-256 values remain
`04b7ce9963d957ed07667f4d1a6f13c3882aeedb20e0da5f6525fbe1feb07b66`,
`ccfa48363aad1a7a6597501f37a8269a7029bf4a1c7c80ebd37139288b109647`,
and `f349ef2a2f26aa1362b535f98cd9c6abd5f1184ba54403344286cb302a919f8f`.

The exact CLI admits only explicit Python-float `EV=1.0`, `EV=1.5`, and
`EV=2.0` as an isolated field on the plain 40×24 FilmType-1, FilmCurve-2,
Gamma-2.2 baseline-control cell. Integer spellings, uncaptured float values,
cross-combinations, and other geometries remain fail-closed; no general EV
arithmetic is inferred beyond these captured multipliers.

## Computed white balance, 2026-12-27

The admitted mosaic cells now calculate their shift-12 multipliers in
[`scanner_white_balance.py`](../flexcolor/scanner_white_balance.py).
The previously recorded integers are independent checks. A discrepancy stops
rendering. The bypass cases preserve every source word, including zero.

The 31 Robertson records as little-endian binary64 quadruples start at **file**
offset `0x6e0e10`. The original installer and historical reference copy have
the same 992-byte data block, SHA-256
`a99c331793135f413f1e2cc43bc24c6dded4fa7ee15c805610ddc5488b59961f`.
Only the seven knots used by the admitted cases are needed. Their ordered
bytes have SHA-256
`c7a7e3ce073bd30645407bd40b6720d8f96bc541f3be657d586efa3bf43372f9`.
The 325 row has u = 0.24702 in these copies.

Interpolate u and v in reciprocal megakelvin. At 3200 K use the normalized
sum of the two unit isotherm directions at 300 and 325, then add Tint
times that unit vector. Directly averaging the two slopes gives 7688
and 13327 for blue with Tint +0.01 and −0.01. The recorded values are
7691 and 13318. The successful construction is distinguished from this
control, though other interpolations could round identically at the midpoint.

Use `d = 2*u - 8*v + 4`, then `x = 3*u/d`, `y = 2*v/d`,
`z = 1 - x - y`. The identity-profile gains are the maximum response
divided by each channel. The three recorded binary64 vectors below match
exactly. All eight active temperature/tint pairs match every fixed-point
multiplier. The test suite checks every uint16 input at every Bayer phase
against the pinned multipliers, plus image hashes and rejection boundaries.
This gives no evidence for the automatically selected Leica temperature
or other profile transforms.

The three isolated EV cells also use the existing shift-12 rule. EV 1.0
bypasses scaling, and truncating `EV * 4096` yields 6144 and 8192 at the
two active values. Combined exposure and temperature remain unsupported.

## ColorTemperature

The controlled source set adds one selected-C519 integer at a time for 2000,
3200, 4000, 6500, and 10000 K. Their SHA-256 values are respectively
`8b9622b4bf4a667339269fb8007ebc1f1ae4e356cd626040eed2388334642fa0`,
`eea6e5cb5b0e1061c3acd43e9a39f66082d2abeaaff621ddb19095a19359557c`,
`8a99729d196b52306af51728fe7117cc1167fdad3552bf3d6378c4c0e1ff1a4b`,
`4ed3b41f974d71a370cc224d09561f9bdf05297f4fea1348a690b0b948026836`,
and `401a7d6e870afbe5fc23f67fffca342f352457993e40672104aeec406dce1d33`.
Every source retains outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.

`CColorTempConversion` at `0x70596D50` uses the 31 binary64 Robertson records
at `0x706E2410`: it converts Kelvin to reciprocal megakelvin, brackets and
interpolates CIE-1960 `u,v`, applies zero tint, converts to an XYZ response,
multiplies by the converter's inverse 3×3 profile matrix, floors response at
0.001, and normalizes reciprocal channel gains. The selected X5/949 converter
has bitwise identity forward and inverse matrices. Complete context captures
at 2000, 3200, and 4000 K prove mapper output equals the later live demosaic
vector. Their binary64 gain vectors are:

- 2000: `(1.0, 1.2743336953797308, 8.778417266187027)`
- 3200: `(1.0, 1.0595246726505518, 2.3701060689610416)`
- 4000: `(1.0, 1.0097939531684559, 1.5669273068980734)`

The code at `0x702EE113..0x702EE1A5` truncates the five recovered gain vectors
at shift 12 to `(R,G,B)` multipliers `(4096,5219,35956)`,
`(4096,4339,9707)`, `(4096,4136,6418)`, `(4741,4594,4096)`, and
`(6292,6125,4096)`. `0x702EE580..0x702EE63A` applies the Bayer-phase matrix
`[[R,G],[G,B]]` as
`clip((uint32(sample) * multiplier) >> 12, 1, 65535)` immediately before
CGradient.

The 3200-K Python replay still matches its native post-demosaic capture at
0/2,880 words, SHA-256
`4d6f8ba351b04b056b89727df300e6edcbd0a060ce71f4fe3e53d8a3c2e72fc8`.
All five complete native reference TIFFs were captured before the deeper
campaign stopped at the 6500-K context run. Their TIFF SHA-256 values are
`943ad7f5e53512b163f729d70ff987e3d2531f4bbec9fa2da4db7bace50b5633`,
`d71a3edbdbef0ea588bc8b7f73619b869a3af1b9ed20909345bf3d1816430c6b`,
`16919f440ea8410b021e7e09c10bba5e17eb691fb8ccebbf8be3a9629840c0ff`,
`1eb099c0c3de83748bff521b4fdc6733b19d6c2fc515006da1eed817074aa760`,
and `4d491eaa82886583b2711da638f95028a59cad6fcb55cfedf764c861edb6588e`.
Python matches every reference at 0/2,880 decoded RGB8 components. The
corresponding RGB8 SHA-256 values are
`b2a4fcfa70b6c385120bbd09c4b61ea9101a3431352d330397fc77f16da4555b`,
`2335f4220d2443834df0129bdf3ab3255bc8b25c00aee081fdc2c2fab0181403`,
`56a737fc6097622b274310e256bac94b638682ff288b5652d47f3f3c89d67ee2`,
`ec6c9b06661e5ac1821409b127ab0c111626a2f8376e4ea1a4aa7784da1d604a`,
and `62fe453778b35317d610c6f8d759ceca14c7100d3efdac6740ce0ce9a2265d07`.
Admission is restricted to these isolated integers on the plain 40×24
FilmType-1, FilmCurve-2, Gamma-2.2 baseline-control cell. Other temperatures,
types, combinations, and geometries remain fail-closed.

### Tint

The completed six-cell Tint campaign used baseline, isolated `Tint=0.01`, and
3200 K with Tint missing, explicit `0.0`, `0.01`, or `-0.01`. Their source
SHA-256 values are respectively
`5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`,
`6c5a6ca6d1f39b774fd6dc14e4ed5995f3bf13dc6c83d264666a52c0da08077b`,
`eea6e5cb5b0e1061c3acd43e9a39f66082d2abeaaff621ddb19095a19359557c`,
`d82bb5c9ee0ea065796a4df892025300f54670c1223357b44f5dfcb74a964881`,
`4ecbf52c82c59f443c029303f4352e5bbf6218dd1018130d08744a0bd791a9f9`,
and `a09414c6e04b2bf1de302d18fc4e6171d2a89e12343cf44f1fc85f28e07fa29e`.
Every source retains the same outside-C519 SHA-256 as the Kelvin campaign.

Tint-only `0.01` is native-identical to the missing-field baseline, proving the
`ColorTemperature==0` bypass. At 3200 K, missing Tint and explicit positive
`0.0` are bitwise identical. The valid native fixed `(R,G,B)` integers are:

- missing or `0.0`: `(4096, 4339, 9707)`
- `0.01`: `(4096, 4532, 7691)`
- `-0.01`: `(4096, 4157, 13318)`

The FXP capture's R/G/B words are statically proven stack reads and all 18 equal
`trunc(binary64_gain * 4096)`. Together with the native `1 << shift` compiler,
this uniquely infers scale 4096 and shift 12. The same capture's attempted shift
and scale fields are not evidence: two live argument pushes move the true shift
to hook `esp+0x5c`, while the hook read `esp+0x54` and derived a value from that
wrong word. The December constructor checks its output against the proven RGB integers
and uses the independently inferred shift.

All 18 reference/hooked/LUT sessions completed; every hooked TIFF was byte
transparent and all six complete captured-LUT replays matched 2,880/2,880
native words. Tint-only and baseline have the same corrected X5 RGB14 SHA-256
`7520d94480b0d1c5efdb6554bb91a6a9ed3647c0a8d37314a286adda0e2f1037`
and decoded RGB8 SHA-256
`200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
For 3200 K, missing/zero, positive, and negative Tint respectively have corrected
X5 RGB14 SHA-256 values
`36671c46c00641dd3b5a53dfeea2893abf6909ab15f300322526541abfd1b910`,
`5c5b5e9172cff7729e71c2f25e5f196a63db004188b7fbf6a07592a1d59ecc0a`,
and `8da81aa799d86bc68f92fe1baf619ca243344b253b53143feb7512d19383ba07`;
their decoded RGB8 SHA-256 values are
`2335f4220d2443834df0129bdf3ab3255bc8b25c00aee081fdc2c2fab0181403`,
`54a07139be646d49eb76f2330688cb7ac7b3449f96ff83f2c49daac958cc49a6`,
and `7fde1d863fbd1a35565631d07266b80e4bbe8541f1b5632cb02983b3cff8342e`.

A separate two-session campaign proves the genuine combined spelling strict
integer `ColorTemperature=0` plus positive float `Tint=0.0` is the same native
bypass. Its source SHA-256 is
`2616fc7a9d948fcbc0fb2844b28f0e20c2553f0caefe548bd7d8bcb7696f0991`;
outside-C519 SHA-256 remains
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The native TIFF, complete RGB chain, decoded RGB16, and RGB8 retain hashes
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
`4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
The three stage hashes are
`b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5`,
`5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`,
and `5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`
again for serializer input. Every stage is 0/2,880 with maximum
delta zero. The sessions ran in reference/candidate order without retry and
ended with live/prehook DLL SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
The durable bundle is
`research/evidence/c519_color_temperature_zero_tint_zero_v1/`. All selected
and historical records in the 21-file local Superia survey use these exact
types and values; that prevalence does not prove another geometry or setting
combination.

Exact admission is limited to strict Python-float positive `0.01` without
ColorTemperature, or strict Python-float positive `0.0`, `0.01`, and `-0.01`
with integer 3200 K, plus the strict integer-zero/positive-float-zero pair.
Missing Tint remains valid for the five admitted nonzero Kelvin values.
Explicit Tint on every other Kelvin, negative zero, integers, booleans, other
floats, other C519 settings, and other geometries remain fail-closed.

### ColorNoiseRadius

The completed five-cell `c519-color-noise-radius-v1` campaign isolated the
missing-field baseline, integer radii 0, 1, and 10, and radius 10 with
`ApplyCNFilter=false`. Their source SHA-256 values are respectively
`5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`,
`0727464a6c1633aa2d71bcf864957379021161d22eb264fac2ff360400e63397`,
`13f4af5b10abd0a5b2605aee7b73e246804a8507efda37b6125fe0a43dde5449`,
`cee90750824c4e49c43c38df1d4e92fe022d7d92d632bc974c4a4e3074543c3a`,
and `e02d1730e9086619906ba5259c5ca6eb14d834a48a09738e2abe7f56254e57ba`.
Every source retains outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.

The baseline, explicit radius 0, radius 1, and radius 10 with the gate disabled
have the same native TIFF SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`
and captured RGB-chain SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`.
Their exact Python X5 RGB14 and decoded RGB8 SHA-256 values are
`7520d94480b0d1c5efdb6554bb91a6a9ed3647c0a8d37314a286adda0e2f1037`
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
The complete serializer LUT remains unchanged at SHA-256
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`.

A separate two-session campaign compared the missing-both reference with the
strict combined spelling `ColorNoiseRadius=0` plus `ApplyCNFilter=true`. The candidate
source SHA-256 is
`4bd1a71d46ac911823be3bd2de190412e7c25719c2615248a012b99a89fccc4f`,
and its bytes outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Its native TIFF, complete RGB chain, decoded RGB16, and decoded RGB8 SHA-256
values are the baseline
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
`4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
The post-demosaic, post-raw-color-correction, and serializer-input stage SHA-256
values are respectively
`b6fea330134ff86556e8b24ee677c6f63dfd6d2b81988662508029da3b65cce5`,
`5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`,
and `5844300e3a5442766d02a8e17e39fb9ea7313dc2e21f4bfeb86cff3b1cace05f`.
Reference and candidate differ in 0/2,880 components at each stage, with maximum
delta zero. The launcher completed exactly two cold sessions in order with no
retry; both the live and prehook DLLs ended at pristine SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
The durable evidence is
`research/evidence/c519_color_noise_zero_true_v1/`.

This combined spelling appears in all 24/24 genuine selected C519 records and
all 59/59 historical C519 records in the surveyed genuine fixtures. That
prevalence identifies a high-value serialization boundary; it does not prove a
full-resolution genuine raw scanner cell. Raw-route admission remains limited
to the controlled plain 40×24 FilmType-1, FilmCurve-2, Gamma-2.2 cell.

An independent two-session campaign adds the active radius-2 cell. The only
semantic change from the same missing-field reference is strict integer
`ColorNoiseRadius=2`; `ApplyCNFilter` remains absent and therefore defaults to
true. Its source SHA-256 is
`943f6fff7f78b69c448ad86052adbec9848a9d34c32b30a5c4f194fcf5f1b1b6`,
and its bytes outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The native TIFF and complete RGB-chain SHA-256 values are
`9a338df243314502eae98bf59db2057975eac1d7161ebd36dc1c14deb07e3e0a`
and `90b42c2bb075aa36d2beed7c4d90d5cc99ebb5a4cfbc72b9a9a4e20387ce1d28`.
The chain's post-demosaic, post-raw-color-correction, and serializer-input
SHA-256 values are
`88b89494efa4256a027c04a3729b42fa7897dad729d2cdaaf245a08a895cf3c5`,
`5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f`,
and `5350ec0c3afcc931535cf23d7daa4fd8d560c2fc2902d3e901dbb87efbbb5b3f`.

The selected `CGradient` object uses fields `+0x2c=0`, `+0x30=2`, and
`+0x34=2`. Native calls H1 at `0x70573180` once and H2 at `0x70572B10` once.
The radius-2 H2 selector uses kernel-table index 6 at VA `0x706e19a0`; its
64-byte SHA-256 is
`a5378d24d39d30febb5f676699be4dd6ddadd053d48f8eddcd8a1f3ec7563388`.
The owner and descriptor geometry are again `(4,4,44,28)`, logical 102×86,
and padded 104×88. This is an independently captured radius-2 cell, not a
generalized radius-to-geometry rule.

The durable `research/evidence/c519_color_noise_radius2_v1/` bundle contains
complete H1-pre, H1-post, and H2-post working-state snapshots with SHA-256
values
`c8e4e6c68b444d25d89d56b4552aa8ec0830b774643b3c77455b754d133cf8b8`,
`79e1887932826a2752fdf77c3c7e91edb1d2f2685b20a4959ddb45cc9fd4c5a1`,
and `52ad8ce064dcb89345d4a28ceb989309501dfdc237ad0b5f86b63ce1227a410f`.
H1 changes exactly 32,337 captured bytes; H2 then changes 82,417 bytes. The
independent replay matches every relevant 88×512 plane block. Production's
corrected X5 RGB14 and decoded RGB8 SHA-256 values are
`5e940515791b1b81177afe7ee330c60f4260d9cd04b649b48f0fadf7d7fca583`
and `7021699e913f5801b718466e9519fd79a098095f132c83e136eac532488bc67c`;
`flexcolor compare` reports 0/2,880 differing components with maximum delta
zero. The campaign ended with the live DLL restored to pristine SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.

Radius 10 with the missing gate is active because native defaults
`ApplyCNFilter` to true. Its native TIFF and RGB-chain SHA-256 values are
`424590fffced221511d5ec4ee7399f6ecaadcb01d38e097e101c03d09091439c`
and `523d393916dd9dc1f842637bf033c79bdb2b468d2188c769b097407495bfef63`.
It differs from radius 1 in 279/2,880 final components with maximum absolute
delta 33,340; the first captured difference is the post-demosaic stage,
422/2,880 components with maximum absolute delta 2,590. The effective object
uses the `CGradient` vtable `0x7071A774`, slot 1 at `0x70579540`, with fields
`+0x2c=0`, `+0x30=10`, and `+0x34=10`. It calls H1 at `0x70573180` and then H2
at `0x70572B10`. The earlier candidate
`CNoiseReduction`/`CRGBNoiseReduction` path at `0x7052DD42`/`0x705ADE60` is not
the active algorithm for this cell.

The native owner is `(4,4,44,28)`. A radius-derived 30-pixel expansion and
four-pixel floor alignment produce the exact 102×86 logical descriptor
`(-28,-28,74,58)`. Native pads only its right and bottom to a 104×88 slot;
the returned 40×24 owner is `x[32:72), y[32:56)`. The recovered loader,
AP/CGradient pre-state, H1, H2, post-H2 clamps, and crop reproduce the native
route. This geometry is a captured cell, not a general radius or padding rule.

The durable `research/evidence/c519_color_noise_radius_v3/` bundle contains
the complete 88×512 working state around both calls and all four call-boundary
records. Its uncompressed H1-pre, H1-mid, and H2-post SHA-256 values are
`e31355b76935df48a4b6bca963898c447389405838eb037c3303e50cf2197bc3`,
`ea08e9ca7f09987dfcc56684c3685c63e45c17ce9c33f8c16f807d2da0aa76dc`,
and `9618de8ede2eb72c601b6acc91bec295a127b4987f55a16f147cb26752dd077d`.
The manifest SHA-256 is
`dfa648a5523429f6ed7a6ece7fe94216387eb7497c13e0e63aa4b10b87171b4d`.
Offline replay is byte-exact across every captured plane: H1 changes 32,337
bytes only in `+0x11c/+0x120`, and H2 changes 84,535 bytes only in
`+0x100/+0x104/+0x108/+0x10c/+0x11c/+0x120`. Production X5 RGB14 and decoded
RGB8 SHA-256 values are
`edf776d357548e71a270d79595ca646f5ce2d919ffa0d8059030913e7e95e2cf`
and `d75b14f5843a00d2429d69e769e0d26ef4882738a62480885aecbd976d2084e8`;
`flexcolor compare` reports 0/2,880 differing RGB8 components with maximum
delta zero.

Admission is presence-sensitive and limited to strict integer radius 0 or 1
with `ApplyCNFilter` absent, the strict pair `ColorNoiseRadius=0` plus
`ApplyCNFilter=true`, or strict integer radius 10 with the gate present and
strict Boolean false, on the plain 40×24 FilmType-1, FilmCurve-2, Gamma-2.2
baseline-control cell. The same cell also admits strict integer radius 2 or 10
with `ApplyCNFilter` absent as active routes. A true gate with any other radius,
standalone or alternate gate spellings, other radii or types,
cross-combinations, and other geometries remain fail-closed.

The controlled `Lightness=15` differential changes only that one field in the
selected baseline record. Its source SHA-256 is
`af11c0f83a8ae26af19deb6f6193d6e9b971d613c3af226cbbf3c798a5a3f31e`;
its bytes outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The native TIFF SHA-256 is
`55958696aaa5f3103d0f0f6e04d20d59533801b79d2e3a4a2947152624709957`,
and its decoded RGB8 SHA-256 is
`0ea40513f5c38ff5022bd5e85eb45db24f43dc85883fa2417cb729d003fb3735`.
It differs from the selected baseline in 2,069/2,880 components with maximum
delta 17.

The `--native-live-f440-lightness-state` hook surrounds the row call at
`0x702F4364 -> 0x702D4720`. Its 13,440-byte, 24-row artifact has SHA-256
`6e614b5206f34d1c118a351e215b5b6289561e8bc8b2a7d466738474a506f27f`.
The captured state confirms signed `Lightness=15` at `cfg+0x96C` and
`ApplySliders=1` at `cfg+0x1218`. The missing-key loader branch at
`0x702D7C1A` explicitly writes that latter default, rather than merely keeping
constructor state.

Native constructs the positive-Lightness `CPointCurve` with control points
`(0,0)`, `(2,39)`, `(50,50)`, and `(255,255)`. Its 16-bit builder at
`0x70268FC0` samples the clamped cubic Cox-de Boor curve 16,383 times using an
iteratively accumulated binary64 step of `1/16383`, truncates every weighted
control term before summing it, and uses signed integer DDA fill between
advancing samples and through the final `(16383,16383)` endpoint. The generated
16,384-entry uint16 LUT has SHA-256
`c55ef08aa7272eb53852674ffc738194b9c1414283ab49458b2badcca83adf09`.
That full-table hash is the instruction-level reconstruction, not a native
table dump; the controlled capture empirically exercises 431 distinct scalar
indices and matches every one.

The concrete color-manager provider method at `0x7025B1F0` converts the three
stored float weights to per-mille integer coefficients. For nonnegative RGB14
input its exact row transform is:

```text
s = (333*R + 333*G + 333*B) // 1000
d = lightness_lut[s] - s
out[c] = min(16383, in[c] + d)
```

The upper clamp is deliberate; native has no lower clamp. The captured pre-row
and post-row canonical SHA-256 values are respectively
`fc0a5813c184aa4a1e7b46d13b0b8bb2f095d94236d3c6e3a003c1b7f3104ece`
and `25a4ce9912c2c07d02fd59195e9fc3f9a5d6f289e2158323820f3526e2a73b2b`.
The table-free Python replay matches all 2,880 post-stage words, and
`flexcolor compare` matches all 2,880 decoded native RGB8 components. The
native TIFF strip is also exactly the captured post-stage RGB14 buffer
shifted left two bits at 0/2,880; its raw-strip SHA-256 is
`9a1d5729aec4ab47b9c2883e0601c0fe06444126d406490e8259df31be5f5377`.
The CLI admits this payload on the baseline 40×24 FilmType-1, FilmCurve-2,
Gamma-2.2 cell with either the missing `ApplySliders` key or explicit true.
Other values, explicit false, geometries, and control combinations fail closed.

The controlled explicit-true fixture has source SHA-256
`0a4bf9415dd3b962a84ca2a7676a810032d5cbb69fa42122959e6b5bf977fa8e`.
Its native TIFF is byte-identical to the missing-key baseline, SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
and compares at 0/2,880 decoded components. The paired
`ApplySliders=true, Lightness=15` fixture has source SHA-256
`856d49d0233ca19b9db634cbc8625afa254def23eb26aafe2211a1901347fb76`.
Its native TIFF is byte-identical to the field-only Lightness TIFF, SHA-256
`55958696aaa5f3103d0f0f6e04d20d59533801b79d2e3a4a2947152624709957`.
The paired 13,440-byte state capture has SHA-256
`0730f4089bee0da476a43e022a46fb885238f2b7c7beb07851cc9e502ea129b4`;
after excluding three run-specific pointer words, its settings, policy values,
pre-stage rows, and post-stage rows are identical to the missing-key capture.

## GradationSliders metadata

The selected loader at `0x702D79A0` handles `GradationSliders` at
`0x702D7DBC`. It clears `cfg+0x530..0x532`, then calls the fixed-array helper
at `0x702D8C70` with key object `0x70A5F50C`. The helper reads at most three
plist integers and stores each low byte. The save helper at `0x702D8E60`
sign-extends those three bytes back to three integers. Missing-key state is
therefore exactly `[0,0,0]`.

The bytes are editor metadata in the proven render path. Reset flow associates
them with optional curve pointers at `cfg+0x44..0x4c`, but constructor/reset
leaves those pointers null and the lazy graph builder does not create them.
The final table builder at `0x702D4A20` walks the main channel chains at
`cfg+0x1c..0x24` and never reads the slider bytes or optional pointers. The
corresponding rendered color state is already represented by `ColorCorr`.

A controlled 40×24 FilmType-1/FilmCurve-2/Gamma-2.2 campaign used these six
selected-C519 sources, all retaining outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`:

| Cell | Source SHA-256 |
| --- | --- |
| missing keys | `5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426` |
| `ApplySliders=true` | `0a4bf9415dd3b962a84ca2a7676a810032d5cbb69fa42122959e6b5bf977fa8e` |
| gate plus `[0,0,0]` | `5c30bec21e6395340b757d43037405301317dc2bfbf22504077edc53d3a6de03` |
| gate plus `[10,0,0]` | `341d48456411699b41760c70db290565d69527c81fcc01525433f675cba8fe63` |
| gate plus `[0,10,0]` | `60e00ffaf73c4d16aefb0ad7a2c0e07e2bb005cd2bdd58b31cd68b4040f72b18` |
| gate plus `[0,0,10]` | `7ed08a58f0838002d01df164e124238029d61d6ed42255f6967e503085a5cbba` |

Each cell ran independently in reference, full RGB-chain, and full serializer
table modes. All 18 native TIFFs are byte-identical, SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`;
all six 17,280-byte chains are byte-identical, SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`;
and all six 98,304-byte tables are byte-identical, SHA-256
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`.
Captured-table replay matches all 2,880 native components. The complete
deduplicated evidence and offline verifier are in
`research/evidence/c519_gradation_sliders_v1/`.

The CLI admits only strict `ApplySliders=true` paired with one of the four
captured three-integer vectors on the isolated baseline cell. Missing/false
gate spellings, other vectors or types, cross-controls, and geometries remain
fail-closed.

## Threshold metadata in Mode 1

`Threshold` uses key object `0x70A5F3A0` (key VA `0x7071A964`). The selected
loader at `0x702D7C2B` stores its unsigned 16-bit value at `cfg+0x11F0`; the
save path is `0x702D7C4A..0x702D7C5D`, with serializer and incremental-update
sites at `0x702D75DB..0x702D75EF` and `0x702D82A6..0x702D82BA`.
Constructor/reset state is 128, but the selected loader does not guard a
missing key: the accessor returns zero and the field becomes zero. Static
control flow finds no Mode-1 render consumer; the value is effective in the
separate Mode-3 thresholding route, which remains unclassified.

A controlled 40×24 FilmType-1/FilmCurve-2/Gamma-2.2 campaign covered missing,
explicit 0, explicit 128, and explicit 65535. The source SHA-256 values are
respectively `5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`,
`fe6ca42123e5937741be5c6a48856d0d1c2ae498d0ffc83b0bcc741f259f54df`,
`d7807f1f6900fcebabef9d715504c396da3a78650b1f7ee9115d8e632ebf7fec`,
and `f5d9e3e048fe14a0ed716ddfbbaf58edf469a4154ea47da6160c9c95225b5f14`.
A transparent `THR1` state hook read back `0, 0, 128, 65535`, including the
missing-key distinction. All four reference TIFFs are byte-identical at
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`;
all RGB chains share `798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`;
all complete 3×16,384 serializer tables share
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`.
Every stage replay and final native comparison is 0/2,880 components.

The deduplicated evidence and standard-library verifier are in
`research/evidence/c519_threshold_v1/`. The CLI admits only explicit strict
integer 128 on the isolated baseline Mode-1 cell because it is the value in
all inspected genuine Superia records. Integer 0/65535, booleans, floats,
cross-controls, other geometries, and Mode 3 remain fail-closed despite their
Mode-1 output equality.

## Selected streamableVersion and ColorModel metadata

An eleven-cell campaign isolates selected `ImageCorrection.streamableVersion`,
selected `ImageCorrection.ColorModel`, and matched Mode-0
controls on the same canonical 40×24 FilmType-1/FilmCurve-2/Gamma-2.2 source.
All sources retain outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
The strict-integer source hashes are:

| Cell | Source SHA-256 |
|---|---|
| Mode 1, fields missing | `5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426` |
| streamableVersion 0 | `c66aef52da10d00e3a4435f72dab840c4558354a6a3d395c4b35bdc54e041abb` |
| streamableVersion 10 | `d7927c085b4f5ec1638662646c7195edae888b4cf3bfbb026eb0a67225900683` |
| streamableVersion 11 | `92e5cdcba97e50cf0b48bd2a33d17f4c3530f11ff7bf429f87b57ee307970692` |
| streamableVersion 12 | `d9dfd0be8749c9baef161122fe9c02421e13e972bff8c18b5d50ab5186ac4b39` |
| ColorModel 0 | `25a8dd3bd9a75c4255d38e93ab35394452c0525b472237e53d0dc3c2088d6b75` |
| ColorModel 1 | `1a50d84c409ca3fa32abbe9a73a56f23b1e367ec955d8561406ab98a5da422a4` |
| streamableVersion 11 + ColorModel 0 | `84961dffef10314624d3ee55ff13ce78ffca731e8cdcf2add46bfc7c724efa4a` |
| Mode 0, fields missing | `9bdb5024ac7084a7734176db4cf1e4b4e3e6ebff8ca80d204eba0b788e0dfb0e` |
| Mode 0, ColorModel 0 | `8bf214b986a5b4bb42fff47cbd4a120ab6b85793af7309aaacb1dea9194f2afb` |
| Mode 0, ColorModel 1 | `8490f9641a7b730fa7b0c426669e3af94d53be167ef0219925b941c679e7ea67` |

A transparent `MTD1` hook at `0x705142F0` captures the selected object.
Missing and input values 0, 10, 11, and 12 all arrive as streamable-version
byte 11; ColorModel at `cfg+0x1238` arrives as requested 0 or 1. Every cell has
the same decoded RGB8 SHA-256
`200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`,
three-stage RGB-chain SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
and complete 3×16,384 LUT SHA-256
`9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743`.
All TIFF, stage, LUT, and captured-table replay comparisons are zero-difference.

The renderer admits only strict integer `streamableVersion` 11 in Mode 1,
strict integer ColorModel 0 in Mode 0 or 1, and their captured combined Mode-1
pair, all on this isolated baseline without other controls. Alternate stream
values are nongenuine spellings. ColorModel 1 remains rejected despite this
fixture's equality because static analysis identifies an active
CRawColorCorrection consumer whose other branches are not covered. The compact
offline-verifiable evidence is in `research/evidence/c519_metadata_v1/`.

## Contrast and Brightness

The scanner loader reads signed-byte `Contrast` into `cfg+0x4FE` and
`Brightness` into `cfg+0x8D`; both default to zero. The active object is
`CContrastCurve` (vtable `0x70719824`), gated by `ApplySliders`, and its exact
14-bit builder is at `0x70267220`. It applies the analytical piecewise curve
after the inner Gamma/point/negative chain. The completed channel tables then
pass through the final high/shadow wrapper and one-sided slope limiter.

Four controlled fixtures change only their named field in C519; their bytes
outside C519 retain SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`:

| Field | Source SHA-256 | Native TIFF SHA-256 | Decoded RGB8 SHA-256 |
| --- | --- | --- | --- |
| Contrast 10 | `8386c1c122cab78b68fe09b0c504cccb4ed3e01414a0b7edbf8301162407fc95` | `6243e03b3ede613c12d3ada0d4ad116b34aea9b6c772d322e1739c9e2ee0c435` | `7bf42638bd150fc62392140f5be089f23f576350ae3c774d8eec8042a260e7f9` |
| Contrast 20 | `e83fb8affdf35dcb6167bc56456b1d9298abdf70ddb83e1f5a42ef892095914d` | `cbb93a030968ef85541b9f9b4b968bac9377b6cb849a4064748926fe665b04af` | `478e82a0c1eefed5cb7e55037098db34ba6e4c9c431559639ed721a7a3727019` |
| Brightness 10 | `56ea6f180eb998826bb11ce3ed62ace822f2485a324fdd803fc40218997ec1ef` | `8999f4dc9f5e89de4ed868ac105e1612b3d6d8d99a0922dec75d795540257e11` | `22c427418e70a631598db36eb6125f8e1eeb06bde3096fc35cfd521ced0c7ad6` |
| Brightness 20 | `dedcee5ffa8d566bd02134311ffde6c3e6c32b893ce04c34e2a63158037b4cc2` | `ca0ec71648fd068075b8fde3197f2b25a1b37494fbf0dd575cdc15cbd03d76d4` | `6fa7c63b927782e1001e8dafbef08ab052a1663c117620fe58fab9f83181c709` |

The existing `--native-live-f440-rgb-luts` hook captured each complete
98,304-byte RGB table. Their SHA-256 values are, in the same order,
`155ea74b0399d5b7c5d29d821105223765ff7a94b9be12379ec5c54202099b3b`,
`f0405fefca151a05e9499e52cb44deb9565c0278dd57e9cfaa6cfb2230d6f8b1`,
`33e15926d9d30e462d2f8c72e0d391f47210b4c23945d384ed89579cb1716ca2`,
and `7069b34fbbe4b2757f2ff55d9ab8e8741e0bb4b0bf04c5097cc21a552c6bd13d`.
The Python analytical composition matches every captured word across all four
tables (0/196,608), and each CLI output compares at 0/2,880 decoded components.

A separate sealed campaign compared the missing-both reference source SHA-256
`5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426`
with the genuine strict-integer `Contrast=0, Brightness=0` candidate SHA-256
`27e7ce16115e8f6b66f9996baa3641df5b683529cc8a0c4e1d7b0416ea04f1fe`.
The candidate retains outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Reference and candidate have identical native TIFF, complete RGB-chain,
decoded RGB16, and decoded RGB8 SHA-256 values:
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`,
`4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
and `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
All three captured RGB-chain stages compare at 0/2,880 words, and final RGB8
compares at 0/2,880 components with maximum delta zero. Exactly two cold
sessions ran without retry. The strict pair appears in 24/24 selected and
59/59 historical records across the 24 surveyed genuine scanner FFFs. The
durable evidence is
`research/evidence/c519_contrast_zero_brightness_zero_v1/`.

Admission remains limited to isolated strict-integer Contrast 10/20 or
Brightness 10/20, or the exact strict-integer zero/zero pair, on the plain
40×24 FilmType-1, FilmCurve-2, Gamma-2.2 cell. Missing both fields remains the
baseline. Isolated zero, any other pair, other values or types, combinations,
and geometries fail closed.

### Integer slider construction and source identity, 2026-12-27

Starting with the recorded `5b1845da…` baseline and replacing only C519
reproduces all four FFF SHA-256 values in the table. The modern synthetic
fixture uses equivalent settings and the same mosaic in a different TIFF
layout. Both layouts now run through the CLI. The native decoded RGB8 hashes
and complete table hashes agree in all four cases.

For input code `x` in 0 through 16,383, add the following integer delta,
then clamp to that range. Only one of the two fields is present, with
a positive value of 10 or 20.

```text
contrast delta   = floor((x - 8192) * Contrast * min(x, 16384 - x) / 409600)
brightness delta = floor(Brightness * min(x, 8192) / 50)
```

The full nonnegative result truncates toward zero. For a negative contrast
term, flooring the term before adding the integer input preserves that result.
Every one of the 65,536 isolated slider evaluations matches the former
piecewise expression. All 196,608 completed channel entries match their
recorded native table hashes. Applying the slider to the source before
inversion instead changes 43,694, 43,998, 44,802 and 44,802 entries in table
order. These are hash checks. The four native TIFF files are unavailable.

The shared final slope limit is the per-channel recurrence
`y[i] = min(x[i], y[i-1]+64)`. Subtracting `64*i` reduces it to a running
minimum, so NumPy can evaluate it exactly in signed arithmetic. The regression
covers ramps, reversals, alternating extremes and a shuffled uint16 domain.

## Selected B4C3 USM

The six USM keys form one coherent loader contract. The selected C519 loader
uses these missing-key defaults: `ApplyUSM=true`, `USMAmount=0`,
`USMRadius=10`, `USMDarkLimit=10`, `USMNoiseLimit=0`, and
`USMColFactor=[100,100,100]`. Four controlled sources preserve outside-C519
SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`:

| USM spelling | Source SHA-256 | Native TIFF SHA-256 | Decoded RGB8 SHA-256 |
| --- | --- | --- | --- |
| all six keys absent | `5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426` | `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e` | `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c` |
| explicit defaults | `36391b1d731706bca17dee57f8dc17294ed50c5a38e470046ad3421b20982711` | `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e` | `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c` |
| `ApplyUSM=false`, amount 250 | `89dc34ee60fd79f0e8d0cd446dc8624f49baebc2b9603d704120531f7b6b0bbe` | `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e` | `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c` |
| `ApplyUSM=true`, amount 250 | `91864ed00d844da42416576650083403cc0d3f2d4b952dedbdc26aa51127a2ea` | `6d52b112c60a54f8878a4ee0f10b64cbc39f98969c5e25e17a04773456ee287c` | `40443b50354d98819076e72af917af39056308483195b05453db258140655901` |

The active off/on native outputs differ in 1,281/2,880 RGB16 components
across 628 pixels. Their post-demosaic, post-raw-correction, and serializer-entry
snapshots are nevertheless pairwise byte-identical; each complete 17,280-byte
capture has SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`.
The serializer-entry hook precedes the streamed provider work, so it is not a
post-USM boundary.

Independent replay against this B4C3 differential proves that the active
provider uses the recovered `CSharpenYcc` arithmetic after the channel-specific
C519 table mapping. The pre-USM RGB14 buffer has SHA-256
`fc0a5813c184aa4a1e7b46d13b0b8bb2f095d94236d3c6e3a003c1b7f3104ece`;
the sharpened buffer has SHA-256
`b7632500023f284e4f213142a1dca5b49c8b0b426f1ff7c89ef35bca0d5932cb`
and matches native at 0/2,880 words. This is native evidence for the exact
40×24 B4C3 cell, not an assumption that every direct-RGB USM parameterization
is shared.

The renderer therefore accepts only all six fields absent, the exact explicit
defaults, the exact disabled amount-250 bundle, and the exact enabled
amount-250 bundle on the plain 40×24 FilmType-1, FilmCurve-2, Gamma-2.2
baseline-control cell. Partial bundles, alternate types or values, other C519
controls, and other geometries remain rejected.

## Dust and output-profile fields

An eleven-cell selected-record campaign isolates `ApplyDust`, `DustLevel`,
`CMYKProfile`, and `GrayProfile` on the same plain 40×24 baseline. All sources
retain outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Every cell produces the same native TIFF SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`,
decoded RGB16 SHA-256
`4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265`,
and Python decoded RGB8 SHA-256
`200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.

| Selected-record change | Source SHA-256 |
| --- | --- |
| none | `5b1845dacb9694c4a0906c1a01e92d33da6c2f617493d2a8a3514db9c4a0b426` |
| `ApplyDust=true` | `186aa344f4ca83ffb01d6c485a2d8cafae3b313d6a10c7fb7e36cb412c23c551` |
| `ApplyDust=false` | `1983feabe10a0a4e64dfb489aaab04101277ef54b5035aac941a573c6c550a61` |
| `DustLevel=0` | `4509fe2f311c878b91f61180598339084372058bf9c2a485b3e692875d9974ab` |
| `DustLevel=50` | `cdb9016bfc049b27ecff7fe7c3657b148655dcf1b8ec776f7d3ddacdae45bb14` |
| `DustLevel=50`, `ApplyDust=true` | `af862c113abcdf12199be4b0aec23878c60716e524c7d5123e705d87607b678d` |
| `DustLevel=50`, `ApplyDust=false` | `4ecf2c446905f4499f577f0fdb00762e1f9d410a7e04053d9b5fe089f55caa81` |
| CMYK constructor default `.dfC:` | `d3989127cd83eb951f26085bcfb8fe27f3c47ed0cbd2d39b24bd6ce3ff237ec3` |
| CMYK `Hasselblad 330Skel 30K75` | `b2eeb044c195493e623f30f8fe584ed3ea20421f8b86e9b5d253f3b2967b7b8a` |
| Gray constructor default `.dfG:` | `cf3a38d2294f525c9b4fe8c077eb19b344a06967981f27ceae9f059ce1fab499` |
| Gray `Hasselblad Gray` | `fce1b0b1ae84730d35c358b2b0fdbe9dda17c85b3657e3911211c27e4e9d7f96` |

The native loader's absent `ApplyDust` fallback is true, while its constructor
default is false; the output equality proves both spellings are inert only in
this captured B4C3 execution cell. Likewise, the profile probes establish that
these CMYK/Gray output references do not affect RGB serialization here; they do
not prove arbitrary profile records irrelevant. The renderer therefore admits
only the ten explicit spellings above, individually or in the two listed dust
pairs, on the plain baseline cell. Wrong types, other values or names,
cross-field combinations, other C519 controls, and other geometries fail
closed.

### `NoiseFilterBias=0` alternate arm

The isolated source with selected `ApplyDust=true` and strict integer
`NoiseFilterBias=0` has SHA-256
`11cd4f5d8a744a942ad6a2c873a64060d5272ec5ee2b7af84630af8b80c30250`
and retains the baseline outside-C519 SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Two independent probe generations produced the same complete reference and
hook TIFF SHA-256
`b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e`.
V3 used exactly one unhooked reference session followed by one memory-only
hook session; both runner statuses were zero and both 6,316-byte TIFFs were
byte-identical.

The target hook makes no API call or variable copy. After the TIFF settled, a
separate PE32 helper opened the one FlexColor process with only
`PROCESS_QUERY_INFORMATION | PROCESS_VM_READ` and read exactly 256 bytes from
FlexColor.dll RVA `0x00aec800`. Its fixed `NFB3` record has SHA-256
`c2e7945a99d195773ff85a05a951f43ea28ed21cffc54c86d55b5ac98b3ef2e8`,
flags `0x04`, and counts `accessor=0`, `gate=1`, `vcall_pre=0`,
`vcall_post=0`. The captured gate fields are request `+0x94 = 1`, signed
request `+0xB0 = 0`, global word `0`, and caller word `0`. Native therefore
took the request-94 alternate arm and never entered the probed CRGB
noise-reduction VCALL in this exact cell.

The original v3 post-run verifier exited 98 because it required LF while the
Windows helper emitted CRLF and it did not enumerate the observed gate-only
state. This was an offline classification defect after both native sessions,
not an oracle failure. The original scripts, exact CRLF bytes, attempts,
TIFFs, source, logs, preflight, and pristine cleanup report are preserved in
`research/evidence/c519_noise_filter_bias_zero_v3/`; its independent verifier
accepts only the recorded bytes.

The renderer admits only `ApplyDust=true, NoiseFilterBias=0` on the existing
plain 40x24 baseline cell. A missing `ApplyDust`, false, another bias, another
dust/profile combination, an active noise VCALL, or another geometry remains
rejected.

## EnhancedShadow, SoftProof, and VignetteAmount

An eleven-cell selected-record campaign isolates `EnhancedShadow`,
`SoftProof`, and `VignetteAmount` on the plain 40×24
FilmType-1/FilmCurve-2/Gamma-2.2 baseline. Every source retains outside-C519
SHA-256
`63cdd8746c8f687de7d2a22d374e4e83ca9257ab0b94dade2350f4b8b9b3b258`.
Each cell was rendered in three serialized cold sessions: an unmodified
reference, a transparent selected-state plus three-stage RGB-chain capture,
and a complete 3×16,384 serializer-LUT capture. All 33 sessions completed
once, without retries. Every hooked TIFF was byte-identical to the cell's
reference, and every captured-table replay matched at 0/2,880 components.

The state hook records exactly 15 initialized bytes using
`<4sBBBII`: the `CDF1` header, selected `EnhancedShadow` byte at `cfg+0x518`,
selected `SoftProof` byte at `cfg+0x11EE`, selected `VignetteAmount` dword at
`cfg+0x1248`, and selected `Mode` dword at `cfg+0x970`. No pointer, padding,
or neighboring storage is included. It establishes missing-field defaults of
`false`, `false`, and `100`, respectively.

All eleven cells share the same complete three-stage RGB chain, SHA-256
`798cad33305b74924ae20017d0e5a836e28b5672ba64fbe6c2f5e2217ffbaa59`.
The output classes are:

| Selected cell | Effect | Native TIFF SHA-256 | Native output SHA-256 | LUT SHA-256 |
| --- | --- | --- | --- | --- |
| Mode 1, fields missing | baseline | `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e` | RGB16 `4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265` | `9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743` |
| Mode 1, `EnhancedShadow=false` | baseline-identical | `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e` | RGB16 `4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265` | `9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743` |
| Mode 1, `EnhancedShadow=true` | active captured table | `bd719a22801446c492aa071c2fd1455085fecf241581d26c4345823cd40f2724` | RGB16 `a843a53e6e7be408e7d30d2944a5c551deca301875ca96a1617aefc5097020d6` | `0ae192e76ece3c95433b4effd15ee593a3f9f98b859b22bd452a562f974c1cdc` |
| Mode 1, `SoftProof=false/true` | baseline-identical | `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e` | RGB16 `4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265` | `9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743` |
| Mode 1, `VignetteAmount=0/100/200` | baseline-identical | `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e` | RGB16 `4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265` | `9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743` |
| Mode 1, explicit false/false/100 defaults | baseline-identical | `b58cf80657d8e8dc65a3b57c4aae45eca40b8ff39d57499990c370a96bcf395e` | RGB16 `4c474596c8b68a896df48d9147ae32e9e9473d622a57ba1eab5b6b1b508a9265` | `9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743` |
| Mode 0, `SoftProof=false/true` | baseline-identical RGB8 | `e6ad1f12a7dba954c0fd6a9d4460df88746bc03abf0092aac4d18f1db39330c1` | RGB8 `200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c` | `9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743` |

Mode-1 baseline decoded RGB8 has SHA-256
`200850a804c379f58d896268e64f18f52f5cd9bc52338883b7f84f60bbd5ac6c`.
`EnhancedShadow=true` instead produces decoded RGB8 SHA-256
`ccb60dc0a9bbf6e09127fdc87c010f8fa5c8206687427b4a1afa8beb9e0f81a3`.
It changes 48,062/49,152 LUT values, 1,828/2,880 native RGB16 components
(maximum absolute delta 4,196), and 803/2,880 decoded RGB8 components
(maximum absolute delta 17). Its captured LUT replay is exact.

The Python boundary therefore admits only eight new Mode-1 signatures:
isolated strict Boolean `EnhancedShadow` false/true, isolated strict Boolean
`SoftProof` false/true, isolated strict integer `VignetteAmount` 0/100/200,
and the combined explicit false/false/100 defaults. Mode 0 admits only the two
isolated strict Boolean SoftProof signatures. All ten public CLI outputs
compare against their native references at 0/2,880 components with maximum
delta zero. `VignetteAmount` is proven inert only while this fixture's
lens-correction consumer is disabled; the campaign does not establish an
active-vignetting implementation. Wrong types, other values,
`EnhancedShadow` or `VignetteAmount` in Mode 0, uncaptured cross-combinations,
any other optional control or USM bundle, and any other geometry fail closed.

The compact offline-verifiable bundle is in
`research/evidence/c519_default_fields_v1/`. Its retained final verification
JSON has SHA-256
`7cdedc843b13f66244581269be696c568fc997798110a96f1a4d6a30305d742e`.
