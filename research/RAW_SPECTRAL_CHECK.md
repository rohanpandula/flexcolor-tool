# What fixes the absolute negative codes?

**Keep film transmission, scanner gain and rendering separate.** The strongest discrepancy on these Sony captures comes from the assumed transmission of unexposed film. Rescaling the camera data to its own clear edge removes exposure variation. It also discards the absolute transmission of that edge. The [trial station](kodak_station.json) puts this scale back from a stock preset. The measured camera edge itself never sets the scanner's absolute scale.

## An independent check on the Sony film base

I compared the film meter's edge estimates on 50 Sony sets with the [open-gate reference](air_reference.py) from the corresponding roll. Both use projected camera amplitudes after spatial gain correction. I scaled flat exposures 77 and 95 to the film pulse times using [the recorded ratios](SONY_STOCK.md). The ratio of edge to scaled flat estimates transmission if output is proportional to pulse duration and the optical path is stable.

| Camera band | UltraMax preset under assumed LEDs | Median of 50 edge / air ratios | 5th–95th percentile | Extra optical density, median |
| --- | ---: | ---: | ---: | ---: |
| Red | .5807 | .4691 | .4568–.4802 | .0927 |
| Green | .2431 | .1543 | .1506–.1558 | .1974 |
| Blue | .1201 | .0873 | .0851–.0884 | .1383 |

These are three **camera** bands. Multiplying scanner RGB by these three ratios would assume its channels see the same spectra. The existing X5/949 chart fit has effective centers of 633, 548 and 465 nm, compared with the assumed copy light's 655, 525 and 455 nm. Film stock, processing, edge selection, spectral weighting, pulse scaling and stray light can all affect this comparison. The camera data alone cannot assign the discrepancy to the orange mask.

I tested the specific case where the entire discrepancy is a smooth change in mask density. I fitted three coefficients per edge to its measured transmissions, then kept the preset's density increments above that new base. For each of 14,156 interior points I solved for the film spectrum as described below, holding the scanner and its 949 reference fixed. The median changes in estimated RGB14 were **−1,120 / −1,416 / −863** against direct inversion with the original base and **−1,320 / −1,521 / −889** against the current polynomial trial. Varying the width of the mask interpolation from 25 to 35 to 45 nm gave median full ranges of 145 / 46 / 2. These are conditional shifts. They give no correction to apply automatically to unrelated rolls or to Fuji.

## Separate the spectrum from the encoding

I recalculated the camera ratios directly from 34 GFX100 II sets modeled as Pro Image 100 and 50 A7CR sets modeled as UltraMax 400. I used no positive image, scene-fitted curve or corresponding scanner frame. Each alternative below keeps the 949 reference except the explicit open-white test. Values are median absolute differences in 14-bit codes per channel. Ranges use the maximum minus minimum at **each point** before summarizing.

| Change | Fuji R / G / B | Sony R / G / B |
| --- | ---: | ---: |
| Trial station median codes, for scale | 7,235 / 4,493 / 3,636 | 10,747 / 7,617 / 5,407 |
| Replace polynomial with direct inversion of its three-band dye family | 115 / 42 / 9 | 163 / 85 / 17 |
| Change the dye shapes in the direct inversion | 32 / 9 / 21 | 23 / 10.5 / 13 |
| Use digitized LED curves in the direct inversion | 150 / 99 / 83 | 93 / 56 / 72 |
| Range across five scanner responses for the first inversion | 50 / 123 / 25 | 63 / 106 / 43 |
| Range across all 15 combinations | 204 / 226 / 125 | 170 / 196 / 117 |
| 95th percentile of the same 15-way range | 280 / 259 / 172 | 299 / 256 / 219 |
| Replace the trial's 949 gain with 17,406 times transmission, retain pedestal 35 | 304 / 517 / 399 | 455 / 895 / 610 |

The [five KLI-8023 hypotheses](x5_candidate.json) span 2.80–3.23 RMS levels out of 255 on 108 held-out **positive chart** patches. The fits share a sensor assumption, inferred spectra and reference. The 15-way ranges cover only those tested alternatives. An actual X5 can lie outside them. Scaling to [the measured 949 base](X5_ACQUISITION.md) forces agreement there and cannot verify the scale on another stock or scanner.

## A physical control

Insert an ideal neutral filter with transmission 0.5 **over the measured patch alone**, keeping the clear edge and white unchanged. For that experiment every integrated linear transmission halves, whatever the sensor. I compared the station's prediction on half the input ratios with half the original predicted scanner signal, applying the same offset and square root last. The median absolute differences were 248 / 42 / 56 codes for Fuji and 610 / 247 / 106 for Sony. This illustrates a limitation of the polynomial outside its assumed film family. An achromatic filter adds a new spectral degree of freedom. Real exposure changes develop colored dyes, so this control cannot establish the error for a particular scene or justify a new tone curve.

## Reproduction details

- Start with [registered captures](rgb_capture.py) from inventory sets 2–37 except 3 and 10, and 38–75 plus 78–93. Correct Sony spatial gain before reducing both dimensions by six with area averaging. Exclude any output cell touching a saturated input. Use [the edge estimator](film_meter.py) with no roll fallback. Sets 46, 57, 74 and 75 lacked an accepted edge. Single-edge estimates are included.
- Use the central half in each dimension, divide by the edge and take every 320th unmasked cell in row order starting at zero. Keep positive ratios at most one and require no density extrapolation limit on either the original or halved ratios. Keep only solutions with all three coefficients between zero and two for all three inversions. This retains 17,495 of 18,700 Fuji and 14,156 of 16,340 Sony samples. Points share frames and cannot be treated as independent experiments.
- Use the [station's 10 nm spectra](hct_station.py). Let B and M be stock base and midscale transmissions. Define three Gaussian shapes P normalized to sum to one at each wavelength. Solve for three coefficients u in `T = B × (M/B)^(u @ P)`. This is the [three-band simulation](fit_density.py) inverted directly. Starting from zero, use Newton steps on `log((camera @ T) / ((camera @ B) × observed_ratio))`. Maximum absolute log residual was below 0.0000000001. The three alternatives use center/standard-deviation triples in nm of (450,535,655)/(40,35,50), (455,550,640)/(33,37,45), or the first set with [digitized LED bands](rgb_film.py) replacing nominal bands. These smooth shapes are hypotheses. The two stock curves do not uniquely specify individual dyes.
- For each scanner, multiply the Kodak RGB responses by its DINS common shape, normalize each channel to unit sum, and integrate T and the [Superia base](superia_check.py) separately. For their ratio r and observed 949 base A, round `sqrt(35 × 16383 + (A² − 35 × 16383) × r)` to nearest integer. The five alternatives use smoothing 0.001, 0.01, 0.1, fixed A4 and A4 with smooth optics. The reference is 0.01.
- For the mask test, solve the same equations with M replaced by 0.5 B, centers 455, 525, 655 nm, common standard deviation 35 nm and target equal to measured edge / air. Denote that solution spectrum by B′. Recompute the nominal direct inversion using B′ and M × B′/B. Apply the observed edge normalization only once.
