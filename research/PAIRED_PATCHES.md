# Measure camera and scanner patches

Use `calibrate-patches` when you have captured the **same physical negative** on a camera rig and a scanner. Start with a fit that writes nothing. Review the errors on patches excluded from the fit before saving the model.

```sh
flexcolor calibrate-patches pairs.json
flexcolor calibrate-patches pairs.json -o rig.json
flexcolor calibrate-patches another-frame.json --check rig.json
```

## Choose the pair

- Use a single camera transmission capture in ARW, Bayer DNG, LinearRaw DNG or linear RGB TIFF. For TIFF the `camera` field declares linear transmission, either unsigned 16-bit RGB or normalized floating-point RGB. Supply the upstream converter's `preprocessing_revision` for TIFF and LinearRaw DNG. Omit it for Bayer RAW, where the decoder records its own revision.
- Use the full scanner plane of a direct color-negative FFF or a corrected scanner RGB14 TIFF. For TIFF the `scanner` field declares the existing X5 input convention, with codes from 0 to 16383 in unsigned 16-bit RGB or corresponding normalized float RGB. The fit targets the **selected scanner's actual source codes**. The v4 schema uses X5 field names. It cannot identify the hardware that made a direct FFF. Finished positives, including Lightroom exports, are unsuitable.
- Keep one `rig_id` for a fixed camera, light, lens, exposure setup, scanner and processing configuration. Use a fresh ID when that setup changes. The program verifies recorded camera provenance. Physical correspondence, illumination and scanner identity are up to the operator.

## Mark patches

Paths inside the manifest resolve relative to its directory. Each rectangle is `[x, y, width, height]` in the respective full decoded image, starting at the top left with zero-based integer coordinates. Camera RAW coordinates use the active image after decoding. FFF coordinates use IFD0 before any saved crop or rotation. Match the same uniform area on each side. The two rectangles can have different positions and sizes.

The example coordinates illustrate the format. Replace them with measurements from your own images.

```json
{
  "rig_id": "bench-A",
  "camera": "frame-01.tif",
  "scanner": "frame-01.fff",
  "preprocessing_revision": "pipeline-24.1",
  "base": {"camera": [32, 20, 40, 20], "scanner": [16, 10, 20, 10]},
  "train": [
    {"camera": [180, 240, 60, 60], "scanner": [90, 120, 30, 30]},
    {"camera": [420, 240, 60, 60], "scanner": [210, 120, 30, 30]},
    {"camera": [660, 240, 60, 60], "scanner": [330, 120, 30, 30]},
    {"camera": [900, 240, 60, 60], "scanner": [450, 120, 30, 30]}
  ],
  "holdout": [
    {"camera": [180, 600, 60, 60], "scanner": [90, 300, 30, 30]},
    {"camera": [660, 600, 60, 60], "scanner": [330, 300, 30, 30]}
  ]
}
```

Choose unexposed, developed film for `base` and avoid the holder, holes and bare light source. Use at least three independent color densities in `train`. A neutral step wedge alone can leave the fit underdetermined. Reserve at least one additional pair in `holdout`. Prefer multiple colors and densities in both sets.

The measurement is the median of each channel. Scanner medians round to the nearest integer, with ties to even. The check rejects overlapping rectangles on either image, duplicate median triplets, clipped samples, medians above the measured clear film, clipped predictions and rank-deficient fits. A patch index in an error counts the base as 0, then training and holdout rectangles in order.

Rounding can make a gray-only strip appear to span three colors. The fit
checks both training sets before fitting. For each code it estimates the
largest log error from half a code of rounding, including the measured
base and camera floating-point precision. The smallest singular value of
the density data must exceed the Frobenius norm of these error bounds.
This conservative check can reject weak color targets. It does not account
for sensor noise or an incorrectly paired patch. The reported
`density_condition` is the ratio of largest to smallest singular value.
A larger ratio indicates greater sensitivity to small measurement errors.

## Read the assessment

The fit uses the existing v4 zero-intercept 3 × 3 optical-density model. Only training patches determine the matrix. `train_density_rmse` is in density units. Each set also reports the following in 14-bit scanner codes.

- `residual_rgb14` gives predicted minus measured RGB, in manifest order.
- `rmse_rgb14` gives the root mean square across all patches and channels.
- `max_abs_error_rgb14` gives the largest absolute component error.

For an independent check, point a second manifest at a new camera and scanner pair from the same rig. **Omit the train field** and include its own base and holdout rectangles. The check uses the new camera base and keeps the fitted matrix and scanner base unchanged. `clear_residual_rgb14` gives the model's clear level minus the new scanner measurement. Inspect this drift alongside holdout errors. The tool cannot tell whether a frame was previously used for fitting.

There is no automatic quality threshold. A low training error alone gives little information about a new frame. The command writes a v4 calibration only with `-o`, into an existing directory under a new name. If publishing fails, retry with an unused filename on a filesystem that supports hard links. Existing files stay intact. Keep the manifests and assessment reports alongside the model to preserve the measurement context.

## Apply the model

Use the same rig and preprocessing revision with a clear-film rectangle
measured on the new camera capture. Keep every sample in that rectangle
away from clipping. Alternatively pass three normalized, measured linear
values strictly between 0 and 1 with `--film-base R G B`. The base is read before the output crop. Omit `-o` to inspect the analysis first.

```sh
flexcolor auto-negative frame-02.tif --input-space linear-rgb \
  --linear-preprocessing-revision pipeline-24.1 --x5-calibration rig.json \
  --rig-id bench-A --base-rect 32 20 40 20 --crop 100 100 1000 700 -o preview.png
```

The automated checks use synthetic measurements with a known transform and a second pair with deliberate drift. They verify the calculations and the no-overwrite behavior. They do not establish color accuracy on a physical camera and scanner pair.
