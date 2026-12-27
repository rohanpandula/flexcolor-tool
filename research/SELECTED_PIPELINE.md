# Which selected settings survive the full pipeline?

The retained 40×24 B4C3 cases distinguish applying already selected anchors
from calculating new ones. In the stored Portra case, switching both
RemoveCast flags off still preserves the unequal channel endpoints. Replacing
them by the minimum shadow and maximum highlight changes 535 of 2,880 RGB16
components. Automatic endpoint calculation remains open.

## Reproduce the December 27 check

Run from the repository root. The data is portable. Each campaign verifier
checks the original records, controls and provenance. The second command
checks the Python pipeline against their data.

```sh
for verifier in research/evidence/*/verify.py; do python3 "$verifier" || exit 1; done
python3 -m research.verify_selected_pipeline > /tmp/selected-pipeline.json
cmp /tmp/selected-pipeline.json research/selected_pipeline_evidence.json
python3 -m research.verify_c519_sources
python3 -m pytest -q test_selected_pipeline.py
```

[The report](selected_pipeline_evidence.json) lists each group and label.
The corresponding `research/evidence/c519_<group>_v1/` directory holds the
source, control and native hashes. Noise filter bias uses v3. The verifier
reconstructs the complete original FFF using its original C519 allocation,
checks its SHA-256 and reads the selected record through the actual parser.
It uses neutral curves and anchors only for fields missing from these specific
fixtures. Supplied values override those defaults.

| Comparison | Result |
| --- | --- |
| Original FFF through final raster, public RGB8 path also checked | 37 cases matched, 33 RGB16 and 4 RGB8 |
| Original FFF through final raster, offline only | 7 cases matched, 6 RGB16 and 1 RGB8. Both public entry points rejected every case. |
| Complete raw chain from source | All 43 available comparisons matched at demosaic, correction and serializer input, including low bits. The dust case has no saved chain. |
| Generated versus captured lookup tables | All 49,152 words matched in each of 37 cases with tables, including the seven rejected cases |
| Radius 10, counted separately | Reconstructed source, three-stage chain and decoded RGB8 matched historical hashes. No original TIFF was available. |

The 44 comparisons include repeated baselines. There are **41 distinct source
hashes, three distinct captured table sets, three distinct chains and six
distinct rasters**. The two groups of 37 above overlap. These counts describe
the same data from different stages.

For metadata and default-field experiments the verifier looks up complete
TIFF bytes by the recorded file SHA-256. The matching containers also occur
in the historical Gamma 2.2 Mode 0 and Threshold bundles. This recovers
native-depth comparisons even where a campaign stored only decoded RGB8.
There are 43 cases with a matching TIFF and one with a saved RGB16 raster
only (EnhancedShadow enabled). Five distinct TIFF files cover the 43 cases.
No native bytes are generated or replaced.

For these 40×24 captures the generated table receives the corrected 16-bit
code shifted right by two. The output is the resulting 14-bit word shifted
left by two for native RGB16 or right by six for native RGB8. The public
RGB8 result also matches the high byte of each admitted RGB16 raster.
The comparisons keep these output formats separate. The research packing
check does not enable rendered RGB16 in the CLI.

## Additional original C519 sources

The [recovery manifest](c519_recovered_sources.json) supplies 44 further
settings changes against the same original baseline. The source digests were
already in [the settings ledger](C519_SETTINGS_BOUNDARY.md), and the decoded
RGB8 references were already in `test_cli.py` at commit `9ab0d6f`. The newer
synthetic test builder uses the same settings and mosaic in another TIFF
layout. It cannot establish original file identity.

[The second verifier](verify_c519_sources.py) checks the baseline, all bytes
outside C519 and each complete reconstructed FFF. XML dictionary order
matters. The installed Portra points put `DY` first. The true USM and dust
flags use the eight-byte text `<true />`, matching the width of `<false/>`.
Changing the spelling or reordering a point can preserve the selected
numbers and still fail the file check. Preserve dictionary order when
handling this manifest.

All 44 produced the previously recorded decoded RGB8 hashes, covering 20
distinct outputs. For the 19 cases explicitly recording the same baseline
TIFF digest, the verifier also checks every RGB16 word against that retained
TIFF. The other 25 comparisons are decoded-hash checks only. The calculation
starts at the public corrected RGB14 boundary and composes the settings
separately from the public RGB8 renderer, using shared arithmetic primitives.

Across both verifiers there are 86 distinct 40×24 source files after including
the separate radius-10 record. The public RGB8 renderer matches the recorded
RGB8 pixels or hashes on 79. The other seven match from source only in the
offline experiment below. These counts overlap the graph and CLI test suites.
Many cases share a mosaic, processing stages and even the complete TIFF.

### How independent are those results?

All 86 files use **one 48×32 raw mosaic** with a 40×24 active region.
Removing the C519 allocation gives the same SHA-256 in all 86, recorded
as `outside_c519_sha256` in the recovery manifest. The SHA-256 of the
row-major big-endian B4C3 words is
`2be0847e43269be8145769427a76b0f3d6a73c3a9f5a3b96e6c730942a83b770`.
This isolates changes to saved settings. It provides no new information
about adapting to a different negative.

Deduplicating by full FFF digest, with each file assigned its strongest
recorded comparison, gives the following counts.

| Source files | Matching native TIFF | Native RGB16 raster only | Decoded RGB8 hash only | Total |
| --- | ---: | ---: | ---: | ---: |
| Public renderer checked | 52 | 1 | 26 | 79 |
| Offline only | 7 | 0 | 0 | 7 |
| Combined | 59 | 1 | 26 | 86 |

Five distinct TIFFs cover the 59 file matches. For counting repeated
results only, take the high byte of each RGB16 word and compare decoded
RGB8 digests. There are 25 distinct results. The baseline RGB8 digest occurs 54 times,
including all seven offline cases. The high-byte comparison is additional
to the original native-depth checks above.

## Seven settings tested offline

Each rejected source has an admitted control in the same campaign.
Rewriting exactly one selected integer in the original C519 record must
reproduce the recorded SHA-256 of the entire control FFF. A second change
such as adding EV 1.5 fails this check.

| Original setting | Matching control | Mode | Sources |
| --- | --- | --- | ---: |
| Threshold 0 or 65535 | Threshold 128 | 1 | 2 |
| ColorModel 1 | ColorModel 0 | 0 and 1 | 2 |
| streamableVersion 0, 10 or 12 | streamableVersion 11 | 1 | 3 |

The verifier takes the crop geometry from the verified control. It uses the
untouched original mosaic and its selected settings to test whether the
changed field leaves pixels unchanged in this particular case. All three
predicted stages match every 16-bit word. The table indices come from the
prediction. The native stage bytes serve only as comparison data. Flipping
a low bit in the last recorded stage fails the check even though the final
pixels would be unchanged.

These isolated results leave the public boundary intact. They cannot settle
other ColorModel branches, Mode 3 thresholding or alternate file versions.
The CLI checks also preserve existing RGB8 and X5 destinations on rejection.

## Counterexamples

All rows below change one assumption against a preserved native RGB16 output.
A zero table count for EV or radius reflects where the changed processing
occurs. It alters the indices supplied to the same table.

| Wrong assumption | Changed LUT words | Changed RGB16 components | Largest absolute error |
| --- | ---: | ---: | ---: |
| Broadcast stored shadows | 19,671 | 318 | 13,728 |
| Broadcast stored highlights | 16,586 | 286 | 16,128 |
| Broadcast both | 30,492 | 535 | 16,128 |
| Use each channel's own Gray output | 18,152 | 285 | 2,048 |
| Ignore EnhancedShadow | 48,062 | 1,828 | 4,196 |
| Ignore radius 2 | 0 | 264 | 10,376 |
| Ignore EV 1.5 | 0 | 1,192 | 65,296 |

The rejected cases are explicit Threshold 0 and 65535, ColorModel 1 in
Modes 0 and 1, and streamableVersion 0, 10 and 12. Both public entry points
must continue to reject them. A changed table word fails the test even if
no image pixel uses the changed entry.

## Missing observations that would distinguish the remaining rules

These are evidence requirements for evaluating separately available records.
All require the actual selected state, source identity, profile and calibration
controls, and the complete native output for the same input.

| Question | Distinguishing observation |
| --- | --- |
| Does initialization use fixed profile anchors or image statistics? | With no stored histogram, compare two inputs sharing a profile and central patch but with different asymmetric channel tails. Compare selected endpoints and base values, then the patch output. Repeat with explicit anchors as a control. |
| When does RemoveCast share endpoints? | On the asymmetric input without stored anchors, compare each Boolean pair with the per-channel and shared extrema. The saved pair tests above cover only replay after selection. |
| Does the color manager alter Gray? | For Gray [128,128,127,128] and a nonneutral profile, compare the three observed GrayIn/GrayOut pairs and full tables against common 127, rounded 128 and channel-specific outputs. All existing typed manager captures have neutral 128→128. |
| Where are exposure and white balance rounded? | A combined 1.5 EV, 3200 K, nonzero Tint case with dark odd codes and near-clipping values on all four phases would separate two shift-and-clip operations from a single product. The individual captures cannot establish their interaction. |
| How do noise and dust combine? | For an isolated chromatic edge, compare adjacent radii around 2, the filter disabled, then dust with nonzero bias. First divergence in the prefilter, corrected image or serializer distinguishes the active stage. The recorded zero-bias case bypasses the noise call. |
| How do disabled Histogram and active curves combine? | A nonidentity master gradation with Histogram disabled and stored Gamma 2.2 would distinguish suppression of only histogram and Gamma from suppression of the entire curve group. |

The historical evidence uses the compatibility-patched prehook baseline.
No new native runs, device operations or admission expansions are involved.
