# Sony roll settings and the copy light

Keep UltraMax 400 as the working stock for the two Sony rolls from 7 December 2026. Both rolls used the same recorded light timings. **The lamp spectrum remains an assumption.** These captures have Dock Connect records, so assigning them the published characteristics of a Scanlight v4 would require additional evidence.

## What the roll records establish

The two source folders are `2026-12-07-01` and `2026-12-07-02` under the private Sony scans folder. The following counts use the film captures alone. The flat fields are separate.

| Roll | Triplets on disk | In the 245-set inventory | Last frame outside that inventory | Active flat set |
| --- | ---: | ---: | --- | ---: |
| 01 | 39 | 38, sets 38–75 | 039 | 77 |
| 02 | 17 | 16, sets 78–93 | 017 | 95 |

Both `dock-cache/roll.json` records specify Kodak UltraMax 400, `kodak-ultramax-400`, color negative, zero push and expired set to false. Both active `dock-cache/dock-film-stage.filmlut` files name `kodak-ultramax-400@1#ff092830`. The LUT text matches across rolls apart from the `air` line. The recorded air triples are (0.243281, 1.637559, 2.030015) and (0.226163, 1.614324, 2.004852). They belong to Dock's processing. They are unsuitable as direct normalized camera samples.

Film is a [selection in Dock Connect, step 5](https://lento.fun/support/manual/first-roll/). The choice supports the stock used by the preview. It cannot establish the physical emulsion, its processing history or the accuracy of the [UltraMax model](rgb_film.py). No readable stock inscription appeared in the inspected embedded green previews of roll 01 frames 038 and 039 or roll 02 frame 017. Frame 038 looks nearly uniform. Frame 039 contains a light region on the left and a dark region on the right. Roll 02 frame 017 looks very bright except for a narrow left edge. These are observations from processed previews only. They do not establish RAW clipping or certified clear-film transmittance.

## Exposure checks

The frame names in `roll.json` → `seq_triples` match the actual three files in each indexed set. All 56 groups have matching entries in `light.applied_us` and `dock-capture-light.json`. Each capture records the three sibling flat filenames and the same reference timing data as the active `dock-capture-ref.json`. The historical plural `dock-capture-refs.json` contains alternative sessions. Choosing an older entry from that history could introduce a factor of 20 in nominal light time on roll 02.

| Light | Applied per film exposure, µs | Nominal scan, µs | Reference flat, µs | Applied ÷ flat |
| --- | ---: | ---: | ---: | ---: |
| R | 45,264 | 45,260 | 5,658 | 8.00000 |
| G | 121,035 | 121,040 | 15,129 | 8.00020 |
| B | 33,701 | 33,700 | 4,213 | 7.99929 |

Both rolls have `dock.adaptive=false`, `dock.expo=SEQ`, `light.level_source=reference_p99`, `light.film_base_only=true` and profile-derived `light.acq_ratio`. The red-to-green and blue-to-green log₂ time ratios are −1.41898831 and −1.84456099, matching that profile entry. The applied timings are constant across the 56 groups. A change in these settings cannot explain frame-to-frame changes in the positives.

ExifTool's metadata-only check covered all 174 ARWs. All use the Sony ILCE-7CR, manual exposure, ISO 100, black level 512 and white level 15,360. All 168 film exposures and flat set 77 record 1 s. Only the three files in flat set 95 record 0.8 s. Lens model and f-number are unavailable. No aperture change can be inferred from the recorded zero. A shutter time alone does not measure the light reaching film. [Lento's Dock specifications](https://www.lento.fun/shop/dock-35/) describe separate control of illumination during the shutter interval, and [the Split workflow](https://www.lento.fun/trichromy/) uses separate narrowband colors. Neither source supplies a measured spectrum for this unit.

## Calibration implications

The [film meter](FILM_METER.md) divides by the clear strip from the same exposure, so it already cancels a uniform per-light exposure factor when the response is linear and unclipped. Keep the sibling maps as spatial corrections. Applying the eightfold timing ratio to that normalized result would count exposure twice.

For a separate test against an open-gate flat, scale the flat by its same-channel film-to-flat pulse ratio before taking a transmission ratio. Such a test would still need consistent sensor data, spatial alignment, no clipping, negligible stray light and a stable intensity per unit of pulse time. The logged values establish timing, with no absolute radiant-power scale or measurement of LED linearity. The proposed 655/525/455 nm centers in [the preview](rgb_film.py) remain a comparison model. No numerical wavelengths were established by these sidecars.

## Recheck on the private originals

For each roll, join the red filename in `roll.json` to the same key in `dock-capture-light.json`. Compare `applied_us` in RGB order to `light.applied_us[filename]` by the explicit r, g and b keys. Compare `reference_at_capture.flat_raw` by basename with the actual sibling files because the original directory names changed after offload. Check the `profile` line of the active film LUT and compare EXIF for the roll and its three references. Run in one roll folder at a time.

```sh
exiftool -fast2 -csv -Model -ExposureProgram -ISO -ExposureTime -FNumber -LensModel -BlackLevel -WhiteLevel ./*.ARW ./flatfield/*.arw
```
