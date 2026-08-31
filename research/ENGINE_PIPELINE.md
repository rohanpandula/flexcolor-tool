# FlexColor Engine Pipeline Composition

## Overview

FlexColor.dll (10.5 MB, Windows x86 OLE server) implements the complete scan-to-output
rendering pipeline. This document reconstructs the pipeline from the RTTI class
hierarchy, string references, and Ghidra decompilation of the curve/gamma builders.

The pipeline transforms raw CCD line data into a final display/print image through
these stages:

```
Scanner CCD → Raw 3F Capture → Pixel/Line Correction → Color Correction
  → Gradation Curves → Negative Gamma → ICC Color Transform → Sharpen/Filter
  → Output (8/16-bit TIFF/sRGB/CMYK)
```

## Stage 1: Raw Capture (3F/FFF Format)

### Capture Flow Classes
```
CCaptureFlow (abstract)
└── CCaptureFlowPC              — Windows implementation
CCaptureFetcher (abstract)
├── CCaptureFetcher3fr          — 3F raw file fetcher
├── CFileFetcher                — generic file fetcher
├── CLosslessReaderFetcher      — lossless (compressed) reader
├── CTaskCaptureFetcher         — task-queued capture
└── CFlexColorDirFetcher        — FlexColor directory watcher
CActiveCapture (abstract)
└── CActiveCapturePC
```

### 3F Raw Format
The scanner outputs raw frames in Hasselblad's proprietary 3F format:
- File extension: `.3fr` (scan) or `.fff` (flexible format)
- Internal: TIFF container with **SGILog codec** (LogLuv32 / LogLuv24)
- Compression: PackBits-style RLE or uncompressed 16-bit RGB
- Vendored libtiff in the Photoshop plugin handles decoding

### TIFF/SGILog Decode Strings
```
%s: No space for LogLuv state block
%s: No space for SGILog translation buffer
%s: Out of memory (TIFF structure)
%s: Uncompressed data (not supported) at scanline %d
%s: Bad code word at scanline %d
%s: Decoding error at scanline %d, %s
%s: Premature EOF at scanline %d
```

The decoder validates strip boundaries:
```
%ld: Strip out of range, max %ld
%lu: Invalid strip byte count, strip %lu
%s: Data buffer too small to hold strip %lu
```

### Scan Line Analysis
- `CScanLineAnalyzer` — analyzes incoming scan lines for quality
- `CScanSpec` — scan specification (resolution, region, bit depth)
- `CSourceInfo` — source image metadata

## Stage 2: Sensor Corrections

### Pixel/Line/Column Correction
```
CImageCorrection (base)
├── CPixelCorrection            — dead/stuck pixel removal
├── CLineCorrection             — line-level offset/gain correction
├── CLineHandlerCorrection      — line handler calibration
├── CColumnCorrection           — column-level fixed-pattern noise
├── CCameraPixelCorrection      — camera back pixel map
└── CCorrectChromaticAberration — lens CA correction
```

### CCD Calibration Parameters
From mode page strings:
| Parameter | Purpose |
|-----------|---------|
| `CCDType` | Sensor model identifier |
| `CCDWidth` / `CCDHeight` | Active area in pixels |
| `CCDOrientation` | Mounting angle (0°/180°) |
| `CCDSerialNumber` | Sensor serial for calibration lookup |
| `ADCGain` / `ADCOffset` | Analog-to-digital converter settings |
| `ADCVoltage` | ADC reference voltage |
| `Black Integration` | Black reference integration time |
| `NumBlackShots` | Number of black calibration frames |

### DNG Black/White Level
The engine reads DNG-compatible black/white level metadata:
- `kDNGBlackLevel`, `kDNGWhiteLevel`
- `kDNGBlackLevelDeltaH` / `kDNGBlackLevelDeltaV` — per-pixel offset deltas
- `kDNGBlackLevelRepeatDim` — repeat pattern dimensions

### Dark Current / Noise
- `DarkNoise.raw` — dark current reference file
- `Average Column Noise = %.2f` / `Average Row Noise = %.2f`
- Noise estimation: `offset = %d  level = %d  Noise = %g`

## Stage 3: Lens Corrections

### Chromatic Aberration
`CCorrectChromaticAberration` applies per-channel geometric correction using
5-coefficient polynomial models:
```
SelectLens: Red:   [0-4]: [%e, %e, %e, %e, %e]
SelectLens: Blue:  [0-4]: [%e, %e, %e, %e, %e]
SelectLens: Dist:  [0-4]: [%e, %e, %e, %e, %e]
SelectLens: Illum: [0-4]: [%e, %e, %e, %e, %e]
```

### Vignetting / Illumination
- `// Number of vignetting elements`
- `// Vignetting data`
- Illumination correction polynomial (5 coefficients)

### Lens Database
- `LeicaLens_%d.txt` — per-lens calibration files
- `LensID = %d` — lens identification
- `LensCorrection` — correction toggle
- `LENSCONTROL S` / `LENSCTRL S` — lens control protocol

## Stage 4: Color Correction

### Raw Color Correction (Pre-ICC)
```
CRawColorCorrection (base)
├── CRawColorCorrectionInfo     — correction parameters
└── CRawColorParams             — parameter container
CColorCorrection               — applied color correction
CColorCorrectionWindow         — UI for color correction
```

### White Balance / Color Temperature
- `CColorTempConversion` — color temperature conversion
- Presets: `Daylight`, `Tungsten`, `Fluorescent`
- Manual: `kManualColorTemperatureMaker`
- `WhiteBalance: %d` — white balance mode
- `ColorTemperature` — Kelvin value
- `Change color temperature` / `Change white balance`

### Color Cast Reduction
- `Reduce color cast calibration of camera back %s`
- `RGB Diffusion: %3d %g %g %g` — per-channel diffusion
- `colorBlur: %d` / `colorBlurPrep: %d` — color noise blur

## Stage 5: Gradation Curves

### Curve Class Hierarchy
```
CCurve (abstract base)
├── CSinglePointCurve           — single control point
├── CPointCurve                 — multi-point B-spline (Cox-de Boor)
├── CAggregateCurve             — composite of multiple curves
├── CBufferedCurve              — cached/precomputed LUT
├── CContrastCurve              — contrast adjustment
├── CContrastBrightnessCurve    — contrast + brightness
├── CHighShadowCurve            — highlight/shadow tone
├── CThresholdCurve             — binary threshold
├── CFilmCurve                  — per-film stock curve
├── CGammaCurve                 — standard gamma
├── CGammaNegCurve              — negative film gamma
├── CNegativeCurve              — negative inversion
├── CCubicSpline                — cubic interpolation
└── CResizeSpline               — resize spline
```

### CGradation
The `CGradation` class manages the 7-gradation film profile system:
- `Gradation CurvePoints` — control points (x, y)
- `Gradation CurvePoints dy` — tangent data (editor only, not used by LUT builder)
- `Gradation Selected` — active gradation index
- `Gradation Preset` — preset name
- `Gradation Version` — format version
- `GradationLines` / `GradationSlider` / `GradationSliders` — UI controls

### Film Curve Types
`eFilmCurveType` enum drives `CFilmCurve`:
- Per-film stock curves (Portra, Tri-X, Superia, etc.)
- `CalculateCurves = %s` — curve computation log
- `Initialize gradation tool...` — tool startup

### CPointCurve Interpolation (from Ghidra decompilation)
For ≥3 control points, the LUT builder uses:
1. **Knot vector**: `[0]*n + [1]*n` where n = number of points (clamped uniform)
2. **Cox-de Boor basis**: recursive B-spline basis evaluation at `t = k/255`
3. **Degenerate case**: with order = n, this reduces to **Bernstein polynomials**
   (a single global Bézier over the control polygon)
4. **DDA fill**: between sampled points, integer DDA ramps fill the LUT

For ≤2 points: linear interpolation (`interp_lut`).

### CGammaNegCurve (Negative Gamma)
From decompilation of `FUN_70266310` (8-bit) and `FUN_702664e0` (16-bit):
- Runtime parameters: `NegVarGamma` (default 0.2, range [0.099, 10.1]) and
  `StretchNegGamma` (default 1.0)
- These are **name-keyed runtime store parameters**, separate from the film
  plist's `Gamma` value (typically 2.0/2.2)
- Formula: `LUT[i] = trunc(out_max * pow(1-(i/scale)², 1/NegVarGamma))`
- 8-bit variant: 256 entries, scale = 255.0
- 16-bit variant: 16384 entries, scale = 16383.0 (or 17700.0 alt)

### NoScannerGamma
`NoScannerGamma` flag disables scanner-applied gamma, passing through linear data.

## Stage 6: ICC Color Management

### Color World Classes
```
CColorWorld (base)
├── CCachedColorWorld            — cached transform
CColorManager (base)
├── CICMColorManager             — Windows ICM 2.0 integration
CDeviceColorProfileCache         — per-device profile cache
```

### ICC Profile Application
The engine applies ICC profiles in this order:
1. **Input profile** (scanner sensor → working space): `Flextight_*` profiles
   - mft2 LUT with 3×3 matrix, input tables, CLUT (17 or 33 grid), output tables
2. **Working space** (Hasselblad_RGB or sRGB): matrix + TRC only
3. **Output profile** (working → display/print): `Hasselblad_*GCR`/`*Skel` devicelinks
   - 4→3 (CMYK→RGB) or 3→4 (RGB→CMYK) mft2 transforms

### ICM Integration
- `SetGrayProfileGamma` — gray profile gamma configuration
- `SetDeviceGammaRamp` / `GetDeviceGammaRamp` — monitor LUT access
- `AdobeRGB1998.icc` — bundled working space
- `kWhiteBalance`, `kWhiteBalanceMaker` — white balance EXIF tags

### mft2 Pipeline (implemented in `flexcolor/iccapply.py`)
```
input (0..65535)
  → input tables (per-channel LUT, 256/515 entries)
  → 3×3 matrix (s15Fixed16 colorant matrix)
  → CLUT interpolation (n-linear, 17/33 grid points per channel)
  → output tables (per-channel LUT, 515/1024/4096 entries)
  → output (0..65535)
```

## Stage 7: Sharpening & Filtering

### IIR Filters
```
C2DIIRFilter2Order_Float         — 2nd-order IIR, float
C2DIIRFilter2Order_FloatSSE2     — SSE2 optimized
C2DIIRFilter2Order_Short         — 2nd-order IIR, int16
C2DIIRFilter2Order_UShort        — 2nd-order IIR, uint16
C2DIIRFilter4Order_Float         — 4th-order IIR, float
C2DIIRFilter4Order_FloatSSE2     — SSE2 optimized
C2DIIRFilter4Order_Short         — 4th-order IIR, int16
```

### Sharpening
```
CSharpen (base)
├── CSharpenAndBlur              — combined sharpen/blur
├── CSharpenAndBlurSSE           — SSE optimized
└── CSharpenYcc                  — YCC-space sharpening
```

### Noise Reduction
- `CStatMinMaxFilter` — statistical min/max filter
- `CLuminanceMatchFilter` — luminance matching
- `Color Noise Filter amount` / `Color Noise Level` / `ColorNoiseRadius`
- `ApplyCNFilter` — color noise filter application
- `APFilter` — adaptive pixel filter

## Stage 8: Negative Inversion

For negative film scans, the pipeline inverts the image:
- `CNegativeCurve` — applies negative inversion curve
- `Negative: %i` / `Positive: %i` — mode flags
- `BW negative standard` / `Negative RGB standard` — preset modes
- `Setting negative gamma to zero` — gamma reset for negative path
- `Negative Setup` / `Positive Setup` — configuration

The CxImage library provides pixel-level operations:
- `?Negative@CxImage@@QAE_NXZ` — CxImage::Negative
- `?Flip@CxImage@@QAE_NXZ` — CxImage::Flip
- `?AlphaInvert@CxImage@@QAEXXZ` — CxImage::AlphaInvert

## Stage 9: Output

### Output Formats
- `3fOutputPPI` — output PPI (pixels per inch)
- `3fSaveFinal` — save final image
- `Preview` / `PreviewReady: %d` / `PreviewScale: %d` / `PreviewSize: %d`
- Thumbnail generation: `with %d x %d thumbnail image`

### Monitor Output
- `*.dMonitor` — monitor profile
- `SetDeviceGammaRamp` / `GetDeviceGammaRamp` — display calibration
- Shadow buffering for preview: `Shadow buffering is OFF! on updating lowres previewing`

### CxImage Library
FlexColor uses CxImage (a C++ image library) for format I/O:
- TIFF, JPEG, PNG, GIF, BMP read/write
- Pixel manipulation (GetPixelColor, SetPixelColor)
- Palette management
- Selection operations
- RLE encoding (GIF: `rle_output`, `rle_output_plain`, `rle_output_flush`)

## Pipeline Data Flow Summary

```
┌─────────────┐
│ Scanner CCD │  Raw 16-bit linear RGB (per scanline)
└──────┬──────┘
       │ SCSI READ 10 / 3F file
       ▼
┌─────────────────┐
│ CCaptureFetcher │  3F/FFF TIFF decode (SGILog → 16-bit RGB)
└──────┬──────────┘
       │
       ▼
┌──────────────────┐
│ CScanLineAnalyzer│  Line validation, strip bounds check
└──────┬───────────┘
       │
       ▼
┌──────────────────────┐
│ CPixelCorrection     │  Dead pixel, line/column offset
│ CLineCorrection      │  Fixed-pattern noise, dark current
│ CColumnCorrection    │  ADC gain/offset, black level
└──────┬───────────────┘
       │
       ▼
┌──────────────────────────┐
│ CCorrectChromaticAberr.  │  Lens CA (5-coef poly per channel)
│ Vignetting/Illumination  │  Light falloff correction
└──────┬───────────────────┘
       │
       ▼
┌──────────────────────┐
│ CRawColorCorrection  │  White balance, color temp, color cast
│ CColorTempConversion │  Daylight/Tungsten/Fluorescent/Manual
└──────┬───────────────┘
       │
       ▼
┌──────────────────┐
│ CGradation        │  7 per-film tone curves (CPointCurve Bézier)
│ CFilmCurve        │  Film stock character
└──────┬───────────┘
       │
       ▼
┌──────────────────┐
│ CGammaNegCurve    │  Negative gamma (NegVarGamma/StretchNegGamma)
│ CNegativeCurve   │  Negative→positive inversion (if negative film)
└──────┬───────────┘
       │
       ▼
┌──────────────────────┐
│ CColorWorld (ICC)    │  Input profile (mft2 CLUT) → working space
│ CICMColorManager     │  → output profile (devicelink mft2)
└──────┬───────────────┘
       │
       ▼
┌──────────────────┐
│ CSharpen / IIR   │  Unsharp mask, luminance match, color noise
│ CStatMinMaxFilter│  2nd/4th-order IIR (SSE2 optimized)
└──────┬───────────┘
       │
       ▼
┌─────────────┐
│ CxImage I/O │  8/16-bit TIFF, JPEG, PNG → file or display
└─────────────┘
```

## Task Queue Architecture

The engine uses a multi-threaded task queue system:
```
CTaskQueues (abstract)
└── CTaskQueuesPC
CThreadMessageQueue (abstract)
└── CThreadMessageQueuePC
CDataMessageQueue
CServerTaskQueue
CRemoteEventQueue
```

Message types:
- `CDataMessage` — scan data
- `CUIMessage` — UI updates
- `CThreadMessage` — thread control
- `CEventHeader` — event headers
- `CServerTask` — server tasks

Events:
- `CEventScan3fRequest` / `CEventScan3fResponse` — 3F scan requests
- `CEventFlexColorLogonRequest` / `CEventFlexColorLogoffRequest` — session management

## Mode Pages (Pipeline Configuration)

The engine reads pipeline configuration from SCSI mode pages:
```
CModePage (base)
├── CModePageCCD              — CCD parameters (type, size, orientation)
├── CModePageCapture          — capture settings (exposure, gain)
├── CModePageCapture2         — extended capture
├── CModePageLeicaCapture     — Leica-specific capture
├── CModePageDeviceID         — device identification
├── CModePageDeviceID2        — extended device ID
└── CModePageScannerStatus    — scanner status
```

## Key Findings

1. **The gradation system is per-film**: 7 curves per film stock, using Bézier
   (degenerate B-spline) interpolation for ≥3 points. This is the "Flextight look".

2. **Negative gamma is separate from film gamma**: `NegVarGamma` (0.2 default) is
   a runtime parameter, not the film plist's `Gamma` (2.0/2.2). This was a key
   reconciliation finding.

3. **ICC profiles use mft2 (lut16) format**: Scanner profiles are 3→3 with 17/33
   grid CLUTs; devicelinks are 4→3 (CMYK→RGB) or 3→4 (RGB→CMYK).

4. **The pipeline is heavily multi-threaded**: Task queues, message queues, and
   event-driven architecture with SSE2-optimized filters.

5. **CxImage is the image I/O backbone**: All pixel manipulation, format
   conversion, and display go through the vendored CxImage library.
