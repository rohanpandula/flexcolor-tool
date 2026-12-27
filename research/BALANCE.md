# Where the color balance comes from

A scanner preset, a camera-back white point and a camera photographing a
negative solve three different problems. Use the input that matches your job.

| What you have | What to do |
| --- | --- |
| A supported scan and its original edits | Use `flexcolor fff` for exact replay. |
| Another negative from a known setup | Pass `--tone-profile setup.xml` or `--tone-profile reference.fff` to `auto-negative`. Levels are measured again. |
| Three known Gray inputs | Pass `--gray-rgb R G B`. The first master slot is omitted. |
| A known neutral surface | Use `--neutral-rect X Y WIDTH HEIGHT` on a color frame. One pixel is allowed. |
| The same negative photographed and scanned | [Measure the rig](PAIRED_PATCHES.md), then check a second pair before relying on the profile. |
| A camera photo without a scanner reference | Use the ordinary automatic preview. It estimates the film base and midtones. |

## One scan with Gray withheld

The [inventory](gray_provenance.json) covers 114 settings files and 39
history records on four distinct scans. There are 90 color-negative files
with 86 different RGB Gray triplets. No color-negative triplet has three
equal values. All four generic Negative RGB and CMYK setups use 94, 92, 90.
Their common target is 92. All 39 history records have temperature 0, tint
0 and EV 1, including records with different Gray values.

For a more stringent check, [withhold Gray](gray_replay.py) from the original
and edited records of the public Kodak negative. Match the film type, all
four shadow and highlight settings and all seven gradations of the original
record against the installed profiles. Exactly one file qualifies,
`Kodak_VPS_III_160.xml_2`. Import just its Gray and preserve the actual
selected record's edited endpoints, curves, color controls and sharpening.

| Test on the same 4877 × 4916 source | Result |
| --- | --- |
| Profile predicts RGB inputs 133, 143, 124 | All four history records agree |
| Computed curve tables | Same hash as the retained 49,152 entries |
| Full image with the predicted Gray | Same hash as the retained 71,925,996 decoded RGB8 components |
| Reset only Gray to 128, 128, 128 | 38,789,415 components change, with a maximum change of 13 |

These [results](gray_replay.json) support retaining that setup's midtone
balance through those edits. This retrospective check uses one known case
and an archived pixel hash. It cannot identify film stock from a photograph
or establish what the Auto button did. The modern custom negative contains
128, 128, 128, absent from the installed color-negative setups. A forced match
to the closest stock would lose that distinction.

## Scanner controls

The [static check](auto_level_regions.json) compares 87 regions across the two
archived program images. It reads both files as data.

- The histogram reset at `0x702D6A80` puts 128 in all four Gray slots.
  It is reached from initialization and from the reset path at `0x7016F370`.
- The observed Auto dispatch at `0x7016F311` calls `0x702DBE30`. The final
  loop at `0x702DC120` writes three shadow and three highlight values.
  Its endpoint synchronization uses the related master and channel limits.
  These stores do not assign new Gray inputs. We have no native before/after
  Auto pair proving what all other handlers or devices do.
- On the scanner picker branch, `0x70024B56` shifts each 14-bit value right
  six bits. With selector 1 the cast-sharing logic for the two endpoints is
  bypassed. `0x70024CDD` stores three individual bytes as words at correction
  offsets `0x538`, `0x53A`, `0x53C`. The master at `0x536` stays separate.
- For negatives, `0x702D4840` sets the common output anchor to the truncated
  arithmetic mean of the three input bytes. Each channel gets its own
  piecewise quadratic curve. The master does not enter that mean. The
  output anchor is a construction point, so quantization, existing curves
  and clipping can affect the actual final sample.

The [scanner guide, pp. 87–91](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=87)
describes Auto broadly and gives a separate manual picker procedure. A
reading near 150 is guidance for selecting a surface. The recovered common
target depends on the actual RGB sample.

### Reuse a balance or measure one

```sh
flexcolor auto-negative frame.fff --tone-profile reference.fff
flexcolor auto-negative frame.fff --tone-profile stock.xml --gray-rgb 133 143 124
flexcolor auto-negative frame.ARW --neutral-rect 1200 900 20 20 -o measured.tif
```

Tone transfer reads the selected record of a direct scanner FFF or one XML
setting. It requires the matching film type and an enabled histogram.
It takes Gamma, Gray, Gradations, ApplyCurves and EnhancedShadow. It ignores
the saved endpoints, crop, input profile, saturation, lightness and sharpening.
The exact renderer remains separate.

The patch is in **full source coordinates before rotation**, inside the
requested crop. Use a neutral midtone such as a photographed gray card.
Clear film at the edge measures the film base and serves a different purpose.
The tool resets only Gray for this measurement so it does not stack an old
balance on the new one. It evaluates full-resolution pixels after the other
preview curves. It excludes pixels with any clipped RGB8 channel and samples
the median 14-bit value in each channel before shifting right six bits.
The same usable pixels produce the after reading. If none qualify, pick
another area. JSON includes `gray_reset_rgb8`, `after_rgb8`, sample counts,
`gray_source` and `gray_target`. Larger rectangles, clipping rejection and
the reset are our measurement choices. The actual FlexColor preview buffer
and picker aperture have not been captured.

An explicit RGB setting or patch replaces any preset Gray and disables the
camera estimate. On a plain uncalibrated camera preview the shared transfer
still applies. For reproducibility use the same setup and mapping when
reusing a measured triplet. Without a patch, stock or calibration, the
existing [camera estimate](AUTO_LEVELS.md) is unchanged.

## Camera-back white balance

The [camera controls](https://cdn.hasselblad.com/d85c569e-0fa4-43c6-899c-0835dbf84ea9_flexcolor-4.5-addendum.pdf#page=21)
use temperature and tint. In the camera branch at `0x70024AD2`, a neutral
sample gives gains equal to the largest channel divided by each channel.
The downstream gain converter at `0x705970C0` reconstructs the relative
white using the minimum gain divided by each gain. Apply the selected
flash matrix with columns scaled by the flash white vector and map the
result to CIE 1960 u,v. Interpolate reciprocal temperature between the
bracketing isotherms. For tint, interpolate their **unit directions**,
normalize the interpolated direction again, and project the displacement
from the interpolated point onto it. The calculation uses the original
weight before the final integer Kelvin conversion.

```sh
python3 -m research.camera_balance --profiles "$FLEXCOLOR_RE" --ids 7 0 --gains 1 1 1
python3 -m research.camera_balance --identity --picker-rgb14 8192 8192 8192
```

The IDs above illustrate a camera-state lookup. The [calibration report](CALIBRATION_PROVENANCE.md)
covers the observed identifiers, profile availability, matrix arithmetic,
grid and eight exports. The diagnostic fails if the requested table is missing.
Use `--identity` explicitly to study that control. It models 90 through
600 reciprocal megakelvin and omits UI tick rounding and the intermediate
double inversion. Calculated tint is a prediction. We have no saved tint
readout from this picker.

The [round-trip checks](../test_balance_evidence.py) take eight recorded
temperature/tint settings, including two equivalent 3200 K states. Inverting
their integer gain triples recovers continuous temperature within 1 K and
tint within 0.000025. Truncation and gain quantization are lossy. For example,
at 3200 K and +0.01 the continuous forward gains return 3199.783 K, while the
stored integer gains return 3200.185 K. These controls do not reveal where an
automatic camera routine would select a neutral object. Feeding Sony film
transmission directly into this camera-back calculation would also treat
the film mask as part of the scene illumination.

## Reproduce

With the environment from [the handoff](../HANDOFF.md), run from the source folder.

```sh
python3 -m research.gray_provenance | cmp - research/gray_provenance.json
python3 -m research.gray_replay --negative "$FC_PUBLIC_SAMPLES/color_negative.fff" \
  --profiles "$FLEXCOLOR_RE" | cmp - research/gray_replay.json
python3 -m research.auto_level_regions --installer "$FLEXCOLOR_RE/FlexColor.dll" \
  --prehook "$FC_ORACLE_ROOT/FlexColor.dll.prehook" | cmp - research/auto_level_regions.json
python3 -m pytest -q test_auto_balance.py test_balance_evidence.py test_gray_provenance.py \
  test_calibration_matrix.py test_paired_patches.py
```

For an independent test of Auto, keep the extreme patches, selected crop and
setup constant and vary the midtone hue. Repeat with two setups differing
only in Gray. Save untouched before/after settings, the exact analysis raster
and the full export for each action. Compare Auto, 3F Auto Levels and the
manual picker separately. Our spatial and histogram branches preserve the
setup across this synthetic hue change. A real scene-driven Gray change under
those conditions would falsify preset inheritance for that path.
