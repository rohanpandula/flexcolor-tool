# How the scanner handles the orange mask

**Keep the unequal raw film-base values when imitating a scanner.** On the ordinary FlexColor 4.8.9.1 scanner path the first negative lookup acts the same way on R, G and B. Fresh Auto compensates for channel differences by setting separate limits **after** this lookup. Replaying an existing edit uses the stored limits. Additional color differences enter through built-in channel curves, selected Gray, gradations and later color processing. I found no separate operation on this path that measures clear film and divides raw pixels by the orange mask.

Estimating a camera's illumination is a separate job. The [camera exposure model](RAW_AUTO.md) needs a way to infer transmission through the negative. Dividing by clear film produces a relative measurement. The stock model then has to supply the missing absolute film transmission. Neither the six Auto limits nor a pleasing positive image can verify that assumption.

## Test on the original calculation

I ran [the bounded offline Auto comparison](native_auto.py) on the original Windows calculation with the 848 and 949 color-negative previews and the eight reduced [camera estimates](RAW_AUTO.md). I used the same metering rectangles in each case. The inputs included the decoded raster and a separately calculated integer negative table. On each image I tested Negative RGB standard, both RemoveCast controls off and EnhancedShadow on, changing one condition at a time. The [spatial formula](SCANNER_AUTO_ROUTE.md) matched **180 of 180 channel endpoints** in those 30 runs. The original calculation preserved Gray, Gamma and the supplied image-description fields. This tests endpoint selection on prepared inputs. It does not test native acquisition or a complete export.

For the 949 example, the measured clear area has median RGB14 values 10,640 / 7,131 / 5,184. With the standard setup, the fresh limits were 743 / 5,176 / 9,012 for shadows and 9,848 / 13,798 / 15,034 for highlights. Turning off both cast controls broadcasts the lowest shadow and highest highlight. The channel medians in the resulting tone preview go from 5 / 5 / 3 to 3 / 36 / 56. The same test on Sony set 38 moves 2 / 3 / 0 to 2 / 19 / 26.

As a countercheck I multiplied each 949 preview channel by a common target divided by its measured base code, then clipped and rounded to RGB14 **before** Auto. A target of 10,640 produced shadow limits of 743 / 771 / 668 and median brightness 2.49. Choosing 5,184 gave 9,169 / 9,209 / 9,012 and brightness 8.48. Both disagree with the original calculation on the untouched preview, which gave 5.14. This tests the specific shortcut of equalizing encoded base codes.

The [stored-histogram evidence](C519_SETTINGS_BOUNDARY.md#removecastshadow-and-removecasthighlight) also reverified. On that 40×24 controlled source, changing only the two flags through all four combinations or omitting them left the same unequal stored limits, lookup tables and TIFF. The distinction matters when comparing an archived edit with a new Auto click. A [manual neutral click](BALANCE.md) is a separate way to set Gray.

## Where orange really matters in Scan 3F

The optional **crop detector** uses an orange reference. This can affect Auto indirectly by changing which pixels it sees. The live Scan 3F branch differs from reopening a saved file. In the Windows build, `CropOption` zero at `70248BD0` calls `702DF450`. The detector copies the RGB raster and calls [the scanner's decode slot](X5_READOUT.md) on the copy. It makes a rotated copy so it can examine all four sides. It walks **from the outside inward**, starting at the first and last rows, then the first and last columns. Within a single line, the two boundary finders at `70278040` and `702781F0` instead start near the middle, look outward for ten consecutive white samples, then reverse to find usable film. The outer search stops by halfway along each dimension. A cut is recorded only after passing one third and accumulating at least nine nonmatches. Two successive matching lines reset that count. The cut subtracts the count and a signed allowance derived from `Bleed`.

- At `702776F5`, the line classifier uses the fixed RGB vector **1,000 / 525 / 275** at `706E23B2`. It calls `70277C80` for the angle between that vector and the line's mean RGB. A truncated angle below 9°, red above 4,000 and summed relative dispersion below 12 form one border test. A separate low-variation branch accepts angles up to 27° on negatives. This is a broad color cue. In isolated arithmetic replay with supplied line bounds, a uniform row of 160 pixels at 6,910 / 3,103 / 1,640, close to the decoded 949 base, returned 3° and a match. Uniform 10,000 / 10,000 / 10,000 returned 26° and matched only in the negative test.
- A transient RGB reference at scanner offsets `+230/+232/+234` can further narrow acceptance **for either film sign**. All three words must be nonzero. Then `702DF86E–F914` requires RGB distance below 5% of the larger of 1,000 and the reference's Euclidean norm. The triplet clears at `703656AE` and can be populated after a successful frame search at `70365A14`.
- I replayed the outer search separately with supplied line decisions and checked every row address. On a synthetic 90×60 image, matching outer widths of 6 / 12 / 5 / 9 in top, bottom, left, right order gave trims of 5 / 11 / 4 / 8 at zero Bleed. The allowance includes one pixel at zero. A conflicting nonzero reference gave zero trims for both positive and negative tests. These checks isolate two stages. They do not recover the crop of a historical live scan.

`UseFormat` can then center-trim the rectangle at `702DF290`. With `AutoLevels` enabled, the host scales the rectangle by the saved-to-live resolution ratio, invokes spatial Auto at `70248D6F`, copies the six channel words unchanged and stores the minimum shadow and maximum highlight at full precision at `70248E19–E20`. The named settings map through `7051D2C0–D3DA`. No multiplication of the saved raw channels by the orange vector appears in this procedure.

## A dormant switch with a visible effect

In the archived DLL identified in [the acquisition trace](FILM_EXPOSURE_PATH.md), the string `NoNegCurve` at `70719594` has two references. The 14-bit builder at `70266AC0` tests FilmType 1 and looks up the named switch at `70266AF5–6B07`. A nonzero result selects the identity loop at `70266C79–6C95`. The byte builder at `70266CA0` has a corresponding branch. The 14-bit method is at slot `+20` of table `707198FC`, installed at `702D5AD9` and `702D5D11`. Its fixed input/output points from `70735298–52B7` are 158.7 → 100.6 globally, then 107.5 → 145.1, 139.9 → 124.5 and 146.7 → 90.4 for R, G and B. These are the built-in negative curves **inside** the endpoint wrapper, separate from the common outer lookup and the Gray curves.

I checked the [captured direct scanner tables](DIRECT_COLOR_RECOVERY.md) using the actual stored settings in each file. I then replaced only those four built-in point curves with identity in a local simulation. No application preference was changed.

| Saved case | Mismatches in 49,152 words, ordinary graph | Mismatches with the four curves disabled |
| --- | ---: | ---: |
| 848 color negative, record 3 | 0 | 23,584 |
| 949 Superia settings variant, record 0 | 0 | 40,890 |

The dormant option would explain a **different** look. Both captures support keeping the four curves. For example, removing only the global curve in a diagnostic calculation moved Sony 51 from 57.76 to 110.62, removing only the channel curves gave 66.39, and removing all four gave 118.53 with RGB medians 63 / 129 / 172. Only the combined condition corresponds to this switch. None of these changes supplies new raw-pixel evidence.

## Factory setups and other controls

Among 90 archived FilmType 1 XML setups, all have Gamma 2, EnhancedShadow off, both cast controls on, Auto percentages zero, 36 zero ColorCorr entries and the same input profile name, Flextight Input. There are 86 distinct RGB Gray triples and ten gradation patterns. In 81 presets all seven editable curves have identity endpoints only. Built-in negative curves still apply. No setup in this group supplies an explicit orange-mask vector.

The table uses fresh standard Auto unless the column names a change. For the factory range I applied each of the 88 Mode 0 setups' own Gray and editable gradations with the same freshly measured limits. I omitted the two CMYK setups. Brightness is median RGB8 weighted by .2126 / .7152 / .0722 on the [same sample grids](RAW_AUTO.md), before saturation, sharpening and output color conversion. The final column simulates the dormant switch above. All ten ordinary medians reproduced the earlier results.

| Input | Standard | Factory RGB range | EnhancedShadow | Display Gamma 2.2 | NoNegCurve |
| --- | ---: | ---: | ---: | ---: | ---: |
| 848 | 24.49 | 12.08–30.08 | 28.85 | 33.84 | 67.35 |
| 949 | 5.14 | 1.72–6.79 | 5.85 | 8.78 | 21.09 |
| Sony 38 | 2.43 | 0.72–3.29 | 3.07 | 4.65 | 11.15 |
| Sony 43 | 13.46 | 6.15–17.45 | 15.65 | 20.01 | 45.65 |
| Sony 51 | 57.76 | 37.68–66.84 | 63.61 | 70.90 | 118.53 |
| Sony 81 | 45.17 | 27.39–53.41 | 48.41 | 57.43 | 101.91 |
| Fuji 2 | 125.57 | 102.58–135.50 | 130.94 | 139.61 | 184.61 |
| Fuji 9 | 118.63 | 94.94–128.84 | 125.94 | 133.15 | 178.75 |
| Fuji 18 | 89.45 | 66.51–99.33 | 96.81 | 103.86 | 153.39 |
| Fuji 29 | 150.35 | 129.40–159.53 | 155.85 | 163.36 | 200.93 |

The outer 14-bit table at `702664E0` computes `trunc(16383 × (1 − (code / scale)²)^(1 / NegVarGamma))`. The fallback at `7026656B` is 0.2. A lookup result must be strictly between .099 and 10.1 to replace it. EnhancedShadow changes scale from 16,383 to 17,700. A separate StretchNegGamma value strictly between 1.01 and 1.11 multiplies that scale. Recomputing both Auto and the tone lookup with stretch 1.10 alone gave 3.22 / 16.15 / 64.86 / 49.10 on the four Sony samples. Setting NegVarGamma to .25 alone gave 3.39 / 16.65 / 66.16 / 50.05. No evidence here selects either override. [NoScannerGamma](X5_READOUT.md) concerns acquisition, before the displayed negative conversion.

One omitted factory setting has a predictable direction. Negative RGB standard requests Saturation 15. The [verified post-lookup rule](C519_SETTINGS_BOUNDARY.md) with ColorCorr zero maps each value c to `max(0, trunc((115 c − 15 max(R,G,B)) / 100))`. It can only preserve or lower components. Applying this rule before dropping six bits gives 2.36 / 13.08 / 55.43 / 44.05 on the four Sony samples. The exact display or export still depends on sharpening and color management. These tests supply no evidence for a missing raw mask correction that would lift dark midtones.
