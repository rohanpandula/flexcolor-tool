# x86 Scanner Firmware Analysis

## Overview

The Flextight scanner's x86 controller board runs a custom real-mode DOS-like environment
on a Cyrix/MediaGX SoC. The firmware consists of a boot loader, a kernel (oscode), the main
application (fwcode), and FPGA bitstreams. Two camera-back families are supported:
"Carnival" (FlexFrame digital backs) and scanner-only modes.

Build stamp: **Mon Jun 24 15:35:16 2002, version 6103**

## File Inventory

| File | Size | Role |
|------|------|------|
| `osloader.bin` | 8,192 bytes | Boot loader (real-mode x86, copies OS to SRAM) |
| `oscode.bin` | 131,072 bytes | Kernel / OS (real-mode x86, task switching, heap) |
| `fwcode.bin` | 389,186 bytes | Main application firmware (real-mode x86) |
| `pgacode.bin` | 50,844 bytes | FPGA bitstream (current/default) |
| `pgacode3020.bin` | 50,948 bytes | FPGA bitstream (FlexFrame 3020 back, stamped 2001-10) |
| `pgacode4040.bin` | 50,844 bytes | FPGA bitstream (FlexFrame 4040 back) |
| `CC324003.pga` | 50,844 bytes | "ZuluFpga" bitstream (original FPGA generation) |
| `CC325011.bin` | 228,354 bytes | Alternative controller firmware (real-mode x86) |
| `CC325012.bin` | 228,354 bytes | Alternative controller firmware (differs by 190k bytes from CC325011) |

## Boot Sequence

1. **osloader.bin** — Real-mode x86 bootstrap. Header starts with `FA FC` (CLI; STC),
   copies itself to segment 0x0040 (offset 0x08), then copies a block from flash to SRAM
   at segment 0x0800, transfers control, and checksums the copy. Contains a "NULL CHECK"
   string and a ROM BIOS-style interrupt vector setup (vectors at offset 0x00, target
   address 0x0800).

2. **oscode.bin** — Similar structure: real-mode x86, copies to SRAM, relocates to
   segment 0x093F. Provides:
   - Far heap allocator in SRAM (`free memory in far heap (SRAM)=%u`)
   - Timer interrupt infrastructure (`Invalid Timer Nb=%d`, `Timer %d Configuration`)
   - Flash programming API (`ProgFlashblock`, `InitFlashProg`)
   - Wait/delay functions (`Waitms`, `Waiting %lu ms, TimeTick=%lu`)
   - Interrupt vector table manipulation (`Enter Base Interrupt vector`)

3. **fwcode.bin** — Main application. Starts with a text stamp header (not code):
   `Stamp,Mon Jun 24 15:35:16 2002,6103` followed by zero-padded header. The actual
   code begins at a later offset. The binary contains the full scanner control logic.

## Controller Board Identification

The firmware detects three board generations at boot:

```
Hello, I am a  40MHz F8 Controller Board!
Hello, I am a  60MHz F8+ Controller Board!
Hello, I am a  64MHz MkII Controller Board!
Hello, I am an  unknown Controller Board (%d?)
```

- **F8** — 40 MHz base
- **F8+** — 60 MHz upgrade
- **MkII** — 64 MHz final revision

Boot sequence: `BOOT - Found HW: Type=%d, Pcb vers=%d, Eco vers=%d, Ccd id=%d, NStatus=%d`

A glitch-detection mechanism re-reads FPGA version: `A glitch occured.. get_Fpga_PCB_ver inconsistent! Boot aborted.`

## SCSI Subsystem

The x86 firmware implements a full SCSI initiator (target) interface:

### SCSI Phases
- Phase detection: `Unknown SCSI Phase: 0x%0.2X`
- State codes: `SCSI StateCode: 0x%0.4X`
- Message handling: `ReceiveSCSIMsg: err in Message Out`, `SCSI: got unexpected message: %02X`
- Abort/reset: `SCSI_MSG_ABORT`, `SCSI_MSG_BUS_DEV_RESET`, `SCSI: Terminate w. ATN (not supported)`

### CDB Dispatch
- CDB received via: `SCSI got cdb:%d, msg:%d, cmd:%d, ccmd:%d, csubcmd:%d`
- Format string reveals CDB layout: `identifier=%02Xh, message=%02Xh, command=%02Xh, cccmd=%02Xh, lenmmsb=%02Xh, lenmsb=%02Xh, len=%02Xh, ccsubcmd=%02Xh`
- Error on unknown CDB length: `SCSI error: unknown CDB-length: %d`
- Check condition: `SCSI_CheckCondition:cdb->command=%d`
- Multi-step receive: `SCSI_CMDREG_ReceiveCommandSteps` (with timeout)

### SCSI Commands (from handler strings)
- **SCSI_GetCurHRTemp** — Read current head/roller temperature
- **SCSI_GetLastHRTemp** — Read last recorded temperature
- **SCSI_SetBoxLight** — Control light box / light source
- **SCSI_SetEEPROMData** — Write to scanner EEPROM
- **SCSI_GetEEPROMData** — Read scanner EEPROM
- **SCSI_GetErrorStatus** — Read error register
- **SCSI_GetCtrlStatus** — Read control status
- **SCSI_MasterReset** — Full SCSI bus reset
- **SCSIreset** — Scanner reset

### Synchronous/Fast SCSI
- Configurable sync offset and transfer period
- `Fast SCSI is Enabled/Disabled`
- `Synchronous Offset register set to %d`
- `Synchronous Transfer Period register set to %d`
- `FastSCSI: %dns, %dbytes`
- Falls back to async: `Fast SCSI disabled. Forcing Asynchronous mode.`
- SCSI ID negotiation: `Requested Scsi ID=%d larger than max=%d, using=%d`

### Data Transfer
- DMA-based: `DMA datalength=%lu TarAdr=%lXh`
- Image to DRAM: `Error transferring Image from DRAM to SCSI`
- `SCSI enabled in Start_Image_to_DRAM()`

## TAXI Chip Interface (Camera Back Link)

The controller communicates with camera backs via a TAXI chip (Transparent Asynchronous
Transmitter-Receiver Interface):

### FIFO-based protocol
- `TAXI_FIFO_REG`, `TAXI_nEF_LSB` — FIFO status bits
- `ERRORSTATUS: Back-taxi received data with an invalid checksum!`
- `ERRORSTATUS: Ctrl-taxi received data with an invalid checksum!`
- `ERRORSTATUS: FIFO was read while empty!`
- `ERRORSTATUS: FIFO was written while full!`

### Interrupt sources
- `HotLink Line End Interrupt!`
- `RX FIFO OverFlow`, `RX UnderFlow`, `RX VIOLATION`, `RX FLT`, `RX_LEND_INT`
- `Acknowledging RX ABORT (FPGA-DONE!)...`

### Debug/diagnostic
- `Trace Taxi I/O:`
- `Trace SCSI I/O:`
- `Trace Timer I/O:`
- `Test SCSI-wheel` (interactive wheel test mode)

## DRAM / Memory Architecture

- Dual-bank DRAM: `DRAM: Bank0: %uMB (%u Images), Bank1: %uMB (%u Images)`
- `InitReadDRAM`, `InitWrite2DRAM`, `ReadDRAM`, `Write2DRAM`
- DRAM-to-Flash: `WriteDRAM2FlashFile`
- Flash-to-DRAM: `PostReadFlashFile`
- Temporary buffer: `gTempMemBuffer less than %u bytes!`
- Far heap in SRAM for OS allocations

## FPGA Management

### FPGA Types
- `Fpga HW Type=%u (10K)` — Altera Flex 10K
- `Fpga HW Type=%u (20K)` — Altera Flex 20K
- `Fpga HW Type=%u (30K)` — Altera Flex 30K (or higher density)

### FPGA Programming
- Serial programming via FPGA regs: `WriteFpga`, `PostWriteFPGA`
- Boot: `Booting FPGA:`, `Resetting FPGA...`
- Checksum validation: `Checksum error in Fpga data:`
- Version check: `* This FirmWare requires FPGA version %d.%d or higher! *`
- Compatibility checks on HW type, PCB version, eco version, CCD ID

### FPGA Registers
- Read/write via indirect addressing: `Read_Fpga_reg_ASM timeout!`
- Done pin: `g_FpgaDone` — protects register access
- Clock control: `FPGA clk enabled/disabled`
- Mirror registers: `FpgaMirr Value`, `Print Fpga mirrors`

### ZuluFpga (pgacode3020)
- Header: `ZuluFpga*!` at offset 0
- Stamped `Wed Mon 10 18:20:21 2001,4800` (date appears garbled)
- Separate bitstream for FlexFrame 3020 camera backs

## CCD Types

| CCD ID | Description |
|--------|-------------|
| (value) | Kodak 4k × 4k |
| (value) | Philips 3k × 2k and Kodak 4k × 4k |
| (value) | Philips 3k × 2k |
| (value) | Thomson 2k × 2k |

- Orientation: `CCD is mounted 0deg` or `CCD is mounted 180deg`
- CCD files stored in flash: `Ccd file Stored in back (0=NO, 1=Yes)`
- CCD-DAC programming: `Setting CCD-DAC no %x to value %x`
- SACK error detection: `CCD SACKerror R1/W1/W2/W3` (read/write handshake)

## Camera Body Support (Shutter/Aperture/Mirror)

| Body | Supported |
|------|-----------|
| Hasselblad 503CW | Yes |
| Hasselblad 553ELX | Yes |
| Hasselblad 555ELD | Yes |
| Mamiya 645 Pro | Yes |
| Mamiya RZ67 | Yes |
| Rollei 6008 AF | Yes |
| Contax 645 | Via ARM firmware |
| Hasselblad H1/H2 | Via ARM firmware |
| Mamiya AFD | Via ARM firmware |

Operations per body: `Open Shutter`, `Close Shutter`, `Mirror Up`, `Mirror Down`,
`SetCamAperture`, `SetCamShutter`, `Set_Expose`, `Clear_Expose`.

## Temperature Monitoring

- CCD PCB temperature: `CCD-PCB: %.2f C` (via DS1621 sensor)
- Power PCB temperature: `PowerPCB: %.2f C`
- Head/roller temperature: `SCSI_GetCurHRTemp`, `SCSI_GetLastHRTemp`
- Fan control with configurable thresholds: `SetTempLimit: CFanOn=%d, CFanOff=%d, PFanOn=%d, PFanOff=%d`
- Analog power control: `Analog power is now ON/OFF`

## Imaging Pipeline

### Exposure
- `SetExpose` — Program exposure duration
- `Start_Image_to_DRAM()` — Begin image acquisition
- Image parameters: `SetVideoParams: Vers=%d, Type=%d, TLX=%d, TLY=%d, BRX=%d, BRY=%d, Exp=%d, Gain=%d`
- Image cropping: `SetImageCrop(fpga)` — defines active region

### Line Reading
- `CB_CMD0_GETLINE` — Read one scan line from camera back (with timeout: `state.backbusy!!`)
- `CB_CMD0_FrameRunfree` — Continuous readout mode

### Piezo Control
- Dual piezo channels: `Piezo0`, `Piezo1` with 4 parameters each
- Voltage range: 0V–200V (`Setting Piezo to max (200V)`)
- Used for FlexFrame multi-shot / micro-step sensor positioning
- `SetPiezo`, `ExercisePiezo`, `SetWaitPiezoTime`

## Slider / Mechanical

- Three-state slider: `0: No LCShutter`, `1: Slider is up (start live video)`, `2: Slider is down (ready for normal exposures)`, `3: Slider is between positions`

## Debug CLI

The firmware exposes a serial/UART debug console with interactive menus:

- **SCSI menu**: init, reset, enable/disable Fast SCSI, show status, wheel test
- **DMA menu**: channel configuration, transfer
- **FPGA menu**: boot, reset, register read/write, ADC init, clock enable
- **ADC menu**: gain, offset, port value
- **Camera IF menu**: body-specific commands
- **I/O register menu**: direct hardware register manipulation
- **Timer menu**: clock speed, IR line, tick rate
- **Chip Select menu**: address, mask, channel selection
- **Production menu**: controller release type (normal/CCD-tester/PCB-tester)
- **Temperature menu**: read CCD PCB temp, set limits, fan control
- **Flash menu**: fill patterns (0x00/0x55/0xAA), test, read/write

## Carnival Camera Back Protocol

Two Carnival generations are detected:
- `Carnival 2000CPU (OEMid=%d)` / `Carnival 2020CPU`
- `Carnival 3020 Controller, Type 670` / `Carnival 3020CPU`

Commands use a hierarchical dispatch: `Camera Cmd=%Xh, CCCmd=%Xh, CCSubCmd=%Xh`
with separate BACK and CTRL command paths.

## CC325011.bin / CC325012.bin

These are 228KB real-mode x86 binaries (same size, but 190,366 bytes differ — 83% divergence).
They start with `FA FC` (same boot pattern as osloader/oscode), suggesting they are
alternative controller firmware versions for different hardware revisions. Their headers
show similar BIOS-style initialization code. The extreme divergence suggests different
CCD sensor support or board layouts.

## Key Addresses / Offsets

| Binary | Offset | Content |
|--------|--------|---------|
| fwcode.bin | 0x00 | Stamp string (header, not code) |
| pgacode3020.bin | 0x00 | `ZuluFpga*!` magic + FPGA config header |
| osloader.bin | 0x00 | `FA FC` (CLI; STC — real-mode boot) |
| oscode.bin | 0x00 | `FA FC` (same boot pattern) |
| CC325011.bin | 0x00 | `FA FC` (same boot pattern) |
| CC325012.bin | 0x00 | `FA FC` (same boot pattern) |
