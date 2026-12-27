# Sony, copy light and X5 without paired negatives

**Choose the density estimate for a color negative only when you have a
credible film and light model.** A matching blank light exposure can add
spatial correction. It cannot tell us all the wavelengths the light emits.
For unknown film, the [earlier preview](UNPAIRED_SONY.md) remains available.
Exact FFF rendering has its own admission tests and is unchanged.

## What Trichroma helped establish

[Trichroma's method](https://trichromalab.com/method) describes separating
a frame into light measurements, dividing by the empty holder and grading
in optical density. Its white-light conversion was trained with two types
of capture at a particular station. Its scanner comparison used a Frontier.
Those numerical calibrations would not establish an X5 response. Local
historical Trichroma Color Lab experiments also concerned a Pakon color
pipeline. This project uses its own fit, no Trichroma model or app runtime.

### Three separate observations

1. **Sony color filters.** The [public TriRGB set](https://github.com/rohanpandula/TriRGB/releases/tag/negpy-rgb-sample-1)
   contains a Sony ILCE-7CR capture under each of three different lights,
   with the same negative in place. We verified the original hashes.
   On the left half of the image we measured relative leakage into the other
   sensor channels after subtracting the black level. We added the three
   exposures mathematically and tried to recover the separate signals on
   the right. Across 13,026 usable regions, median absolute relative error
   was 1.23%, 2.08% and 1.30% for R, G and B. The 95th percentiles were
   3.33%, 6.27% and 2.01%. This is a within-frame test. It does not measure
   true mixed-light capture, the full sensor sensitivity, the wavelengths
   or a white-light conversion. [Measurements](sony_bands.json)
2. **Copy light and lens.** The local Lento Dock 35 records preserve
   two f/8, ISO 100 empty-holder references, a three-exposure RGB set at
   1/15 s and a broadband white set at 1/30 s. Their reduced arrays describe
   spatial response. The single white exposure had median camera RGB
   0.1409, 0.3174 and 0.2089. Its own correction reduced red variation
   from 19.15% to 3.41% using the larger deviation of the 1st and 99th
   percentiles from the median. Applying the other capture's gain shape
   reduced it to 3.19%. These figures do not identify the lamp spectrum.
   The broadband LED level was not recorded. [Reference checks](lento_station.json)
3. **Flextight X5.** The ICC supplies 528 device and reference pairs from
   profiling. The alternate model uses 31 polynomial terms in fourth roots
   of white-relative XYZ. White stays fixed. It continues very dark values
   toward black and blends back to the earlier model on extrapolation.
   On 108 patches excluded from fitting, component RMS decreased from
   5.616 to 0.788 out of 255. The new 95th percentile was 1.713 and the
   maximum was 2.721. Five training-row folds gave 1.072 RMS. The variants
   were explored on the same profile. Beyond the measured color range
   there were still 353 decreasing channel steps in a stress test. These
   scores are internal diagnostics of encoded profile colors.
   **No evidence identifies them as raw pre-inversion RGB14 for negatives.**
   [X5 results](x5_response_check.json)

### Why the saved light was rejected for Roll 2

In frame 070 the median of 3,136 red sites on clear orange film was 4,470.
With the decoder levels 512 and 15,360 this gives 0.26657. At the same
nominal f/8, ISO 100 and 1/30 s, the largest red reading anywhere on the
stored white reference was 0.15540. The frame passed 1.72 times that
signal through film. A direct division would put the red transmission
above 100%. The saved reference is incompatible at its original scale.

We also tested transferring only its spatial pattern. On each of 29
two-sided detections we followed a narrow strip through the central 60%
of the edge. Each of 12 measurements was compared to that strip's center.
The last column predicts the shape from other strips of the same orientation,
leaving the current frame out. Values are median absolute deviations.

| Strip direction | Frames | Original | White gains | RGB gains | Same roll |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vertical | 26 | 0.889% | 1.270% | 1.323% | 0.615% |
| Horizontal | 3 | 1.699% | 1.645% | 1.635% | 0.613% |

The same-roll estimate improved 23 of 26 vertical strips. Film markings,
uneven development, holder, alignment and lens shading can all affect the
result. There is no observation of the image center in this experiment.
None of these corrections is baked into the preview.
[Field results](roll_field_check.json)

## How the new conversion works

The example station uses the saved generic Sony, Skier Sunray Copy Box
and Kodak UltraMax 400 settings. A preset is an assumption about the rig.
The [station generator](fit_density.py) also accepts replacement spectra.

- On a 360–790 nm grid at 10 nm intervals, multiply each sensor sensitivity
  by lamp power and normalize its integral. Model absolute transmission
  as 10 raised to minus optical density.
- Generate 3,600 simulated transmissions from the stock base, a neutral
  reference, and smooth absorption bands. Integrate each through the
  camera model and through the CIE 1931 observer under D50. Divide by
  the corresponding clear-film measurements before taking minus log10.
- Fit a three-channel quadratic in relative camera density to relative XYZ
  density. Fix zero and the modeled neutral exactly. This preserves a
  neutral anchor without claiming to identify individual dye spectra.
  At run time the fit needs only the station JSON. No calibration scan of
  the same frame is involved.
- In the optional empty-gate path, compute a 17 by 25 median grid over
  the active sensor area. Interpolate the light at the film patch and
  each output pixel before division. Reject an inconsistent film base
  when a channel reaches unit transmission or differs from the model by
  over 0.10 optical density. This is a consistency check, not an accuracy
  guarantee. Without a gate the preview has no spatial illumination correction.
- Limit extrapolation at very low transmission and very large channel
  differences. The JSON counts limited pixels, use of the older chart
  fit and RGB14 endpoint hits independently. The chart then supplies
  estimated codes to the existing negative tone engine.
- Sample the predicted neutral with Gray reset. The default scene check
  makes up to three small corrections if three brightness intervals show
  a consistent cast. It needs at least 1% of sampled pixels and at least
  32 candidates per interval. It rejects disagreement above 12 levels and
  cumulative shifts above 24. For deliberate casts use `--stock-midtones`.
  A neutral patch, explicit Gray or saved tone setup takes precedence.
  None of these decisions is claimed to reproduce FlexColor Auto exactly.

Under the same chart model, the camera fit reduced simulated RMS from
5.45 to 0.33 for 114 colored perturbations, and from 5.84 to 2.33 for
168 synthetic filters built from reflectance shapes. A 10 nm response
shift increased the latter to 3.02. The film assumptions are shared between
simulation and fitting. None of these figures measures finished-picture
accuracy. [Numerical checks](density_check.json)

## Practical capture and verification

Follow the [Trichroma light setup](https://trichromalab.com/quickstart).
For a new white-light session, remove the film, keep the holder, lens,
focus and light fixed and make one unedited empty ARW. Start with the
brightest channel between 60% and 92% and no clipping. Check the empty
file before locking exposure for the roll. The checker is deliberately
conservative and currently needs a clean, evenly illuminated field with
no clipped pixels. Opaque holder edges in the active area can make it refuse.
If that happens, use an estimated preview and leave the gate out.

```sh
python3 -m flexcolor.gate empty.ARW
python3 -m flexcolor auto-negative frame.ARW --density-x5 research/ultramax_station.json "$ICC"
python3 -m flexcolor auto-negative frame.ARW --density-x5 research/ultramax_station.json "$ICC" \
  --white-gate empty.ARW -o preview.tif
```

The optional measured-input CSV needs exactly 44 rows in increasing 10 nm
steps, with header `nm,red,green,blue,light,base_od,mid_od`. Use linear sensor
responses including the lens, light power at the film plane, and absolute
optical densities of processed blank film and a neutral section of the
same stock. Include no headers beyond that line. The optional generator
uses colour-science 0.4.7. It never overwrites an existing JSON.

```sh
python3 -m research.fit_density --csv spectra.csv --label "Measured station" -o station.json
python3 -m research.fit_density --preset local-settings.fprc -o another.json
```

To move toward physical X5 calibration without paired photographs, characterize
each device separately. Measure the lamp and camera with narrow spectral
bands or a transmission target of known spectra. Measure the X5's transmission
path using scanner-compatible film with certified neutral steps and color
patches. Preserve raw corrected RGB, processing settings, and exposure.
Reserve separate steps and colors to test both devices. The X5's reflective
white sheet is a different calibration from its transmission path
([Hasselblad manual](https://cdn.hasselblad.com/a99c4b40-9059-4122-afd2-04e004395e55_x1-x5-scanner-manual-v1.5_eng.pdf#page=11)).
There is no measured scanner response file here for that last step. A
finished-pixel claim would additionally need native FlexColor output with
the same image region and settings. A three-channel photograph generally
cannot uniquely determine an arbitrary transmission spectrum.

## Reproduce the observations

```sh
python3 -m research.sony_bands "$FLEXCOLOR_SONY_RGB_LIGHT_FIXTURES" "$FC_UNPAIRED_SETTINGS"
python3 -m research.lento_station "$FC_LENTO_FOLDER"
python3 -m research.sony_roll "$ROLL" > roll.json
python3 -m research.roll_field_check "$ROLL" roll.json "$FC_LENTO_FOLDER"
python3 -m research.x5_response_check "$ICC"
python3 -m research.density_check "$FC_UNPAIRED_SETTINGS" "$DCP" "$ICC"
```

The Lento report compares the saved frame 070 red measurement. Set
`FC_LENTO_REBATE` to that ARW for the independent native-site regression
in `test_lento_station.py`. Source photographs, saved flat arrays and
proprietary profiles stay outside the repository.
