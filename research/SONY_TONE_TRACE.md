# Why the Sony positives look dark

**Sony 38 and 43 are already dark when the endpoint stretch finishes.** The built-in negative curves push them darker. Sony 51 and 81 lose more of their brightness in the curves themselves. The archived previews omit the standard setup's finishing controls and color conversion. A test with those operations still leaves the first two frames very dark.

Keep the photographic result separate from any optional brightness lift. A single correction across the roll would change a low-light indoor scene, a backlit window, a portrait and a mountain landscape by the same rule. None of these frames has an X5 reference to determine which rendition is right.

## What was checked

I used the five estimated TIFFs, five positive TIFFs and their reports from `flexcolor-film-meter-588a991/renders`. The 16-bit negatives store 0–16,383 without shifting. An ordinary 16-bit viewer displays these too dark. The positive TIFFs are already 8-bit RGB. Their appearance has a different explanation.

I rebuilt the cropped preview and all six Auto endpoints from each estimated TIFF using the [scanner method](SCANNER_AUTO_ROUTE.md). All 30 endpoints matched. Rebuilding the tone tables from the entire standard correction record with these endpoints gave the same entries as importing just its tone fields. Replaying and undoing the archived rotations for comparison gave **zero differences in 222,533,430 RGB8 components**. This verifies the saved experiment. There was no native FlexColor export from these camera files to compare against.

In the following tables each number is the median of `0.2126 R + 0.7152 G + 0.0722 B` over the same grid in the report's meter rectangle. This measures brightness in image codes, with no linearization or conversion to physical luminance. Intermediate 14-bit values are divided by 64. The saved positive discards the fractional part per channel.

| Frame | After inversion and Auto stretch | After global negative curve | After RGB curves | Final preview | Pixels below 8 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sony 38 | 7.03 | 2.01 | 1.60 | 0.93 | 84.7% |
| Sony 43 | 34.14 | 12.39 | 9.23 | 8.80 | 46.9% |
| Sony 51 | 102.73 | 54.10 | 45.86 | 45.26 | 23.3% |
| Sony 81 | 92.22 | 45.90 | 38.63 | 38.01 | 3.8% |
| Fuji 2 | 184.93 | 133.03 | 125.94 | 125.17 | 4.5% |

The [selected curve graph](../flexcolor/selected_graph.py) first converts scanner code `c` to `floor(16383 × (1 − (c / 16383)²)⁵)`. The channel-specific interval between shadow and highlight expands to the full range. The standard preset's Gamma 2.0 gives exponent `1 / (2 − 1) = 1` in this child curve. I checked all 16,384 entries for identity. A display power of 1/2.2 here would add a new operation.

The seven gradations are identity curves, yet FilmType 1 also applies the global point 158.7 → 100.6 and RGB points 107.5 → 145.1, 139.9 → 124.5 and 146.7 → 90.4. The standard setup then takes Gray inputs 94, 92, 90 to a common target of 92. Resetting Gray alone to three 128s changes the five preview medians by at most 0.28. Those Gray values balance channels. They do not force the median of a photograph to 92.

## How much light survives the negative

The Sony trial uses the UltraMax 400 model supported by the [roll settings](SONY_STOCK.md). The numbers in this report identify archived sets, so Sony 38 is the first indexed set of roll 01. The Fuji trial uses Pro Image 100. Their predicted clear-film RGB14 codes are respectively 13,601 / 10,210 / 7,473 and 12,856 / 9,275 / 7,129. I divided the median estimated linear signal by the model's clear signal, using `(c² − 35 × 16383) / (clear² − 35 × 16383)` with unrounded clear values.

| Frame | Median estimated RGB14 | Fraction of clear light, RGB | Auto shadow RGB | Auto highlight RGB |
| --- | --- | --- | --- | --- |
| Sony 38 | 12788 / 9886 / 7385 | .884 / .937 / .976 | 32 / 1261 / 4876 | 13059 / 15068 / 15577 |
| Sony 43 | 11800 / 8446 / 6054 | .752 / .683 / .653 | 45 / 1434 / 5135 | 12566 / 15024 / 15918 |
| Sony 51 | 9994 / 6729 / 4276 | .539 / .431 / .320 | 40 / 1381 / 4998 | 8293 / 13132 / 15213 |
| Sony 81 | 9657 / 6373 / 4110 | .503 / .386 / .295 | 489 / 3409 / 7553 | 8506 / 13085 / 15156 |
| Fuji 2 | 6113 / 3703 / 3062 | .223 / .154 / .175 | 597 / 4773 / 8465 | 12452 / 15064 / 15729 |

The estimated Sony 38 median transmits nearly as much light as blank film. For example, green 9,886 inverts to 1,703, only 442 above shadow in a span of 13,807. That gives about 8.2 out of 256 before the global curve. As a control, passing the UltraMax model's assumed midtone 6,883 / 4,438 / 3,196 through the same Sony 38 tables gives RGB8 **96 / 114 / 108**. This is a synthetic control. It establishes neither the actual film nor its exposure.

The green highlight window centers in unrotated TIFF coordinates are approximately (4132, 340) on Sony 38 and (3684, 1908) on 43. They coincide with the visible lamp and the bright window respectively in the comparison images. Only 0.028% of the 3×3 preview windows on 38 reach the upper tenth of the green span, against 7.31% on 43. Replacing the window extrema with the first and 99th percentiles would give 4.63 and 8.80. This diagnostic changes the algorithm. Rejecting isolated highlights alone cannot account for the darkness.

## Counterfactual checks

Each column changes one part of the experiment from the standard preview. The final column combines finishing operations.

| Frame | Fixed XML levels | All 90 setups with fresh levels, min–max | Equal integration with 17,406 | ICC alone | Saturation, USM and ICC |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sony 38 | 0.00 | 0.00–1.64 | 1.86 | 0.72 | 0.72 |
| Sony 43 | 0.00 | 3.65–11.66 | 11.79 | 7.01 | 6.80 |
| Sony 51 | 17.34 | 27.74–53.63 | 53.85 | 55.50 | 51.97 |
| Sony 81 | 24.37 | 22.10–45.64 | 42.94 | 47.76 | 45.81 |
| Fuji 2 | 150.59 | 102.06–135.05 | 131.39 | 144.28 | 142.82 |

- **Preset.** `Negative_RGB_standard.xml` stores shadows 448 / 4352 / 8832 and highlights 11072 / 14336 / 15232. Auto replaces these. All 90 installed color-negative presets have Gamma 2.0, EnhancedShadow off, Auto offsets zero and both cast-removal controls on. I varied their tone fields with the same fresh endpoints for each image. The film assumption used upstream stays fixed.
- **White reference.** The [film calibration path](FILM_EXPOSURE_PATH.md) aims at 15,000 during acquisition and uses a 17,406 reference for the host gain. The [trial station](kodak_station.json) instead estimates scale from a preserved 949 Superia base. For the 949 base codes A = 10640 / 7131 / 5184, its implied gains `(A² / 16383 − 35) / base_signal` are 18,986.52 / 22,410.46 / 22,234.16. I removed the pedestal, multiplied each linear channel by 17,406 divided by its gain, restored 35, re-encoded with the square root, rounded and reran Auto. This assumes equal integration for open light and film plus a correct transmission model. The actual reference readings are unknown.
- **Color management.** The XML sets Convert and EmbedProfile true, input `Flextight Input` and output `.dfR:`. The output is a default-profile reference. The five positive TIFFs have no ICC tag. I tested `Flextight_Input.icc` to sRGB using LittleCMS 2.20, perceptual intent, RGB16 input shifted left two from RGB14, and the high byte of RGB16 output. The source ICC SHA-256 is `f436a3fcd80aada10709bb64f0f0895a265d0b87596c90f72f8517768470d79f`. The output profile, rendering intent and conversion order are test choices. Assigning the shared X5/949 reversal profile here would conflict with the standard negative setup's source choice.
- **Finishing.** I applied `apply_c519_rgb14_tail` with Saturation 15, then the [direct scanner](../flexcolor/scanner_direct.py) 3×3 USM with amount −60 to actual source neighbors around each sample, then the ICC test. USM alone moved these post-saturation medians by at most 0.07. These component tests cannot establish native selection or export parity.

Two existing scanner negatives provide a cross-check. I substituted the same standard tone and spatial Auto controls on each actual embedded preview, using the current crop. The 848 `color_negative.fff` goes from 67.95 after stretch to 24.49 final. The 949 `genuine-base-mode0.fff` goes from 21.58 to 5.14. The latter contains substantial near-base signal. Its own stored tone and levels give 33.28 on that preview. Both scanner inputs can yield dark results with standard settings. They are different photographs and neither measures a Sony-to-X5 discrepancy.

## Reproduce the five-frame comparison

<details>
<summary>Offline Python check for the stage medians, sensitivity tests and pixel equality</summary>

From the repository root, run the block below with the two paths adjusted. It uses the project Python dependencies and a local LittleCMS 2 library. The code uses the actual rows and columns adjacent to each sampled center when testing the 3×3 filter. ICC results can vary with the color engine. The 16-bit test used LittleCMS 2.20 on macOS.

```sh
python3 - /path/to/renders /path/to/RE <<'PY'
import ctypes as ct
from ctypes.util import find_library
import json
from pathlib import Path
import sys

import numpy as np
import tifffile

from flexcolor import inversion as inv
from flexcolor.auto_levels import Levels
from flexcolor.auto_negative import _crop, _render, _tables, _tone_setup
from flexcolor.profiles import image_setting, load_profile
from flexcolor.scanner_direct import _apply_usm_rgb14_rows
from flexcolor.selected_graph import selected_curve_graph
from research.auto_presets import read_controls
from research.rgb_preview import scanner_measurement

renders, factory = map(Path, sys.argv[1:])
standard = factory / "Negative_RGB_standard.xml"
setup, controls = _tone_setup(standard, False), read_controls(standard)
record = image_setting(load_profile(standard))
fixed = Levels(tuple(record["Shadow"][1:]), tuple(record["Highlight"][1:]))
presets = []
for path in factory.glob("*.xml*"):
    candidate = image_setting(load_profile(path))
    if candidate and candidate.get("FilmType") == 1:
        assert read_controls(path) == controls and not candidate["EnhancedShadow"]
        presets.append(_tone_setup(path, False))
assert len(presets) == 90
codes, rgb = np.arange(16384), np.arange(3)
assert np.array_equal(inv._c519_gamma_lut(2.0), codes)
station = json.loads(Path("research/kodak_station.json").read_text())
gain = (np.array(station["base_rgb14"]) ** 2 / 16383 - 35) / station["base_signal"]
signal = (codes[:, None] ** 2 / 16383 - 35) * 17406 / gain + 35
direct = np.sqrt(np.maximum(0, signal * 16383)).round().astype(np.uint16).T

# LittleCMS 2.20, TYPE_RGB_16, perceptual conversion.
cms = ct.CDLL(find_library("lcms2"))
ptr, u32 = ct.c_void_p, ct.c_uint32
cms.cmsOpenProfileFromFile.restype = cms.cmsCreate_sRGBProfile.restype = ptr
cms.cmsCreateTransform.restype = ptr
cms.cmsCreateTransform.argtypes = [ptr, u32, ptr, u32, u32, u32]
cms.cmsDoTransform.argtypes = [ptr, ptr, ptr, u32]
cms.cmsDoTransform.restype = None
cms.cmsDeleteTransform.restype = None
source = cms.cmsOpenProfileFromFile(bytes(factory / "Flextight_Input.icc"), b"r")
target = cms.cmsCreate_sRGBProfile()
assert source and target
fmt = (4 << 16) | (3 << 3) | 2
transform = cms.cmsCreateTransform(source, fmt, target, fmt, 0, 0)
assert transform


def median(values):
    return round(float(np.median(values @ [0.2126, 0.7152, 0.0722])), 3)


def managed(block):
    data = np.ascontiguousarray(block, dtype=np.uint16) << 2
    out = np.empty_like(data)
    cms.cmsDoTransform(transform, data.ctypes.data, out.ctypes.data, data.size // 3)
    return median(out >> 8)


def neighbors(start, length, limit):
    centers = start + np.arange(0, length, length // 400)
    return (centers[:, None] + [-1, 0, 1]).ravel().clip(0, limit - 1)


total = 0
for name in ("sony-038", "sony-043", "sony-051", "sony-081", "fuji-002"):
    report = json.loads((renders / f"{name}-report.json").read_text())
    plane = tifffile.memmap(renders / f"{name}-estimated.tif", mode="r")
    saved = tifffile.memmap(renders / f"{name}-positive.tif", mode="r")
    x, y, w, h = report["geometry"]["meter_xywh"]
    ox, oy = report["geometry"]["output_xywh"][:2]
    rect = x - ox, y - oy, w, h
    sample = _crop(plane, rect)[::h // 400, ::w // 400]
    levels, _ = scanner_measurement(plane, rect, controls)
    lo, hi = levels.shadow, levels.highlight
    assert report["endpoints"] == dict(shadow=list(lo), highlight=list(hi))
    tables = _tables(setup, levels)
    correction = dict(record, Shadow=[min(lo), *lo], Highlight=[max(hi), *hi])
    assert np.array_equal(tables, selected_curve_graph(correction))
    aligned = np.rot90(saved, report["rotate_positive"] // 90)
    assert np.array_equal(_render(plane, tables, False), aligned)
    total += saved.size
    outer = inv._c519_outer_negative_lut()[sample]
    stretch = np.stack([
        inv._c519_highshadow_input(codes, lo[i], hi[i])[outer[..., i]]
        for i in rgb
    ], axis=-1)
    curve = inv._c519_single_point_lut
    global_tone = curve(*inv._C519_GLOBAL_NEGATIVE_POINT)[stretch]
    points = inv._C519_CHANNEL_NEGATIVE_POINTS
    color = np.stack([curve(*points[i])[global_tone[..., i]] for i in rgb], axis=-1)
    print(name, [median(t / 64) for t in (stretch, global_tone, color)],
          median(tables[rgb, sample] >> 6))
    values = [median(_render(sample, _tables(p, levels), False)) for p in presets]
    alt, _ = scanner_measurement(direct[rgb, plane], rect, controls)
    print("fixed, preset range, equal integration",
          median(_render(sample, _tables(setup, fixed), False)), min(values), max(values),
          median(_render(direct[rgb, sample], _tables(setup, alt), False)))
    rows = neighbors(rect[1], h, len(plane))
    cols = neighbors(rect[0], w, plane.shape[1])
    tiles = plane[rows[:, None], cols[None, :]]
    assert np.array_equal(tiles[1::3, 1::3], sample)
    saturated = inv.apply_c519_rgb14_tail(tiles, tables, saturation=15)
    filtered = _apply_usm_rgb14_rows(
        saturated, halo_start=0, output_start=0, output_rows=len(rows),
        image_height=len(rows), amount=-60,
    )
    print("ICC only, combined", managed(tables[rgb, sample]), managed(filtered[1::3, 1::3]))
cms.cmsDeleteTransform(ptr(transform))
cms.cmsCloseProfile(ptr(source))
cms.cmsCloseProfile(ptr(target))
print(total, "matching RGB8 components")
PY
```

</details>
