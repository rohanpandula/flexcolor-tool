# What sets exposure for X5 and 949 film scans?

**Use 17,406 for film in the regular host gain calculation.** The film holder selects that branch. The scanner measures its illumination and can reuse calibration. In the acquisition paths traced here, neither film stock nor a histogram of the photographed scene selects a target. Saved `Exposure=12` supplies no measured integration time. The negative conversion and automatic tone decisions are separate stages.

The evidence covers the Windows FlexColor 4.8.9.1 build identified below. Addresses and field offsets are hexadecimal. Table row numbers start at zero. A saved setting may have been edited after capture. The trace does not show which calibration was active for any historical scan.

## The frame selects the white target

The [X1/X5 manual, p. 11](https://cdn.hasselblad.com/a99c4b40-9059-4122-afd2-04e004395e55_x1-x5-scanner-manual-v1.5_eng.pdf#page=11) and [949 manual, p. 20](https://cdn.hasselblad.com/manuals/scanners/949_Manual.pdf#page=20) describe automatic white calibration for transparencies and a separate calibration target for reflective originals. The DLL gives a concrete selector.

1. At `7035B3CD–B406`, frame −1 means the current image description's frame at `+1C`. The lookup via `7028EB10` yields a holder record. Its byte `+34` becomes scanner flag `+480`. A failed lookup leaves the flag zero.
2. The built-in frame table begins at `709842B8`, stride 60 bytes. The terminal row participates before the stop test at `7028E911–E91D`. Construction at `7028E828–E8B0` and `7028CE40–CF5F` copies row ID `+4` to record `+8`, flag `+10` to `+34`, model mask `+30` to `+2C` and a separate menu mask `+32` to `+30`. The one-based name index from row `+3A` is passed to the string lookup at `7028CEF2–CF07`. The table below uses the English `Messages.FrameNames` list in `messages.xml_3`. The model filter uses `7028D410` and `70366A20–6A28`. Of 65 rows, 35 match each model's mask. Additional filters can affect menu visibility.
3. Only frames 4 and 5 have flag one among those matches. Their dimensions, the absence of these matches for X1, and the two stored white tables used by this branch identify the reflective holders. At `70359B79` this branch goes to `70359EA8`. The call at `7035A22D` to `7034F390` loads calibration tables, with selection at `7034CA30`. Custom records can inherit the parent flag at `7028E535–E555`. A custom number alone cannot identify the parent.

| Factory row | Frame | Model mask | Flag | Target for 949 and X5 |
| ---: | ---: | --- | ---: | ---: |
| 17 | 59, 24x36x4 HiRes in the 949 fixture | `4810` | 0 | 17,406 |
| 29 | 1, 60x60 in the negative presets | `6FFF` | 0 | 17,406 |
| 51 | 5, 4″×6″ Reflective | `4A1F` | 1 | 13,000 |
| 52 | 4, A4 | `4A1F` | 1 | 13,000 |

Both models are family 2 with scanner field `+4` zero. At `70347F83–7FC3` the film branch subtracts each dark reading from the corresponding white reading. At `70347FF1–8057` it retains 17,406. The reflective branch selects 13,000. Thus the usual film gain is proportional to `17406 / (white − dark)` **per sensor position and color**. See [readout arithmetic](X5_READOUT.md) for integer scaling, fallback and clipping. Normalizing each photo to its brightest pixel would change this behavior.

## Fresh and reused calibration

- `703575B0` checks reuse through `703632E0` before taking the fresh path at `703575F3` to `70358080`. The family 2 cache tests at `703632E0–633BF` include an optical resolution of at least 3,000 dpi. They compare model, mode, optical resolution and Adaptive Light against saved fields `+444`, `+440`, `+448` and `+43C`. The test also requires `+6E0` and `+212` clear, validity `+45C` set and nonzero timing `+438`. See `70347E30–7EF7` for saved state. The resolution field `+20C` is calculated using width and sensor columns at `7035B6B0–B743`. The preset's output resolution alone cannot establish cache eligibility. If otherwise eligible, a timing mismatch prompts restoration of the saved timing and shutter at `70363390–33BA`.
- The `ReuseOfWhite` preference affects multiple decisions. An explicit 1 forces the cache check to return false at `703633BF–63405`. An explicit 0 takes a separate branch at `70359A5A–9A69` and skips gain rebuilding at `70347F73–7F7D`. The ordinary path assumes the preference is absent.
- On the fresh film path, `703582D7–8346` starts at shutter zero and calls `70367C90`. The enabled firmware loop aims for a **15,000 peak** on calibration lines. The host can retry with shutter steps of five. See [timing](X5_TIMING.md) for operating limits and mode dependence. This peak controls integration. The later 17,406 gain target operates on the acquired values.
- For these models `7034CFA0` returns false at the `703583F2` call. The path via `70358605` to `703599C0` requests **50 white lines** by default through `7035A830`. The alternate statistic at `70359B8C–9BA1` requires scanner field `+4` equal to 2. The ordinary loop at `70359C64–9D5E` and `7035A099–A1DE` skips indices 0–5 and averages the remaining **44** lines by position.
- The initial 60 at `70347404` is superseded at `7034A8B3–A8C5`. The Windows dispatch slot `7072BF6C + 78` points to `70350000`, true for family 2, giving **180 dark lines**. `70358727` calls `7034B4A0`. Indices greater than 5 and below count minus 4 leave **170 eligible**, subject to additional rejection. Integer means use the included count at `7034B9FC–BA5E` and `7034BB62–BB7E`. Positive `WhiteLineCount` and `DarkLineCount` preferences can override defaults, via `7035A830` and `7034BDF0`.
- Positive Adaptive Light temporarily adjusts timing during dark acquisition at `7034B5D5–B617`, restores it at `7034BC0D–BC1F` and reapplies it at `70358769–87B8` before the gain call at `703587CD`. The requested timing is `floor(T × (100 + AdaptiveLight) / 100)` for measured timing T. Zero skips the adjustment. The [scanner manual, p. 40](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=40) describes its use for dark originals. An operator can therefore respond to a dark frame.

## Why the saved Exposure field cannot reconstruct timing

The [FlexColor scanner manual, p. 19](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=19) excludes Flextight scanners from the Exposure Window. The shared image description constructor `702E1080–10EF` supplies Exposure 12, Aperture 9, ISO 50 and AdaptiveLight 0. Serialization at `702E1F80–1F90` and `702E20E7–20F0` confirms the Exposure slot `+2C`. The camera controls at `7015D75E–D77C`, `7015DD5B–DD9B` and `7015F523–F537` use a discrete code table at `706E29B0`. Code 12 occupies zero-based indices 11 and 33 in the two lists. In `FlexColorLang.dll` (SHA-256 `86dfe49f9c63981d235c83cd0c395d8c632ebf38e010d32a46d0feb695ab8b67`), parallel English resource ranges `1B58–1B67` and `1B69–1B96` both have “1/60” there. This is consistent with a camera menu code. Inferring a scanner shutter speed from that label would be unwarranted.

All 90 archived XML presets with `FilmType=1` have these four defaults and frame 1. The same four settings occur in all 39 stored image descriptions across `color_positive.fff` (13), `color_negative.fff` (4), `black&white.fff` (21) and `genuine-base-mode0.fff` (1), even though frame numbers vary. These are settings records across four files. Recovering a particular scan's physical integration, dark and white arrays or spectral response from them remains unresolved.

## Offline table check

Run this from a Python environment with `pefile` and substitute the paths to the archived DLL and English message file. It checks the frame masks, selectors and numeric constants without loading the DLL as executable code. The control flow above was traced separately.

```sh
python3 - /path/to/FlexColor.dll /path/to/messages.xml_3 <<'PY'
from hashlib import sha256
from pathlib import Path
from plistlib import loads
from struct import unpack_from
import sys

import pefile

blob = Path(sys.argv[1]).read_bytes()
assert sha256(blob).hexdigest() == "429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4"
pe = pefile.PE(data=blob, fast_load=True)
data = pe.get_memory_mapped_image()
base = pe.OPTIONAL_HEADER.ImageBase


def read(fmt, address):
    return unpack_from("<" + fmt, data, address - base)


xml = Path(sys.argv[2]).read_bytes()
assert sha256(xml).hexdigest() == "a5066dc6f2b6dc66ede2399f92fdee778918156d5a5ff450d358de74d510b6db"
labels = loads(xml)["Messages"]["FrameNames"]
names = {}
rows = []
for i in range(65):
    end, frame, flag, mask, name = read("II8xB31xH8xH", 0x709842B8 + 60 * i)
    if i in (17, 29, 51, 52):
        names[frame] = labels[name - 1]
    assert bool(end) == (i == 64)
    rows.append((frame, flag, mask))
assert names == {59: "24x36x4 HiRes", 1: "60x60", 5: '4"x6" Reflective', 4: "A4"}
assert read("16h", 0x706E29B0).index(12) == 11
assert read("46h", 0x706E2A0C).index(12) == 33
assert read("f", 0x707343BC) == (3000.0,)
assert read("f4xf", 0x70735270) == (13000.0, 17406.0)
for model, expected in [(12, 0x0800), (15, 0x4000)]:
    (bit,) = read("I", 0x706DC4A8 + 88 * model)
    assert bit == expected
    assert read("I", 0x706DCAC0 + 88 * model) == (2,)
    assert read("I", 0x706DC4FC + 88 * model) == (0,)
    matches = [(frame, flag) for frame, flag, mask in rows if mask & bit]
    assert len(matches) == 35
    assert sorted(frame for frame, flag in matches if flag) == [4, 5]
    assert (1, 0) in matches and (59, 0) in matches
    print(model, len(matches), "matching rows, reflective IDs 4 and 5")
PY
```
