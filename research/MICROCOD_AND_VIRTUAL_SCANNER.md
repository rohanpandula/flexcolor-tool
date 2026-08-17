# Microcod Firmware & Virtual Scanner Analysis

## The microcod.* Files — Runtime-Uploaded Scanner Firmware

### Discovery

An external researcher discovered that FlexColor uploads firmware to the scanner at
startup via the `microcod.*` files in the firmware folder. Renaming `microcod.3xx`
to `microcod.dtp` turns a Flextight Photo into a Precision II at the firmware level,
confirming these are the actual scanner CPU firmware images.

### File Inventory

| File | Size | Model String | Model Code | Target Scanner |
|------|------|-------------|------------|----------------|
| `microcod.dtp` | 65,536 bytes | `Imacon  FlexTight DTP   M414` | M414 | Flextight Photo (DTP = Desktop Photo) |
| `Microcod.a3` | 65,536 bytes | `Imacon  FlexTight Prg   M532` | M532 | Flextight Progression (Prg = Progression) |
| `MICROCOD.3XX` | 65,536 bytes | `Imacon  FlexTight II    M333` | M333 | Flextight Precision II |

All three are 64KB real-mode x86 firmware images. They differ by 57-69% at the byte
level — they are genuinely different firmware builds for different scanner hardware,
not just configuration variations.

### Binary Structure

```
Offset 0x00-0x1D:  30 bytes of zeros (header padding)
Offset 0x1E:       FA FC (CLI; CLD — x86 real-mode boot)
Offset 0x20:       EA 00 00 00 31 06 (LJMP 0x3100:0x0000 — far jump to OS)
Offset 0x2B:       Model identification string (31 bytes)
Offset 0x50:       Shared lookup table (256 bytes, identical in all three)
Offset 0x1000:     Second entry point (FA FC — relocated code start)
Offset 0x1108+:    Function code (push bp; mov bp,sp prologues)
Offset 0xFFF0:     Padding (0xFF fill to 64KB)
```

### Relationship to osloader/oscode/fwcode

The microcod files are a **combined, compressed upload** of the osloader + oscode
firmware. Evidence:
- `microcod.dtp` contains the osloader binary signature at offset 0x0249
- Both start with the same `FA FC` (CLI; CLD) real-mode boot pattern
- The microcod entry point at 0x1000 sets up the same segment architecture:
  - SS = 0x44D3 (stack segment)
  - ES = 0x4000 (SRAM destination — code runs from here)
  - DS = 0x3513 (source segment — firmware in flash)
  - Far calls to 0x3100 (OS function segment)

The boot sequence at 0x1000:
1. CLI; CLD (disable interrupts, clear direction)
2. Set up stack (SS:SP = 0x44D3:0x400)
3. Copy code from flash (DS:0x3513:0) to SRAM (ES:0x4000:0), 0x3AF0 words
4. Zero BSS region (0x3AF0 to 0x4D20)
5. Far call to OS init (0x3100:0x19B)
6. Set up interrupt vectors
7. STI (enable interrupts)
8. Far call to main application (0x312F:0x3C32)

### Upload Mechanism

FlexColor.dll uploads these via SCSI flash download:
- `Performing Flash Download please wait...`
- `Error %d when starting bulk download`
- `Flash block %d: Start=%06x, Stop=%06x, Size=%06x, Next=%06x`
- `Verifying firmware file please wait...`
- `Invalid checksum on bulk download data`
- `Invalid header on bulk download data`
- `Error when writing to the flash memory!`

The upload uses a block-based protocol with checksum verification. The scanner
enters "Boot mode" for flashing, then returns to "Normal mode" or "Service mode".

### The Photo = Stripped Precision Discovery

The forum researcher found:
1. The Flextight Photo mainboard is identical to the Precision
2. Two stepper drivers and limit switches are bridged (hardware-limited)
3. Swapping `microcod.dtp` → `microcod.3xx` makes the scanner identify as a Precision II
4. CCD calibration becomes available (greyed out on Photo firmware)
5. The CCD sensor is a Kodak KLI-8013 (KLI-8023 also compatible), available on eBay (~$113)
6. The scanner produces pitch-black images with the wrong firmware (processing mismatch),
   but CCD raw values are correct in the debug monitor

This confirms the firmware controls which features are enabled, not just which
hardware is present. The hardware is capable; the firmware gates it.

### Scanner Model Map

From FlexColor.dll's model enumeration:

| Model Name | microcod | Notes |
|-----------|----------|-------|
| Flextight 2848 | (older) | Original Virtuel/2848 |
| Flextight 2848 v2 | (older) | Updated 2848 |
| Flextight 343 | (older) | 343 model |
| Flextight 343 v2 | (older) | Updated 343 |
| Flextight 346 | (older) | 346 model |
| Flextight 646 | (older) | 646 model |
| Flextight Photo | microcod.dtp (M414) | Stripped Precision |
| Flextight Precision | (older) | Original Precision |
| Flextight Precision II | MICROCOD.3XX (M333) | Precision II |
| Flextight Precision III | (not shipped) | Precision III |
| Flextight Progression | Microcod.a3 (M532) | Progression |
| Flextight Progression III | (not shipped) | Progression III |
| Flextight 848 | (OSCodeCC ARM) | 848 (ARM-based) |
| Flextight 949 | (OSCodeCC ARM) | 949 (ARM-based) |
| Flextight X1 | (OSCodeCC ARM) | X1 (848/646 dual) |
| Flextight X5 | (OSCodeCC ARM) | X5 (949-based) |
| Flextight RF | (unknown) | RF model |

Two firmware dynasties:
- **x86 real-mode** (microcod.*): Photo, Precision, Progression (older generation)
- **ARM eCos** (OSCodeCC.bin): 848, 949, X1, X5 (newer generation)

---

## Virtual Scanner — FlexColor Without Hardware

### The "Save from 3F" Workflow

FlexColor.dll contains a complete software-only processing pipeline. You do NOT
need a scanner connected to process 3F raw files through the full render pipeline.

### Task Classes (Pipeline Stages as Software Tasks)

| Class | Purpose |
|-------|---------|
| `CTaskServerImageFileReader` | Read 3F/TIFF files from disk |
| `CTaskContextImageFileReader` | Context for file reading |
| `CTaskServerPreprocess` | Preprocessing (raw corrections) |
| `CTaskContextPreprocess` | Preprocessing context |
| `CTaskServerSaveFrom3f` | Save 3F → processed TIFF |
| `CTaskServerSaveFrom3fPC` | Windows implementation |
| `CTaskContextSaveFrom3f` | Save-from-3F context |
| `CTaskServerReadCalibrations` | Read calibration data |
| `CTaskContextCalibrations` | Calibration context |
| `CTaskContextRawCorrection` | Raw correction (pixel/line/column) |

### The Full Software Pipeline

```
3F file on disk
  → CTaskServerImageFileReader::ReadDirectory (find 3F files)
  → CTaskServerImageFileReader::ReadThumbnail (preview)
  → CTaskServerImageFileReader::RunTask (load raw data)
  → CTaskContextRawCorrection (dead pixel, dark current, ADC correction)
  → CTaskServerPreprocess (white balance, color temp, lens correction)
  → CTaskServerSaveFrom3f (gradation curves + negative gamma + ICC + sharpen)
  → Output TIFF (8/16-bit)
```

Menu string: `"Save TIFF picture from 3f file"` — this is a user-accessible feature.

### 3F Shell Integration

FlexColor registers a shell association for 3F files:
- Registry key: `fc3ffile\shell\open\command`
- Double-clicking a `.3fr` file opens it in FlexColor

### Virtual Device Types

FlexColor.dll registers virtual device types via `AddAllVirtualDeviceTypes`:
- `Virtual scanner` — a software-only scanner device
- `Virtual camera` — a software-only camera device
- `CHWInterfaceVirtual` — the hardware interface implementation for virtual devices

This means FlexColor can operate in a mode where it presents a virtual scanner
to the device list, allowing the full UI and processing pipeline to run without
any physical hardware.

### Scanner-Only vs Full Mode

FlexColor has two memory profiles:
- `"FlexColor is a scanner application only (low memory usage)."` — scanner-only
- `"FlexColor is a scanner and camera aware application (high memory usage)."` — full

The preference `"Scanner application only"` can be unchecked to enable full mode.
In scanner-only mode, camera files are hidden: `"Following camera files are not
supported by FlexColor when running in scanner mode only"`.

### Batch Processing

FlexColor supports batch 3F processing:
- `Batch` / `Batch Feeder` / `Batch Presets`
- `BatchScan` / `Batch scan loop:`
- `BatchSaveThumbnails`
- `BatchPresetsRootFolder`
- `C3fBatchErrorDialog` — error handling for batch 3F processing
- `pC3fBatchErrorDialog`

### Deprecated Path

`"CCaptureFlow::PreprocessFile is deprecated!"` — the old direct-call preprocessing
path has been replaced by the task-queue-based `CTaskServerPreprocess`.

### What This Means

**You can run FlexColor without a scanner.** The software already supports:
1. Opening 3F raw files (shell integration + file menu)
2. Running them through the full 9-stage pipeline (raw correction → preprocess → save)
3. Batch processing multiple 3F files
4. Outputting finished TIFFs with all gradation curves, ICC profiles, and sharpening applied

The only thing you can't do without hardware is **create new 3F files** (i.e., scan
new film). But if you have existing 3F scans, FlexColor can process them fully.

### Firmware Emulation — Not Needed

Given the virtual scanner + Save-from-3F path, emulating the scanner firmware
(osloader/oscode/fwcode/microcod) is unnecessary for software-only use. The
firmware's job is hardware control (motors, CCD timing, ADC, DMA); the rendering
pipeline runs entirely on the PC in FlexColor.dll.

Firmware emulation would only be useful for:
1. Building a DIY scanner (implementing the SCSI target protocol)
2. Understanding the hardware calibration sequence
3. Building a virtual SCSI target that makes FlexColor think a scanner is connected
   (unnecessary given the virtual device path already exists)