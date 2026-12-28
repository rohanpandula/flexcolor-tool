# What the existing 3Fs constrain before Auto

**Keep the square-root acquisition model, nominal pedestal 35 and the ordinary encoded preview reduction.** The actual color negatives support this preview path exactly. The 848 scans also retain a measurable signature of a square-root table earlier in acquisition. The only 949 original does not identify that table on its own. A common exposure multiplier plus a fitted black offset still cannot reconcile the trial response with the observed 949 base.

This checks the scanner input hypothesis with no changes to Gray, gamma, curves or automatic levels. All 3Fs below are the four local files identified by hash in [the reduction results](preview_reduction.json). The 949 results apply to its saved 2,000 ppi raster. A 949 is model 12. A physical X5 is model 15.

## Which numbers reach Auto?

IFD0 is the main scanner raster. IFD1 is a processed thumbnail. IFD2 is the scanner-domain preview for [the traced file Auto path](SCANNER_AUTO_ROUTE.md). The two color negative originals have zero low bits in all IFD0 components. Shift the unsigned 16-bit words right by two to get the lookup indices. For IFD2 the low bits replicate the two high bits. They disappear on the same shift. A technical camera TIFF saved by `--codes-out` already stores 0–16,383 unshifted. Shifting it again would divide the input by four.

I compared ordinary [preview reduction](preview_reduction.py) with a trial that squares the main codes first, divides by 16,383, truncates, reduces in that linear domain and applies the integer square root again. Both trials drop incomplete blocks and use the same spatial averaging and truncation order. Counts compare individual RGB components to actual IFD2.

| Negative | Reduction | Components | Mismatches averaging stored codes | Mismatches averaging decoded values | Mean absolute error of decoded trial | Peak error |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 949 Superia | 4×4 | 487,200 | 0 | 473,238 | 15.46 | 468 |
| 848 public negative | 2×2 then 4×4 | 1,121,778 | 0 | 1,022,700 | 6.29 | 597 |

With full preview and ordinary spatial Auto controls, the decoded trial changes shadow and highlight RGB endpoints by −9 / −22 / −39 and −1 / −5 / −7 for the 949, and 0 / −1 / −1 and −34 / −19 / −17 for the 848. A second square root directly on IFD2 would move at least one endpoint by 7,833 or 7,418 respectively. Both actual negative previews are fully accounted for without a second transfer or profile conversion. For the other two 848 files see the residuals associated with nonzero low bits in [the original tests](preview_reduction.json).

## Is the acquisition square root still visible?

[The host's integer square root](X5_READOUT.md) predicts a sparse set of possible low output codes. [Many IFD0 values lie outside that set](x5_storage.json). Later operations can mix values while leaving small peaks in a histogram at the original quantization steps.

I counted IFD0 samples across all three channels at each predicted code for linear counts 25 through 1,023. At power 2 these codes are mostly spaced by at least two. I compared the total H at these positions against the mean J of counts one code to either side. The score is `(H − J) / (H + J)`. I then varied the power on a grid from 1.7000 through 2.5000 in steps of 0.0001. This is a diagnostic for an integer operation. It cannot recover an underlying continuous spectral response.

| Source | H at 2.0 | J at 2.0 | Score at 2.0 | Highest scoring power | Rank of 2.0 among 8,001 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 848 color positive | 13,341,225 | 7,742,457 | .2655 | 2.0000 | 1 |
| 848 color negative | 5,442,335 | 5,168,213 | .0258 | 2.0000 | 1 |
| 848 black and white | 1,135,367 | 1,081,660.5 | .0242 | 2.0000 | 1 |
| 949 color negative | 518,277 | 514,451 | .0037 | 1.9923 | 292 |

On each 848 original, power 2.0000 also wins when scored on the even counts alone and on the odd counts alone. On the 949 the peak score is only .0128 and the separate estimates differ. Selecting 1.9923 as a camera correction would read too much into that result. Histogram scores depend on which densities the image happens to contain. In particular, the 848 negative's saved editing Gamma of 2.2 coexists with the 2.0 acquisition signature.

## How far can a common exposure and pedestal go?

Use the [trial station](kodak_station.json) and its modeled Superia transmission `s`. The 949 film-base anchor `A` is the median 10,640 / 7,131 / 5,184 from the existing rectangle (300, 100, 1200, 400). Define `X = 17406 × s` and `Y = A² / 16383`. The model predicts `sqrt(16383 × (kX + b))` with exposure multiplier k and common pedestal b. This tests mean codes away from clipping, before final integer rounding.

| Quantity | R | G | B |
| --- | ---: | ---: | ---: |
| X | 6302.87 | 2383.58 | 1256.75 |
| Y | 6910.19 | 3103.90 | 1640.35 |
| Required k at b = 35 | 1.091 | 1.288 | 1.277 |

A simple bound applies even with both k and b free. Green lies between red and blue in X. Its predicted linear value must therefore be the weighted mean of the corresponding predictions with weight `a = (Xg − Xb)/(Xr − Xb) = 0.223308` on red. The same weighted mean of observed Y is `M = 2817.15`, below the observed green 3103.90. To keep every relative code error within e, it is necessary that `M(1 + e)² ≥ Yg(1 − e)²`. Thus

```text
e ≥ (sqrt(Yg) − sqrt(M)) / (sqrt(Yg) + sqrt(M)) = 0.0242289
```

The bound is attained at k = 1.095554 and b = 343.97 with errors +2.423% / −2.423% / +2.423%. This would imply an integer black floor of 2,373. The very same 949 IFD0 contains 11,385 blue and 27 green samples below that value. A strict final floor fails even at the nominal 35, with one blue sample at code 46 at (1083, 222) amid much brighter neighbors. Later spatial processing could move individual samples below a prior floor.

Holding b at 35 gives minimum worst error 4.108%. Allowing b anywhere from 0 to 70 only improves that to 3.917%. These are bounds on this model with the selected published film spectrum and measured anchor. Different emulsion, processing, lamp, optical filters or scanner corrections could change the inputs. The numbers do not establish an unavoidable X5 error or a new setting to apply.

### Pedestal sensitivity on camera estimates

For the five archived `flexcolor-film-meter-588a991` estimates, I held the 949 base anchors fixed, changed the assumed offset and reran unchanged scanner Auto, standard negative setup and the original meter crop. For each RGB14 estimate C, recover the relative signal `r = max(0, (C²/16383 − 35)/(Y − 35))`. Re-encode `sqrt(16383 × clip((Y − b)r + b, 0, 16383))` rounded to nearest. This changes the offset and adjusts gain to preserve the anchor. The values below are [sampled median preview brightness](SONY_TONE_TRACE.md) out of 255.

| Pedestal | Sony 38 | Sony 43 | Sony 51 | Sony 81 | Fuji 2 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0.93 | 8.51 | 44.90 | 37.82 | 124.92 |
| 35 | 0.93 | 8.80 | 45.26 | 38.01 | 125.17 |
| 70 | 0.93 | 8.94 | 45.62 | 38.21 | 125.46 |

The greatest change from 35 is 0.365 on this sample. Altering the pedestal cannot explain the dark examples under these assumptions.

## Reproduce the acquisition and reduction checks

Run from the repository root with the four original 3F paths. It only reads files. The split tests replace `i` by `i[::2]` or `i[1::2]`.

```sh
python3 - /path/to/genuine-base-mode0.fff /path/to/public-samples/*.fff <<'PY'
import sys
import numpy as np
from flexcolor.scanner_fff import read_scanner_fff
from research.preview_reduction import reduce_rgb14

codes = np.arange(16384, dtype=float)
decode = np.floor(codes ** 2 / 16383).astype(np.uint16)
encode = np.floor(np.sqrt(16383 * codes)).astype(np.uint16)
powers = np.arange(17000, 25001) / 10000
i = np.arange(25, 1024)
for path in sys.argv[1:]:
    scan = read_scanner_fff(path, validate_14bit=False)
    a = scan.pixels_u14
    z = np.bincount(a.ravel(), minlength=16384)
    c = np.floor(16383 * (i[None, :] / 16383) ** (1 / powers[:, None])).astype(int)
    hits = z[c].sum(axis=1)
    adjacent = (z[c - 1] + z[c + 1]).sum(axis=1) / 2
    scores = (hits - adjacent) / (hits + adjacent)
    print(path, hits[3000], adjacent[3000], powers[scores.argmax()],
          1 + np.count_nonzero(scores > scores[3000]))
    if scan.all_settings[scan.current_ix]["ImageCorrection"]["FilmType"] == 1:
        target = scan.preview_rgb16 >> 2
        factor = a.shape[0] // target.shape[0]
        print("below 2373", (a < 2373).sum(axis=(0, 1)))
        assert np.array_equal(reduce_rgb14(a, factor), target)
        trial = encode[reduce_rgb14(decode[a], factor)]
        delta = np.abs(trial.astype(int) - target)
        print(np.count_nonzero(delta), delta.mean(), delta.max())
PY
```
