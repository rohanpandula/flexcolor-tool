# Inferring a base without film edges

**Use a consistent reference from the same roll and lighting when possible.** On these three named rolls, the extra color measurements inside a frame gave no consistent improvement over a simple median. The independent Sony repeats also show why a reference has to use compatible flat fields.

## Held-out estimates

I used the private film-meter index from build 588a991, the registered reduced images and the center-tile statistics. The target for each frame was the [automatic edge estimate](FILM_METER.md). These are repeatability measurements against another estimate. Stock, exposure and scanner accuracy were not independently measured.

The comparison includes all 84 named frames with direct edge estimates, including single-edge candidates. For each roll, divide usable frames in set-number order into four contiguous blocks with `numpy.array_split`. Hold out each block in turn. Measure the mean of the three absolute log₂ ratios to the target, then take the median over held-out frames. All entries are in stops.

| Roll | Frames with a base | Multiple edges | Other blocks' median | Nine camera measurements | Density from six ratios | Center 99.9th percentile |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fuji Pro Image 100 | 34 | 32 | 0.0136 | 0.0116 | 0.1345 | 0.2379 |
| Sony 1 | 34 | 18 | 0.0111 | 0.0131 | 0.0927 | 0.0317 |
| Sony 2 | 16 | 2 | 0.0060 | 0.0207 | 0.0836 | 0.5782 |

The first predictor takes each channel's training median in log₂ space. The second uses three log₂ center medians plus the six log₂ off-diagonal ratios from the [raw tile measurement](rgb_validation.py) to predict each log₂ base. The third uses only the six ratios to predict the difference between log₂ base and log₂ center median, then adds the observed center median in log₂ space. Both regressions standardize inputs using training means and population standard deviations with a 0.0001 floor. Use ordinary ridge regression with mean squared loss and a 0.35 penalty on squared slopes, leaving the intercept free. Tile statistics come from the central roughly 60% of each dimension. The last predictor uses each light's 99.9th percentile over valid pixels in the central half of both dimensions. These crops exclude the outer detector strips and may still contain unexposed material.

Training on the other named Sony roll gave median errors of 0.0233 and 0.0204 stops for the constant log median when testing rolls 1 and 2 respectively. Using all nine measurements gave 0.0259 and 0.0288. All exposures in those two rolls had 1 s and ISO 100 in EXIF. The Fuji roll used 1/6 s and ISO 80. This comparison does not establish how a learned constant would behave if the lamp power changed. The underlying camera fit was already made on this archive. Only the base predictors were refitted for this check.

## Rotated Sony repeats

The archive includes earlier captures of some of the same negatives. For a check independent of seeking the brightest picture pixels, I compared the green-channel scene structure of sets 78–93 with 282–297. The groups have distinct capture times and both used 1 s at ISO 100. The earlier frames match in reverse order after a half turn. These two groups must stay together when evaluating generalization to unseen scenes.

For the repeat test, rotate each earlier RGB amplitude tile by 180°. High-pass its log₂ green channel by subtracting a Gaussian blur with sigma 8 reduced pixels. Match a centered template covering 2/7 of its width and 1/3 of its height against the corresponding region of the later frame with translation search up to 1/5 width and 1/16 height. Keep normalized correlations above 0.8 and verify neither matched rectangle is clipped. Measure the per-light median log₂ ratio over the matched pixels, subtract the log₂ ratio of the corresponding film bases, then take the mean absolute difference across channels. The table below reports the median of this error over matches.

Using reverse order, the proposed earlier set for each later set i was 376 − i. The accepted sequence runs from 79 through 93 against 297 down to 283, with correlations 0.892–0.991. Earlier set 282 resembles 283 and was omitted to avoid counting that scene twice. Similar scenes could still be confounded.

| Relative field correction and base estimate | Pairs scored | Median repeat difference, stops |
| --- | ---: | ---: |
| As indexed, correction on the named roll only, edge estimate on both | 15 | 0.2436 |
| Neither corrected, edge estimate on both | 15 | 0.0422 |
| Both corrected with the named maps, edge estimate on both | 15 | 0.0120 |
| Both corrected, earlier base predicted from the other named frames | 15 | 0.0073 |

The last row hides all earlier edges and excludes the matched later frame from the per-channel log median of the 16 named frames. Its comparison target still uses that later frame's edge estimate. The field sensitivity test applies the named roll's maps in camera coordinates before rotation, then reruns the existing detector. For the untreated comparison, divide the named thumbnail by its resampled gains and rerun the detector. Rows with no usable base on either side are left out of that comparison.

These are provisional repeats found after looking at the archive. The earlier frames have no verified linked gain maps. The test shows the risk of mixing corrections and the potential value of a consistent roll prior. It cannot certify transfer of a particular map to another setup. No X5 captures entered these comparisons.
