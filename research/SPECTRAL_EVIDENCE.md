# Can we model FlexColor without another scan?

**Acquisition update.** [The scanner and midtone checks](RGB_VERIFICATION.md)
identify the archived Superia plane as a 949 record under the available
model map. Its profile is shared with the X5. The two devices cannot be
distinguished from that profile alone.

**We can estimate the camera, lamp and scanner separately.** The new
profile preview is the best tested against the X5 profile. The alternative
transmission preview is a closer fit to one piece of clear negative film.
Neither validates a finished photograph. The two tests answer different
questions.

## What to run

Both examples assume a Sony ILCE-7CR ARW with clear film visible, the
Skier Sunray light and UltraMax 400. The ICC is the original local
Flextight_X5_949.icc. Use an unused output name or omit the output option
to get measurements only. Run the following commands from the project root.

```sh
python3 -m flexcolor auto-negative frame.ARW --density-x5 research/sony_skier.json "$ICC" --monotone-x5 -o chart.tif
python3 -m flexcolor auto-negative frame.ARW --density-x5 research/sony_transmission.json "$ICC" -o trial.tif
```

The station file selects the target space. Combining the second model with
the chart flag is an error. The old density command stays available with
`research/ultramax_station.json` and no new flag. All three report
`exact: false`. The [film-edge, gate and midtone controls](INDEPENDENT_STATION.md)
are unchanged. The original exact FFF renderer is separate.

## Camera and lamp

- **Camera.** I found no directly measured ILCE-7CR sensitivity table.
  [Sony confirms the A7CR shares the A7R V sensor](https://www.sony.eu/presscentre/sony-releases-two-new-alpha-7c-series-cameras).
  The [Academy's aliases](https://github.com/AcademySoftwareFoundation/rawtoaces-data/blob/main/data/aliases.json)
  map the A7R V to [Wētā's A7R IV table](https://github.com/AcademySoftwareFoundation/rawtoaces-data/blob/e9b8503cf8a0641f40e5345d9757bde60c15f423/data/camera/Sony_ILCE-7RM4_380_780_5.json).
  The table covers 380–780 nm every 5 nm. Wētā lists Lightsaber as the
  measurement equipment. The grid can include interpolated values. On this
  host the A7CR and A7R V Adobe Standard profiles agree in both ColorMatrix
  and both ForwardMatrix tags. The A7R IV differs on all four. The proxy
  leaves uncertainty in optical filters, lens and relative gains.
- **Check against the A7CR.** On the right half of the earlier [three-light
  Sony experiment](sony_bands.json), mean absolute error across the six
  cross-channel ratios fell from 7.58 to 4.38 percentage points. The left
  half went from 7.50 to 4.34. This comparison uses ideal impulses at 665,
  525 and 455 nm. The true emission bands are uncertain. Green relative to
  blue under the blue exposure was 0.430, versus 0.292 predicted. There is
  only one scene, and the two halves are related.
- **Lamp.** I read the [published intensity plot](https://www.kphoto.com.tw/image/catalog/Product/AAA5/AAA520B_8.jpg)
  linked by the [Skier Sunray Copy Box 3 listing](https://www.kphoto.com.tw/index.php?category_id=57&product_id=27475&route=product/product).
  Tick positions determine wavelength. The height of the colored region
  gives relative output. This is a digitized plot. Spectrometer readings,
  revision, setting and exact unit remain unknown. CIE 1931 integration
  gives about 5,345 K with a blue peak near 453 nm. The label says 5,600 K.
  The model uses the curve directly. It does not assume a blackbody at
  either temperature.
- **Check against Roll 2.** All 37 ARWs had an associated settings file
  with the same [FilmLab Skier preset](https://www.filmlabapp.com/release-notes).
  36 also specified generic Sony and UltraMax 400. The lamp curve differed
  from the chart by 0.68% of peak RMS at 41 common wavelengths. Both may
  come from the same source. Neither records the actual lamp. No verified
  Lento Dock 35 spectrum was found. The unrelated Lento reference stays off.

[Camera and lamp calculations](spectral_station.json) include a contrary
result. The measured roll median red/green and blue/green ratios at the
orange film border were 0.839 and 0.372 across 29 earlier detections. The
generic prediction was 0.772 and 0.424. The new estimates are 0.716 and
0.400. The red prediction is worse. Unverified film and channel gains matter.
The renderer always measures the actual rim or uses an explicit film-base
input. The models work from ratios to that base, so constant gains cancel.

The 5 nm products of sensor sensitivity and lamp power are integrated
against piecewise-linear interpolation of film transmission. This preserves
the existing 10 nm film grid and its two reference points. A uniform empty
exposure remains optional. At frame 070's exposure the new model implies
an empty green channel around 123% of the camera ceiling. This warns of
possible clipping. No empty shot was taken or substituted.

## What the X5 profile tells us

The [HutchColor guide](https://www.hutchcolor.com/PDF/User_Guide.pdf#page=6)
describes a 22 by 29 layout with 528 active patches. The local X1/848/646
and X5/949 ICCs have that layout and identical patch IDs, XYZ, Lab and media
white. The original emulsion and serial are unknown. The profile tables
contain no wavelength measurements.

For the new [chart model](monotone_check.json), fit 55 terms up to degree
five in the fifth roots of relative XYZ. Fix white. Beyond well-supported
colors, blend toward the earlier six-term model. Tabulate the prediction
on 33 by 33 directions per face and 49 intensities. The cumulative maximum
on each line makes predicted RGB nondecreasing as the same XYZ color gets
brighter. Trilinear interpolation uses fixed weights between directions
on a ray. Above unit intensity the response continues with a positive
power and a cap. This property applies only to the chart stage. The camera
density limits, local contrast and midtone choices can still change color.

| Test on the shared profile | Earlier chart fit | New chart fit |
| --- | ---: | ---: |
| RMS channel error on 108 excluded colors, out of 255 | 0.788 | 0.474 |
| RMS over five folds on the 419 training colors | 1.072 | 0.824 |
| Downward steps on 528 fixed-color lines, 129 intensities | 353 | 0 |

Rows D, I, N and S and a repeated training XYZ are excluded during fitting.
The options and thresholds were explored on this profile, so these are
internal comparisons. The prediction equates fully transparent film with
the scanner profile white. Using absolute XYZ instead changes exposure.
Both are tested below. The chart model cannot tell us how the X5 encodes
negative data before inversion.

## Inferring a possible wavelength response

[Wolf Faust's public test set](https://www.colorreference.de/testdata/index.html)
includes five Velvia 100F slides with spectral transmissions every 10 nm
and scaled Flextight 848 TIFF exports from FlexColor 4.5. The reference
and scan files describe the same test slides, with no Sony photographs
or new scans. All 1,440 patch windows were unclipped. The exports have
different Photoshop color-space labels. I kept the recorded RGB separate
from the ICC device values.

1. Use the first four slides as a library of 1,152 film spectra. For each
   X5 profile color, start from the closest eight library colors in log XYZ.
   Vary the log spectrum in three principal directions until its calculated
   XYZ agrees with the reference. Several spectra can have identical XYZ.
   This approach specifically assumes Velvia-like behavior for the profile.
2. Fit independent nonnegative, smooth weights on 400–710 nm and one power
   per channel to predict the 419 training codes. Changing the smoothness
   penalty moves the fitted peaks over 610–640 nm red, 540–550 nm green
   and 460–470 nm blue. The middle setting gives 630, 550 and 470 nm.
   Its 108-color RMS error is 3.17 out of 255. These are effective weights
   including optics, illumination and processing. They cannot identify an
   individual CCD or lamp.
3. **Independent slide check.** With slide 5 held out, reconstructed spectra
   differed from actual transmission by 0.00348 RMS on a 0–1 scale. Fitting
   encoded 848 exports on slides 1–4 from measured spectra gave 2.89 levels
   RMS on slide 5. Reconstructing the training spectra from the other
   training slides gave 2.94. Directly substituting the 848 profile yielded
   20.39. Never feed those edited TIFFs to a raw scanner calibration.
4. A separate cubic adjustment from 848 profile RGB to X5 profile RGB
   dropped the 108-color RMS from 1.73 to 0.37. It requires the actual
   encoded 848 chart values. It cannot be used to score a Sony conversion.

[Scanner calculations and weights](scanner_spectra.json) keep the 848
exports out of the X5 fits.

## An existing negative tests the assumption

I extracted the minimum and typical mid-scale dye densities from Figure 18
of [Fujifilm's Superia X-TRA 800 sheet](https://www.fujifilm.com.hk/products/consumer_film/pdf/superia_xtra800_datasheet.pdf#page=4).
The known [Superia RGB14 plane](../docs/PROJECT_EFFORT.md#L645) is preserved
in a local settings variant. Its entire pixel hash matches the original.
A 1,200 by 400 clear-film region had median **10,640 / 7,131 / 5,184**.
The published specimen and this roll can differ in age, version and processing.
There is no corresponding measured midtone.

| Model after scaling red to 10,640 | Green error | Blue error |
| --- | ---: | ---: |
| Monotone chart, clear light as white | −21.22% | −17.63% |
| Monotone chart, absolute D50 divided by media white | −19.16% | −16.25% |
| Effective spectral model with chart gains | −9.14% | −15.81% |
| Unit-integral weights, power 2.0 | −5.59% | −7.41% |
| Unit-integral weights, power 2.2 | −1.58% | −0.47% |
| Unit-integral weights, power 2.4 | +1.89% | +5.72% |

[Archive check](superia_check.json) and [power comparison](inferred_station.json).
For the last three rows, divide each estimated response by its sum and
integrate transmission. Take the corresponding root and multiply by a
single value to match the measured red code. We explored these powers
after seeing the sample. The 2.2 candidate uses a gain of 1.038668.
This power is a hypothesis about scanner encoding, independent of the
FlexColor Gamma control. The good agreement applies to the film base used
for selecting the model. Neither of the other two colors is an independent
validation set. A base measurement cannot test midtones, saturation or
the Auto algorithm. The trial applies the same encoding to modeled
UltraMax densities, a further assumption.

**Best next evidence without making a scan** would be an archived X5/949
3F transmission target with its own measured patch file and recorded settings.
A second independently identified base could test the gain at another
point. Generic film curves or edited TIFFs cannot certify exact output.

## Reproduce the numerical checks

Use the project's imaging dependencies plus SciPy, colour-science 0.4.7
and Poppler's pdftocairo. Use the original local ICCs side by side, and the
[Set 9 reference](https://www.colorreference.de/testdata/testscan9cgt.zip)
and [848 exports](https://www.colorreference.de/testdata/scans/Imacon%20848.zip)
in a single folder with their original names. The camera table, chart JPEG,
Fuji PDF and archives are checked by hash. The base check verifies the
decoded pixel plane. The roll count alone is optional.

```sh
python3 -m research.spectral_station "$SONY_JSON" "$SKIER_JPG" "$FPRC" --roll "$ROLL" -o chart-station.json
python3 -m research.monotone_check "$ICC"
python3 -m research.scanner_spectra "$ICC" "$ARCHIVES"
python3 -m research.superia_check "$FUJI_PDF" "$SUPERIA_FFF" "$ICC"
python3 -m research.inferred_station "$SONY_JSON" "$SKIER_JPG" "$FPRC" "$FUJI_PDF" "$SUPERIA_FFF" -o trial-station.json
```

The final two commands use the saved middle fit in `scanner_spectra.json`.
No automatic downloads, camera connections or native application are required.
