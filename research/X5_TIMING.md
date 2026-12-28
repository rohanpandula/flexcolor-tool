# How the X5 and 949 choose integration time

**The scanner adjusts its exposure using a measured line of light.** In the traced calibration branch it tries to put the strongest RGB sample near 15,000 on a 14-bit scale. The actual integration count depends on what the sensor sees. A film profile or an old file's `Exposure=12` cannot tell us that count. Setting the brightest pixel of each negative to 15,000 would conflate the calibration measurement with the scene.

The offline [replay](x5_timing.py) covers the firmware integration loop, timing readback, positive AdaptiveLight scaling and the core dark adjustment arithmetic. [Tests](../test_x5_timing.py) use synthetic signals. No scanner was operated. No physical time unit, response by wavelength or particular X5's calibration has been established.

## Evidence and model identity

Read-only analysis used two local files from the FlexColor 4.8.9.1 extraction. DLL locations are virtual addresses. Firmware locations are offsets in the file.

| File | SHA-256 |
| --- | --- |
| FlexColor.dll | `429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4` |
| oscode.bin | `da08d071fbb3dd601cf8cd492703003476928cc3ea82716867255e3bfa3a4971` |

- At `0x7035E829–E886`, the DLL assigns model 15 to Flextight X5 and 12 to Flextight 949. Both select the names `949Main.bit` and `949CCD.bit` at `0x703560AC–60E4`. Sharing these names and an ICC profile leaves optical differences unresolved.
- The bundled 16-bit scanner firmware has the inquiry string `R185` at `0x14B3C`. Its own model index is 7 for X5 and 4 for 949, from `0x1C1B–1C60` and strings `0x1431B`, `0x1434F`. This establishes support in this image, with the version actually installed in any physical scanner still unknown.
- Startup copies initial data from file offset `0x14230`. The table at `0x143A0–143C7` contains the limits, targets and mode data. For X5, 949 and RF the enabled initializer at `0x107CB–1080C` replaces four generic coefficients with 6, 6, 8 and 10. The initial state at `0x10887–108BF` has count 128, first mode and three offsets of 2048.

## When calibration happens

DLL callers `0x70358331–8346` and `0x70362418–2429` pass three true flags to `0x70367C90`. With shutter initially zero this invokes the enabled light mode at `0x70367D6B–7D7C` through `0x7035EA20`. The firmware's scan-mode decoder at `0xF666–F6C4` separates mode and calibration enable. The dispatch table at `0xD028` sends mode 1 to `0xCC1C`. With the operation active and adjustment enabled, `0xCD44–CD64` invokes `0x109FA` on the scanner's live state. This is a separate call chain from the DLL's [TestIntTime diagnostic](SCANNER_AUTO_ROUTE.md).

The host can reuse calibration or invoke the mode with adjustment disabled. In a retry branch it also checks a center section of the line, increases the shutter setting in steps of five, and tests the same 14,750 and 15,250 boundaries (`0x70367E34–800C`). The replay models the enabled, uninterrupted firmware loop. It does not simulate the host's shutter retries or assert this loop runs on every frame.

## Measured light and dark

1. The integration loop starts at the minimum count for the mode. For each new line, `0x10A5B–A9B` calls `0x10664` over the selected three-channel interval. Each 16-bit sample is shifted right two bits. The single largest value across all channels is the peak.
2. Two successive peaks in **14,750 through 15,250 inclusive** finish the adjustment. A peak of **15,783 or higher** halves the count. Otherwise, outside the band, the new count is the integer part of `count × 15000 / peak`. The firmware stores the quotient as a 16-bit word, nudges a stalled result by one after the first pass and limits the count to the mode minimum through 4095. A zero reading is unusable for this division. Replay rejects it.
3. Limit errors 12 and 13 and the retry counter appear at `0x10B46–10BE8`. The comparison allows a 21st pass, then sets error 10. The firmware can apply a separate 1–1000 percent field at `0x10BE8–10C3B`. This scale is applied **after** the feedback loop. The replay defaults to no such scaling.
4. A separate enabled mode invokes `0x10C54` at `0xCC05`. For each channel, `0x106CE` takes the sixth-lowest **unshifted** word in the selected central interval. The target is 450 with an inclusive 400–500 band. Outside it, the offset moves toward the target by the integer part of the absolute difference divided by five. All three channels must settle for two passes. The helpers cover the statistic and one update per channel. These raw words are in a different scale from the 14-bit peak.

## Timing values and AdaptiveLight

The DLL initializes mode page `0x20` at `0x7034712A–7140` and reads it through `0x70300E40`. The little-endian 32-bit field at page offsets `0x1B–1E` is read by `0x703510A0` from fresh or cached data, and logged as integration time at `0x70352659–26B3`. In firmware `0xAE32–AED3`, page start is object offset `0x14D` and the calculated field is at `0x168`. This identifies both ends of the same value.

| Mode | Minimum count N | Coefficient k | Minimum reported T |
| --- | ---: | ---: | ---: |
| 1 | 128 | 6 | 4926 |
| 2 | 64 | 6 | 2468 |
| 3 | 43 | 8 | 2212 |
| 4 | 32 | 10 | 2059 |

- Reported timing is `T = floor(64 × N × k / 10) + 11`. The values in the table are lower limits. A specific scan can have a higher measured count.
- At `0x70358769–87B8`, positive AdaptiveLight A requests `floor(T × (100 + A) / 100)`. For these values the DLL passes that request through `0x703546E0` and the window field at `0x70355B58–5B90`. Firmware `0xC502–C542` and `0xC651–C710` convert a direct request R back to `floor((floor(10 × R / k) − 11) / 64)`, clamped to the mode range. The offset of 11 is placed differently in each direction. Zero AdaptiveLight skips the adjustment.
- When the shutter is zero at `0x7036807F–80B2`, the host checks `ForceIntegrationtime`. The preference variable starts at −1 at `0x70354421`. The reader at `0x70588170` calls `0x705862B0`, which writes only on successful lookup at `0x705862FA–6329`. Thus a missing preference retains −1. Zero disables this override. A negative value selects a ceiling request of `8000 / mode` for X5 or `12000 / mode` for 949, and a positive setting substitutes its value divided by mode. The host requests the ceiling only when the reported timing exceeds it. A scan's history cannot establish which setting was in use.
- These are **conditional host requests**. The encoding at `0x703546E0–47B2` treats 1–1001 as slider values and 1002–2000 as a second range with 1000 subtracted. For instance, X5 mode 4 gives a host cap request of 2000. That value is in the special range, so it cannot be interpreted as a direct physical maximum. The helper `host_limit_request` stops before this encoding.

## Verification and limits

Run `python3 -m pytest -q test_x5_timing.py`. To compare the [replay with the firmware](x5_timing_check.py), use a Python environment with the optional dependency `unicorn` (tested with 2.1.4). From the repository root, supply the local image named in the table above.

```sh
python3 -m research.x5_timing_check /path/to/oscode.bin
```

The script checks the image digest before loading the X5 / 949 coefficient initializer and isolated 16-bit arithmetic at `0x10A00–10C3A` and `0xAE9A–AEC0` in memory, with sensor operations and waits omitted. All 400 synthetic peak sequences across the four modes agreed with the replay on per-pass counts, final count, pass count, error and timing. These comparisons verify arithmetic for the checked build.

For example, a simulated peak of 60 times the count converges at N = 250 in mode 1. A peak of 30 times the count converges at N = 500. Both produce a peak of 15,000. To recover the actual result we would need the scanner's measured line response or recorded timing and mode. Even that result would leave the wavelength-dependent response, scanner optics and individual pixel variations unknown. The camera pipeline should keep this as a calibration model, separate from FlexColor's crop-based Auto Levels.
