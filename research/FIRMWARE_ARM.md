# ARM Scanner Firmware Analysis (OSCodeCC)

## Overview

The Flextight 848/949 scanners and iXpress digital camera backs use an ARM-based
controller running **eCos** (embedded Configurable operating system). Two firmware
images ship with FlexColor 4.8.9.1:

| File | Size | Target |
|------|------|--------|
| `OSCodeCC.bin` | 457,280 bytes | Standard scanner controller (CCD = iXpress back) |
| `OSCodeCCIxzeed.bin` | 449,636 bytes | Ixzeed variant (7,644 bytes smaller, possibly stripped debug) |

Build date for both: **eCos : Oct 9 2003**

## ARM Vector Table

Both images share an identical vector table at offset 0x00:

| Vector | Offset | Value | Meaning |
|--------|--------|-------|---------|
| Reset | 0x00 | `0xEA00000E` | `B 0x00000040` — branch to init code |
| Undef | 0x04 | `0xE59FF018` | `LDR PC, [PC, #0x18]` — indirect (loaded from 0x1C+4) |
| SVC | 0x08 | `0xE59FF018` | `LDR PC, [PC, #0x18]` — indirect |
| Prefetch Abort | 0x0C | `0xE59FF018` | `LDR PC, [PC, #0x18]` — indirect |
| Data Abort | 0x10 | `0xE59FF018` | `LDR PC, [PC, #0x18]` — indirect |
| Reserved | 0x14 | `0x00000000` | Zero (unused) |
| IRQ | 0x18 | `0xE59FF018` | `LDR PC, [PC, #0x18]` — indirect |
| FIQ | 0x1C | `0xE59FF018` | `LDR PC, [PC, #0x18]` — indirect |

The vector table at offset 0x20 contains address pointers:
- `0x02000400`, `0x02002400`, `0x02002A80`, `0x02002E00`, `0x02003400`,
  `0x00000000`, `0x020042C0`, `0x02003F40`, `0x02004C2C`

Base address `0x02000000` is consistent with an ARM SDRAM mapping.

## C++ Runtime

Both images include full C++ RTTI support:
- `__vmi_class_type_info`, `__si_class_type_info`, `__class_type_info`
- `type_info`, `bad_typeid`, `bad_cast`, `bad_exception`, `exception`

This confirms the firmware is written in C++ (not bare C like the x86 fwcode).

## Display / UI System

### CDisplayUI Class Hierarchy
```
CDisplayUI (base)
├── DisplayUI_Info
├── DisplayUI_Name
├── DisplayUI_Value
├── DisplayUI_DateTime
├── DisplayUI_Idle
├── DisplayUI_Browse
├── DisplayUI_Confirm
├── DisplayUI_Menu
```

- LCD initialization: `LCD init`, `LCD init COLOR1`, `LCD init COLOR2`
- Display thread: `DisplayThread`, `Starting execution DisplayThread`
- Menu system: `MenuUpd0`, `MenuUpd1`
- Font system: `AuxFont0`

## Camera Back Support

### CCD Sensor Types
- `CCD_HW: KodakKAF_16802C` — 16MP full-frame (Kodak KAF-16802)
- `CCD_HW: KodakKAF_22000C` — 22MP full-frame (Kodak KAF-22000)
- `CCD_HW: UnknownCCD!!!`

### CCD Sizes
- `16M CCD size`
- `22M CCD size`

### Camera Body Adapters

| Adapter | Protocol | Commands |
|---------|----------|----------|
| **Hasselblad H1/H2** | Proprietary TTL | Init, WakeUp, StartLV, EndLV, StartMulti, EndMulti, DoExposure, SetExpValue, GetExpValue, StopUp, StopDown, CbmStatus |
| **Contax 645** | RS232 serial | Init, SetISO (50/100/200/400), timeout detection |
| **Mamiya AF / AFD** | Serial | Init, WakeUp, DoExposure |
| **Rollei 6008 AF** | RS232 serial + LensCtrl | Init, Set_Expose, Clear_Expose, MirUp, MirDown, Open/Close_Shutter, Set_Aperture, Set_Speed, Set_DIN, Get_Lensinfo, Get_BatteryStatus, Schneider Kreuznach lens control |
| **Schneider Kreuznach** | LensCtrl serial | Init, Close, aperture/speed control |

### Rollei 6008 AF Protocol Detail
The Rollei adapter has the most verbose protocol:
- Initialization: `Rollei6008AF_Init - succeded/failed`
- Wake-up sequence: `Wakeup6008 - 1/2`, `WakeupLensControl 1/2`
- Serial commands formatted as: `P1%02X`, `P2%02X`, `LM00`, `LM04`, `LM05`, `LM06`, `UP02`, `UP03`, `UP04`, `UP18`, `UP65`
- Lens control: `TA%02X%02X` (aperture/speed), `LW%X` (lens write)
- Expose: `EF000801`
- Mode select: `ROLLEI6008AF: failed to select mode 5`
- Settings: `Use 'A' settings!`

### Adapter CPU Flash Programming (C2 Interface)
The firmware programs C8051F-series microcontrollers on lens adapters via a 2-wire C2
debug interface:
- `(1)Adapter CPU Device ID : %02x` / `(2)Adapter CPU Device ID : %02x`
- Operations: Init → Erase → Program → Verify → Read back
- `ERROR: C2 has only support for Device ID: 0x0a`
- `ERROR: C2 DeviceErase failed`
- `ERROR: C2 Verify failed, addres 0x%04x, wrote 0x%02x, read 0x%02x`
- `ERROR: C2 BlockWrite failed`
- `Found Adaptor FW-version: 0x%02x`

## Voltage Monitoring

The firmware monitors 6 voltage rails with strict tolerance ranges:

| Rail | Nominal | Valid Range |
|------|---------|-------------|
| +3.3V | +3.3V | 3.1V – 3.4V |
| +6.6V | +6.6V | 6.4V – 6.8V |
| +8V | +8V | 7.8V – 8.2V |
| +11V | +11V | 10.8V – 11.3V |
| +16V | +16V | 15.7V – 16.3V |
| -15V | -15V | -14V – -19V |

- Low voltage detection: `Device reports low voltage`
- Out-of-range: `*** ERROR: Voltage out of range!`
- Pre-scan power test: `*********** Running internal tests (Power etc.) *********`

## Temperature Monitoring

- CCD temperature: `CCD-temperature: %.2fC (Range: +10C to +50C)`
- Out-of-range: `*** ERROR: Temperature out of range?!`
- Temperature sensor test: `Testing temperature sensor on CCD-pcb:`
- Peltier cooling implied by voltage rails (+16V, -15V typical for TEC drivers)
- Fan control present

## FPGA Management

### Bank Architecture
Multiple FPGA banks are programmed independently:
- `Bank FPGA init`
- `Err: Failed to program CCDFpga (DONE is Low/nINIT is High/Low)`
- `Err: FPGA CCD Program` — CCD timing FPGA
- `Err: FPGA Link Program` — FireWire link FPGA (Lynx)
- `Err: FPGA MB Program` — motherboard FPGA

### Lynx FireWire Link FPGA
The "Lynx" FPGA implements the 1394/FireWire physical+link layer:
- `Err: Lynx version 0x%X`
- Extensive async packet HAL: `LynxHALSendAsyncPacket1` through `LynxHALSendAsyncPacket9`
- DMA through Lynx: `LynxHALDMABIPktRWExec`, `LynxHALAbortDma`
- Doorbell registers: `LynxHALClearDoorbell`
- CSR operations: `CSRRead`, `CSRWrite`, `CSRBusReset`
- Error codes: `ATFTX_ERROR` (async transmit FIFO error)

## FireWire (IEEE 1394) / SBP-2 Transport

### CSR Space
- `AddressInCSRSpace` — CSR address validation
- `CSRBusReset` — bus reset command
- `CSRRead`, `CSRWrite` — configuration ROM access
- CRC checking: `InitCSR_CRC1/2`

### DMA Engine
- `CPU_DMA_Test %lu` — DMA self-test
- `DMAChkStatus`, `DMAretries`
- `InitDMAItem` — DMA descriptor setup
- `Err: DMAChkStatus %d`, `Err: DMAretries`

### Async Packet Layer
- 12+ async packet send/recv variants
- Read/write packet setup: `SendAsyncRWPacket1` through `SendAsyncRWPacket12`
- Agent status: `LynxHALGetAgentStatus`, `LynxHALClearCmdAgent`
- Unsolicited status: `LynxHALClearUnsolicitedStatus`

## Non-Volatile Storage

### EEPROM + Flash Backup
- Primary: EEPROM (`EE-ERROR: wrote 0x%04x to EEReg, verified 0x%04x`)
- Backup: Flash (`EE-backup: flash_cookie: 0x%04x, flash_chksum 0x%04x`)
- `ERROR: Both EEPROM and backup in FLASH failed!!!!`
- Block write with verify cycle

### NAND Flash
- `*** ERROR: Failed to initialize Nand Flash`
- `*** ERROR: NFLASH Wrong Chip-ID!`
- `*** ERROR: NFLASH Wrong Maker-ID!`
- `Device is in program suspend state`
- `Err: FlashTest memory`

## Boot Sequence

1. ARM reset vector branches to offset 0x40
2. eCos kernel initialization (`eCos : Oct 9 2003`)
3. Hardware self-test (power, temperature, DMA)
4. FPGA bank programming (CCD, Link, MB)
5. Camera body adapter detection + init
6. CCD sensor initialization (`CCD init`)
7. Display/UI thread startup
8. Main application thread (scan control)

## Threads

| Thread | Purpose |
|--------|---------|
| `BootDiskThread` | Initial boot from flash |
| `DisplayThread` | LCD UI rendering |
| `Idle Thread` | Background/idle state |
| `DebugThread` | Debug output |
| Main thread | Scan/exposure control |

## Scanner-Specific Commands (from x86→ARM interface)

The ARM firmware receives commands from the x86 controller via the TAXI link or
FireWire. String references show command protocol:

- `SG0%03X` — Set Group 0 command
- `ZB%02X%02X` — Zulu back command (ZB = Zulu/FlexFrame protocol)
- `DN%02X`, `ZW%02X` — Digital Negative / Zoom Write
- `KE04`, `KE05` — Error codes
- `TK000` — Token command
- `BE00` — Back End command
- `LM00`–`LM27` — Lens Motor commands (aperture range, battery status)
- `LP03` — Lens Protocol
- `UP02`–`UP65` — Universal Protocol commands
- `P103` — Protocol variant

## Calibration

- `Calibration` mode present
- `Color Init` / `Col Init` — color calibration pipeline
- `BackInit` — camera back initialization (reads config from flash)
- `BackInitfileID` — file-based back configuration

## OSCodeCCIxzeed.bin Differences

The Ixzeed variant is 7,644 bytes smaller than the standard OSCodeCC.bin. Both share:
- Identical ARM vector table
- Identical eCos build date
- Same C++ RTTI symbols
- Same adapter support strings

The size difference likely reflects:
- Different camera body feature set (Ixzeed = scanner-only, no camera back)
- Possibly different FPGA bitstreams embedded
- Different CCD sensor support (no Kodak KAF-22000C path?)

## Key Addresses / Offsets

| Image | Offset | Content |
|-------|--------|---------|
| OSCodeCC.bin | 0x00 | ARM vector table (reset → 0x40) |
| OSCodeCC.bin | 0x20 | Exception handler address table (base 0x02000000) |
| OSCodeCC.bin | 0x628 | `eCos : ` build string |
| OSCodeCCIxzeed.bin | 0x00 | Identical vector table |
| OSCodeCCIxzeed.bin | 0x628 | `eCos : ` build string (identical) |
