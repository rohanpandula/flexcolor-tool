# Fuji Pro Image 100 reference

**Retain the same-roll base estimate.** The independent November calibration supplies a real upper-tail exposure measurement. It does not recover the median light through clear film in the current camera model. The two older sets of empty-gate RAFs are unsuitable for an absolute scale.

## What the rig saved

The 3 November 2026 Pro Image roll journal, NegPy Lab rig profile and calibration log agree on the stock, shutter 1/6 s, light settings 99 / 205 / 65 and channel measurements below. The profile records a region starting at (0.73, 0.44) of the image and measuring (0.017, 0.10) of its dimensions. The log reports a target of 58,982 and zero clipping in the calibration tests. The roll records ISO 80. The original calibration images were separate from the subsequent photographs.

| Quantity | Red | Green | Blue |
| --- | ---: | ---: | ---: |
| Calibration peak | 57367.476 | 58767.428 | 58961.952 |
| Peak divided by 65535 | .875372 | .896733 | .899702 |
| Median of 34 archived edge estimates | .716808 | .792446 | .764565 |
| Peak above edge median, stops | .288 | .178 | .235 |

This difference is between two statistics and two sets of samples. Applying it as three new white gains would assume their equivalence.

## How the numbers relate

I inspected the local NegPy source at commit `689ad0ef`, a 2 November snapshot of the 0.66.0 Dock line. The capture reports `0.66.0+dock.1`. An exact executable identity was unavailable.

- `negpy/services/rollrun/rig.py` passes a separate exposure per light. `services/capture/rig_probes.py` stores the peaks from the solve and calls `linear_demosaic` at half size.
- `infrastructure/capture/raw_demosaic.py` uses sensor RGB, unit white balance, linear gamma, fixed black-subtracted saturation, no automatic brightness or per-frame white rescaling. `services/capture/calibration.py` selects the **99.9th percentile** of the matching demosaiced channel in the region. The solve uses temporary captures.
- [Our decoder](rgb_capture.py) subtracts the site black level, normalizes by white minus black, aligns the color planes and projects all three sensor channels onto the response for each light. With normalized sensor vector u, unit-dominant response column m and D = diag(1, 2, 1), its amplitude is `(mᵀ D u)/(mᵀ D m)`. If u is exactly proportional to m, the normalized dominant reading already has those units. An individual channel percentile loses the other two channels, their spatial correspondence and the difference between a peak and a median.

I checked this scale with the actual frame 001 RAFs. They report black 257 and white 65535. In the same fractional region of each decoder's image, dominant sensor medians were .115084 / .104265 / .150088 and projected medians .115091 / .104388 / .151290. Dominant 99.9th percentiles were .270363 / .289298 / .324493. Frame 001 has picture content at that location. The check confirms similar units on this example. It cannot recreate the earlier calibration patch.

## What happened to the flats

The run's `flat_at=end` describes scheduling. The recorded check says `flat_later`, and the NegPy Lab profile still points to a stale 30 October flat. Its three GFX100 II RAFs were at 1/6 s and ISO 80. The 28 October set was at 1/8 s and ISO 80. Both sets reach 65535 in the red and blue dominant-channel 99.9th percentiles in the calibration region. On 30 October the central green exposure has median normalized RGB .523 / .996 / .999. With the blue exposure the same area reads .211 / .997 / .999. These near-ceiling measurements cannot establish a linear three-light open-gate reference. The separate NegPy station maps are labeled for Sony.

The Lab camera receipts retain file details, but the calibration RAFs were absent there. The remaining single receipt RAF uses 0.4 s. None of the RAF sizes in the GFX100 II Camera Scans folder on FilmscanWorkingDrive matched the 14 receipts from the calibration interval. No independent unclipped, matching November open-gate triple was identified in these locations. This check does not rule out another copy elsewhere.
