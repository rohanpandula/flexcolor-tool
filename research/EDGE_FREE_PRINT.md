# Exposure and midtones without a visible border

**Use a picture-only print to recover dark negatives.** For a scanner-style experiment with a known roll, use the other frames to estimate its clear film and fit a custom set of curves. The measured factory Auto behavior remains available unchanged. Neither procedure needs an image from another scanner.

## Where the darkness comes from

Both named Sony rolls used the same recorded exposure and LED timing, with UltraMax 400 selected. The [capture audit](SONY_STOCK.md) identifies the Dock workflow. The three wavelengths in the older scanner model are still assumptions. The stock selection cannot prove the emulsion in the holder.

On Sony 38 the median green transmission is very close to the clear-film reference. The small bright lamp sets a far endpoint. The stretch leaves most of the room very close to black. On 43, the bright window plays a similar role. The [stage measurements](SONY_TONE_TRACE.md) show frame 38 dropping from 7.03 to 2.01 and then 0.93 on a 0–255 scale as the negative curves run. An alternative output color conversion did little to change that. The camera's raw brightness, amount of image density the negative contains and chosen print brightness are different quantities.

The [scanner Auto reconstruction](SCANNER_AUTO_ROUTE.md) retains Gray and Gamma and remeasures endpoints. Replacing a poor film reference can stabilize scanner inputs. It cannot by itself choose how bright a face should look. On these four Sony examples, changing just the reference moved the median by less than a quarter of one level.

## Three operations

1. **A reference from other negatives.** [Roll metering](roll_reference.py) leaves the entire requested frame out. Take the per-light log₂ median of the remaining measured edges in the same verified group, reject a triplet if any component differs by over 1/16 stop and recenter. Require at least five inliers, at least 75% retained, per-light median absolute deviation at most 0.025 stop and maximum absolute deviation at most 1/16 stop. These are empirical checks for the tested sessions. Single-strip donors remain uncertain. The local launcher binds the original filenames to the set number and calls this only for three named groups with consistent correction. Day folders alone do not establish a common setup. Do not transfer a reference across different illumination, aperture, processing or gain maps.
2. **A print made from the picture alone.** [Automatic balance](scene_balance.py) takes the registered, linear, black-subtracted per-light measurements, applying matching spatial gains where available. Only framing can use a recognized border. For an unrecognized holder, meter the central two thirds of each dimension. An explicit crop takes priority. Area-reduce the picture for measurements, exclude saturated or nonpositive cells and decline very low variation. In each channel subtract the 0.5th percentile of −log₂(signal) and divide by the span up to the 99.65th. A constant multiplication of one light translates both endpoints and every density equally. That shift cancels, provided the capture remains linear, unclipped and the crop stays fixed. These percentiles are print anchors, never a measurement of blank film.
3. **A custom FlexColor curve fit.** [Print fitting](print_curves.py) keeps the estimated scanner codes, measured Auto endpoints, selected Gray and EnhancedShadow. Replace the preset gradations for this print. Try display Gamma from 2 through 4 in half steps. For each, fit three monotone eight-point Bézier curves to the channel quantiles of the relative print using nonnegative increments. Rebuild the integer tables with [the selected curve graph](../flexcolor/selected_graph.py). The report includes all fitted fields. There is no adjustment to the factory software or existing settings. The fitted curves approximate the picture-only result because three independent tables cannot describe every cross-channel correction. This is our extra adjustment after Auto. It has not been observed as a factory decision.

The relative tone function is `x / (s + (1 − s)x)`, with normalized x clipped to [0, 1] and s bounded to [0.2, 2]. The chosen midpoint follows the scene, with more help for very dark frames. The color estimate favors the less colorful midtones, skips the adjustment if evidence is sparse and limits each correction to 0.08 at its strongest. It fades toward black and white. Thin negatives receive less saturation. The print uses RGB8 values 4 through 249. This is a rendering choice. Strong casts, subjects of one color, fog, underexposure, clipped channels and unusual crops remain difficult. Film grain and light unevenness become visible with the recovered detail.

## Validation on the private archive

Two rolls contain 54 indexed Sony triplets and one contains 36 Fuji triplets. Fuji 3 and 10 failed the existing consistency or registration checks. Among the remaining 88, 84 had a usable candidate border against which to compare a withheld estimate. The other four had no such reading, including two nearly blank end captures. Each number below is the median across eligible frames of the mean of the three absolute stop differences from that frame's own candidate reading.

| Group | Readings | Center 99.8th percentile | Other frames |
| --- | ---: | ---: | ---: |
| Sony 01 | 34 | 0.0302 | 0.0106 |
| Sony 02 | 16 | 0.5272 | 0.0051 |
| Fuji Pro Image | 34 | 0.2290 | 0.0103 |
| All | 84 | 0.1082 | 0.0097 |

Use area averages at one sixth of each dimension. The baseline uses the central 60% in both dimensions, excluding flagged cells. The 95th percentile of the other-frame error was 0.0384 stop. These numbers measure consistency with this camera meter. They include single-edge readings, thresholds selected using this archive and an earlier camera fit using the archive. For a blocked check, alternate signals and repeated frames see the [independent comparison](EDGELESS_TRIAL.md).

**Repeatability depends on framing.** For the 15 rotated repeats, use the same tentative field maps as the last two rows of that comparison. Fit the relative print separately on each matched interior rectangle. For each print take the median of each RGB component on that rectangle, then compare the two vectors using the absolute difference of their weighted brightness. The median across repeats was 0.35 levels. When the prints were metered on the central two thirds of each capture instead, the same matched rectangles differed by 6.86 levels. A small translation changes the highlights and shadows that enter the measurement. The earlier captures lack confirmed linked flat fields, so this sensitivity check does not justify attaching a map automatically.

**Physical crop test.** Remove the outer fifth of every side from the reduced camera images before fitting. Use only the remaining arrays and the other-frame reference. Force the crop to the entire remaining array. Both print methods returned images for 86 negatives and declined the two nearly blank captures 74 and 75. The median absolute difference of their picture medians was 0.565 levels. Median per-frame mean absolute RGB difference was 2.55 levels. The median fraction of pixels with any channel at 0 or 255 fell from 6.40% to 2.26% with the fit. The fit still reached 13.83% on set 66. The reference print has its own headroom by design. These are reduced-resolution stress tests and the target is our print, not a physical scanner.

**Full image comparison.** On eight original triplets the same output bounds and rotation were used for all versions. The table uses a common grid inside the prior scanner measurement rectangle and the weighted sum of RGB8 codes with weights 0.2126, 0.7152 and 0.0722. This is a brightness proxy. Individual reports may use a different sampling area for the relative print.

| Set | Prior preset | Roll reference only | Roll + fitted curves | Picture only |
| --- | ---: | ---: | ---: | ---: |
| Sony 38 | 0.93 | 0.93 | 75.55 | 73.78 |
| Sony 43 | 8.80 | 8.94 | 80.58 | 81.52 |
| Sony 51 | 45.26 | 45.02 | 123.68 | 123.25 |
| Sony 81 | 38.01 | 38.25 | 112.79 | 113.57 |
| Fuji 2 | 125.17 | 125.57 | 126.17 | 126.74 |
| Fuji 9 | 118.52 | 118.63 | 125.35 | 125.86 |
| Fuji 18 | 89.61 | 89.45 | 116.64 | 116.56 |
| Fuji 29 | 150.48 | 150.35 | 142.31 | 143.07 |

The eight saved field records reconstructed all 360,734,034 RGB8 components of the fitted previews on regenerated estimated codes. This checks serialization and local replay. On Sony 43 the fraction above brightness 247 rose from 0.14% to 1.88%. Full prints omit native sharpening and output color conversion. No reference X5 captures were used. A scene's three measurements cannot identify both illumination and absolute transmission or determine an unknown scanner's response to every dye. The [spectral ambiguity example](rgb_film.py) also shows that different transmission spectra can have the same camera measurements. Exact agreement for arbitrary film remains unverified.

## Direct use

With an already supported three-light camera capture, dry run first or specify a new output path. The standalone print requires no stock selection. For the second example supply the actual standard setup path and choose the applicable trial film. The local packaged launcher exposes the additional indexed `--roll-meter` mode.

```sh
python3 -m research.rgb_preview red.ARW green.ARW blue.ARW --auto-balance -o print.tif
python3 -m research.rgb_preview red.ARW green.ARW blue.ARW --film ultramax --film-meter --kli-8023 --scanner-auto --tone-profile Negative_RGB_standard.xml --fit-print -o fitted.tif
```

When there is no reference at all, prefer the first command. The second may fall back to an unverified base if no strip is found. Choose a new filename on retry. All output options refuse to replace existing files.
