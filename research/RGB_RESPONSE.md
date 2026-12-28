# How far the 245 sets take us

Use the separately fitted camera responses for three **sequential** exposures through the same negative. The new command estimates what the scanner might have recorded, then applies the existing negative curves. Keep the ordinary FFF renderer and the [single white-light workflow](RGB_VERIFICATION.md) separate. Matching a finished X5 photograph on arbitrary film remains unverified.

## A preview with no paired scans

Run from this checkout using Python with NumPy, rawpy, OpenCV and Pillow. No archive, external ICC or other photo is needed to render new inputs. The three RAWs must show the same framing. Their order is inferred. The example stock choices are explicit assumptions.

```sh
python3 -m research.rgb_preview r.RAF g.RAF b.RAF --film pro-image -o trial.tif
python3 -m research.rgb_preview b.ARW r.ARW g.ARW --film ultramax --lift -o lifted.png
```

- Omit the output name to print measurements only. Output is a new 8-bit RGB TIFF or PNG at one sample per 2×2 Bayer cell before alignment trim and crop. It has no attached ICC. Existing files are protected.
- Use `--base-rect X Y W H` on clear film or `--crop X Y W H` on the photo. Coordinates are in the aligned image before rotation. The JSON includes that size and both rectangles. A provided base patch must avoid saturated sites. For clipped or mismatched exposures, find a different capture of the frame.
- Default level measurement uses the recovered histogram branch with 0.8% tails. Try `--levels spatial` to use local extrema. A bright point can then suppress much of the picture. Default Gray estimates the cast from moderately colored midtones, falling back to equal Gray inputs when evidence is sparse. `--balance stock` tries the modeled neutral instead and declines if it clips.
- `--lift` keeps the measured endpoints and Gray inputs. If the metered median Y′ is below 64, it tests display Gamma values from 2.1 to 3.5 in tenths, stopping on reaching 64 or at the cap. Y′ weights the preview codes by 0.2126, 0.7152 and 0.0722. This optional preference can expose grain and residual casts. It is independent of the earlier scanner power in `--power 2.2`.
- Two agreeing bright edges can supply a base. Four known boundaries, including up to one inferred dark holder, also define a crop. When uncertain, retain the image, trimming only thin opaque bands and metering inward. The 99.8th percentile fallback can include dye. A remaining film number or adjoining frame calls for a crop. `weak_channels_disagree` is an advisory flag for unusual color response.

## What the cameras actually measured

Of the [previous inventory](RGB_VERIFICATION.md), all 245 higher-coverage groups reproduced their stored measurements when re-read. There were **735 distinct tile-data digests**, including the saturation masks. This checks for repeated exposure data and changed measurements. Different captures can still show the same picture. The 1,334,601 accepted central tiles cover 206 Sony candidates, 36 Fuji candidates, two labeled Sony flats and one labeled Fuji A/B test.

For each 64×64 tile, average each Bayer position, subtract its own pedestal, normalize by its white range and average the two greens. Keep the inner three fifths along each axis, rejecting tiles with any clipped site or intended response outside (0.01, 0.90). Each retained group has at least half the central tiles usable. Normalize each column by the same tile's intended channel. Take medians by frame, then across frames. Exclude named flats and tests. An exploratory five percentage point maximum discrepancy from the candidate median separates 19 additional Sony groups. It was chosen after seeing this archive. Their cause is unresolved. The gate is for applicability and did not improve the overall Sony mean error.

The [camera profiles](rgb_group_fit.json) have rows in camera R, G, B order and columns in light R, G, B order. The diagonal is 1 by construction.

| Camera | Fit | R under G / B | G under R / B | B under R / G |
| --- | ---: | ---: | ---: | ---: |
| Sony A7CR | 187/208 | .1074 / .0430 | .1654 / .4604 | .0196 / .2489 |
| Fujifilm GFX100 II | 36/37 | .1258 / .0418 | .1357 / .4304 | .0179 / .2529 |

These are relative sensor signals including lens, film and lamp. They do not supply an absolute exposure, wavelengths or a simultaneous white-light calibration. The preview estimates each isolated light's amplitude by a least squares projection onto its column with equal weight per Bayer site. This gives the green average weight two. It aligns site centroids and registers each exposure to red. Applying an inverse mixing matrix to already separate exposures would mix the lights again.

### Checks on measurements withheld from training

Each fold recomputed the median and exclusion mask on training groups only. The tests keep every candidate, including those that would normally trigger the guard. The Sony folds hold out entire days of 39, 2, 152 and 13 groups. The Fuji folds hold out four successive groups of nine on one roll. For each test frame, take the mean absolute error of its six normalized ratios. Compare the medians of those frame errors in percentage points.

| Camera | Own fit | Other camera's fit | Own 95th percentile |
| --- | ---: | ---: | ---: |
| Sony | 0.320 | 1.460 | 2.786 |
| Fuji | 0.545 | 1.359 | 1.159 |

A [second test](rgb_tile_check.json) hides every intended channel and predicts it by least squares from the two weaker readings in the same exposure. True values are used for eligibility, integrity and scoring. The figures below are medians across frames of median absolute relative tile errors for red, green and blue light.

| Camera | Tiles | Red | Green | Blue |
| --- | ---: | ---: | ---: | ---: |
| Sony candidates | 990,041 | 1.34% | 1.89% | 2.10% |
| Fuji candidates | 324,560 | 1.68% | 3.23% | 3.12% |
| Separate Fuji A/B test | 9,020 | 1.87% | 4.19% | 5.44% |

The Sony 95th percentile for green was **21.89%** and the worst Sony frame exceeded 270% in red. A warning based on 20% disagreement between two independent weak estimates caught all 20 candidate frames with a median error above 10% in any light, with seven false alarms. This threshold was explored on the same archive. An inverse-brightness model improved the Fuji ratio median to 0.308 points but worsened typical green reconstruction and its worst case. The preview uses the constant fit and keeps the strong measurement. Its all-site projection differs from the dominant sample by typical amounts below 0.9% per channel on these accepted candidate tiles. That last comparison includes the dominant input, so it only checks consistency.

## What can be inferred about the scanner

[The archived base check](shared_response.json) verifies the 949 RGB14 plane by hash. The settings variant names the shared profile but does not contain its bytes. The [scanner model map](https://github.com/narrowstacks/flexdrum/blob/main/crates/flextight/src/model.rs#L40-L50) assigns ID 12 to 949 and 15 to X5. The local Windows FlexColor.dll (SHA-256 `429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4`) agrees. The one-based name table at VA 0x70346b30 and selector at 0x70346c60 route both to the same profile. The ICC and both measurement records date to 12 September 2005, before the [September 2006 X5 introduction](https://www.imaging-resource.com/ir-archive/show-reports/hasselblad-two-new-film-scanners/). [Hasselblad's parts list, page 2](https://www.jvhtech.com/JVH_Info/HbladScanPL-Feb09.pdf#page=2) lists distinct transmission lamp assemblies, 10700025 and 10700032. This leaves spectral equivalence unproven.

1. On the shared profile's own XYZ to device mapping, the [monotone chart model](SPECTRAL_EVIDENCE.md) scores 0.474 RGB levels RMS out of 255 across 108 held-out patches. That score belongs only to chart predictions. The preview uses a separate effective spectral fit with a Velvia prior.
2. For the spectral fit, keep each original weight sum as a linear gain, then take the square root. For the published Superia 800 base this gives RGB14 **10816 / 7079 / 5043** against **10640 / 7131 / 5184** measured in one 949 frame. The differences are **+1.65%, −0.73%, −2.73%**. No channel was scaled to the 949 in this comparison, but this model was tried after inspecting that frame. Using the chart's exponents instead gave +1.00%, −8.23% and −14.97%. Assigning the raw codes to the profile's device inputs directly also gave poor agreement with the nominal stock, ΔE76 13.8. Stock variation and the two different stages can both contribute.
3. For previews, normalize the inferred scanner weights to unit sum per channel. With those effective transmissions T, use `code = observed_base × (T / modeled_Superia_base)^(1 / power)`. The denominators are .355924, .142496 and .072425. This anchors all channels by design. Use power 2 as an estimate because both halves of the green plane show the expected odd/even pattern. About a quarter of the green codes are incompatible with a lone final integer square root. Intermediate correction and exposure remain uncertain.
4. Both powers 2 and 2.2 reproduce the same anchor exactly. With a controlled Gamma 2.2 negative tail and no automatic levels, the two give Superia trial midpoints 197/211/226 and 185/202/219, and UltraMax 93/114/133 and 85/107/125. The 7–12 level difference is **model sensitivity**. When endpoints are recomputed, the effect can shrink or reverse. No measured X5 gray was available.

## Light and film assumptions

[Scanlight v4](https://jackw01.github.io/scanlight/v4.html) lists 665/525/455 nm. The [LED cluster schematic](https://github.com/jackw01/scanlight/blob/main/pcb/sl_v4_b/led_cluster.kicad_sch) identifies the parts. The preview uses their typical peak specifications and estimated widths as Gaussian bands. The exact emitter, drive, camera sensitivities and setup for these RAWs are unconfirmed.

| Emitter | Peak table | Approximate plotted width at half height |
| --- | ---: | ---: |
| [Honglitronic red, pp. 3 and 5](https://www.honglitronic.com/upload/file/2025-03/col24/1741662154790.pdf#page=3) | 655 nm | 20 nm |
| [TOGIA green, pp. 3 and 4](https://datasheet.lcsc.com/datasheet/pdf/807d9687379622364927e3e3e7940b0f.pdf?productCode=C440451#page=3) | 525 nm | 22 nm |
| [TOGIA blue, pp. 3 and 4](https://datasheet.lcsc.com/datasheet/pdf/601f667e025c3ec117aa1050932356bd.pdf?productCode=C440452#page=3) | 455 nm | 23 nm |

The green and blue plots instead peak around 520 and 465 nm. We also sampled all three drawings at 5 nm spacing, with uncertain tails. Combining those samples with the [Wētā A7R IV proxy](SPECTRAL_EVIDENCE.md) predicts the six Sony ratios to 1.49 percentage points on average, compared with 4.38 for Gaussian table peaks. This compares a different camera in modeled open light to a capture through material. It cannot select the actual LED spectra. No measured full GFX100 II response was assumed.

The [film model](rgb_film.json) uses the [Kodak Pro Image 100 E-4L sheet, p. 3](https://vklaboratori.com/wp-content/uploads/2018/07/kodak-pro-image-100.pdf#page=3) or the existing UltraMax preset. We read minimum and midscale density from the vector paths of figure F009_0053AC, interpolating across 400–700 nm and holding boundary values beyond the curves. We fit a bounded quadratic in relative optical density to the estimated scanner signals, constraining clear film and the stock midpoint. Real dyes, light falloff, development, age and flare can differ.

For 1,000 synthetic Pro Image three-band variations, median absolute errors fell from .169/.119/.115 to .063/.046/.034 optical density units versus copying the input densities. Substituting the sampled LED plots in the test drives the fitted blue error up to .079. The fit also includes a counterexample. Two different smooth transmissions below the clear-film curve give the same modeled three light measurements to floating-point precision and different scanner signals. This proves ambiguity within that model. It does not measure how often real films behave that way.

## Reproduction

The first two commands use the private, ordered 245-row inventory. The tile command can resume after interruption. Keep its cache private. The last two commands are offline rebuilds using the named inputs. Regenerating the film model needs Poppler's pdftocairo. See [earlier input provenance](SPECTRAL_EVIDENCE.md).

```sh
python3 -m research.fit_rgb_groups "$INVENTORY/high-coverage.json"
python3 -m research.rgb_tile_check "$INVENTORY/high-coverage.json" "$CACHE" --build-cache
python3 -m research.shared_response "$ICC" "$SUPERIA"
python3 -m research.rgb_film "$PRO_IMAGE_PDF" "$ULTRAMAX_FPRC" "$SONY_TABLE"
```

The strongest independent verification would be an existing X5 raw 3F of a characterized transmission target with measured spectra at multiple densities. That would not require scanning the same negative on both devices. A finished FlexColor export of that same scanner file would separately test the settings and rendering stages.
