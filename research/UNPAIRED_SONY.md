# Estimating X5 colors from a Sony negative

**Use a clean film edge and the two local profiles for a first preview.**
A Sony photo and an X5 scan of the same negative are unnecessary for this
estimate. The ICC chart describes device colors. It does not establish how
raw X5 negative data relates to those colors. A real FlexColor match remains
unmeasured. This command always reports `exact: false`.

## Run it

Use an unedited color ARW from a Sony ILCE-7CR with the orange film border
visible. Supply the Adobe Standard DCP for that camera and the original
Flextight X5 & 949 ICC. The project contains neither profile. It checks both
file hashes before using them. Start with a measurement, then choose a new
output filename.

```sh
flexcolor auto-negative frame.ARW --unpaired-x5 "$DCP" "$ICC"
flexcolor auto-negative frame.ARW --unpaired-x5 "$DCP" "$ICC" -o positive.tif
```

For each new roll, check the patch at `calibration.base_xywh`. Blank film
should have no image, lettering, perforations or opaque holder. Use coordinates
in the unrotated active image. The border is measured before any output crop.

- If the automatic patch is wrong, set `--base-rect X Y WIDTH HEIGHT` on
  clear film. For measured camera-native values at this same exposure use
  `--film-base R G B`. Each value must lie strictly between zero and one.
- With only one visible strip, take `base_rg_bg` from a trusted frame of
  the same stock, camera and light. Supply `--rim-color R_OVER_G B_OVER_G`.
  Each ratio must agree to within 5%. This permits one stable strip and
  checks every qualifying edge. It never copies the previous exposure.
  The tool declines when the evidence fails. Choose a clear patch manually
  or recapture with the border visible.
- Check `meter_xywh_in_crop`. When the usual border detector cannot find
  three sides, the automatic meter drops the outer tenth on every side.
  It also excludes detected film strips. This can omit important highlights
  near the edge. Use `--crop X Y WIDTH HEIGHT` to analyze and export a
  specific region, or `--whole-frame` to include the borders deliberately.
- The ordinary midtone estimate looks at nearly neutral scene colors.
  `--tone-profile` uses saved tone settings, including Gray. An explicit
  `--neutral-rect`, `--gray-rgb` or `--film-mid-xyz` replaces that Gray.
  `--keep-midtones` skips the estimate on the plain preview. A sampled
  neutral must be inside the output crop. Clipped camera, projected and
  mapped samples are excluded.
- The output is an RGB8 preview. It does not include all the scanner's
  sharpening, color management and other finishing operations. Measured
  rig calibration and exact FFF replay are separate commands.

## What is measured and what is assumed

1. Decode the active sensor area as linear camera RGB. Apply the recorded
   white balance once. The DCP forward matrices for illuminants A and D65
   are interpolated in reciprocal kelvin and normalized by their white
   values. The default of 5500 K matches the recorded setting on the test
   roll. Set `--light-k` between 2856 and 6504 when appropriate. A recorded
   setting does not measure the spectrum of the light. This uses only a
   subset of the [Adobe DNG color model](https://helpx.adobe.com/content/dam/help/en/camera-raw/digital-negative/jcr_content/root/content/flex/items/position/position-par/download_section_733958301/download-1/DNG_Spec_1_7_1_0.pdf#page=102).
2. Match the 528 chart entries in the X5 ICC's DevD and CIED tags by ID and
   name. Divide XYZ by each component of the profile white. Fit separate
   channel powers from a neutral ramp, then fit X, Y, Z and the three
   square roots of pairwise products to the linearized device signals.
   Unit white stays fixed. Scale predicted device values to the scanner
   graph's 14-bit range. **This last correspondence is an assumption.**
3. Exposure has no known absolute scale between devices. With no stock
   reference, set one scalar so the predicted clear red equals 10640,
   the [independent Superia measurement](../docs/PROJECT_EFFORT.md#L820).
   Green and blue are predicted. Another stock or scanner setup may differ.
   With `--film-base-xyz`, instead set all three relative XYZ components
   using the film reference. This route uses no Superia value.
4. Measure endpoints on the predicted image and use the existing negative
   tone graph. For `--film-mid-xyz`, pass the modeled neutral through the
   first curve with Gray reset. Use those RGB values as Gray inputs, with
   their integer mean as target. This is a modeled reference for this
   exposure and crop. It does not recover a recorded FlexColor Auto event.

### Optional film reference

The selected local settings identify a generic Sony sensor, Skier Sunray
Copy Box and Kodak UltraMax 400 (400 GC). They describe a preset. They cannot
verify the actual stock, backlight or individual sensor. The example uses
D50 XYZ divided by the corresponding components of D50 white, with clear
light equal to (1, 1, 1). Use the example only with the corresponding film.

```sh
flexcolor auto-negative frame.ARW --unpaired-x5 "$DCP" "$ICC" \
  --film-base-xyz .42889721 .34742398 .13578476 \
  --film-mid-xyz .11809794 .08352698 .02285297 -o stock.tif
```

If both the sensor and the light models are applicable, optionally add
`--film-mid-ratio .279382338 .201354200 .171699621`. These are the modeled
linear camera midtone divided by clear film in each channel. This fits a
power per relative XYZ channel to the two anchors. The extrapolation guard
accepts exponents from 0.5 to 2. The correction changes colors throughout
the frame, so leave it off unless you have checked the result.

## Checks and limits

- [Chart results](x5_chart_check.json) use 419 training patches, exclude
  one duplicate XYZ and test 108 patches in rows D, I, N and S. RMS error
  is 5.616 on the 0–255 component scale. Median absolute error is 3.267,
  95th percentile 10.696 and maximum 29.029. A gamma-2 matrix scored 9.433
  RMS. Letting white move reduced RMS to 4.673, but loses the white
  constraint used for transmission. None of these scores compares real
  Sony and FlexColor images.
- [Neutral simulation](neutral_ramp.json) excludes the two fitted anchors,
  while reusing the same model spectra. The optional density correction
  improved 19 of 19 synthetic neutral samples, lowering chart RMS from
  4.72 to 0.52. At 0.30 additional optical density it improved 73 of 114
  simulated colors. It worsened all 19 samples with added absorption
  centered at 630 nm. This is why the option stays separate.
- [Spectral ambiguity](unpaired_spectra.json) gives two smooth synthetic
  transmissions with the same modeled camera RGB to within 1e-12. Their
  estimated chart colors differ by up to 8.8 levels. This is a model
  counterexample, not a measured scanner discrepancy or a demonstration
  that one particular film stock must have this ambiguity. See the
  [ICC discussion of spectral calibration](https://www.color.org/resources/photography/spectral_calibration/).
- The [X5 manual](https://cdn.hasselblad.com/a99c4b40-9059-4122-afd2-04e004395e55_x1-x5-scanner-manual-v1.5_eng.pdf#page=16)
  and profiles examined here did not supply a measured X5 lamp and sensor
  response by wavelength, or the full transformation to negative raw codes.

For a stronger independent calibration, measure the actual copy light,
the Sony's response to known transmission patches, and the X5 response to a
separately characterized transmission standard under its negative settings.
Use certified spectra or a common physical reference scale and reserve
unused patches for testing. That avoids scanning the same photographs on
both devices. A claim about final pixels still requires independent native
output with the relevant crop, setup, history and finishing settings.

### Reproduce the numerical checks

The last two commands use the original local settings and optional
`colour-science==0.4.7`. They emit aggregate predictions. The preview needs
neither the settings file nor that extra package.

```sh
python3 -m research.x5_chart_check "$ICC"
python3 -m research.unpaired_spectra "$FC_UNPAIRED_SETTINGS" "$ICC"
python3 -m research.neutral_ramp "$FC_UNPAIRED_SETTINGS" "$DCP" "$ICC"
```

### Estimate the two roll ratios from a folder

Run `python3 -m research.sony_roll /path/to/one-roll` from the source checkout.
This reads the top-level ARW files and prints a report. It selects the median
R/G and B/G of the measured strips, provided at least three frames have
two qualifying sides and no measured ratio differs from the median by more
than 5%. Use the printed `option` with `--unpaired-x5` when the samples are
clear film. Check rejected frames separately. This consistency check alone
cannot detect a mix of similar stocks or a shared systematic error.

In one local 37-frame run with the same Sony body model, recorded white
balance, ISO and aperture, 23 frames had matching opposite sides and six
others had matching adjacent sides. A reference of R/G 0.832 and B/G
0.373 from one frame admitted six more single strips. Two still required
manual patches. No automatic selection contained clipped samples. These
counts measure coverage on the roll used during development.

For each of the 29 two-sided detections, the median from the other 28
predicted the R/G and B/G ratios within 2.43% and 2.74% respectively at
the 95th percentile. Predicting the absolute base RGB using the same
method with shutter-time normalization gave 95th percentile errors of
12.08%, 12.57% and 13.08%. This is the reason to reuse only the ratios
and measure brightness again on every frame.
