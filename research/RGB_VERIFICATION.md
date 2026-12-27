# What changed the midtones

Use the linked preview for transmission color at a similar brightness to the chart preview. The original chart and trial commands remain available. None measures an error against a finished FlexColor export.

```sh
python3 -m flexcolor auto-negative frame.ARW --density-x5 research/sony_transmission.json "$ICC" --chart-midtones research/sony_skier.json --rotate 90 -o linked.tif
```

The command decodes the A7CR once. It separately meters the two projections at full resolution using the same border, crop and level controls. The chart calculation supplies one number, the output value of Gray. The transmission calculation still supplies its own three Gray inputs, scanner codes and endpoints. The new option requires the same modeled camera base and film midpoint in both station files. It rejects competing midtone options and tone profiles. Processing takes two passes. Leave off `-o` for measurements. Existing files are protected. This is a deliberate intervention in the preview curve. It does not imply native FlexColor chooses that value.

### Why it got darker

In the previous trial, the conversion of clear film and a modeled typical gray into scanner codes changed. The automatic black and white points changed with those codes. That placed the stock reference at different RGB values on the inverted scale. The Gray constructor normally takes the integer mean of the three inputs as the output target. In the portrait those three values went from 62, 131, 134 to 77, 91, 89. The mean dropped from **109 to 85**. Scene balancing alone did little to undo that change. Even the stock values were already at 109 and 85.

All 16 combinations of the two projections, endpoints, Gray inputs and output targets were evaluated on identical samples. In the portrait the mean chart midtone was 121.90. The older transmission trial gave 97.01. Changing the output target alone raised it to 119.89. The table gives mean **absolute** differences, so opposite errors do not cancel. This intervention is conditional on keeping the other three choices fixed. The controls interact. [All swap orders and results](midtone_check.json) include a separate average of marginal effects across the 24 possible orders.

| Full-resolution metering | Chart / trial targets | Earlier trial error | Linked error |
| --- | --- | ---: | ---: |
| 1, scene correction declined | 111 / 84 | 30.32 | 6.65 |
| 2, manual edge | 126 / 102 | 21.97 | 1.83 |
| 3, portrait | 109 / 85 | 24.90 | 3.95 |
| 4, large remaining RGB difference | 95 / 74 | 21.71 | 5.76 |
| 5, difficult brightness difference | 109 / 78 | 39.90 | 11.11 |

Midtones are fixed by the chart result on the metered area. For each sampled pixel compute Y′ = 0.2126R + 0.7152G + 0.0722B in output code values and include 64 ≤ Y′ < 192. This is a brightness proxy out of 255. Samples above use every 12th row and column after full-resolution levels. Cases 4 and 5 were chosen after seeing the roll test. In case 4, linked RGB error remained 15.57 levels despite much closer brightness. The chart's brightness is the explicit target of the experiment. Closeness to it is an internal consistency check.

In a separate faster test on one roll, subsample every tenth row and column **before** computing levels, then measure every third pixel in each direction. This changes the level neighborhoods. The portrait targets at that scale were 106 and 84. With a fully automatic border, median per-frame brightness error fell from 21.86 to 4.00 on 29 frames. A same-roll color reference recovered six more, two needed manual rectangles. Across all 37, the median fell from 20.86 to 3.13. All 37 improved in this comparison. A second control using a square root and unit gain instead of the previous 2.2 root and fitted gain gave 3.61. The linked version had the smaller error on 31 of 37. Neither result establishes true scanner exposure.

### What the RGB captures measure

We measured the camera's response under each of three separate lights. Subtract the black pedestal of each Bayer site after averaging inside 64 by 64 pixel tiles. Normalize by the usable sensor range and give the two green sites equal weight. Keep the center after dropping one fifth from each edge. Exclude tiles where a single site clips in any exposure or any intended channel falls outside the open interval 0.01–0.90. Compute the median response relative to the intended channel per frame, then take a median over training frames. Rows are camera R, G, B. Columns are red, green and blue illumination. The result includes the light, optics and material in the gate. It has no wavelength axis.

On separate captures compare the fitted matrix to observed ratios. Also add the three measurements numerically and solve for the individual signals. The error below is per-channel median absolute relative error on those recovered signals, with equal weight per accepted test tile. Repeated scenes are possible. The resulting percentages measure neither a camera-to-X5 transform nor an actual single white-light capture.

| Fit and test | Usable test sets | Tiles | Red | Green | Blue |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sony first 39 sets, test another roll | 16 of 17 | 87,840 | 1.57% | 1.57% | 1.09% |
| Same Sony fit, different day | 62 of 63 | 191,708 | 0.56% | 1.01% | 0.73% |
| Fuji first 18, test last 18 | 18 of 18 | 162,218 | 1.38% | 2.02% | 1.12% |

The Sony fit reduced the average absolute error of the six off-diagonal ratios on the second roll from 5.23 percentage points for the Wētā proxy at three assumed wavelengths to 0.54. This tests relative band response. The assumed wavelengths and actual LED distributions remain uncertain. Do not insert that matrix into the Skier white-light preset. In the other-day Sony test 31.35% of arithmetic sums exceeded one in at least one channel. The Fuji figure was 8.15%. A real simultaneous exposure might clip. The 95th percentile of the Fuji green recovery error was 6.02%, with a maximum of 27.34%. See [matrices, counts and tails](rgb_validation.json).

Some dark or overexposed groups had very little usable area. In a further check, require at least half of the central tiles to qualify. On 152 additional Sony groups with this coverage, including some of the other-day tests, median errors were 0.88%, 1.40%, 1.01%. The off-diagonal ratio error was 0.96 percentage points against 5.58 for the three idealized proxy bands. This is a mixed set of tests, fields and possible repeated frames. These 152 sets cannot be counted as additional independent negatives. The coverage filter was chosen after seeing the tile counts.

A separate exposure sweep had unclipped red, green and blue fields at 1/6, 1/25 and 1/50 second respectively. The ratio of green to blue under blue light was 0.414, versus 0.451 in a later subject set. Unknown lamp settings, material and exposure conditions make a single hard-coded response unsafe. Both Fuji reference sets clipped in the center. Even with the same 1 s exposure, one Sony field had a weaker red reading than the film. None is treated as an absolute empty-gate reference.

**A real spatial check.** On another sequence, all eight A7CR captures used 0.8 s and ISO 100. Fit three scalar weights to the left side of one measured reference using three individual fields. Predict the right side of a second reference with three *other* individual captures. The median channel errors were 0.30%, 0.61%, 0.73%. Fitting three channel gains using the green field alone gave 0.72%, 1.08%, 1.79%. Repeating the reference itself gave 0.37%, 0.71%, 0.82%. The differences are small even for a repeated exposure. These are smooth fields. This test supports spatial consistency, without identifying a light recipe, film, full spectral response or an X5 conversion. [Field results](rgb_fields.json)

### Which files actually came from an X5?

The direct RGB14 Superia plane used for the [earlier trial](SPECTRAL_EVIDENCE.md) has acquisition model 12. This corresponds to **949** in [Flexdrum's model map](https://github.com/narrowstacks/flexdrum/blob/main/crates/flextight/src/model.rs#L40-L50). The three existing [Know-How Transfer samples](https://www.knowhowtransfer.com/how-to/resources/3f-system-revolutionary-pro-scanning-system-by-hasselblad/) have model 5, consistent with **848**. X5 is 15 in this third-party reconstruction. The ID is from [the source record](https://github.com/narrowstacks/flexdrum/blob/main/docs/re/3f-format.md#L459-L470). The name of the shared X5 & 949 ICC is insufficient to distinguish the scanner. The [FlexColor Reborn demo](https://github.com/zhoumengyang17/FlexColor-Reborn/blob/main/examples/demo_848.fff) declares simulation. Searches of raw sample catalogs, public issue threads and scanner repositories did not establish a second independent negative with known spectrum or a verified X5 target.

**Encoding clue.** A square-root encoding of integer 14-bit inputs tends to advance two codes per step near 4096. A 2.2 root predicts this near 4766. The 949 green histogram had a 12.71% odd-even imbalance near 4096 and 0.19% near 4766. Both 848 color samples showed a similar preference. The black-and-white example did not. The windows were examined on these same files. This is consistent with [the 848 acquisition description](https://github.com/narrowstacks/flexdrum/blob/main/docs/re/scan-flow.md#L329-L332). Rounding, resampling and exposure can alter the signature. It cannot establish the X5 response, or tell us to change the user's output Gamma control. [Scanner results and synthetic controls](scanner_encoding.json) list the Superia variant, black-and-white, negative and positive scans in that order.

Three sensor responses do not uniquely determine a spectrum. Different transmitted spectra can yield identical Sony values and different scanner values. A stock-specific dye model restricts the possibilities. Direct testing of the X5 estimate still needs independent evidence, ideally an existing X5 3F target with its measured transmission data and capture settings. No new or paired scans were made.

### Reproduce

Use the adjacent local package's private split manifests for the two-camera tests. They list already recorded exposures in R, G, B order. No photographs, personal file lists or proprietary profiles are committed. The original automatic preview and exact scanner renderer are separate.

```sh
python3 -m research.rgb_validation "$INVENTORY/sony-split.json"
python3 -m research.rgb_validation "$INVENTORY/sony-other-day-split.json"
python3 -m research.rgb_validation "$INVENTORY/fuji-split.json"
python3 -m research.rgb_validation "$INVENTORY/sony-coverage-split.json"
python3 -m research.rgb_fields R1.ARW G1.ARW B1.ARW reference1.ARW R2.ARW G2.ARW B2.ARW reference2.ARW
python3 -m research.midtone_roll "$ICC" frame.ARW --stride 1 --detail
python3 -m research.midtone_roll "$ICC" roll/*.ARW --stride 10
python3 -m research.scanner_encoding "$SUPERIA" "$SAMPLES"/*.fff
```
