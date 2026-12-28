# What changes during a fresh film scan?

**Use the same exposure model for positive and color-negative film on the same holder.** The Windows FlexColor 4.8.9.1 build can make a separate, shorter measurement for focus and film detection. In that pass it compensates for the shorter timing and corrects the dark and white response by sensor position and color. We found no extra red, green or blue shutter adjustment triggered by choosing color negative. Selection of film type changes the image corrections.

These results concern the X5 and 949 host software. The DLL matches the SHA-256 in [the readout check](x5_readout.py). All addresses and object offsets below are hexadecimal. Numerical examples use decimal counts. No running application, scanner, driver or firmware was operated.

## The early measurement

1. The Scan 3F preferences store `AutoLevels` at +4C3 and `FilmTypeOption` at +4C8. See 7051D2C0–D315 and 7051D562–D5AC. The film option table at 7024B29C, dispatched at 7024AF7D–AFB9, maps 0 to the incoming film classification, 1 to positive, 2 to color negative and 3 to monochrome negative. These option numbers differ from the image correction's `FilmType` values 0, 1 and 2.
2. For X5 and 949, the branch at 70249812–981B and 70249AB3–9B77 enables the measurement if **AutoFocus is on or film type is automatic**. The global preference +1DF4 defaults on at 703162CC and is read from the AutoFocus key at 70317B17–7B32. The callee at 7035CD56–CD90 checks family 2, excludes known reflective holders and checks the enable flag. Forcing positive and forcing negative pass the same Boolean here. Auto Levels is a separate choice.
3. At 7035CED9–CEF4 the analysis path checks whether calibration can be reused. Otherwise it calls 70362360. With a positive stored timing `T` at scanner offset +438, the host requests **A = min(T, 9000)** at 7035D119–D151. The same limit appears at 703647EF–64824. The first path requests the original T again at 7035D834–D843. These are host timing units. They do not establish a duration in seconds. A firmware limit or rounding can change the actual integration.
4. These paths supply the ratio `float32(T / A)` to the analysis object at 7035D3A3–D3F5 and 70364999–649EB. The dark table at +3F8 is a saved copy of the averaged +3F4 table, copied at 70362863–6287F or 7034BBAD–4BBC9. The gain table at +404 holds the results of 703480A9–480EB. When these tables are present, 70277DF0 sets flags +F9 and +F8 to 1 and 0, respectively. With the detector active, 70276DFC–6E17 then selects 70277EA0. The missing-table branch instead copies the row.
5. With `u` a delivered 14-bit site sample, `d` its dark reference, and `g` its floating point gain table entry, 70277EC5–7F37 computes the following for ordinary finite inputs.

```text
analysis = clamp(trunc((u - d) × trunc(g) × float32(T / A) / 10000), 0, 16383)
```

The calculation runs independently at matching positions in the RGB arrays. There is **no addition of 35** in this kernel. In the ordinary film case, `g` is approximately 17406 × 10000 divided by net white. The [regular readout](X5_READOUT.md) subsequently used for imaging has its own offset and possible square-root encoding. These paths cannot be interchanged.

For example, with net white 12,000 the gain is 14,505. At T = 12,000 an analysis request of 9,000 uses a multiplier near 1.33333. A net signal of 4,500 in that shorter pass yields 8,703. A net signal of 6,000 at full time also gives 8,703 before the ordinary readout offset, or 8,738 including it. Cancellation assumes proportional light and unsaturated measurements. It does not recover the actual calibration arrays. Subtracting 35 from every stored square-root code would also put the subtraction in the wrong space.

## When the film type matters

At 7035D478–D4CE the analysis rows go through 70276DD0 and then 702772E0. The classification call is at 70277396. With a valid result the routine records film type and obtains RGB extrema with the 0 and 1000 per mille arguments at 7035D4E3–D523. The general setup call at 70249E48 passes a 48-byte record to 7024AF20. A separate model 13 case at 70249CB7 also calls it. The film option sets the correction at +51C. If Auto Levels is enabled, 7024B0CB calls 702D87A0. This procedure reverses the extrema for a negative, transforms the endpoints and applies the percentage and cast controls. It writes master and RGB endpoints at 702D88FE–893A. See [the endpoint equations](AUTO_LEVELS.md). A later spatial measurement is possible at 70248CE9–8D6F. This early assignment alone cannot establish the final stored levels.

The actual scanner setup calls at 702DA041 and 702DD671 pass the controller's image description from +1C into slot +5C. That dispatch entry at 7072BFC8 points to 703574C0. The latter passes the description through 70357540–7545 to 70357665, which stores it at scanner +0C. The correction containing film type is a separate controller pointer at +18. The XML keys for AdaptiveLight and FilmType map to description +37 and correction +51C at 702E1ED5–1EE6 and 702D78FC–7908. The separate `CaptureShutter` application preference at +1E34 is serialized beside camera aperture and ISO at 7031732A–7367.

With positive Adaptive Light, [the host timing adjustment](FILM_EXPOSURE_PATH.md) is one scalar. A separate instruction at 70355CFC–5D0A appears to cap Adaptive Light at 50. It belongs to another layout. Family 2 at 70355709–574F selects length 68, then 70355B4D–5B52 bypasses that branch and 70355B58–5B90 handles one timing field. Applying that alternate cap to X5 or 949 would be unjustified. The measured calibration peak and retries are described in [the timing trace](X5_TIMING.md).

Two other genuine film-type decisions can be mistaken for exposure adjustments.

- **Dust removal.** At 702D9F69–9F7D and 702DC5A1–C5B2, a false `ApplyDust` skips the call to 702DDEC0. The field is mapped at 702D77B1–77C5. When enabled and eligible, 702DDF31–DFAB supplies film type and dust level to the processor. The row path at 7034FB26–FB8B can use this object after column gain and before scaling. Its effects on individual pixels are outside this check.
- **Sharpening.** With the controller field +68 equal to one and override words zero, 702DE476–E4AD selects 120 for color negatives and 200 otherwise. Both callers at 7036DFAB–E01A and 7051440C–447D pass the destination used for `USMAmount`, confirmed at 702D76FC–7710 and 7069F930–F93A. These numbers concern unsharp masking.

## Disabled and unsuccessful measurements

**A skipped measurement can yield full-range endpoints. A rejected measurement drops the position.** The distinction matters even when an operator has selected the film type. These cases apply to an ordinary nonreflective holder with the same active Scan 3F preferences at 70249856 and 7024AF5B.

| Film type choice | AutoFocus | Measurement result | Provisional endpoints with Auto Levels on |
| --- | --- | --- | --- |
| Automatic | Either | Valid | Use the measured extrema and the classification. |
| Forced | On | Valid | Use the measured extrema and the forced type, even when the vote disagrees. |
| Forced | Off | Disabled | Use RGB triples of zeros and 16,383s for each enumerated holder position. |
| Automatic or forced | Any setting that runs analysis | Invalid | Omit that position. No provisional endpoints are assigned for it. |

Turning off Auto Levels skips the provisional endpoint assignment at 7024B0AE–B0CB regardless of whether the position has real or default extrema. It does not by itself disable the early measurement. Under ordinary zero percentage controls, full-range extrema produce a 0–16,383 span for both positive and negative. These initial values may be superseded later.

- **Disabled.** The call at 7035D88F goes to 7035DE20. The initializer at 70346E70 sets a default film field of zero and the two RGB triples at offsets +24 and +2A of the 48-byte record. At 7035DEAE–DED4 all three pairs are explicitly reset to 0 and 16,383. The holder enumeration at 7035DF21–DF3B and 7035E085–E0A9 appends a record and increments the count per position. Here the forced film option replaces the default type. No detector evidence is implied.
- **Invalid.** A valid positive classification has type zero and can still yield measured extrema. Validity uses a separate flag at detector +5. The angle and coverage checks at 70277953–796B and 70277B52–7BA8 govern that flag. When it is clear, 7035D4D9 jumps to 7035D66A. This skips classification transfer, extrema extraction, append and count increment at 7035D65E–D663. It continues with any remaining positions. Forcing film type comes later and cannot revive a dropped position.
- **No output or interrupted.** At 7035D807–D812 the procedure returns the count of appended records. A nonzero status at 70249B82–9B84 or 70249BFD–9BFF, or a zero count at 70249C05–9C0A, bypasses the per-position setup loop and reaches cleanup at 7024A38C. The code does not synthesize full-range extrema in response to such a failure. This describes the traced call only. No conclusion about an operator retry or a different scanning mode follows.

## Factory setup comparison

The 114 installer XML files containing both image records have identical AdaptiveLight 0, Exposure 12, Aperture 9, ISO 50, CaptureType 0 and AutoFocus true. All have ApplyDust false, EnhancedShadow false and USMColFactor [100, 100, 100]. Among all 101 positive and color-negative setups, only crop and resolution vary in the 19-field image description. The single 480 ppi exception is Kodak Royal Gold 400. The rest specify 300 ppi. Saved setup fields cannot show an actual scan's integration.

| Standard preset | FilmType | Gray, master then RGB | Saved shadow RGB | Saved highlight RGB | USMAmount |
| --- | ---: | --- | --- | --- | ---: |
| RGB | 0 | 128, 128, 128, 128 | 960, 960, 960 | 14400, 14400, 14400 | 250 |
| Negative RGB | 1 | 128, 94, 92, 90 | 448, 4352, 8832 | 11072, 14336, 15232 | −60 |

These two standard descriptions agree in every field. Both use Gamma 2. Auto can replace the saved endpoints. Those endpoint differences cannot be used as analog RGB exposure multipliers.

## Recheck using the local archive

The following probe uses the same dependencies and pinned DLL as [the existing arithmetic tests](x5_readout.py). It checks two capped timing selections, both ratio handoffs and the calibrated analysis arithmetic against 12 synthetic component readings at each of five timings. All **120 component comparisons** passed. It deliberately stops before each device call. This tests numerical behavior only. The final checks also exercise both models’ gate and type choices, initialize fallback extrema and test the invalid-result jump. The remaining control flow was read separately.

```sh
python3 - "$FLEXCOLOR_RE" <<'PY'
import hashlib
import plistlib
import struct
import sys
from collections import Counter
from pathlib import Path

import pefile
import unicorn as uc
from unicorn import x86_const as reg
from research.x5_readout import SHA256

root = Path(sys.argv[1])
records = {}
for path in root.glob("*.xml*"):
    try:
        doc = plistlib.loads(path.read_bytes())["ImageSetting"]
        records[path.name] = doc["ImageDescription"], doc["ImageCorrection"]
    except (KeyError, plistlib.InvalidFileException):
        continue
assert Counter(c["FilmType"] for d, c in records.values()) == {0: 11, 1: 90, 2: 13}
assert records["RGB_standard.xml"][0] == records["Negative_RGB_standard.xml"][0]
common = {tuple(d[k] for k in ("AdaptiveLight", "Exposure", "Aperture", "ISO",
                                "CaptureType", "AutoFocus")) for d, c in records.values()}
assert common == {(0, 12, 9, 50, 0, True)}
assert all(not c["ApplyDust"] and not c["EnhancedShadow"] for d, c in records.values())
blob = (root / "FlexColor.dll").read_bytes()
assert hashlib.sha256(blob).hexdigest() == SHA256
dll = pefile.PE(data=blob, fast_load=True)
data = dll.get_memory_mapped_image()
base = dll.OPTIONAL_HEADER.ImageBase
obj, det, stack, row, darks, gains, out = range(0x20000, 0x27000, 0x1000)
vm = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
vm.mem_map(obj, 0x7000)
vm.mem_map(base, (len(data) + 4095) & ~4095, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
vm.mem_write(base, data)

def run(start, end, **registers):
    for name, value in registers.items():
        vm.reg_write(getattr(reg, "UC_X86_REG_" + name), value)
    vm.emu_start(start, end, count=10000)
    assert vm.reg_read(reg.UC_X86_REG_EIP) == end

def put(addr, *values, fmt="I"):
    vm.mem_write(addr, struct.pack("<" + str(len(values)) + fmt, *values))

dark = [100, 90, 110] * 4
signal = [0, -10, 1, 3000, 4000, 5000, 6000, 4000, 2000, 11000, 11000, 11200]
gain = [14505., 13983.75, 16666.625] * 4
put(obj + 0x3f8, darks)
put(obj + 0x404, gains)
put(obj + 0x220, det)
put(obj + 0x48, 4, fmt="H")
put(det + 0xc0, out, 4)
put(darks, *dark)
put(gains, *gain, fmt="f")
put(row, *(v + d for v, d in zip(signal, dark)), fmt="H")
n = 0
for t in [4926, 9000, 9001, 12000, 18000]:
    for a, b, c, d in [(0x7035D119, 0x7035D151, 0x7035D3A3, 0x7035D3FA),
                       (0x703647EF, 0x70364824, 0x70364999, 0x703649F0)]:
        put(obj + 0x438, t)
        run(a, b, ESP=stack, EBP=obj)
        request = vm.reg_read(reg.UC_X86_REG_ECX)
        assert request == min(t, 9000)
        run(c, d, ESP=stack, EBP=obj)
        scale, = struct.unpack("<f", vm.mem_read(det + 0xd8, 4))
        assert scale == struct.unpack("<f", struct.pack("<f", t / request))[0]
        put(stack + 4, row)
        run(0x70277EA0, 0x70277F56, EDI=det, ESP=stack)
        actual = struct.unpack("<12H", vm.mem_read(out, 24))
        assert actual == tuple(max(0, min(16383, int(s * int(g) * scale / 10000)))
                               for s, g in zip(signal, gain))
        n += len(actual)
print(len(records), "setups and", n, "component values checked")

# Supply model-family and AutoFocus flags without calling an external device.
for model in (12, 15):
    for autofocus in (0, 1):
        for option in (0, 1, 2, 3):
            put(obj + 0x4c8, option)
            put(stack + 0x60, model)
            put(stack + 0x37, 1, fmt="B")
            run(0x70249ab3, 0x70249acc, ESP=stack, EDI=obj)
            run(0x70249ad7, 0x70249af8, EAX=autofocus, ECX=model)
            run(0x70249b35, 0x70249b50)
            assert vm.reg_read(reg.UC_X86_REG_ECX) & 255 == (autofocus or option == 0)
            for voted in (0, 1):
                put(stack + 0x80, voted, fmt='H')
                run(0x7024af7d, 0x7024afb9, ESP=stack, EDI=obj, ECX=1)
                assert vm.reg_read(reg.UC_X86_REG_ESI) == (voted, 0, 1, 2)[option]
put(stack+0x68,*([12345]*6),fmt='H')
run(0x7035deae,0x7035ded6,ESP=stack)
assert struct.unpack("<6H",vm.mem_read(stack+0x68,12))==(0,0,0,16383,16383,16383)
put(obj + 0x220, det)
put(det + 5, 0, fmt="B")
run(0x7035d4d3,0x7035d66a,EBP=obj)
print("gating and fixed extrema pass")
PY
```
