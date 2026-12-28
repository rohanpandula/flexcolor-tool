# How much light did the negative transmit?

The Sony records let us estimate transmission relative to an open gate for **these two rolls**. The estimate assumes that a pulse eight times as long gives eight times the signal. An independent exposure tests that assumption. The red signal with the gate apparently open was **8.8% below** the projected value. The strongest green and blue channels clipped. Keep the air estimate separate from measured clear film and from any claim about the X5.

## Sony in the units used by the preview

[The raw measurement](air_reference.py) uses the Sony coefficients from [the camera fit](rgb_group_fit.json), the same Bayer-site projection as [capture](rgb_capture.py) and [the sibling gain maps](film_meter.py). Flat fields already share camera coordinates. We used zero registration shifts, the corresponding two-pixel trim and the middle half in both dimensions of the original projected plane. Each central region had 3,763,584 pixels. Neither flat had a clipped site there.

| Active flat | Corrected median at flat timing, RGB | Expected open gate at film timing, RGB |
| --- | --- | --- |
| 01, set 77 | 0.060421, 0.326371, 0.492418 | 0.483368, 2.611037, 3.938991 |
| 02, set 95 | 0.058982, 0.322664, 0.488539 | 0.471859, 2.581375, 3.907966 |

Values above one extrapolate past saturation. They can be denominators in a model, never recovered highlights. These amplitudes depend on the projection and gains. The Dock LUT's own `air` numbers use a different scale. The [capture records](SONY_STOCK.md) give actual film pulses of 45,264, 121,035 and 33,701 µs against flat pulses of 5,658, 15,129 and 4,213 µs. We applied their ratios once. The shutter was open 1 s on film, 1 s on flat 77 and 0.8 s on flat 95. Multiplying by a second shutter ratio would assume continuous illumination.

The following uses the same projection and gains on nearly uniform film or the indicated fragment, divided by that roll's extrapolated air. The two incomplete end exposures have **filenames** 039 and 017. They are outside the numbered set inventory.

| Roll and frame | Region | Corrected signal, RGB | Estimated transmission, RGB |
| --- | --- | --- | --- |
| 01-037, set 74 | center | 0.21968, 0.39752, 0.34431 | 0.45448, 0.15225, 0.08741 |
| 01-038, set 75 | center | 0.21978, 0.39722, 0.34386 | 0.45469, 0.15213, 0.08730 |
| 01-039 | left fragment | 0.22544, 0.39996, 0.34478 | 0.46640, 0.15318, 0.08753 |
| 02-017 | narrow left strip | 0.22898, 0.40019, 0.34104 | 0.48528, 0.15503, 0.08727 |

Coordinates in the original half-resolution Bayer plane are zero-based and half-open. Both fragments use rows 768–2367. The left fragment uses columns 384–1407, the narrow strip 32–159. For 02-017, the adjacent bright region in columns 256–383 read 0.44498 in red. The red film-to-bright ratio there was **0.515**, with identical pulse and shutter time. At the center the red open signal was 0.43032, compared with the extrapolated 0.47186. Every central projected pixel had at least one clipped site under both green and blue. Neither a clean empty gate nor truly unexposed film has been certified.

[The station](kodak_station.json) assumes UltraMax base transmission of 0.58072, 0.24312 and 0.12011 under [three assumed spectral bands](rgb_film.py). Set 75 appears denser by 0.106, 0.204 and 0.139 optical-density units using the projected estimate. The discrepancy includes the stock model, possible base fog, actual illumination, projection, flare and timing. It cannot be assigned to one cause. Applying it to an image already divided by measured film base would count the same film base twice.

## Independent site check

We averaged 64 × 64 native sensor tiles within the active crop, subtracted 512 and divided by 15,360 − 512. Green uses both green sites. For each light we divided each tile by the corresponding tile of its own flat times that light's pulse ratio, with no projection, gain maps or registration. The center used tile rows 24–73 and columns 37–110. The same-color sensor sites gave the following results.

| Set | Median transmission, RGB | Central tile 5th–95th percentiles, RGB |
| --- | --- | --- |
| 74 | 0.48079, 0.15273, 0.08559 | 0.47470–0.48549, 0.15106–0.15425, 0.08475–0.08642 |
| 75 | 0.48068, 0.15241, 0.08548 | 0.47576–0.48608, 0.15122–0.15433, 0.08471–0.08646 |

The narrow ranges measure spatial consistency. A systematic error remains possible across the entire frame. For 02-017, the ratio of apparent open signal to flat 95 should have been close to eight. Under red light the R, G and B sites gave **7.576, 4.620 and 1.994**. Under green the unclipped R and B sites gave 8.045 and 7.748. Under blue the unclipped R sites gave 7.368. Thus projection using the weaker sites can shift the result, especially in red. The site measurements and the projected preview amplitudes are not interchangeable.

### A second check where the bright gate fades into shadow

The lower edge of 02-017 includes unsaturated green and blue samples. Even a fraction of a Bayer cell of motion across this steep transition materially changes the result.

| Same-color sites | Unclipped samples | Before alignment | After alignment | Median shift in Bayer rows |
| --- | ---: | ---: | ---: | ---: |
| Red | 95 | 10.41 | 7.71 | 0.680 |
| Green | 99 | 8.38 | 8.32 | 0.011 |
| Blue | 107 | 9.06 | 7.67 | 0.229 |

Each number compares a region of 02-017 with flat 95. We divided raw crop rows 6144–6335 and columns 2672–6767 into blocks two rows high and 128 columns wide. For each light we used the unsaturated red sites in each of the 32 vertical profiles to locate the half-height crossing by linear interpolation. High and low levels were medians of the first 25 and final 16 blocks. We shifted the flat's same-color profile by the median crossing difference for that light, using linear interpolation. The table gives median ratios over blocks with no clipped site of that color and a film-timing signal from 0.10 to 0.75, capped at 0.30 under red to exclude the plateau. Using blue sites instead to locate the green-light edge gave 8.24. This supports roughly eightfold scaling near the gate shadow, with no validation of the saturated center.

## Reproducing the Sony air estimate

In each original roll folder use the red frame filename to select its active entry. Check that the recorded flat basenames are the ones used by the frame's spatial correction. Full historical paths can change when the scans move.

```python
import json
from pathlib import Path
import numpy as np
from research.air_reference import measure

def air_for(red):
    folder = Path(red).parent
    records = json.loads((folder / "dock-cache/dock-capture-light.json").read_text())
    row = records[Path(red).name]
    ref = row["reference_at_capture"]
    paths = [folder / "flatfield" / Path(p).name for p in ref["flat_raw"]]
    return measure(paths, np.array(row["applied_us"]) / ref["flat_us"])
```

The helper rejected reversed paths, a mixture of rolls, nonfinite ratios, ordinary film filenames and missing maps or files. It requires an explicit verified timing ratio and matching spatial correction. It cannot check that the requested shutter, aperture or illumination occurred.

## Fuji red setting check

The two Pro Image 100 records in `.run/journal.jsonl` have the same `run.base.metered_at` and `peaks` despite different `run.base.values` of (48, 205, 65) in the single A-B Normal RGB case and (99, 205, 65) in the 36-frame run. The peak records are insufficient as an independent measurement of open-gate light. The [Fuji calibration check](FUJI_REFERENCE.md) identifies an upper-tail measurement from the earlier metering operation and explains why it cannot substitute for an open-gate RAF triplet.

Three additional sessions ending in `RGB Red 48`, `RGB Red 64` and `RGB Red Headroom` recorded red settings of 48, 64 and 88. The first member of each of two attempts, `a1_01.raf` and `a2_01.raf`, provides a rough check on the same apparent scene. The runs flagged movement. These files do not qualify as accepted RGB sets.

We compared the red site means in corresponding 64 × 64 tiles after subtracting 257 and dividing by 65,535 − 257. Only tiles with signal between 0.01 and 0.40 at 48 and between 0.01 and 0.80 at both higher settings were used. To reduce movement sensitivity we required a maximum-to-minimum ratio below 1.10 in a 3 × 3 neighborhood at 48.

| Red setting comparison | Numeric ratio | Median signal ratio, attempt 1, 5,432 tiles | Attempt 2, 5,409 tiles |
| --- | --- | --- | --- |
| 64 / 48 | 1.3333 | 1.2744 | 1.2747 |
| 88 / 48 | 1.8333 | 1.6822 | 1.6827 |

Within those selections the red images correlate above 0.9999 in both attempts. Relaxing the neighborhood threshold to 1.20 changed the first attempt to 1.2749 and 1.6837. This suggests the settings do not directly scale recorded red light. The measurements cannot distinguish light electronics from sensor response, drift or movement. No physical pulse duration or camera-to-X5 transfer follows from the setting numbers.
