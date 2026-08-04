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
