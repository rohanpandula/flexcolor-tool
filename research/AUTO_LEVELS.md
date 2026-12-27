# How FlexColor chooses a starting point

Use `flexcolor auto-negative` for an experimental positive from a new frame.
Use `flexcolor fff` for exact replay of a supported saved recipe. The two
commands have independent acceptance rules. No approximate path runs as a
fallback when an exact render fails.

## Start with the image

```sh
# Measure only. These commands print JSON.
flexcolor detect-film scan.fff
flexcolor auto-negative scan.fff

# Write a new positive preview.
flexcolor auto-negative scan.fff -o positive.png
flexcolor auto-negative scan.fff --use-fff-preview --method capture -o capture.tif
flexcolor auto-negative scan.fff --tone-profile stock.xml -o stock.png
flexcolor auto-negative bw.fff --monochrome -o bw.png
flexcolor auto-negative negative.ARW --rotate 90 -o portrait.tif
flexcolor auto-negative linear.tif --input-space linear-rgb -o camera.png
flexcolor auto-negative scanner.tif --input-space scanner-x5-rgb14 -o scanner.png
```

The preview contains 8-bit RGB or grayscale. It has no output ICC transform,
sharpening, dust removal or color slider effects. The report gives the source
space, actual analysis dimensions, meter rectangle relative to the crop,
chosen shadow, gray and highlight values, and output path. Existing destinations
are refused. A failed encode leaves no partial destination. Publishing uses a
hard link in the output directory, which needs a filesystem that supports links.
Choose a local output path if writing to a removable volume fails.

- `--crop X Y WIDTH HEIGHT` uses full-resolution source pixels, before rotation.
  It changes both measurement and export. `--use-fff-preview` measures the
  corresponding region of the reduced scanner RGB16 image and applies the
  results at full resolution. It never samples the rendered RGB8 thumbnail.
- The plain setup starts at Gamma 2, Gray 128 and identity gradations.
  `--tone-profile` reads the matching negative type's Gamma, Gray, Gradations,
  ApplyCurves and EnhancedShadow. Its saved endpoints and Auto settings are
  deliberately omitted. All 90 color and 13 monochrome negative XML setups in
  the local collection constructed tables on one common endpoint test. That
  checks compatibility only. It gives no evidence of a native visual match.
  A selected record in a direct scanner FFF can also supply the tone fields.
  Use a donor with Histogram enabled. See [Balance](BALANCE.md) for the
  picker, explicit Gray, setup transfer and archived pixel tests.
- Direct scanner FFF requires the observed 49- or 63-byte acquisition record,
  an uncompressed big-endian RGB16 strip and supported sample alignment.
  A conflicting saved film type or orientation is rejected for rendering.
  The detector diagnostic ignores saved film type. A stored crop is never
  applied implicitly. Mosaic, camera 3FR and rotated FFF require other paths.
- Supply one interleaved linear RGB TIFF or the supported single ARW/DNG input.
  A TIFF must use uint16 or normalized float RGB without a transfer profile,
  alpha, separate planes, reduced-image flag or nested images. The X5 option
  requires corrected scanner codes, 0–16383 for uint16. Gamma-encoded JPEG,
  arbitrary TIFFs, monochrome single-channel scans and already inverted images
  are outside this input contract.

## What is automatic

The [scanner addendum, pp. 30–31](https://cdn.hasselblad.com/d85c569e-0fa4-43c6-899c-0835dbf84ea9_flexcolor-4.5-addendum.pdf#page=30)
describes positive versus color negative detection followed by the operator's
chosen setup for that type. It specifically excludes automatic B&W recognition.
The [scanner guide, pp. 57–58](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=57)
explains that moving an existing crop can leave the earlier settings in place.
The application therefore has no obligation to reproduce all historical
settings from the last visible crop. The [Auto percentage description, pp. 44–45](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=44)
fits the spatial path below. Other branches treat those controls differently.

The numerical rules below come from read-only inspection of the Windows
4.8.9.1 installer. [Region hashes](auto_level_regions.json) match between
the pristine file and historical compatibility-patched baseline in all 87
selected regions (13,627 bytes). No DLL or scanner session was run. Region
identity supports static interpretation. It cannot tell us what happened
when an older scan was saved.

### Before capture

[Detector](../flexcolor/film_detector.py) and [capture levels](../flexcolor/capture_levels.py)
model one prepared RGB14 sensor area. Actual device-specific gain and offset,
area selection and the scanner's analog response remain unknown. The direct
FFF diagnostic uses the reduced RGB16 image shifted right by two bits, then
squares each code and divides by 16383 with truncation. This is a hypothesis
for recovering linear input from a gamma 2 raster. The capture preview uses
the same conversion on the chosen raster. Both apply the observed horizontal
five-sample median per channel, extending the nearest complete window at the edges.

1. Accumulate pairs of codes from 120 through 14999 in each channel.
   For enough valid samples, take ranks at 5% and 95%, truncating the product
   with a float32 fraction and taking at least one sample. Return the upper
   edge of the first bin that reaches the rank. The rank fallback for a channel
   with at most `floor(total / 30)` valid samples uses an evenly spaced index.
2. Compute integer angles between the low and high RGB vectors and the
   respective references `(1000,400,200)` and `(1000,525,275)`. The model
   retains float32 intermediate rounding and clamps tiny cosine overshoots
   to 1. The high angle must be below 90 degrees and at least one channel
   must have more than 3.3% valid samples. Otherwise report undetermined.
3. Count nine tests. Low angle below 8, high below 10, sum below 18, sum
   below 9, low red strictly between 800 and 12000, low green between 300 and
   8000, low blue between 250 and 5000, high green below 8000, high blue below
   5000. Four votes select color negative. Fewer select positive. The software
   can override this using the operator's film setting.
4. The 0 and 1000 per mille readings supply extrema independently of the
   classification percentiles. For negative film, swap their order and use
   `floor(16383 × (1 − x/16383)^5)`. For positive, use
   `floor(sqrt(16383 × x))`. Move both ends inwards by their positive percentages
   of the initial span, limited to 100. Then apply cast sharing. The preview
   command always requests negative conversion, including when the diagnostic
   predicts positive. A collapsed span is refused.

The assignments to film type and the optional endpoint call are at
`0x7024AF7D..0x7024B0D0`. The numerical conversion is at `0x702D8700` and
`0x702D87A0`. This path cannot identify a film stock, scanner profile or Kelvin
value. The [separate Leica calibration](CALIBRATION_PROVENANCE.md) concerns a
different reader.

### Auto Levels on an existing image

The [two crop methods](../flexcolor/auto_levels.py) use the negative lookup
`floor(16383 × (1 − (x/scale)^2)^5)` with scale 16383 or 17700 for
EnhancedShadow. The ordinary path uses this transform before collecting
statistics. Additional device processing is outside the reconstruction.

* **Spatial** is the default here. At `0x70248D6F` scanner capture selects this
  branch of `0x702DBE30`. In `0x702DA910`, split RGB into planes, average
  adjacent triples horizontally and then vertically, truncating each pass.
  Take each channel's min and max over complete 3×3 windows. A narrow source
  or flat channel can have insufficient usable range.
* **Histogram** can be selected by the other device path. `0x702DB740` counts
  the first set of per-channel bins at `mapped >> 6`. `0x702DCBE0` and
  `0x702AF300` walk each tail independently. Zero means 0.008 in float32,
  a positive value means that percentage divided by 100, and a negative
  value means zero tail removal. The first cumulative count strictly greater
  than the truncated rank wins. Return `bin × 64`. Values below −1 also
  expand the selected span. A setting of −1 selects the extreme populated
  bin with no expansion.

Both methods use independent per-channel endpoints by default. With
`--keep-shadow-cast`, broadcast the lowest shadow, and with
`--keep-highlight-cast`, broadcast the highest highlight. Sharing comes
before any post-adjustment in these two paths. The spatial percentages and
applicable histogram expansions both use the original span at that point.
Truncate signed offsets toward zero and clamp to RGB14. The CLI rejects
inverted spans and limits its percentage inputs to the modeled range.

### Gray

The Gray array has a master slot and three channel inputs. `0x702D4840`
averages just the three RGB values, stores float32 and truncates the common
output. Every possible byte sum from 0 to 765 gives the same result as
integer division by three. The guard at `0x702D48EE` skips manager compensation
when FilmType is nonzero, including both negative types. Example inputs
`133,143,124` target `133` in each channel. This says how to use the three
inputs once chosen. It does not show a hidden gray picker on new negatives.

## Where the evidence stops

[Detector comparison](film_detection_check.json) uses one unprocessed preview
per file. No saved class enters the calculation. The stored class could have
been set manually. There are just three color cases.

| Stored class | Direct votes | Squared-input votes | Squared-input prediction |
| --- | ---: | ---: | --- |
| Legacy negative | 3 | 8 | Color negative |
| Superia negative | 4 | 9 | Color negative |
| Positive | 3 | 0 | Positive |
| Black and white | 3 | 3 | Positive, a known failure |

[History comparison](auto_level_histories.json) covers 39 records on these four
images, including a positive control. The older files predate this software
version. It uses saved crop and Auto controls, compares two raster sizes and
both crop methods, then reads the saved shadow and highlight values for scoring.
The frame extent is inferred from the largest origin-aligned crop. The
integer crop is an estimate. No method matches all six saved values exactly
in any record. Flooring spatial results to multiples of 64 matches one B&W
preview at index 8. This diagnostic rounding is absent from the implementation.

The first color-negative record matches one of 114 installed setups, Kodak
VPS III 160, on Shadow, Highlight, Gray and Gradations. Later records retain
the original Gray values while changing both endpoints and the blue curve.
None records an explicit Auto event. The modern Superia example contains
custom settings and a historical mode change. The observations cannot
separate edits, setup defaults and earlier automatic calculations.

## Camera and linear TIFF preview

The [camera adapter](../flexcolor/transmission_preview.py) makes separate
assumptions to give a useful first preview without calibration. Where bright
rims and sharp drops occur on at least three sides, restrict metering to the
interior. Keep all pixels in the output. Use `--whole-frame` to disable this
or `--crop` to set both areas manually. For each channel estimate a clear
reference at the sampled 99.9th percentile. Divide by that estimate, clamp,
and take a square root with a reference scale derived from the installed
profiles' median shadow levels. This estimate can be wrong when no clear
film is visible.

Plain camera color uses the same negative transfer for each channel while
retaining RGB. Estimate Gray by measuring channel deviations from the pixel
mean in low-chroma midtones and limiting the correction to 24 steps.
Use `--keep-midtones` on intentionally warm or cool scenes. Explicit stock
tone profiles use their own curves and Gray entries. For a physical rig with
known calibration and blank film measurements, both `auto-negative` and
`invert` can apply a [measured camera model](PAIRED_PATCHES.md). The new preview does not infer an ICC
profile, a camera matrix or the photographer's intended color.

On a real 9504×6336 ARW, the automatic meter chose a rectangle starting at
(572,105) and measuring 8712×5783. The resulting highlights were
(14223,15200,15915). Including the black holder drove all three to the top
of the scale. The entire frame survived the clockwise rotation. A synthetic
neutral wedge through an orange filter stayed within one RGB8 step across
channels with both crop methods. Neither test supplies a native reference.

## Reproduce the comparisons

Use the environment variables in [the handoff](../HANDOFF.md). The static
image check also requires the optional Python package `pefile`.

```sh
python3 -m research.auto_level_regions --installer "$FLEXCOLOR_RE/FlexColor.dll" \
  --prehook "$FC_ORACLE_ROOT/FlexColor.dll.prehook" | cmp - research/auto_level_regions.json
python3 -m research.film_detection_check --public-samples "$FC_PUBLIC_SAMPLES" \
  --genuine "$FC_ORACLE_ROOT/rgb-fff-fixtures/genuine-base-mode0.fff" | cmp - research/film_detection_check.json
python3 -m research.auto_level_histories --public-samples "$FC_PUBLIC_SAMPLES" \
  --genuine "$FC_ORACLE_ROOT/rgb-fff-fixtures/genuine-base-mode0.fff" \
  --profiles "$FLEXCOLOR_RE" | cmp - research/auto_level_histories.json
python3 -m pytest -q test_auto_levels.py test_auto_input.py test_auto_negative.py \
  test_film_detector.py test_capture_levels.py
```

The best next evidence would be two archived before/after Auto pairs from
the same scanner and film setup, with distinct asymmetric color tails, known
crops, the prescan pixels, the actual selected controls and the complete
native output. Compare all six endpoints before considering final rendering.
