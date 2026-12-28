# Meter camera negatives using clear film

Use `--film-meter` for a new, independent estimate of each light's signal through clear film. It works on the existing sequential RGB workflow. It never needs a matching scanner image. Keep the prior preview available by omitting the flag.

The [film exposure trace](FILM_EXPOSURE_PATH.md) now separates three different operations. The enabled scanner calibration aims at 15,000 on the reference line. The ordinary film path then computes column gains with a white target of 17,406 before clipping to 14 bits. Finally, [Auto Levels](SCANNER_AUTO_ROUTE.md) measures the cropped preview and retains the setup's Gray and gamma. No traced step sets a new sensor exposure from the brightness of each scene. The camera meter compensates for changes in the reproduction lighting. It makes no assumption that every original should be equally bright.

## How to use it

```sh
python3 -m research.rgb_preview R.ARW G.ARW B.ARW --film ultramax --film-meter --kli-8023 --codes-out estimated.tif
python3 -m research.rgb_preview R.RAF G.RAF B.RAF --film pro-image --film-meter --kli-8023 --scanner-auto --tone-profile Negative_RGB_standard.xml -o positive.tif
```

Choose the film model deliberately. The second command applies fresh levels to the selected setup. Both options work independently of `--kli-8023`. Omit output paths to see the measurements alone. The technical TIFF stores the aligned RGB14 estimate before rotation or tone processing. A separate JPEG or TIFF comparison of positives is needed to judge appearance. Use a fresh output path. The original captures remain read-only.

Look under `geometry.film_meter` in the report or the technical TIFF's image description.

- **Multiple agreeing edges** is the strongest automatic result. The full side records use the reduced image's coordinates. The final base and crop refer to the aligned image.
- **Single edge, unconfirmed** means one bright band passed. Check the edge, especially if there is a bright area that extends to the frame boundary. The command warns on standard error.
- **Fallback** means no consistent candidate was found. It retains the earlier estimate, without applying any new gain map. If that also fails, no file is produced.
- A user-selected `--base-rect X Y W H` on clean unexposed film overrides detection. Use aligned coordinates before display rotation. The original samples and mask are checked for clipping before applying gain. A corrected value can exceed one even when the RAW is intact.

## How the measurement works

1. Project the three camera exposures onto the separately fitted camera responses and register as before. Keep the same framing decisions. Reject incompatible camera groups and unreliable registration.
2. For named A7CR sequences with an unambiguous complete sibling set of three relative flat-field maps, read the per-light gains. Map them to sensor coordinates including the registration shifts and overlap crop. Incomplete, ambiguous or malformed matching map sets stop the opt-in operation. These checks identify the local layout. The files cannot verify that a lamp or lens stayed in the same position.
3. Look on each side of a reduced image for three consecutive lines agreeing within 5% in every channel. On each, at least 70% of the central width must be unclipped and within 7.5% of the line medians. Search the outer 16.6%. Require a drop toward the image interior. Choose an RGB triplet from the same strip. The largest mutually consistent group must be unique. Reject if the center is heavily clipped or implausibly brighter. [Detector and thresholds](film_meter.py) are empirical.
4. Divide the registered image by the RGB film base, channel by channel. A common multiplier on one light cancels so long as it affects both the image and the base and neither clips. Apply the existing stock model and chosen scanner approximation. This cannot replace missing spectral data, undo clipping or infer an original scene exposure.

## What the archive supports

The [study](film_meter_check.json) accounts for 245 indexed sets. Two supplied flat fields, 19 were outside the existing camera response range and two failed capture checks. The remaining **222** each went through the detector. Of those, 86 had multiple agreeing sides and 105 had one candidate. Another 28 used the earlier estimate and three lacked a usable base. Sixteen of 19 previous base failures now produced a candidate, 15 on a single side. These counts measure coverage, not accuracy. A separate stress test retaining only the middle half of each dimension produced seven single-side candidates and zero multi-side candidates. A center crop may still contain a film boundary, so this is not a labeled false-positive rate.

The archive pass used 6× area-reduced registered data for the detector, with the maps sampled at that resolution. The command applies gains before reduction. The eight full-size comparisons retained the earlier geometry and agreed on the selected edges. This run checked the index and exposure estimates. Only selected cases were rendered.

The two Sony rolls each had a flat-field trio. Neither flat's absolute brightness represents clear film, and one set used 0.8 s compared with 1 s on its roll. Applying one roll's relative maps to the other roll's flat fields reduced the standard deviation of log intensity multiplied by 100 from 5.11–7.20 to 0.45–1.66 across the six tests. No relative field was inferred for the Fuji from Sony data.

For each frame with both successful measurements, predict its base as the per-channel median of the other frames on its named roll. Measure the mean absolute log2 difference across the three channels. The numbers below give the median over frames. This tests repeatability within the sample, with no absolute scanner reference.

| Named group | Comparable frames | Earlier, stops | Film meter, stops |
| --- | ---: | ---: | ---: |
| Fuji Pro Image | 32 | 0.01378 | 0.01096 |
| Sony first roll | 34 | 0.05533 | 0.01044 |
| Sony second roll | 16 | 0.02181 | 0.00519 |

Sets 74 and 75 look like repeated captures of a uniform piece of film at the end of the first roll. Treat them as a single possible reference. Compare each method against the average of the two central patch medians in that method's own signal space. On the 34 other usable frames, the median difference fell from **0.07019 to 0.02651 stops**. The 95th percentile fell from 0.21062 to 0.03851. These end captures did not set the frame estimates. They were included in the earlier camera response fit and have no certification as unexposed film. This is a proxy check on one roll. The archive informed the thresholds.

## How much the optics tell us

[CCD evidence](CCD_EVIDENCE.md) links the previous Kodak trace to the 2008 DAA documentation. The 8013 and 8023 both fit the row spacing. The two newer traces are labeled by line style in the manufacturer's plot because its legend and numerical tables disagree. [Lamp evidence](LINEX_EVIDENCE.md) compares two OSRAM family curves. Neither is a spectrometer measurement of part 10700032 in an X5.

[Optics test](x5_optics.json) compares the same 528 shared profile patches for every model. Five disjoint groups of color rows and one neutral strip are each left out of training. Remove duplicate references across that split. Predict every patch once using the same inferred Velvia spectra. Each fixed fit estimates per-channel gain and power. The other fits allow an extra common smooth optical factor. The table reports pooled RMS error in 8-bit profile levels.

| Published response | A4 fixed | Family fixed | A4 with optics | Family with optics |
| --- | ---: | ---: | ---: | ---: |
| Period Kodak DAA | 3.255 | 3.262 | 3.015 | 3.014 |
| Newer dotted trace | 3.631 | 3.685 | 3.304 | 3.295 |
| Newer solid trace | 9.900 | 10.170 | 6.953 | 6.910 |

The earlier Kodak curve is a better working hypothesis among these choices. The lamp comparison is too close to identify the X5 source. The older 8013 blue data are partial. No missing sensor curves were supplied. These profile tests cannot substitute for direct negative pixel measurements. Even the full-chart DAA models with smooth optics miss a channel by about 4.8% on the separate 949 Superia base after optimizing a common multiplier. The [earlier trial](X5_ACQUISITION.md) still supplies its existing gain and film model. We did not promote any new optical fit to a default.

## Reproduction

Use the private index in its original numbering. The archive test needs its mounted sources and reads many gigabytes. All optical data sources are identified in the linked reports. The checks use local files.

```sh
python3 -m research.film_meter_check /path/to/private/sets.json
python3 -m research.x5_optics "$FC_KODAK_CCD" "$FC_ONSEMI" "$FC_LINEX" "$OSRAM_LINEX_FAMILY" "$FLEXCOLOR_ICC_DIR/Flextight_X5_949.icc" "$FC_HCT_DIR/F45T__4062.zip" "$FC_RVP_DIR" "$FC_SUPERIA_PDF" "$FC_SUPERIA_SAMPLE"
python3 -m pytest -q test_film_meter.py test_linex_family.py test_x5_acquisition.py test_rgb_preview.py
```
