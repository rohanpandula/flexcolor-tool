# FlexColor format notes (recovered from FlexColor 4.8.9.1)

Extracted from the public installer `fc4891win.zip`
(`https://cdn.hasselblad.com/archive/2017/10/fc4891win.zip`).

## 1. Installer chain

```
fc4891win.zip
└─ SetupFlexColor4891.exe            (WinZip SFX; unzip reads it directly)
   └─ fc/FlexColor_v4891_Installer.exe  (packed installer)
      ├─ CFB / MSI database (Windows Installer)
      └─ MSCF cabinet (0x18b600, ~22 MB; cbCabinet 22090807)
         └─ 231 files, ~50 MB
```

Use: `7zz x` recursively, or extract the MSCF cabinet by offset and
`7zz x fc.cab`.

## 2. Key artifacts (231 files)

**Engine / app**
- `FlexColor.dll` — 10.5 MB, x86, CxImage-based. OLE exports:
  `RunFlexcolorDLL`, `OLEInitialiseFlexcolorDLL`, `SetVMBaseAddress`,
  `SetCmdLineArg` @ ~0xA47C0-0xA4AE0. Embedded string symbols reveal the
  pipeline: `CGradElement`, `CGradation`, `CGradientInterpolate(Optimized/SSE2)`,
  `CContrastBrightnessCurve`, `CGammaNegCurve`, `CFilmCurve`, `CAggregateCurve`,
  `CHistogram`, `CCameraCalibration`, `CCaptureFetcher3fr`,
  `CCCDCalibrationDialog`, `CHWInterfaceSCSIScanPC`, `CDeviceColorProfileCache`,
  SGILog / LogLuv TIFF paths (the `.3fr` codec), `.3FRu`/`%s%08d.3fr` naming.
- `FlexColor.exe`, `FlexColorLang.dll` (x6 locales), shell/thumb handlers.

**Per-film profiles (~100)** — Apple plist XML, `ImageSetting` dict. Distinct
films include Kodak Portra 160 NC/VC, 400 NC/VC, Gold 100/200, Royal Gold,
Tri-X, Plus-X, T-Max, Ektachrome-class `T_400_CN`; Fuji Superia/NPS/NPH/NHG/
Super G/HQ/HG; Ilford (Delta/FP4/HP5/XP2/PanF); Konica; Agfa; Mitsubishi;
Polaroid. Also B/W and CMYK presets.

**Per-sensor color profiles** — `LUTTable22MPC/31MP/31MPC/39MP/39MPC/Ixpress/
leica.xml`, `Flextight_*.icc`, `Hasselblad_*.icc`, `Leica_DMR.icc`.

**Firmware / CCD** — `ccd.BIT`, `main.BIT`, `bank.bit`, `p3ccd.bit`,
`MICROCOD.3XX`, `pgacode*.bin`, `fwcode.bin`, `oscode.bin`.

## 3. Film profile format (plist)

`ImageSetting.ImageCorrection` fields:

```
ApplyCC, ApplyCurves, ApplyDust, ApplyHistogram, ApplySliders, ApplyUSM : bool
AutoHighlight, AutoShadow, Brightness, Contrast, Lightness, Saturation   : int
FilmType  : int   (1 = color, 2 = B&W)
Mode      : int   (0 / 2)
Gamma     : real  (e.g. 2.0)
Convert   : bool
EndPoints : list[2]  (black/white clip)
Gradations: list[7]  (tone curves)
   [i].Points = list[{X, Y, DY}]  (0..255 coords; DY = slope flag)
ColorCorr : list[36]
DotColor  : list[14]
Gray      : list[4]; Highlight/Shadow: list[4]
USA fields: USMAmount, USMRadius, USMDarkLimit, USMNoiseLimit, USMColFactor[3]
ICC refs  : InputProfile, RGBProfile, CMYKProfile, GrayProfile (embedded dicts)
```

Verified per-film distinctions (examples, from `flexcolor profiles --expand`):
`Kodak_Portra_160_NC`: FilmType 1, Mode 0, Gamma 2.0, 4-point S-curve g0
[(0,0),(100,45),(197,190),(255,255)].
`Kodak_Tri_X_400`: FilmType 2, Mode 2, linear default.
`Ilford_HP5_Plus_400`: FilmType 2, 4-point curve.
`Fuji_Superia_400`, `Kodak_Gold_200`: FilmType 1, linear default.

## 4. LUTTable color profile format (plist, ColorProfile v2)

```
tf, tt        : int  (temps)
vf, vt        : list[3] (white points)
mf, mfd, mt   : list[9] (3x3 color matrices, row-major)
CbS, CbE      : int  (Cb clip start/end)
CrS, CrE      : int  (Cr clip start/end)
DivFactor     : int
LUTTableFlashStd / LUTTableTSStd /
LUTTableFlashRepro / LUTTableTSRepro : list[18690] float (calibration LUTs)
```

Example (`LUTTable39MPC.xml`): `mf` `[-0.3385,-1.5495,-2.1836, -1.4931,
-0.0293,-2.4777, -1.8723,-3.0483, 0.5704]`, `CbS=-20 CbE=84 CrS=-32 CrE=56
DivFactor=32`, LUTs spanning ≈[-25,+56] with 18,690 entries.

## 6. 3F / FFF / 3FR raw decode (LogLuv32)

## 5. Engine internals (FlexColor.dll)

- OLE COM entry: `RunFlexcolorDLL` (the workhorse), plus init/uninit and a
  `SetVMBaseAddress` for the scanner VM.
- Image layer is CxImage (GIF/TIF) plus a LogLuv/SGILog TIFF codec = the
  `.3fr` raw reader (`CCaptureFetcher3fr`).
- Film pipeline classes: gradation/curve/histogram modules; calibration
  dialogs confirm the workflow is camera-back calibration → film curves →
  gradation.

Next RE step: decompile `RunFlexcolorDLL`, `CGradation`,
`CGradientInterpolate*` to recover the exact curve/grad application math, and
map how the 3×3 matrices + 18,690-point LUTs are consumed to reproduce the
sensor line-up and film grade faithfully.

## 6. 3F / FFF / 3FR raw decode (LogLuv32)

The scanner raw files (`.3fr`, `.fff`) are TIFF-family containers whose pixels
are **not** linear RGB: they are **LogLuv32** (SGI LogLuv, Greg Ward) — 32 bits
of log luminance + CIE u',v' chroma, run-length compressed per byte-plane
(Thunder-style). This is why generic negative-inversion tools (NLP et al.) that
assume linear/sRGB RGB fail on them — worst on the red channel, where the
per-channel sensor black/gain is biggest (weak red CCD response) and the C-41
cyan record is the shallowest-density (least bit-range) layer.

`flexcolor/threef.py` implements the decode (constants mirror libtiff
`tif_luv.c`: `UVSCALE=410`, `L=2^((Le+.5)/256 - 64)`, Rec.709 XYZ→linear-RGB
matrix), with a minimal TIFF IFD reader that searches for the TIFF magic past
any prepended Flextight header.

```
python -m flexcolor decode scan.3fr -o neg_linear.tif --info
python -m flexcolor decode scan.3fr -o neg_linear.tif        # 16-bit linear
python -m flexcolor decode scan.3fr -o prep.tif --gamma 2.2  # known-gamma prep
```

Pipeline: TIFF strip -> (LogLuv32 Thunder RLE | LogLuv24 uncompressed) ->
LogLuv -> XYZ -> linear sRGB -> per-channel black/white normalize
(rebate->1, Dmax->0, default percentiles counter the red gain/black-floor) ->
known-gamma 16-bit TIFF (or 8-bit PNG).

Both encodings are supported:
- **LogLuv32** (`COMPRESSION_SGILOG` 34676): 32-bit pixels, per-byte-plane
  Thunder RLE; `L=2^((Le+.5)/256-64)`, u/v scaled by `UVSCALE=410`.
- **LogLuv24** (`COMPRESSION_SGILOG24` 34677): **uncompressed** 3 bytes/pixel;
  10-bit `L=2^((Le+.5)/64-12)` + 14-bit index into libtiff's `uvcode.h` uv_row
  table (163 rows, `UV_SQSIZ=0.0035`, `UV_VSTART=0.01694`).

Status: internally validated (LogLuv32/24, RLE, TIFF round-trips in
`test_threef.py`). Not yet verified against a real scanner sample — the offset
past any prepended Flextight header and the exact per-channel red behavior need
one real `.3fr`/`.fff` to lock down.

## 7. ICC profiles (Day 5 — parsed by `flexcolor/icc.py`)

15 unique ICCs ship with the installer (`_1` suffixed files are CAB
duplicates). Three families:

| family | files | class | what it is |
| --- | --- | --- | --- |
| sensor input | `Flextight_2848(_ref/_v2)`, `343_v2`, `X1_848_646`, `X5_949`, `Flextight_Input` | input, RGB→Lab | the per-sensor "Flextight look": 3×3 colorants + 515-pt TRC tables + 17³ (or 32³/33³) `lut16` A2B0/1/2 dev-transforms into Lab PCS |
| print/proof | `Hasselblad_{250,280,330,350}{GCR,Skel}_*.icc` | **output**, CMYK→Lab | not devicelinks: classic press profiles. Name decodes as total-area-coverage % / GCR % / black-start (e.g. 250GCR 40K90 = 250% TAC, 40% GCR, K starts at 90%); "Skel" = skeleton black |
| working spaces | `Hasselblad_RGB` (wide-gamut, γ2.2, D50), `Hasselblad_Gray` (γ2.2), `Leica_DMR` | input/display | Hasselblad RGB's red primary (0.649, 0.299, 0.005) is wider than Adobe RGB |

`Flextight_Input` is the odd one: plain γ=1.797 TRCs (≈ 1.8) — the rest carry
measured 515-point sensor curves (real S-shapes, not gammas). All are ICC v2.
The sensor media-white (0.7625, 0.7883, 0.6519) is the scanner illumination,
not D50/D65.

```
python -m flexcolor icc Flextight_X5_949.icc --trc redTRC
```

## 8. Photoshop plugin (Imacon_3f.8bi / Imacon_3fX64.8bi — Day 5)

"Imacon 3f file format module" **v1.3, Hasselblad A/S 2010** (Adobe SDK
sample lineage, VC90/VS2008 CRT). Exports `PluginMain`/`GenericProc` —
standard PICA format-module selector dispatch. Findings:

- Embeds **vendored libtiff (3.6/3.7-era)** including the full SGILog codec
  (`LogLuvDecode24/32`, `TIFFInitSGILog`, the 2004-era "LZW … Unisys patent"
  string). Its decode is the same `tif_luv.c` algorithm `threef.py`
  implements — the plugin is an independent confirmation of our decoder.
- **No gamma constants anywhere** (no 2.2/1.8/0.4545/1.797 doubles in either
  binary; the only math constant is LogLuv's `UVSCALE=410`). No ICM/cms
  imports. ⇒ the plugin applies **no tone or color transform of its own** —
  whatever ColorPerfect measured as "gamma-encoded on import" comes from
  libtiff's LogLuv→RGB semantics and/or the host, not a hidden plugin curve.
- No `tif_getimage` (RGBA-interface) strings ⇒ reads strips/scanlines
  directly and hands raw data to the host.
- Save path refuses format conversion and errors on depth/proportion
  changes ("The Hasselblad 3f plugin doesn't support file format conversion.").

## 9. Device stack (Day 5)

```
FlexColor.dll  (CHWInterfaceSCSIPC / CHWInterfaceSCSIScanPC, CStillImageManager)
  → HasDeviceLink64.dll   SCSIScanClient — CDB builder, SCSIScanServer via
                          DeviceIoControl ("SCSICommandSend")
    → scsiscan.sys        Windows in-box STI SCSI scanner driver (INF: STI.SCSISection)
      → SCSI bus or SBP-2 FireWire (all models also appear as SCSI\ devices)
        → scanner (SCSI scanner command set)
```

- INFs enumerate the whole fleet: Flextight I/II/III/848/949/646/343/2848/
  X1/X5/RF, Progression + III, FlexTight DTP, SCSI/A3 loaders, iXpress backs,
  H-cameras, Leica DMR — FireWire IDs `SBP2\Imacon__…&CMDSETID104D8`.
- FlexColor demands **its own modified scsiscan.sys** ("requires a newer
  version of the scsiscan.sys driver… found in the INF subdirectory") —
  that .sys is NOT among the 231 extracted files; it lives in the inner
  `FlexColor_v4891_Installer.exe` bootstrapper (unexplored) or installs from
  the original media. Loose end.
- `HasDeviceLinkMFC64.exe` is a small test harness for the link.
- PDB paths leak the build tree: `E:\FlexColor488\FLEXCOLOR\NextGenWin\bin\…`.
- Hidden developer sheet in `DebugDlg.dll` (`ShowDebugPropertySheet`): pages
  Calib / Color / ID / **LCAC** (lateral chromatic-aberration correction),
  gated by a "DebugCommandoKey" screen-position combo.
- ASPI path exists too (`SRB_Status` strings) for legacy 9x/SCSI hosts.

## 10. Firmware / FPGA map (Day 5)

| file | size | what it is |
| --- | --- | --- |
| `osloader.bin` | 8 KB | x86 **16-bit real-mode** boot loader (SS:SP=49:400, `rep movsw` self-copy) |
| `oscode.bin` | 128 KB | x86 scanner OS, same family |
| `fwcode.bin` | 389 KB | `"Stamp,Mon Jun 24 2002,6103"` 64-B header + x86 real-mode (port 0x92 A20, **Cyrix config ports 0x22/0x23**) ⇒ Cyrix/MediaGX-Geode-class x86 SoC |
| `CC325011/12.bin` | 228 KB | x86 OS images (same Cyrix ports), "CC" 325-generation (343-era) |
| `OSCodeCC.bin`, `OSCodeCCIxzeed.bin` | 457/449 KB | **ARM** (vector table `b 0x40`, `ldr pc,[pc,#0x18]`) — newest generation; "Ixzeed" variant |
| `ccd.BIT`, `main.BIT`, `bank.bit`, `link.bit`, `p3ccd.bit`, `p3main.bit` | 70–235 KB | **Xilinx bitstreams, current gen**: 2-B length prefix + `0FF0…` preamble + `aa995566` sync (Spartan-II era; `link.bit` = 2s50fg256, 2004). Per-function: CCD front-end / main logic / bank / interface link; `p3*` = Flextight III |
| `pgacode.bin`, `CC324003.pga` | 51 KB | legacy FPGA images, `"ZuluFpga"` magic |
| `pgacode3020.bin`, `pgacode4040.bin` | 51 KB | legacy FPGA images, `"Stamp,<date>"` headers — Xilinx **XC3020 / XC4040**, the 1990s original generation |
| `MICROCOD.3XX`, `Microcod.a3`, `microcod.dtp` | 64 KB | per-variant microcode (3XX-series / A3=Progression / DTP), zero-padded, `ff×8`-style payload |
| `Chinese_1/2/3.bin` | 17–20 KB | `"AuxFont1/2/3"` — UI glyph fonts, not firmware |

Two scanner-CPU dynasties (x86 SoC → ARM) and two FPGA dynasties
(XC3020/4040 → Spartan-II) — one installer covering every scanner generation
from ~1996 to 2010.
