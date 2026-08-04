# FlexColor 4.8.9.1 — unpacking the Flextight software

The running story, chronological. The sibling
[noritsu-tool](https://github.com/rohanpandula/noritsu-tool) log is
`../docs/JOURNEY.md` there; this is the second vendor in the same line of work:
same questions, different machine.

## Day 1 — "here's the software"

The ask was simple: someone pointed at
`https://cdn.hasselblad.com/archive/2017/10/fc4891win.zip` — the FlexColor
4.8.9.1 Windows installer from Hasselblad's archive CDN — and said "do
everything you can to extract the fun stuff."

FlexColor is the driver software for the Hasselblad/Imacon **Flextight** film
scanners (X1/X5, and the 343/848/949 sensors). These are the famous high-end
drumless scanners with a cherished look. If the Noritsu question was "what does
the LS-600's RD5X engine do to a negative?", the Flextight question is the same
for this machine.

## The installer kept being another installer

`fc4891win.zip` was a 32 MB zip with one file: `SetupFlexColor4891.exe`. That
turned out to be a **WinZip self-extractor** — `unzip` read it directly in one
step (83 embedded files, one EOCD). The payload was a bootstrap: a 23.7 MB
`fc/FlexColor_v4891_Installer.exe` plus VC++ redistributables.

The nested installer wasn't a zip. Signature scan found an **MSI database**
(CFB) and an **MSCF cabinet**. `msiextract` choked on the sliced MSI, so 7-Zip
Plus raw CAB extraction won: the `MSCF` header at `0x18b600` with
`cbCabinet=22090807` sliced out and `7zz x` unpacked **231 files, ~50 MB**.

## The fun stuff

Inside the cabinet:

- **`FlexColor.dll`** (10.5 MB) — the engine.
- **~100 per-film profiles** — Apple plist XML, one per film stock. Portra
  160 NC and VC, Portra 400 NC/VC, Gold, Royal Gold, Tri-X, Plus-X, T-Max,
  XP2, Superia family, NPS/NPH, Ilford Delta/FP4/HP5/PanF, Konica, Agfa,
  Mitsubishi, Polaroid… each a full `ImageSetting` dict.
- **Per-sensor LUTTable color profiles** — `LUTTable39MPC.xml` and friends:
  3×3 color matrices, white points, clip points, and four 18,690-float
  calibration LUTs.
- **ICC profiles** — Flextight / Hasselblad / Leica DMR.
- **Firmware + CCD calibration** — `ccd.BIT`, `main.BIT`, `MICROCOD.3XX`,
  `pgacode*.bin`, `fwcode.bin`.

## What the formats turned out to be

The film profiles are plain plists (`ImageSetting → ImageCorrection`). The
signature fields: `FilmType` (1 color / 2 B&W), `Mode`, `Gradations` (7 tone
curves, each a `Points` list of `(X, Y, DY)` on 0..255), `EndPoints`, a
36-value `ColorCorr`, ICC-profile refs, USM + gradation settings.

The LUTTable profiles are `ColorProfile` v2 plists: `mf`/`mfd`/`mt` 3×3 color
matrices, white points, clip points, and four 18,690-float LUTs per sensor.

And the profiles differ *meaningfully*: Portra 160 NC ships a real 4-point
S-curve; Tri-X, Superia and Gold default to linear. So these encode the actual
per-film character, not generic placeholders.

This gave a working tool: parse a film profile, apply its gradation curves to
a linear scan. The full engine math (how the matrices + LUTs are consumed,
the `.3fr` decode) is the next step, but the format — the part presets guess
at — is recovered and in the repo.

## Where this goes

Same trajectory as noritsu-tool: format recovered → engine decompiled → a
faithful renderer + calibration against real machine outputs. And — as with
Noritsu — a single real **negative → Flextight-output pair** would let us
calibrate the whole thing end-to-end and finally pin down the "Flextight look"
computably.
