# Can raw exposure make standard Auto give the desired midtones?

**The two named Sony rolls now have a better source of exposure information. Their light records let us estimate how much light reached the camera without requiring visible clear film. This does not establish X5-equivalent pixels.** On the current model the dark Sony frames remain dark with the standard preset, even after allowing a very wide range of scanner gain and black offset. For the Fuji roll the existing reference from other negatives is still the best supported option.

## What the scanner files establish

The [scanner file tests](SCANNER_RAW_BOUNDS.md) reproduce all 1,608,978 RGB components of the two genuine color-negative embedded previews by averaging encoded scanner values. They also find evidence for a square-root stage in three 848 scans. The 949 by itself gives a weak signature. Moving the nominal pedestal between 0 and 70 barely changes the dark previews. An exposure multiplier plus a common offset does not reconcile all three channels of the measured 949 base with the candidate spectrum.

Using the original preview and current crop in each file, I read its tone record and compared the same pixels three ways in the local reconstructed graph. Brightness is the median weighted sum of RGB8 codes, using weights .2126, .7152 and .0722. This is a display proxy before sharpening and output profile conversion.

| Existing acquisition | Standard preset, fresh Auto | Stored setup, fresh Auto | Stored settings including saved levels |
| --- | ---: | ---: | ---: |
| 949 Superia, history 0 | 5.140 | 6.634 | 33.276 |
| 848 color negative, history 3 | 24.491 | 25.481 | 24.944 |

On the 949, 60.0% of standard Auto samples are below 8. The standard interpretation of a genuine scan can be dark too. The desired brightness, a particular saved edit and what Auto selects are different pieces of information. These photographs are independent controls. Neither is an X5 or a camera match.

## Camera measurements and assumptions

- [Sony](ABSOLUTE_CAMERA_CHECK.md) uses the actual three flat ARWs, gain maps and recorded light times for each named roll. Bind each capture to its three filenames, active reference session and applied pulse lengths. Project the flat and film into the same linear camera units. Use the central median of the corrected flat multiplied by film pulse divided by flat pulse. This estimates the illumination with no film present. It assumes proportional light output, stable optics and unchanged sensitivity. The extra open-looking shot gave 8.8% less projected red than this model, and green and blue clipped at the center.
- Fifty measured Sony edge estimates divided by this open-gate estimate have medians .469, .154 and .087. The selected UltraMax preset predicts .581, .243 and .120 in the assumed camera bands. Normalizing to a clear edge alone would discard that difference. In the new path the input to the existing optical density model is linear camera signal divided by the projected open gate times the nominal mask in the denominator. Thus the measured mask difference is carried into the stock model. Treating this discrepancy as additional film density is a hypothesis. It need not represent only the film.
- [Fuji](FUJI_REFERENCE.md) retains the existing Pro Image 100 calibration from other frames on the same roll. The November log records peak readings. The two older reference sets clip and neither is the matching flat. The selected frame is never a donor for its own estimate. This is a relative reference. It still assumes the nominal mask.
- [The spectral check](RAW_SPECTRAL_CHECK.md) shows that several possible film spectra can give the same camera observations and different scanner values. Three inverse models and five equally anchored sensor hypotheses span median ranges of 170 / 196 / 117 codes for Sony and 204 / 226 / 125 for Fuji. The shared ICC chart and 949 negative constrain different parts of the calculation. They cannot identify this X5's lamp, filters, exposure and negative response uniquely.

## Reproduction path

[Raw Auto](raw_auto.py) produces a fixed scene field per exposure hypothesis. In each channel the model predicts scanner transmission t. With 949 base code A and modeled Superia transmission s the pre-offset signal is `L = t (A² / 16383 − 35) / s`. The alternate white-line test uses `L = 17406 t`, assuming identical integration against calibration white. It does not establish the actual integration ratio. The encoded estimate is `round(sqrt(16383 min(16383, L + 35)))`. Technical TIFFs store 0–16,383 unshifted in uint16. They are not scanner 3Fs.

For previews only, measure scanner Auto on the reduced estimated raster and the chosen crop. Use the [recovered Auto path](SCANNER_AUTO_ROUTE.md) with the effective settings of Negative RGB standard. The selected Gray is 94 / 92 / 90, Gamma is 2, the seven editable gradations are straight identity lines and both Auto percentages are zero. Each channel gets its own measured shadow and highlight. The manufacturer's built-in negative transform still operates. No picture-only rendering, target median, curve fitting or paired scan enters this path. The package exports a separate local verification tool that reads the TIFFs, repeats Auto from the full original preset and checks every channel of every preview.

| Full frame | Other frames and 949 | Camera reference and 949 | Camera reference and 17,406 | Upper bound with variable gain and offset |
| --- | ---: | ---: | ---: | ---: |
| Sony 38 | 0.93 | 2.43 | 3.15 | 10.68 |
| Sony 43 | 8.94 | 13.46 | 16.15 | 34.26 |
| Sony 51 | 45.02 | 57.76 | 64.34 | 101.26 |
| Sony 81 | 38.25 | 45.17 | 48.81 | 73.49 |
| Fuji 2 | 125.57 | 125.57 | 131.88 | 168.71 |
| Fuji 9 | 118.63 | 118.63 | 127.39 | 171.34 |
| Fuji 18 | 89.45 | 89.45 | 98.14 | 142.15 |
| Fuji 29 | 150.35 | 150.35 | 156.78 | 194.17 |

Each row uses one fixed scanner crop and output orientation. The sampling stride along each dimension is the greater of one and the integer length divided by 400. The last column is an intentionally loose ceiling for the second field. No one exposure need attain it. The previous picture-only print medians on the same Sony grids were 73.78, 81.52, 123.25 and 113.57. These earlier numbers are a comparison of appearance, never ground truth.

## Why the exposure bound holds

The [implementation](exposure_envelope.py) covers a continuous family of independent per-channel linear gains g from 1/16 to 2 and pedestals b from 0 to 128. It assumes fixed linear field L, ordinary nearest-integer square-root encoding, successful spatial Auto, fixed reduction and meter rectangle and the standard tone choices above. No bound is claimed for new spectral fields, different film assumptions, spatial gain changes, other presets or clipping earlier in the physical device.

1. Write N = 16,383. The negative transfer on decoded counts is `F(x) = N max(1 − x/N, 0)^5` for nonnegative x. It decreases and is convex. Put `d = 1 − b/N`. Then `F(gL + b) = d^5 F(gL/d)`. Divide all values by the common factor d⁵ and cover the effective gain g/d with 1,024 log intervals. The normalization removes that factor.
2. Rounding the square root changes decoded counts by at most `1 + 0.25/N` before this rescaling, hence by less than two counts afterwards. Hard clipping can only lower the decoded input relative to an unclipped high value. Flooring the encoded preview averages only lowers them further. The square of an average cannot exceed the average of the squares. Convexity therefore bounds each 3×3 window from below by applying F to the underlying linear mean at the upper interval gain, plus two counts inside F. The transfer truncation and two three-sample mean truncations lose less than `3/d^5` levels. Subtract five for margin, flooring the bound at zero.
3. The largest underlying window mean gives a lower bound on the shadow endpoint. The smallest mean gives a lower bound on the highlight endpoint. For an individual pixel use its linear signal rounded down to a whole count at the lower interval gain, subtract two and apply F. If the input becomes negative, the bound already permits full output. Decreasing either endpoint can only increase the clipped normalized fraction. For a nonpositive bound on the span allow full output.
4. Take the maximum across all intervals for each pixel and channel. Allow 0.01 code for float32 normalization and round upward. Use a cumulative maximum of the standard tone tables up to that value. The final slope limiter can only reduce output. Taking the median of a positively weighted sum preserves an upper bound. These relaxations let different pixels use different maximizing exposures, making the ceiling conservative. Random integer replay tests cover both reduction factors, clipping and extreme settings.

## Testing changes in spectral response

For a separate test, area-reduce the registered, corrected stacks to one sixth in each dimension. Remove the outer fifth on every side before measuring Auto. This tests photographs without visible edges and changes the crop and resolution relative to the table. The 52 Sony and 34 Fuji pictures exclude two near-blank Sony ends and two Fuji capture failures. The earlier picture-only method supplies a comparison number after the estimates are made.

On these 52 Sony crops the old roll reference produced a median 23.57. Using the camera light reference produced 31.61. Equal integration gave 35.20 and applying one quarter of the nominal gain gave 46.82. The median previous picture-only print was 95.38. On Fuji the roll, equal integration and quarter-gain medians were 90.96, 97.69 and 120.64. Matching the median of a collection would not validate a scanner gain.

I also rebuilt the fixed density polynomial for each combination of the five DINS scanner hypotheses in [the component fit](x5_candidate.json) and the two camera band functions `bands` and `curve_bands` in [the film model](rgb_film.py). Each used the same 949 anchor, selected stock and camera reference. No photographic tones were fitted. Across 860 different replays the typical range of a frame's median was only 1.78 levels on Sony and 4.39 on Fuji. Even taking the highest of the ten exposure ceilings, the earlier picture-only comparison was brighter for 50 of 52 Sony frames and 2 of 34 Fuji frames. The sensitivity test used 128 intervals per combination. The single-model reduced test used 256. Passing a ceiling never proves that a suitable gain exists.

The missing independent measurement is the effective X5 response across known color and density samples. An authenticated model 15 scan of a measured transparency target could test that transfer without pairing any of these photographs. Even an exact camera-to-scanner transform would still leave the factory Auto decision dependent on scene content, framing and selected settings.
