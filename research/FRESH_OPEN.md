# What a fresh negative does in Windows FlexColor 4.8.9.1

**Keep the orange film color in the scanner estimate. Use the original negative preset and measure the right area.** A fresh scan and a saved 3F can give quite different prints from the same raw samples. In this build, orange is a clue to film type and borders. There is no separate clear-film division in the ordinary negative conversion we traced. The final Auto calculation chooses six limits after a common negative transform. It keeps the setup's midtone controls.

[Opening a 3F](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=70) normally loads the marked default history row. It need not be the last row or the original edit. [Scan 3F](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=119) gives the operator separate choices for film type, setup and Auto Levels. A [new selection](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=57) can also run Auto, depending on preferences. [File loading and history](OPEN_HISTORY.md) gives the exact Windows selectors and exceptions.

## From light to positive

1. **Measure the scanner.** The ordinary transparency path corrects the dark reading and response of each sensor site using calibration tables. The [early detector pass](FRESH_ACQUISITION.md) may use a shorter integration, capped at 9,000 host units, and compensates for its length. It omits the normal 35-count offset. On a suitable X5 or 949 holder, autofocus or automatic film detection can request this measurement independently of Auto Levels. The common factory settings supply no evidence of a different per-color shutter time for negative film.
2. **Choose the setup.** The [detector](AUTO_LEVELS.md#before-capture) checks the colors and strengths of low and high readings against two references. The test distinguishes film classes, without identifying a particular emulsion. The operator can force a type. The same-type current setup can be selected by preference, otherwise the job looks up a configured setup. The fallback for a color negative is Negative RGB standard. The archived settings constructor clears both indexed flag groups, turns on Auto Levels, selects automatic film type and crop, sets Bleed to zero, resolution to 300, and UseFormat off at 7051CFFA and 7051D073–D0E9. Persistent preferences and job overrides can replace these choices.
3. **Set provisional limits.** With Auto Levels on, 7024B0AE–B0CB uses the detector's minimum and maximum for each channel. These are separate from the classification percentiles. For a negative it reverses the ends and uses the integer part of `16383 × (1 − linear / 16383)^5`. If measurement was disabled, the host supplies the full range. A failed measurement can skip a position. The two proxy tests in the JSON reverse a square-root encoding on a reduced picture with and without subtracting 35. Neither reconstructs the earlier sensor rows.
4. **Acquire and find the picture.** The [readout](X5_READOUT.md) normally adds the pedestal and square-root encodes the corrected signal. The crop search makes a separate decoded copy, examines all four edges and can change the area used for Auto. See [the orange reference and control tests](ORANGE_MASK.md). The lookup for the eventual negative stays on the encoded samples.
5. **Measure the final limits.** If Auto Levels is off, the gate at 70248CE9 skips remeasurement. Otherwise 70248CF6–8D69 multiplies the selected rectangle by the ratio of record to working resolution and 70248D6F calls spatial Auto. On the standard path each encoded code x first becomes `floor(16383 × (1 − (x / 16383)²)^5)`. Each channel is averaged over complete 3 by 3 windows with truncation after each axis. The smallest and largest averages set its limits. Standard uses zero percentage adjustments and both Remove Cast controls on. A neutral edge is unnecessary. Sharing the limits across channels instead leaves a strong color cast in the controls.
6. **Save and display.** The gate copies the six measured words and stores the exact minimum shadow and maximum highlight at 70248D74–8E26. The file's current record goes through 70340760 at 70248E32. The Auto button synchronizes the two masters at 64-code display precision instead. Only the channel words enter the tested tone tables. The standard preset keeps Gamma 2 and Gray inputs 94, 92 and 90, mapped to their truncated mean of 92. Built-in negative curves and the separate Gray adjustments are active even with identity editable curves. Auto does not infer a scene-specific midtone or a new lamp exposure.

## Which border reference applies?

The optional RGB comparison in the crop search matters only with three populated words. The scanner initializer at 703477AC–77E2 zeros +230/+232/+234. In the ordinary Scan 3F path, 702497FE–9801 copies the scanner model from +64. At 70249C25–9C34 **only model 13** can enter the branch containing 70249C75 and 70249D19. The latter is the direct caller of 70365200, which can store the RGB reference at 70365A14–5A1A. The later calls to 703660C0 at 70249EF0 and 70249F2E also require model 13 at 70249EA7–9EC6. [X5 is model 15 and 949 is model 12](X5_TIMING.md). The working assumption is therefore an empty transient reference for a fresh X5 or 949. The fixed orange comparison within the line classifier still applies. A different code path or a live memory trace showing nonzero state would change this assumption.

The [line classifier](border_line.py) and [four inward searches](scan_crop.py) implement the negative branch. The ordinary input to the latter is a copy decoded by the X5/949 slot at 70360920. For a reduced preview of width w and a full image of width W the scale is the truncated value of `w × working resolution / W`. At zero Bleed the allowance subtracts one pixel. A cut of k pixels from the left gives a left coordinate `float32(2.54 × k × W / (w × record resolution))` in centimeters. The right edge uses w minus the right cut. Height uses the corresponding vertical quantities. The Auto step measures integer origins and extents separately. A rectangle explicitly spanning the frame can lose a last row or column during conversion, unlike the four-zero whole-frame sentinel.

## The same samples at each setting

Values are median weighted RGB8 codes on an unchanged sample, before saturation, sharpening and ICC conversion. Scanner cases use their selected IFD2 preview area. Camera cases use a fixed grid over the previous meter in the full estimate. Every column uses the unmodified standard preset. The earlier meter uses the saved scanner crop or the previous camera area. The automatic search uses zero Bleed, no format constraint and an empty reference. The whole-preview column bypasses physical rounding.

| Input | Auto off | Earlier meter | Automatic search | Whole preview | Search trims left, top, right, bottom |
|---|---:|---:|---:|---:|---|
| 848 negative | 15.598 | 24.491 | 24.481 | 24.491 | 5, 5, 4, 5 |
| 949 Superia settings variant | 10.069 | 5.140 | 5.140 | 5.140 | 0, 0, 0, 0 |
| Sony 38 | 0.000 | 2.430 | 2.430 | 3.924 | 18, 1, 7, 124 |
| Sony 43 | 9.147 | 13.458 | 15.659 | 15.659 | 3, 0, 7, 0 |
| Sony 51 | 44.838 | 57.758 | 58.194 | 59.334 | 1, 0, 7, 0 |
| Sony 81 | 55.177 | 45.165 | 63.892 | 70.229 | 0, 0, 7, 0 |
| Fuji 2 | 150.182 | 125.568 | 125.568 | 125.568 | 0, 0, 0, 0 |
| Fuji 9 | 124.047 | 118.625 | 118.625 | 118.625 | 0, 0, 0, 0 |
| Fuji 18 | 76.447 | 89.447 | 89.447 | 89.447 | 0, 0, 0, 0 |
| Fuji 29 | 164.153 | 150.354 | 150.354 | 150.354 | 0, 0, 0, 0 |

Sony 81 changes from RGB shadows 1021, 5774, 9511 to 323, 3872, 7740. Its highlights stay fixed. The 593 by 387 preview with seven pixels excluded on the right gives a final 585 by 386 meter after physical conversion. Directly using 586 by 387 yields 66.510, missing the rounding step. Sony 38's dark lower area is a warning against using the detected rectangle as a destructive trim. Its two changing shadow limits move by just four codes each. Even the brightest of the 88 tested RGB factory setups with the earlier meter only reaches 3.29 there.

On the 949 file, opening the saved record gives 33.276. Pressing Auto on that setup gives 6.634. A new standard interpretation gives 5.140. The 848 file gives 24.944 saved and 25.481 after Auto. These files are useful controls for the rendering decision. Their saved histories do not identify the live job.

## Verification boundary and use

The [fresh gate comparison](verify_fresh_open.py) ran the original Windows arithmetic offline against prepared RGB14. Ten inputs times three settings matched 240 of 240 endpoint words including masters. The tests cover Auto off, Auto on and Auto on after substituting unrelated initial limits. The latter two agreed on every input. A separate test checks unequal resolutions. The local graph with the two different master rules produced zero differences across 491,520 table entries. The earlier meter still reproduced all 360,734,034 RGB8 components of the eight earlier camera previews.

The line test matched 1,111 synthetic rows. The private full search replay supplied decoded rows, rotation, scratch storage, line initialization and arithmetic services. The original classifier and search loop matched all 40 side trims and all 40 floating coordinates, then the final gate matched the ten areas and 80 limit words. A sensitivity check with the 949-like triple 6910, 3103, 1640 in the extra reference rejected all nonzero trims. That is a counterfactual check only.

Use an existing direct scanner color negative or an unshifted technical TIFF from [raw_auto](raw_auto.py). The optional automatic crop changes measurement only. Remove that flag to use the earlier area. The result is a fresh standard rendering with comparison numbers for the alternatives.

```sh
python3 -m research.fresh_open negative.fff --scan-crop --out preview.png
python3 -m research.fresh_open estimated-raw.tif --scan-crop --full-size --out result.tif
python3 -m research.verify_fresh_open negative.fff estimated-raw.tif
python3 test_border_line.py "$FLEXCOLOR_RE/FlexColor.dll"
```

Set FLEXCOLOR_RE to the local archive containing Negative_RGB_standard.xml. The numerical verification additionally requires the exact 4.8.9.1 image, pefile and Unicorn. No user preferences or original files are written.

**What is still unknown.** We supplied the working raster and geometry to the arithmetic. A real live crop can see different holder borders, reduction, scanner calibration and job preferences. The raw estimates reuse the previous [camera model](RAW_AUTO.md) and assume 300 dpi for the record and working descriptions. The Sony and Fuji observations alone do not determine the [physical X5 response](RAW_SPECTRAL_CHECK.md). This work uses no paired scans or new curves. It cannot guarantee a match to every X5 scan or to an operator's preferred print.
