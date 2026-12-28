# Flextight X5 film illumination and sensor evidence

Treat the Kodak KLI-8023 and OSRAM LINEX A4 curves as a testable approximation. The X5 film lamp has its own service part number. The CCD manufacturer is known. The exact color filter set, lamp spectrum at the film, optical transmission and per-channel integration times remain unresolved. Keep this experiment separate from production rendering.

## What the X5 does automatically

[Hasselblad's X5 data sheet, pp. 3–4](https://cdn.hasselblad.com/manuals/flextight/uk_x5_x1_datasheet_v4.pdf#page=3) identifies a Kodak three-row CCD with about 8,000 pixels per row, Peltier cooling, Rodenstock optics and a condenser. The [X5/X1 manual, pp. 3 and 6](https://cdn.hasselblad.com/a99c4b40-9059-4122-afd2-04e004395e55_x1-x5-scanner-manual-v1.5_eng.pdf#page=6) shows the lower lamp shining through film.

[Page 11](https://cdn.hasselblad.com/a99c4b40-9059-4122-afd2-04e004395e55_x1-x5-scanner-manual-v1.5_eng.pdf#page=11) says the scanner performs white calibration automatically for transparencies. The white sheet on page 13 is for reflective originals. The manual gives neither a numerical white level nor a rule for choosing exposure from the current frame. White calibration along the CCD and FlexColor's choice of rendered midtones are separate questions.

## Which lamp to model

The [2009 scanner price list, p. 2](https://www.jvhtech.com/JVH_Info/HbladScanPL-Feb09.pdf#page=2) distinguishes three service parts. The [manual, p. 14](https://cdn.hasselblad.com/a99c4b40-9059-4122-afd2-04e004395e55_x1-x5-scanner-manual-v1.5_eng.pdf#page=14) confirms the X5's two tubes are different.

| Film scanner | Transmissive lamp | Supporting evidence |
| --- | --- | --- |
| X5 | 10700032 | [B&H film bulb](https://www.bhphotovideo.com/c/product/530430-REG/Hasselblad_10700032_Transmissive_Film_Replacement_Bulb.html) and [Robert White's 150 mm LINEX listing](https://robertwhite.co.uk/products/hasselblad-scanner-linex-lamp-hasdk10700032) |
| 949 | 10700025 | Separate 949-only part in the price list |
| X1, 848, 646 | 10700022 | Also used for reflection on some models. [Ushio listing](https://robertwhite.co.uk/products/hasselblad-scanner-ushio-lamp-hasdk10700022) covers several scanners. |

The [OSRAM 2009 catalog, p. 9](https://xx.lingonet.com.tw/xxpdf/Display_Optic_2009.pdf#page=9) lists one 150 model, LINEX 150-10W20 (4008321175373), a 20 W daylight lamp with a 30° aperture, 10 mm diameter and 192 mm overall length. Xenon discharge excites a phosphor. The catalog also offers custom configurations. The name and size make this a candidate. No verified manufacturer cross-reference to 10700032 was located. A shared 949/X5 ICC profile cannot establish identical light spectra. Different part numbers alone cannot establish different spectra either.

### Reproduce the family comparison

[OSRAM FO 5042, March 2003](https://datasheet.datasheetarchive.com/originals/library/Datasheet-049/DSA00101801.pdf#page=2) gives a spectrum for **LX24T3/956/A4**, a longer 24 W triphosphor lamp. Its [specified chromaticity](https://dtsheet.com/doc/462053/gilway-lx24t3) is x = 0.324, y = 0.336. The spectrum contains sharp peaks near 544, 592 and 626 nm. A smooth daylight curve misses those features.

[linex.py](linex.py) checks the PDF digest, then uses Poppler's `pdftocairo` to read 192 unique vertices from page 2. It integrates the line segments over bands centered on the requested grid and assumes zero outside the drawn range of about 380–780 nm. This avoids sampling a narrow peak at a single wavelength. For example, with the PDF saved locally, run the following from the checkout.

```sh
python3 - <<'PY'
import numpy as np
from research.linex import spectrum
for width in (1, 10):
    nm = np.arange(350, 851, width)
    y = spectrum("osram-linex-a4.pdf", nm)
    print(nm[y.argmax()], y.max(), width*y.sum())
PY
```

Both grids give 180.4203 in relative intensity times nm. The 10 nm bands peak at 540 nm with mean 2.676. This checks preservation of area. The graph supplies no absolute radiometric scale.

## Which CCD could reproduce the response

| Candidate | Evidence | Constraint |
| --- | --- | --- |
| KLI-8013 | [Kodak's family comparison, table 1](https://electronicsandbooks.com/edt/manual/Hardware/K/Kodak/highRes14400Trilinear%20%5B10%5D.pdf#page=10) lists 3 × 8,000 sites at 9 µm. [Kodak's photometry example, pp. 5–6](https://cw.fel.cvut.cz/b211/_media/courses/b4m39rso/lectures/radiometryphotometry.pdf#page=5) includes a partial blue response. | The example uses a 3,200 K halogen source with 2 mm BG-38 glass. It cannot establish X5 illumination or complete three-channel sensitivity. |
| KLI-8023 | [Kodak rev. 2.0, pp. 1–2](https://www.abcelectronique.com/composants/telechargement_datasheet.php?id=477454&part-number=KLI-8023#page=2) specifies 3 × 8,002 active sites at 9 µm, 12 lines between adjacent channels and 16 dark reference sites per row. | The package is pin compatible with the 8013. Size alone leaves the part uncertain. |
| KLI-8023 color variants | [onsemi, printed pp. 10–12](https://www.onsemi.com/download/data-sheet/pdf/kli-8023-d.pdf#page=11) distinguishes DAA first-generation filters from RAA second-generation filters and recommends infrared rejection. | The filters differ in responsivity. The X5 optical stack and CCD suffix remain unidentified. |

[Kodak's vector plot on p. 6](https://www.abcelectronique.com/composants/telechargement_datasheet.php?id=477454&part-number=KLI-8023#page=6) gives typical response per unit radiant exposure. It lists ±12% three-sigma responsivity tolerances at selected wavelengths. [Page 21](https://www.abcelectronique.com/composants/telechargement_datasheet.php?id=477454&part-number=KLI-8023#page=21) describes independent channel exposure control. The chip's capabilities do not tell us which settings an X5 selected.

For a linear channel, multiply relative lamp power by film transmittance, optical transmission and the channel's energy responsivity, then integrate over wavelength. White normalization divides by the corresponding clear reference. A fixed gain cancels in that ratio. Absolute raw codes still depend on exposure, gain, offsets, clipping and encoding. A measured X5 spectral response or an authenticated X5 capture of independently measured patches would test this approximation without requiring camera scans of the same frame.
