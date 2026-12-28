# From X5 line samples to corrected RGB

**The Windows scanner software aligns three sensor rows and corrects each column and color separately before applying a square-root curve.** The lamp, filters, analogue response and the scanner's own calibration readings still matter. A camera image alone cannot recover this information. Treat the equations below as constraints on a simulation, with no camera-profile change implied.

This is a read-only trace of the Windows 4.8.9.1 installer DLL. Addresses are virtual addresses in the build identified in [the check output](x5_readout.json). The result covers a controller path through its output buffer. Its exact relationship to any particular archived 3F's main image still needs verification.

## What 949 and X5 share

- The scanner name comparisons at `7035E82F–7035E889` identify X5 as 15 and 949 as 12. At `70356088–703560DF`, both select the filenames `949Main.bit` and `949CCD.bit`. This establishes a common firmware selection path. Physical units can have different components, operating points and calibrations.
- In both cases the model table at `706DCAC0 + 88 × model` gives family 2. The field at `706DC4FC + 88 × model` copied to scanner offset `+4` is zero. Family 2 sets scanner field `+4AC` to 1 and nominal width `+6E8` to 7,992 at `703564EE–7035657E`. The calibration table uses an 8,016 stride before division by the capture factor at `7034CA67–7034CACD`.
- At `7034D761–7034D79B` and `70361160–7036118D`, the selected pitch constant is 0.0009, multiplied by resolution and divided by 2.54. Interpreting those units as centimeters and pixels/inch gives **9 µm**.
- The row lag at `703635A0–70363624` comes from entry 12 in the family sequence `1, 2, 3, 4, 6, 12` at `706DCA2E`, divided by the factor at `+48`. Flag `+211` can additionally rescale and round it. For full resolution without that rescaling, the three offsets are 0, 12 and 24 lines. The ring size is twice the lag plus one, or **25 rows**. The gathering loop at `7034F846–7034F8D7` takes its first, second and third components at respective offsets 24, 12 and 0 modulo 25 for this model state. The registration evidence is independent of the stride.

These measurements can narrow a CCD search to candidates with compatible geometry. They leave the chip identifier, precise active area and spectral response open.

## Dark, white and signal measurements

The Windows constructor at `704432F6–7044330D` calls `7044A5C0`, which installs the CScannerSCSIPC dispatch table at `7072BF6C`. Its row operation at slot `+40` is `7034F760`. The transfer routine fills `+25C` or a buffered equivalent. The row copy and slot `+C0` call at `7034FD3D–7034FD7C` feed the ring. That slot is `7044B8B0`, which **right-shifts each unsigned 16-bit transport word by two** for family 2. This establishes a 14-bit host sample range. It leaves the physical ADC and any earlier processing inside the scanner unresolved.

One calibration path at `70362464–703625B6` sums white rows with zero-based index greater than five, then divides each float sum by the included count. Its `WhiteLineCount` helper at `7035A830–7035A8B1` returns 50 for these models unless overridden. At `70362781–70362861`, only dark indices greater than five and less than the configured dark line count minus four are accumulated, and each sum undergoes integer division by the included count. The dark table is at `+3F4` and the white table at `+404`. The call at `703628B1` leads into the gain calculation. Other branches include reuse of earlier calibration data.

At `7035B3C0–7035B40C`, the frame record's byte `+34` sets scanner flag `+480`. For 949 and X5 in the traced gain calculation, the flag selects between two targets.

| Frame flag | Count target | White term entering gain calculation |
| --- | ---: | --- |
| 0 | 17,406 | White table minus dark table |
| 1 | 13,000 | Existing white table, with a separate calibration path |

The subtraction is at `70347F83–70347FC3`. Model and frame selection is at `70347FF1–70348057`. Target 17,406 exceeds the subsequent 14-bit ceiling. These are **normalization factors**, distinct from exposure-control thresholds. This trace has yet to establish the frame flag for a particular saved file.

For flag zero, the regular branch, and a finite non-overflowing product, the per-column and per-color arithmetic is as follows. The inputs are a transport word U, a dark reading D and an averaged white reading W at the matching calibration position.

```text
x = max(0, (U >> 2) - D)
w = W - D
g = 10000 if w < 1 else trunc(float32(17406 * 10000 / w))
corrected = min(16383, uint16(trunc(x * g / 10000) + pedestal))
```

The usual pedestal from `70347CF0–70347D03` is 35. `DarkAdjustmentGainFactor` can scale it at `70347F06–70347F52`. The gain builder is at `703480A9–703480EB`. Dark subtraction runs on incoming rows at `7034FE43–7034FE61` and `70348346–7034837E`. The gather and gain loop at `7034F977–7034FAD3` acts on the registered channels. There is no RGB mixing matrix in that loop. Dark adjustment for other modes, diagnostic skips and calibration reuse are outside this simplified equation.

## Where the square root goes

After white correction, `7034FAD9–7034FAEF` can invoke a defect-list operation. The normal replacement at `70351991–703519A5` averages same-color left and right neighbors. Further optional processing follows. The row code at `7034FBB3–7034FC69` contains a unit-scale copy and a separate callback for scaling. The controller at `702DA1DA–702DA212` and `702DD874–702DD8B2` calls the row operation, then slot `+90`, then copies that result to a queue at `702F3E80`. Thus any scaling inside the row operation precedes this LUT.

The initializer at `70347546–70347677` builds two 16,384-entry tables with truncation toward zero. `NoScannerGamma` can leave the first table absent. Slot `+90` at `703608D0` clamps to 16,383 and uses the first table in place if present. Slot `+94` at `70360920` uses the second. Their ideal mathematical forms are

```text
encode(i) = floor(16383 * (i / 16383)^0.5)
decode(i) = floor(16383 * (i / 16383)^2)
```

A separate loop at `702DB620–702DB66C` sends the encoded row to a word serializer at `70265350`, which selects byte order. This trace stops short of identifying the final 3F IFD0 writer. Earlier resampling alone cannot account for out-of-table codes after a terminal integer LUT. Of 16,384 possible input codes, the ideal square root yields 12,289 distinct outputs. The highest unreachable output is 8,080. Missing-code tests can refute direct storage of this table's output. They cannot independently identify a later operation, another build or a different capture mode.

## Reproduce

Run `python3 research/x5_readout.py --replay /path/to/FlexColor.dll` with `pefile` and `unicorn` installed. [The probe](x5_readout.py) reads the pinned file as data, checks dispatch addresses and constants, enumerates the ideal LUT and tests a synthetic column. With net white 12,000 and net signal 6,000 on flag zero it gives 8,738 before encoding and 11,964 afterward. Those are calculated examples. Actual camera and scanner readings require independent validation.

The optional `--replay` check executes five bounded arithmetic sections of the archived machine code in an isolated emulator. It compares the transport shift, simple dark subtraction, white subtraction, gain construction and registered-row multiplication to the model above. **All 18 synthetic component samples agreed**, including a below-dark input, fractional gain, clipping and the low-white fallback. The probe supplies aligned input arrays and explicit model state. It skips calibration selection, row timing, framing, interpolation, the power-library call and the final writer. No scanner, driver or running FlexColor process is involved.
