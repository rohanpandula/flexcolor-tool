# What the display profile changes

**Keep standard Auto and inspect a tagged copy before judging exposure.** The optional `--srgb` switch adds the setup's saturation and a conversion for viewing. No camera coefficients, exposure, borders, Auto endpoints, Gray settings, gamma or editable curves change. It can lift the middle of a photograph and make its deepest shadows darker at the same time.

The output is a test of a specific rendering choice. FlexColor lets the operator choose the RGB working space and whether to convert or embed a profile. See the [scanner manual, pages 49–52](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=49). The archived Negative RGB standard setup names Flextight Input and a default RGB destination (`.dfR:`). The [X5 and 949 slide profile](HCT_4062.md) serves a different purpose. An existing installation could have another output space.

## What changes on camera negatives

These are median weighted RGB codes on a 0–255 scale. Each row uses one fixed sample from the full camera estimate, including when measuring Auto on the reduced preview. The first column takes the inverted signal through the measured black and white points. The second applies the factory negative shaping, Gray and slope limit. The third adds Saturation 15. The last uses the high byte after conversion to sRGB. The different encodings make this a test of display values. It does not measure light in stops.

| Camera set | Inverted and stretched | Standard tone | With saturation | With sRGB |
| --- | ---: | ---: | ---: | ---: |
| Sony 38 | 11.088 | 2.430 | 2.358 | 0.715 |
| Sony 43 | 50.801 | 15.659 | 15.164 | 15.447 |
| Sony 51 | 119.375 | 58.194 | 55.929 | 69.265 |
| Sony 81 | 126.573 | 63.892 | 62.528 | 77.516 |
| Fuji 2 | 184.880 | 125.568 | 124.100 | 143.297 |
| Fuji 9 | 179.053 | 118.625 | 117.526 | 136.095 |
| Fuji 18 | 153.683 | 89.447 | 87.698 | 105.756 |
| Fuji 29 | 201.212 | 150.354 | 148.583 | 165.400 |

For a separate control, all 16,384 neutral inputs survived Saturation 15 unchanged. At neutral RGB14 input 512 (8 when reduced to 8 bits) the profile yielded RGB8 (4, 4, 5). At 8,192 (128) it gave (146, 147, 147). This difference arises even on a uniform field. It explains why judging earlier untagged scanner values as if they were sRGB can be misleading. Sony 38 has only 4% of its sampled pixels between weighted values 36 and 192 after standard tone. Its median stays near black. The [earlier sensitivity test](SONY_TONE_TRACE.md) used a different camera reference, crop and color engine options.

## Checking the result against actual stored previews

The two small images inside each identified scanner 3F give an independent check on the rendering stage. IFD2 supplies the unsigned scanner preview. IFD1 supplies the stored RGB8 picture. They have identical dimensions. We compare every color component at the same coordinate, with no resampling or fitted curve. The scanner model and acquisition software describe the source. A later application could have written the preview.

| Source and setting | Mean absolute error out of 255 | Largest error |
| --- | ---: | ---: |
| 949 Superia settings variant, saved tone only | 5.388 | 94 |
| Same variant with saved +250 sharpening and conversion off | 0 | 0 |
| 848 color negative, saved tone only | 11.774 | 40 |
| Same file with saved saturation and lightness, no sharpening | 10.549 | 37 |
| Same controls and saved Gray, converted to sRGB | 2.884 | 13 |
| Same, with the recorded −60 sharpening filter as well | 3.429 | 48 |
| Diagnostic only, neutral Gray and no sharpening, converted to sRGB | 0.159 | 5 |
| 848 monochrome, color controls, profile and weighted grayscale | 0.212 | 9 |
| 848 positive, saved saturation and no sharpening or profile conversion | 0.050 | 10 |

The 949 variant matched all 487,200 components. Its record disables conversion. The 848 color negative's marked record is number 3 (zero-based). It stores Gray 128, 133, 143, 124 and Adobe RGB (1998) as output. A stored display preview can follow different rules from a full export. For this file the closest tested check used neutral Gray and no sharpening, with 84.52% of components exact and 99.62% within one. That hypothesis was selected on this sample. We retain the actual standard Gray values on all camera outputs. The [direct export tables](DIRECT_COLOR_RECOVERY.md) include the channel adjustment. The monochrome check uses weights 0.2125, 0.7154 and 0.0721 after conversion. The positive names a custom input profile that was unavailable, so the comparison stops before that step.

## Using the switch

Run in the checkout, with `FLEXCOLOR_RE` pointing at the archive containing the original XML and input profile. Omit `--out` for measurements only. The optional private Mac launcher also accepts an eligible indexed camera set. The same command without `--srgb` restores the previous tone-only output.

```sh
python3 -m research.fresh_open sample-raw.tif --scan-crop --srgb
python3 -m research.fresh_open sample-raw.tif --scan-crop --srgb --out sample.png
python3 -m research.fresh_open sample-raw.tif --scan-crop --srgb --full-size --out sample.tif
python3 -m research.display_check
```

Use an unrotated technical RGB14 TIFF made by [raw_auto](RAW_AUTO.md) or an existing color-negative 3F. The 3F output uses fresh standard Auto. The saved history measurements remain separate. The last command also needs `FC_PUBLIC_SAMPLES` for the three 848 samples and `FC_SUPERIA_SAMPLE` for the exact 949 variant. It verifies each input file by hash and emits measurements only.

- The [display test](display_rgb.py) uses the archived Flextight Input profile, the macOS sRGB Profile.icc and Little CMS 2 with perceptual intent, 16-bit channels and transform optimization disabled. Both profiles must match the recorded digests. RGB14 expands by appending its high two bits. PNG uses the high output byte and TIFF retains all 16 bits. Both carry the destination profile. The factory unsharp mask is omitted to isolate color. Output with a new name is published after encoding. The directory must support hard links.
- The `srgb.stages` report uses weighted RGB8 with coefficients 0.2126, 0.7152 and 0.0722. The sample is the original grid for the camera input or the selected IFD2 area for a 3F. The automatic border search only changes the meter. Original `scan_*` and saved-history measurements stay before saturation and output conversion. The report is independent of rotation and saved image resolution.
- The [raw estimate](RAW_AUTO.md) still depends on the stock, copy light, sensor and 949 anchor. The [Sony signal measurements](ABSOLUTE_CAMERA_CHECK.md) constrain the exposure, with clipping and imperfect scaling under the long pulses. Fuji uses other frames of the same roll. The [spectral alternatives](RAW_SPECTRAL_CHECK.md) disagree on negative color even when they reproduce the positive chart closely.

## What would resolve the remaining question

An authenticated model 15 X5 3F of a measured transmission target, together with its individual reference, would constrain the effective scanner response across colors and densities. It could be an existing scan. An independent negative and its untouched X5 3F would test the whole transfer on that material. Preserve the crop, Auto state, setup, profile and output bit depth if comparing exports. Reserve additional frames that did not influence calibration. A few good matches can validate a particular workflow on those frames. No finite collection proves identical raw values for every material, and a target alone cannot separate the lamp spectrum from sensor sensitivity.
