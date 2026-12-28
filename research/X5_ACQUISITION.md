# How far the scanner measurements take us

**Keep the existing preview as the default.** The new trial gives us a way to test a particular scanner design. It cannot establish identical X5 raw pixels. We have evidence for the electronics and a calibration target in counts. A particular scanner's optical response and its measured white and dark lines are still missing.

## What happens before Auto

1. On the enabled calibration path the scanner looks at the largest 14-bit reading in a calibration line. It aims for 15,000 and accepts 14,750 through 15,250 twice in succession. At 15,783 and above it halves the count. Away from saturation it uses an integer proportional adjustment. The initial minimum, limits, retries and subsequent host requests matter. [Timing arithmetic and original-build comparisons](X5_TIMING.md) cover those cases.
2. The host expects 9 µm sites and a separation of 12 lines between adjacent color rows at full scale. It aligns them, corrects column by column and can apply a square root. In one ordinary path a dark-subtracted sample is scaled by a gain derived from that column's dark-subtracted white. A typical offset is 35 counts. [Readout arithmetic](X5_READOUT.md) explains the two possible white targets, flags, rounding, table and limitations.
3. If signal and calibration white are both multiplied by the same factor, the factor cancels in their ratio in the ideal linear regime. Clipping, offsets, noise and quantization break that simplification. Knowing the integration count would still leave the spectral weighting and the white and dark references unresolved. Setting the brightest point of each camera picture to 15,000 would apply the control to the wrong measurement.
4. The stored 3F and the [Auto calculation](SCANNER_AUTO_ROUTE.md) occur downstream. The selected setup supplies Gray and gamma. Fresh levels depend on the input preview and its crop.

[Hasselblad's scanner manual, p. 11](https://cdn.hasselblad.com/a99c4b40-9059-4122-afd2-04e004395e55_x1-x5-scanner-manual-v1.5_eng.pdf#page=11) confirms automatic white calibration for film. The firmware build examined here may differ from that of a particular unit. All original software comparisons were offline.

## Can we reconstruct the saved integer pixels?

The ideal integer square root yields only 12,289 distinct values. In the archived 2,000 ppi 949 Superia file, 7.22% of red, 25.44% of green and 45.63% of blue samples are outside that set. The mismatches occur in every row and every column for green and blue. The other three originals are from an 848 and also have mismatches. The [full counts](x5_storage.json) record low bits separately. This rules out simply storing that lookup's integer output as the last operation for these files. It cannot tell us which additional processing took place. The trial therefore estimates a continuous mean before rounding into the TIFF. It never forces saved values onto that table.

## Test one candidate sensor

The [component evidence](X5_PARTS.md) narrows the search to a Kodak trilinear CCD and a LINEX film lamp. The exact part, filter variant, lamp at the film plane and optical train remain open. We digitized [Kodak's typical KLI-8023 curves](https://www.abcelectronique.com/composants/telechargement_datasheet.php?id=477454&part-number=KLI-8023#page=6) and compared them with the longer [OSRAM LINEX A4 lamp](https://datasheet.datasheetarchive.com/originals/library/Datasheet-049/DSA00101801.pdf#page=2). The fitted models use the same nonnegative illumination and optics curve for all three channels. Each profile channel also gets a fitted gain and power. Computation covers 400–710 nm at 10 nm intervals. Unmeasured filter leakage outside that interval remains possible.

We reused the [4062 target](HCT_4062.md) and its inferred RVP spectra. These are errors predicting the shared X5/949 ICC's 528 profiling colors, expressed in 8-bit units. Each column leaves out a different test group and removes reference duplicates. The two groups are separate tests. The fits have different flexibility. Looking at several choices on the same holdouts makes this exploratory.

| Spectral assumption | 108 patches, rows D I N S, RMS | 63 near-neutrals, RMS |
| --- | ---: | ---: |
| Earlier independent RVP fits | 2.946 | 2.623 |
| Kodak × fixed A4 | 3.230 | 2.808 |
| Kodak × A4 × smooth optical factor | 2.946 | 2.615 |
| Kodak × fitted light, smoothing 0.1 | 3.053 | 2.645 |
| Kodak × fitted light, smoothing 0.01 | 2.864 | 2.558 |
| Kodak × fitted light, smoothing 0.001 | 2.795 | 2.529 |

[All fits and curves](x5_candidate.json) include the two separate checks below. We used 0.01 for the camera trial, a compromise between smoother spectra and the spiky solution at 0.001. Its effective centroids are 633, 548 and 465 nm. Those are fitted response centers. The illumination estimate cannot be separated from the optics or errors in the assumed CCD. This experiment does not apply a positive-film ICC as the negative conversion.

### Can one exposure correction fix the film base?

The independently published Superia 800 spectrum describes a different specimen from the 949 scan. The measured base medians are 10,640 / 7,131 / 5,184. We kept them out of the spectral fit. With the chart's gain and square-root encoding the 0.01 model predicts 11,163 / 6,971 / 5,019. With open light taken as white instead, a hypothetical white target of 17,406 and offset 35 predict 10,190 / 6,295 / 4,600. This second calculation ignores clipping and rounding below the rail and assumes identical calibration and film integration.

Under the latter assumptions the three linear signal multipliers required are 1.091 / 1.288 / 1.277. Even the common multiplier that minimizes the worst relative code error, 1.183, leaves **+4.11% / −4.11% / −3.69%**. This is a mismatch in a specific model on the 949. It is neither a measured X5 error nor a universal lower bound.

For camera estimates the three channels are anchored separately by design. Let A be one observed 949 base code and r the model's transmitted signal divided by its modeled Superia base signal. The estimate is the square root of `(A² − 35 × 16383) × r + 35 × 16383`, rounded and clipped. It preserves the anchor and puts the offset before the square root. The unverified Superia midpoint estimate is 3,798 / 2,197 / 1,517. No scene or camera pair was used as a reference.

### Would using all nine camera readings remove the ambiguity?

Two of the 2,301 measured slide spectra, patch E10 in batches V040221 and V041216, differ by at most 0.23% through the three assumed illumination bands. Their predicted scanner blue signals differ by 0.81%. This was the most divergent pair of five within a 0.003 log-signal tolerance. Both observers here are models.

For a stricter test we used the [Sony A7R IV proxy](SPECTRAL_EVIDENCE.md), all three color channels in each of the three sampled LED spectra, and a common modeled Superia base in front of area mixtures of measured slide patches. We matched all nine integrated readings while maximizing one scanner channel's linear difference at a time. [The mixtures](x5_mixtures.json) agree on camera readings to better than one part in a billion and differ by 15, 47 or 20 estimated 14-bit codes for red, green or blue respectively. Each channel uses its own pair. This is an illustration of ambiguity using synthetic mixtures. It supplies no error rate for ordinary negatives or either actual camera. A restricted film model can still predict useful values.

## Use and reproduce

```sh
python3 -m research.rgb_preview R.ARW G.ARW B.ARW --film ultramax --kli-8023 --codes-out estimate.tif
python3 -m research.x5_exposure Negative_RGB_standard.xml estimate.tif
python3 -m research.rgb_preview R.RAF G.RAF B.RAF --film pro-image --kli-8023 --scanner-auto --tone-profile Negative_RGB_standard.xml -o preview.tif
```

Use the appropriate stock assumption for the negative. The experimental TIFF contains three unsigned 16-bit channels with unshifted values from 0 to 16,383, in aligned half-resolution camera coordinates, before rotation and positive processing. The description records the estimate, film, base and crop. The internal TIFF adapter accepts it with input space `scanner-x5-rgb14`. This is a storage convention only. A normal viewer will show a dark negative. The file contains no claim of X5 provenance. Choose a fresh output name. Omitting both output options prints diagnostics. Flat targets can use `--codes-out` even when Auto would have no usable dynamic range.

The exposure sweep changes the linear film signal relative to a fixed white and keeps the offset. It reruns preview reduction, Auto and the setup tables. Sampled median brightness uses 8-bit positive values weighted by 0.2126 / 0.7152 / 0.0722. This is a sensitivity test on already rounded code estimates. It cannot reconstruct a clipped input, absolute seconds or a simultaneous change in white calibration.

With the local pinned inputs, SciPy, Poppler, pefile and Unicorn, the independent checks are reproducible from the project root.

```sh
python3 -m research.x5_timing_check "$FLEXCOLOR_RE/oscode.bin"
python3 -m research.x5_readout --replay "$FLEXCOLOR_RE/FlexColor.dll"
python3 -m research.x5_candidate "$FC_KODAK_CCD" "$FC_LINEX" "$FLEXCOLOR_ICC_DIR/Flextight_X5_949.icc" "$FC_HCT_DIR/F45T__4062.zip" "$FC_RVP_DIR" "$FC_SUPERIA_PDF" "$FC_SUPERIA_SAMPLE"
python3 -m research.x5_mixtures "$FC_RVP_DIR" "$FC_SONY_TABLE" "$FC_SUPERIA_PDF"
python3 -m research.kodak_station "$FC_SUPERIA_PDF" "$FC_PRO_IMAGE_SHEET" "$FC_UNPAIRED_SETTINGS"
python3 -m pytest -q test_x5_acquisition.py test_x5_timing.py test_rgb_preview.py test_hct_response.py
```

The next useful independent evidence would be an existing, unedited model 15 target 3F with its own measured batch reference, dark and clear areas and known setup. It would test the scanner side across densities without matching any of the user's photographs. Capturing the noise and exact spatial detail of a different device remains a separate limit.
