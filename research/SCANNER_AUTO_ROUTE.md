# Which pixels drive FlexColor Auto Levels?

**For a supported scanner 3F opened as an existing image, use the embedded 16-bit preview, meter the current crop with the spatial method and keep the selected negative setup's Gray and Gamma.** A camera photographing a negative has no such scanner preview. Using an estimated scanner image in its place is a separate approximation.

These findings come from read-only inspection of the Windows 4.8.9.1 image matching the installer digest in [auto_level_regions.py](auto_level_regions.py), checked against the structure of four local 3Fs. Addresses below refer to that build. This traces a specific path through the application. It does not establish which UI events produced old settings files or prove the exact processing of other builds. See [the arithmetic](AUTO_LEVELS.md) and [the balance controls](BALANCE.md).

## How the method is selected

1. At `0x7033D8B1`, the reader requests TIFF tag `0xB4C7`. The handler at `0x7058FE40` reads the length, then dispatches through slot zero of the record constructed at `0x70383660`. Its table at `0x7071F6DC` leads to `0x703839A0`. After two bytes, the next signed 16-bit word goes to acquisition offset `0x18` and the following word to `0x24`. For the big-endian files checked here these are the device and model. The device is at byte 2 of the payload, byte 6 including the length. A separate legacy fallback without this tag sets device 1 when tag `0xB4C2` is present.
2. The file-opening routine identified by its own SwitchToFile diagnostics (`0x70718DB8` and `0x70718EA4`) reads acquisition offset `0x18` at `0x7024D447–D470`, stores it in a local variable and copies it to document offset `0x1504` at `0x7024D7D4–D7E8`. The second reader at `0x70246914–695F` agrees. A TIFF-backed scanner is selected at `0x7024D852–D86B`, setting correction offset `0x11E4` to 2. This is a separate state variable.
3. All three UI calls (`0x7002577E`, `0x700FA705`, `0x7016F311`) pass the result of **document device equals 1**. At `0x702DBF9B–BFC7`, true selects the histogram estimator, false selects spatial. Device 0 in all four scanner samples therefore selects spatial. The histogram panel can also compute a histogram just for display at `0x7016E780`. The panel being open does not identify the estimator.
4. On the live scanner capture path, the test at `0x70248CE9` gates a separate call that explicitly pushes false at `0x70248D16` before `0x70248D6F`. The earlier prescan detector and its optional endpoint conversion are another operation. A device 1 camera-back neutral picker also uses a [separate white-balance calculation](BALANCE.md).

## Raster and scaling for the file path

- The device 0 path loads the ordinary buffer at work offset 8. At `0x7024DA46–DA97`, SwitchToFile supplies two limits of 1000 and calls `0x70341C40`. The reader follows two next-directory links at `0x70341CB4` and `0x70341CBF` to zero-based **IFD 2**, checks both dimensions, seeks to the first strip and reads three words per pixel. The display thumbnail is IFD 1. At `0x702E3BE0` the code tests TIFF tag 340 (`0x154`, SMinSampleValue). With that tag absent, the loop at `0x70341D42` shifts each unsigned word right by two. If the entry is present with nonzero type the shift is skipped. All four IFD 2 samples lack this tag. The loader has a distinct failure path for previews over its limits.
- Width and height are cached at document offsets `0x14F8` and `0x14FC` at `0x7024DB75` and `0x7024DB7B`. Getters `0x70247E80` and `0x70247ED0` return them when populated. At `0x700DDB87–DC62`, display dimensions can be exchanged for 90° and 270° rotations, while the TIFF width and height used by Auto come from the unrotated getters. The crop operates on the stored axes before display rotation.
- The TIFF scanner table `0x7072BEC4` has physical extent getters at slots `0x24` and `0x28` and pixel height and width at `0x44` and `0x48`. The physical extent calculation uses full TIFF dimensions (`0x7036A235–A261`), multiplier 1 on this branch (`0x7036A1D8–A1DF`), and the value 2.54 at `0x707339B0`. When TIFF ResolutionUnit is 1, `0x70369D70` takes the current description's resolution at offset `0x26`. Each dimension in cm is `float32(2.54 * full_pixels / Resolution)`. The unrelated nominal TIFF resolution and the original scanner's capture ppi need not equal this setting.
- At `0x702DBE30–BF7D`, the two scale factors are separately rounded to float32. With positive current crop bounds in cm, compute `x = trunc(left * sx)` and `w = trunc((right - left) * sx)`, with `sx = float32(preview_width / physical_width_cm)`. Use the same formula vertically. Truncate origin and extent independently. Clamp the right and bottom limits. If either pair of crop endpoints is equal the routine takes the whole buffer. Width and height must exceed 2 and the buffer count must be positive for this pass to update the endpoints.
- At `0x702DA952–A97F`, an alternate distortion-corrected buffer at work offset `0x10` is used only if a correction bit, object and corrected-preview flag are all active. SwitchToFile initializes the corrected flag to zero for the ordinary scanner path. A separate background high-resolution load may run using the buffer at document offset `0x1520` (`0x7024DB9C–DBEE`, `0x70439050`). That is a different destination. The measured source in the traced ordinary branch remains the preview.
- The spatial pass indexes each channel's table at `0x702DA98A–A9A7`, `0x702DAA30–AA71` and `0x702DAC00–AC44` before splitting planes and computing the two truncated three-sample means. The table builder at `0x702664E0` uses the outer negative curve for enabled negative input. Default NegVarGamma is 0.2, giving power 5, with input scale 16383 or 17700 under EnhancedShadow. The separate StretchNegGamma and NegVarGamma preferences can change that transform. The selected display Gamma, Gray and final output profile are separate from this measurement.

### Checks on the existing files

All 39 settings records use resolution 300. All four files are ResolutionUnit 1. The three legacy files have saved physical bounds matching the two independently calculated float32 dimensions exactly. The fourth contains only a zero crop. The projected rectangles match the previous [history analysis](auto_level_histories.json), which inferred physical extents from each file's largest saved origin-aligned rectangle.

| Source | Device / model | Full TIFF | Measured preview | Explicit physical full crop in preview pixels |
| --- | --- | --- | --- | --- |
| Color negative | 0 / 5 | 4877 × 4916 | 609 × 614 | 609 × 614 |
| Positive | 0 / 5 | 4233 × 5269 | 529 × 658 | 528 × 657 |
| B&W | 0 / 5 | 3356 × 5035 | 419 × 629 | 418 × 628 |
| Superia settings variant | 0 / 12 | 1859 × 1400 | 464 × 350 | Zero crop uses 464 × 350 |

The one-pixel differences arise from rounding the scale and truncating the product. A zero crop uses every pixel in all four cases. An old record need not have been produced by pressing Auto.

## What changes on Auto, a new crop and Reset

In the checked UI branch, the three shadow and three highlight words are written at `0x702DC120–C140`. Gray starts at correction offset `0x536` and Gamma at `0x52C` (`0x702D7CF0–7D28`). Neither is assigned in that loop. The UI then calls `0x7016E860` with its second argument zero. At `0x7016E8B0–E955` and `0x7016EAD2–EB08` it compares master limits to the minimum shadow and maximum highlight **after** dropping six low bits per channel. If a master bin changed, the new master is that bin times 64. An unchanged bin retains the old master's low bits. The three channel values retain their full 14-bit precision. The common routine and synchronization do not select a new gray pixel or set EV. A manual neutral click is a separate action.

The crop path at `0x700253D0` sets a flag when its hit test returns −1 and creates a new rectangle. At `0x70025646` it checks whether the rectangle changed. The call at `0x7002577E` requires both flags and a difference between the application preference byte at offset `0x938` and the Control key state (`GetKeyState(0x11)`). Thus the same final crop can retain different prior levels. Moving an existing crop does not satisfy the new-rectangle test.

Histogram Reset at `0x7016F370` calls `0x702D6A80`. That separate routine writes 128 into all four Gray entries and 16383 into all four highlights. With correction offset `0x11E4` equal to 1 it sets all shadows to zero and Gamma to 2.2. For the file reader's value 2 it sets all shadows to 1024 and Gamma to 2.0. Those defaults are inappropriate as a replacement for a stored negative setup during Auto.

**Limit of the trace.** A different active buffer, live device, user preference, modified setup, later UI callback or earlier edit can affect the result. A native before-and-after Auto action with the same crop would independently test this reconstruction. A separate camera/negative pair is unnecessary for testing this part of FlexColor.

## Direct numerical test on the original Windows build

We then went beyond the static trace. [The test fixture](native_auto.py) reads the exact archived Windows library by SHA-256 and runs the calculation in an isolated x86 emulator. The program code starts at the histogram panel's device test and runs through channel endpoint measurement, percentage and cast controls, master synchronization and panel cache. It stops at the first redraw call. The original negative Gray constructor is invoked separately on the resulting correction state. The harness observes the crop passed to the spatial routine and requires all six endpoint words to be written. Any write outside the master and channel endpoint fields of the correction record fails the test. It also checks that Gamma and the image description containing Exposure 12 and AdaptiveLight 0 are unchanged.

We supplied the decoded RGB14 pixels, setup fields, image sizes, a default negative lookup built independently with exact integer arithmetic, line memory and dimension getters. For comparison only, the device 1 test also supplies accumulated histogram counts. No scanner, application window or live Win32 callback was used. File selection, decoding, preview generation, the driver and processing after the redraw are outside this comparison. The emulator and the Python estimator consume the same input data.

| Validation | Observations |
| --- | --- |
| [Saved 3F settings replayed as fresh clicks](verify_auto.json) | 39 records from four files. Every projected crop, all 234 unrounded RGB endpoints, both masters per record, displayed channel bins and original Gray fields agreed. The separately evaluated Gray control points agreed for the 26 negative records, of which five are color negatives on two files. |
| [Controlled colors](verify_auto.py) | Three fields with different midtone colors between fixed extreme patches, each run with 90 setups. All 270 had identical six endpoints, preserving 86 distinct Gray triples. Removing the bright patch changed the highlights without changing Gray. |
| Additional controls | 128 spatial and 128 histogram cases with different signed percentages, channel linking, enhanced shadow modes, Gray and master low bits. The two formulae for each default and enhanced negative lookup agree at all 16,384 inputs. |
| [Independent legacy decode](legacy_auto_check.json) | Legacy B4C5 and C519 agree on all 39 saved settings. Only one B&W history matches a new spatial calculation on all six display bytes. No history matches the six unrounded endpoints. No saved record labels an Auto click. Older edits are different evidence from numerical replay. |

**Read these results as predictions of a fresh calculation.** The snapshots repeat crops and source pixels. A program with identical input values can reproduce the traced decision. The tests do not prove every archived edit came from Auto or that a new camera negative will produce the same scanner input. The tool refuses flat or inverted spans and crops smaller than three preview pixels, including cases where the original might retain prior values or compute collapsed endpoints.

## Exposure, cast removal and the midtone

The [scanner manual on Adaptive Light](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=40) describes a separate way to increase capture exposure. In the traced timing paths at `0x70358769–87B8` and `0x703625CD–2635`, a positive AdaptiveLight value A scales a timing value T to the integer part of T × (100 + A) / 100. The base integration time, hardware gain and units of the Exposure field are unresolved. AdaptiveLight was zero in all 90 factory negative XMLs and all 39 history records. The [3F capture instructions](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=119) describe selecting a setup and storing Auto Levels with the scan.

The [Auto settings guide](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=44) describes percentages of the tonal span. In this scanner path, zero means no percentage shift. On each channel the spatial algorithm maps the individual scanner codes to negative values, then computes the horizontal mean of each three pixels and the vertical mean of three such rows, truncating each pass. It takes the extrema of those windows. When cast removal is disabled, the affected endpoint is shared before percentage adjustment. The shadow moves inward by the truncated signed AutoShadow percentage of the span. The highlight moves inward by the analogous AutoHighlight percentage. Negative values expand the range. Both moves use the same original span. Color can change substantially from this separate stretching of R, G and B even when Gray never moves.

All 90 [factory color negative setups](auto_presets.json) use 0 and 0 with channel-specific correction at both ends. The 949 settings variant uses −2 and −2. The common negative target is floor((red + green + blue) / 3) using the active Gray inputs. Stored Gray may come from a setup, an edit or a manual neutral sample. Reset has separate behavior. Holding out each distinct six-endpoint tuple in the factory collection, none of three simple predictors recovered a full target Gray triplet exactly. There is no reason to replace the selected setup with a guessed film stock.

## Reproduce and use

For a supported direct scanner 3F, [scanner_auto.py](scanner_auto.py) uses its embedded IFD2 preview with the selected record's crop and controls. The optional image is the entire frame in scanner orientation using tone tables, with no final ICC transform, sharpening or additional color controls. A positive file supports measurement only. A direct file must have device 0, a supported acquisition record, resolution unit 1, and a supported RGB16 preview without tag 340.

For camera data, [the experimental preview](rgb_preview.py) starts from the previous three-light scanner estimate. We reconstructed the reduced RGB14 previews in both archived color negatives with no differences in **1,608,978 channel values**. The observed 8× recipe first averages 2×2 code blocks, dropping fractions, then averages 4×4 blocks of that result. At 4× it directly averages 4×4 blocks. Incomplete blocks on the right and bottom are dropped. A single 8× mean missed 394,933 component values in the Kodak file. The B&W and positive examples retain localized differences near flagged low bits. [Reduction checks](preview_reduction.json)

The camera simulation uses 8× above 3,200 pixels on the long side, otherwise 4×. This cutoff is a working assumption. Both sizes can be tested explicitly. No camera output is claimed to have an exact physical X5 calibration. Keep comparison renders under different names.

```sh
python3 -m research.scanner_auto negative.fff
python3 -m research.scanner_auto negative.fff --record 0 -o predicted.tif
python3 -m research.rgb_preview R.ARW G.ARW B.ARW --film ultramax --scanner-auto --tone-profile "$FLEXCOLOR_RE/Negative_RGB_standard.xml" -o trial.tif
python3 -m research.auto_presets
python3 -m research.preview_reduction
python3 -m research.legacy_auto_check
python3 -m research.verify_auto
```

For the four reports use the original local profiles and unmodified DLL under FLEXCOLOR_RE, the three public sample files under FC_PUBLIC_SAMPLES and the preserved 949 fixture at FC_SUPERIA_SAMPLE. Numerical replay additionally requires pefile and Unicorn. The reports write JSON to standard output. The normal preview commands do not require either emulation package.
