# Which LINEX spectrum can stand in for the X5 film lamp?

The two published OSRAM curves agree on the main emission bands. They provide two ways to test sensitivity to the assumed light. Neither publication gives a spectrum for the X5 film lamp. The attribution to the commercially listed 150-10W20 remains provisional.

## Identifying the tube

[Hasselblad's authorized repair workshop](https://hasselbladrepair.com/webshop/world/new_products/hasselblad-scanner-ushio-lamp/) explicitly assigns Ushio HASDK10700022 to **reflection** on the X5. For film, [B&H lists 10700032](https://www.bhphotovideo.com/c/product/530430-REG/Hasselblad_10700032_Transmissive_Film_Replacement_Bulb.html) and [Robert White describes the 150 mm LINEX](https://robertwhite.co.uk/products/hasselblad-scanner-linex-lamp-hasdk10700032). The [OSRAM catalog, p. 9](https://xx.lingonet.com.tw/xxpdf/Display_Optic_2009.pdf#page=9) gives the 150-10W20 a 30° aperture and daylight color group 1B. It lists no spectral measurements for that model. See [X5 parts](X5_PARTS.md) for the other scanner variants.

## A second OSRAM graph

[OSRAM brochure 123 D05 E, May 2003, p. 2](https://web.archive.org/web/20081203104718id_/http://www.osram.com/_global/pdf/Professional/Display_Optic/Display_Systems/123D005GB_PI_LINEX.pdf#page=2) identifies the white LINEX coating as a blend of three phosphors. The 172 nm xenon emission excites the coating. The larger graph shows visible light emitted by the coating from 380 to 780 nm. The UV graph is a separate inset.

[Page 4](https://web.archive.org/web/20081203104718id_/http://www.osram.com/_global/pdf/Professional/Display_Optic/Display_Systems/123D005GB_PI_LINEX.pdf#page=4) gives 5,400 K and a 75° aperture for both A3-10W40 and A4-10W24. OSRAM offered custom colors. The generic plot does not identify a specific lamp, disclose the blend proportions or document an independent measurement. The [2012 Russian review, p. 67](https://opticjourn.ru/file_storage/article/full_text/e9a3bebab5a239c2493821f064c1d061212fda78.pdf#page=2) traces the A3 specifications to this same brochure in [reference 7](https://opticjourn.ru/index.php/en/abstract/2012-79-10-66-76).

Even the stability claims differ. The brochure's third page describes little color shift. [Roland Dreyer, p. 221](https://www.landesarchiv-bw.de/sixcms/media.php/120/A17_Kulturgut_aus_Archiven_Text.pdf#page=207) reports noticeable color change during the first 300 hours in a discussion of LINEX scanner illumination. He gives no dated measurements or specific X5 tube identifier. No correction for lamp age can be derived from those statements.

## Comparing the plots

[linex_family.py](linex_family.py) reads the clipping outline of the visible spectrum in the brochure. It integrates the horizontal steps, approximating the short curved section near 695 nm with 64 line segments. [linex.py](linex.py) reads the line graph from [OSRAM FO 5042, p. 2](https://datasheet.datasheetarchive.com/originals/library/Datasheet-049/DSA00101801.pdf#page=2). Both calculate means over bands centered on the specified grid.

On the scanner model's 32 centers from 400 to 710 nm at 10 nm intervals, normalize each vector to sum to one. The Pearson correlation is **0.981**. Half the sum of absolute bin differences is **0.0513**. Both have features around 488, 544, 592 and 626 nm. The narrow green peak illustrates how the chart drawing or wavelength registration can affect the modeled result.

| Fraction of selected light | Family brochure | A4 data sheet |
| --- | ---: | ---: |
| 535–545 nm | 13.1% | 15.0% |
| 545–555 nm | 11.2% | 8.8% |
| Combined 535–555 nm | 24.3% | 23.9% |

These differences compare digitized plots. They do not quantify lamp variation or scanner accuracy.

With Poppler and the two original PDFs available, run from the checkout.

```sh
OSRAM_LINEX_FAMILY=123D005GB_PI_LINEX.pdf pytest -q test_linex_family.py
python3 - <<'PY'
import numpy as np
from research import linex, linex_family

grid = np.arange(400, 711, 10)
p = linex_family.spectrum("123D005GB_PI_LINEX.pdf", grid)
q = linex.spectrum("osram-linex-a4.pdf", grid)
p, q = p / p.sum(), q / q.sum()
print(np.corrcoef(p, q)[0, 1], abs(p - q).sum() / 2)
for values in (p, q):
    print(values[14:16], values[14:16].sum())
PY
```

## Chromaticity cross-check

Treating the plotted heights as relative radiant power per nm and integrating against the [CIE 1931 2° observer](https://www.cie.co.at/datatable/cie-1931-colour-matching-functions-2-degree-observer) gives **(0.3420, 0.3614)** for the family graph and **(0.3377, 0.3545)** for the A4 graph. The [A4 sheet, p. 1](https://datasheet.datasheetarchive.com/originals/library/Datasheet-049/DSA00101801.pdf#page=1) lists **(0.324, 0.336)**. Its graph therefore fails to reproduce its own listed chromaticity under these assumptions. The discrepancy might reflect plotting, units, or different lamp samples. The available records give no way to choose between them. Keep the plotted shape as a hypothesis and avoid a forced color correction to this nominal white point.

For this check use the [CIE data table](https://files.cie.co.at/Publications-datasets/CIE_xyz_1931_2deg.csv) with SHA-256 as published in the [CIE metadata](https://files.cie.co.at/Publications-datasets/CIE_xyz_1931_2deg.csv_metadata.json).

```python
import hashlib
from pathlib import Path
import numpy as np
from research import linex, linex_family

csv = Path("CIE_xyz_1931_2deg.csv")
assert hashlib.sha256(csv.read_bytes()).hexdigest() == "fa663e3535a7e0763a745993a1f0a192eb0275ac46ad2d1befd7626841e713c1"
cie = np.loadtxt(csv, delimiter=",")
grid = np.arange(380, 781)
observer = cie[np.isin(cie[:, 0], grid), 1:]
for curve in (linex_family.spectrum("123D005GB_PI_LINEX.pdf", grid),
              linex.spectrum("osram-linex-a4.pdf", grid)):
    xyz = curve @ observer
    print(xyz[:2] / xyz.sum())
```
