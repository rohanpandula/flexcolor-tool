# Which CCD curve belongs in the X5 model?

**Keep the current Kodak curve as the historical KLI-8023 hypothesis.** A second Kodak publication ties that response to the first-generation DAA color sensor. There is still no verified X5 board record naming the chip or suffix. The likely second-generation curve is useful as a sensitivity test, especially for units built or serviced later.

## How far the part identification goes

[Hasselblad's X5 specification](https://cdn.hasselblad.com/manuals/flextight/uk_x5_x1_datasheet_v4.pdf#page=3) identifies a Kodak trilinear CCD. The [Windows scanner code](X5_READOUT.md) uses a nominal width of 7,992, 9 µm pitch and 12 lines between adjacent channels. Both [KLI-8023](https://www.onsemi.com/download/data-sheet/pdf/kli-8023-d.pdf#page=2) and [KLI-8013](https://patents.google.com/patent/US6075236A/en) fit that geometry. The patent explicitly gives 108 µm spacing for the older 8013. A cropped readout width cannot distinguish full active widths of 8,000 and 8,002.

The [848 service list, p. 53](https://hasselbladrepair.com/wp-content/uploads/2019/04/FT848-Service-Manual.pdf#page=53) specifies assembly 50200271 and infrared filter ring 10700009. Those numbers cover the 848. I could not verify a corresponding X5 bill of materials or find a legible chip marking on an authenticated X5 board in published repair material, parts photographs or English, Chinese, German, French and Russian searches. The [2006 X5 launch announcement](https://www.imaging-resource.com/ir-archive/show-reports/hasselblad-two-new-film-scanners/) describes cooling and sensor dimensions without naming the part.

Three dated records narrow the choice **if the chip is an 8023**.

- [Kodak MTD/PS-0219, September 2008, p. 5](https://datasheet.datasheetarchive.com/originals/library/Datasheets-SW12/DSASW00220857.pdf#page=5) lists DAA as the only RGB variant, including the standard part 4H0615. The marking includes DAA. Its [page 18 graph](https://datasheet.datasheetarchive.com/originals/library/Datasheets-SW12/DSASW00220857.pdf#page=18) agrees with [Kodak Rev. 2.0 p. 6](https://www.abcelectronique.com/composants/telechargement_datasheet.php?id=477454&part-number=KLI-8023#page=6) used by [x5_candidate.py](x5_candidate.py). The maximum difference over 96 nonnegative digitized RGB values is 0.02121 V per µJ/cm². The [revision history, p. 35](https://datasheet.datasheetarchive.com/originals/library/Datasheets-SW12/DSASW00220857.pdf#page=35) records format and assembly drawing changes after Rev. 2.0. The graph appears to have been reused, so the agreement confirms provenance without adding an independent measurement.
- [ON Semiconductor discontinuance notice PD20725XA, August 2015, pp. 2 and 5](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/964/PD20725XA.pdf#page=2) names RAA as the DAA replacement. The phase including the 8023 targeted August through December 2015 for the group's first and last Gen2 samples, with final Gen1 shipment scheduled for August 2016. That puts Gen2 well after the X5 launch. The notice gives no scanner-specific adoption date.
- [ON Semiconductor KLI-8023/D Rev. 3, Table 2](https://www.onsemi.com/download/data-sheet/pdf/kli-8023-d.pdf#page=3) shows the later marking as KLI-8023 plus lot and serial. A photograph of just the later package name may leave the filter version ambiguous.

## Two newer curves, one conflicting label

The [2017 graph, Figure 5 on printed p. 12](https://www.onsemi.com/download/data-sheet/pdf/kli-8023-d.pdf#page=13) labels solid RGB as RAA and dotted RGB as DAA. Its [tables on printed pp. 10–11](https://www.onsemi.com/download/data-sheet/pdf/kli-8023-d.pdf#page=11) assign peak values of 29/19/18 to RAA and 32/20/20 to DAA, the opposite of the approximate graph peaks. Keep the drawing styles as the keys. The historical DAA shape agrees more closely with dotted. The [sibling KLI-2113 data sheet, pp. 6–7](https://www.onsemi.com/download/data-sheet/pdf/kli-2113-d.pdf#page=8) also assigns the broad solid response to RAA. That supports the legend as a working hypothesis.

| Published curve | Sampled peak R/G/B in V per µJ/cm² | Red rising half maximum | Blue at 650 nm as % of its peak | RMS difference vs Kodak 2008 in % of peak, R/G/B |
| --- | --- | ---: | ---: | --- |
| Kodak 2008 DAA | 29.70 / 19.05 / 14.57 | 599.9 nm | ≈0 | 0 / 0 / 0 |
| 2017 dotted | 29.79 / 19.09 / 17.58 | 598.6 nm | 0.46% | 1.88 / 2.93 / 2.72 |
| 2017 solid | 32.01 / 20.53 / 19.51 | 584.3 nm | 11.54% | 13.33 / 11.85 / 12.92 |

Each channel was normalized to its own sampled peak before the RMS comparison on 400–710 nm at 10 nm increments. These are graph readings. The near-zero values are limited by line width, drawing precision and interpolation. A gain adjustment cannot shift the red edge by about 16 nm or remove the solid blue curve's red sensitivity. The impact on a negative also depends on lamp and optical transmission.

For the 8013, [onsemi AND9196/D, Table 2](https://www.onsemi.com/download/application-notes/pdf/and9196-d.pdf#page=4) provides the blue sensor response in column 2, separately from illumination and glass. Only nine plotted wavelengths overlap the grid, 400–460 nm and 700–710 nm. After normalization at 460 nm, RMS differences relative to these samples are 0.0429 for Kodak 2008, 0.0447 for dotted and 0.1536 for solid. The omitted 470–690 nm span and both other channels prevent a full 8013 model.

## Reproduce the comparison

Use [ccd_variants.py](ccd_variants.py) with the four published PDFs linked above, Poppler, NumPy, Pillow and SciPy. The optional Kodak comparison imports the existing scanner research module.

```sh
python3 -m research.ccd_variants onsemi.pdf --check y2008.pdf kodak.pdf --blue-8013 photometry.pdf
```

The first argument alone outputs both RGB arrays. The additional flags rerun the two historic comparisons. Each file is checked by digest. The onsemi extraction reads the embedded raster at native size, fits the gray grid, separates continuous strokes from individual colored dots, and interpolates the centers. Gaps greater than 21 pixels are allowed only near the baseline where differently colored dots overlap, up to 80 pixels (about 45 nm). The check compares 24 rounded Figure 5 regression points with a tolerance of 0.55 and requires the Kodak digitizations to agree within 0.04. Both checks passed. These tests validate extraction and comparisons. They leave the installed X5 sensor, the lamp spectrum and the camera conversion unresolved.
