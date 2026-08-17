# SCSI CDB & Transport Analysis

## Overview

FlexColor communicates with Flextight scanners over a SCSI transport. On modern
Windows (x64), the raw SCSI interface is abstracted through three layers:

1. **FlexColor.dll** — high-level scanner abstraction (`CScanner`, `CHWInterface`)
2. **HasDeviceLink64.dll** — SCSI passthrough bridge (`SCSIScanClient`/`SCSIScanServer`)
3. **scsiscan.sys** — Windows kernel SCSI scanner driver (loaded by the OS)

The scanner itself is a SCSI **target** that responds to CDBs (Command Descriptor
Blocks). The host PC is the SCSI **initiator**.

## Class Hierarchy (FlexColor.dll RTTI)

### Device Layer
```
CDevice
├── CDeviceData          — device metadata container
├── CDeviceID            — SCSI vendor/model/LUN identification
├── CDeviceList          — enumeration of connected scanners
├── CDeviceColorProfileCache
├── CDeviceManager       — singleton device manager
└── CDeviceManagerPC     — Windows-specific implementation
```

### Hardware Interface Layer (abstract → concrete transports)
```
CHWInterface (abstract)
├── CHWInterfaceIOCTLPC       — direct DeviceIoControl (SPTI)
├── CHWInterfaceSCSIPC        — ASPI-style SCSI passthrough
├── CHWInterfaceSCSIScanPC    — via HasDeviceLink64.dll (scsiscan.sys)
└── CHWInterfaceVirtual       — offline/virtual device (no hardware)
```

### Scanner Layer
```
CScanner (abstract)
├── CScannerSCSI             — SCSI-attached scanner
│   └── CScannerSCSIPC       — Windows implementation
└── CScannerTIFF             — file-based (TIFF) pseudo-scanner
    └── CScannerTIFFPC       — Windows implementation
```

### Mode Page Layer
```
CModePage (base)
├── CModePageDeviceID        — SCSI device identification page
├── CModePageDeviceID2       — extended device ID page
└── CModePageScannerStatus   — scanner status page
```

## HasDeviceLink64.dll — SCSI Bridge

PDB path: `E:\FlexColor488\FLEXCOLOR\NextGenWin\bin\x64\Release\HasDeviceLink64.pdb`

### Classes (RTTI)
```
IOCTL::SCSIScanInterface  — abstract interface
IOCTL::SCSIScanDevice     — device abstraction
SCSIScanLink              — link/connection management
SCSIScanClient            — host-side client (used by FlexColor.dll)
SCSIScanServer            — device-side server (service loop)
```

### Client API (SCSIScanClient)
| Method | Purpose |
|--------|---------|
| `OpenDevice(%ld)` | Open scanner by device index |
| `CloseDevice()` | Close scanner handle |
| `IsDeviceOpen()` | Check if device is open |
| `PollDataReady(%ld)` | Async poll for scan data |
| `SCSICommandSend` | Send a CDB to the scanner |

### Server API (SCSIScanServer)
| Method | Purpose |
|--------|---------|
| `OpenDevice(%ld)` | Server-side device open |
| `CloseDevice()` | Server-side close |
| `TestDevice(%ld)` | Probe device presence |
| `Service()` | Main service loop |

### Win32 APIs Used
- `CreateFileW` — open `\\.\scsiscan` device
- `DeviceIoControl` — send IOCTLs to scsiscan.sys
- `CreateFileMappingW` / `MapViewOfFile` — shared memory for scan data
- `CreateEventW` / `SetEvent` / `ResetEvent` — async completion signaling
- `GetOverlappedResult` — overlapped I/O completion
- `CreateMutexW` / `OpenMutexW` — singleton server instance
- `CreateSemaphoreW` — request queue signaling

## CDB Structure & Dispatch

### CDB Format (from FlexColor.dll strings)
The CDB is passed as a byte array with explicit length:
```
Cdb: <hex bytes>
CdbLength: %i
```

The x86 firmware (fwcode.bin) reveals the scanner-side CDB layout:
```
identifier=%02Xh, message=%02Xh, command=%02Xh, cccmd=%02Xh,
lenmmsb=%02Xh, lenmsb=%02Xh, len=%02Xh, ccsubcmd=%02Xh
```

This is an 8+ byte vendor-extended CDB where:
- **identifier** — SCSI identifier (LUN/target)
- **message** — SCSI message code
- **command** — SCSI opcode (standard or vendor)
- **cccmd** — Camera Controller command (vendor sub-command)
- **lenmmsb/lenmsb/len** — 24-bit transfer length (most-significant, middle, least)
- **ccsubcmd** — Camera Controller sub-command

Error on malformed CDBs: `SCSI error: unknown CDB-length: %d`

### SCSI Commands (Named in FlexColor.dll)
FlexColor.dll uses an enum for high-level command dispatch:

| Enum | SCSI Opcode | Purpose |
|------|-------------|---------|
| `kHwiInquiry` | 0x12 (INQUIRY) | Device identification |
| `kHwiModeSense` | 0x1A (MODE SENSE 6) / 0x5A (MODE SENSE 10) | Read mode pages |
| `kHwiModeSelect` | 0x15 (MODE SELECT 6) / 0x55 (MODE SELECT 10) | Write mode pages |
| (Read10) | 0x28 (READ 10) | Read scan data (`Read10 res = %i`) |

### SRB (SCSI Request Block) Status Codes
```
SRB_STATUS_PENDING          — request in progress (async)
SRB_STATUS_SUCCESS          — completed successfully
SRB_STATUS_BUSY             — device busy, retry
SRB_STATUS_DATA_OVERRUN     — transfer length mismatch
SRB_STATUS_AUTOSENSE_VALID  — sense data available
SS_PENDING                  — equivalent pending state
```

### Data Direction Flags
```
SRB_DIR_IN    — target → host (read scan data)
SRB_DIR_OUT   — host → target (write mode pages)
SRB_DIR_SCSI  — direction determined by SCSI command (length==0)
```

### ASPI-to-IOCTL Translation
FlexColor.dll contains an ASPI compatibility layer (`IOCTL_IOCTL2Aspi`) that
translates legacy ASPI SRBs to modern DeviceIoControl calls:
- `pae->SrbStatus` — SRB status field
- `pae->Srb.TransferLength` — expected transfer length
- `dwBytesReturned` — actual bytes transferred

Sync validation: `pScsiScan->TransferLength != dwBytesReturned`

## Transport Paths

### Path 1: SCSIScan (primary, via HasDeviceLink64.dll)
```
FlexColor.dll
  → CHWInterfaceSCSIScanPC::CreateInterface - Launch HasDevice
  → SCSIScanClient::SCSICommandSend
  → HasDeviceLink64.dll
  → DeviceIoControl(\\.\scsiscan)
  → scsiscan.sys (kernel)
  → SCSI bus → scanner target
```

### Path 2: Direct SPTI/ASPI (fallback)
```
FlexColor.dll
  → CHWInterfaceSCSIPC::SendCommand
  → DeviceIoControl(IOCTL_SCSI_*)
  → Windows SCSI port driver
  → SCSI bus → scanner target
```

### Path 3: Virtual (offline)
```
FlexColor.dll
  → CHWInterfaceVirtual
  → TIFF file read (no hardware)
```

## Device Discovery

### Enumeration
- `CDeviceManagerPC` enumerates SCSI adapters: `Adapter: %d`
- Device list polling: `Checking the device list now!`
- Timer-based re-enumeration: `Restarting the check-the-device-list-timer again timeout is %d secs.`
- WM_DEVICECHANGE handling: `DBT_DEVNODES_CHANGED SKIPPED`

### Ghost Detection
- `4a.It's a scsi ghost device - just skip it` — phantom devices filtered

### INQUIRY-Based Identification
- `SendInquiryInfo` — sends INQUIRY CDB
- `HandlePeerStatusMessage:eInquiry` — processes INQUIRY response
- Uses InSink/OutSink pattern: `Require m_InSink`, `Got m_InSink`, `Close m_InSink`

### Protocol Negotiation
```
1.Current Imacon device is not accepted since the protocol is either wrong
or the hardware interface can't run it (dev.mode:%d)
CanRunFirewire:%d CanRunIOCTL:%d
```

This reveals **two transport protocols**: FireWire (1394/SBP-2) and IOCTL (SCSI).
The firmware selects based on hardware capability flags.

## Scanner-Side CDB Handling (from x86 firmware)

The scanner's x86 firmware (fwcode.bin) implements the SCSI target side:

### Command Reception
- `SCSI_CMDREG_ReceiveCommandSteps` — multi-step CDB receive with timeout
- `SCSI got cdb:%d, msg:%d, cmd:%d, cccmd:%d, csubcmd:%d` — dispatch logging
- `SCSI_CheckCondition:cdb->command=%d` — CHECK CONDITION generation

### Vendor Commands (CC = Camera Controller)
The scanner uses vendor-specific SCSI commands (opcodes 0xC0-0xFF range or
vendor-extended standard commands). The `cccmd` and `ccsubcmd` fields carry
the actual scanner operation:

| Category | Example Commands |
|----------|-----------------|
| Temperature | `SCSI_GetCurHRTemp`, `SCSI_GetLastHRTemp` |
| Lighting | `SCSI_SetBoxLight` |
| EEPROM | `SCSI_GetEEPROMData`, `SCSI_SetEEPROMData` |
| Status | `SCSI_GetCtrlStatus`, `SCSI_GetErrorStatus` |
| Reset | `SCSI_MasterReset`, `SCSIreset` |

### Carnival Back Commands
Camera backs use a separate command path:
- `Error: Carnival2000/2020 BACK CMD:` — back-side commands
- `Error: Carnival2000/2020 CTRL CMD:` — controller-side commands
- `Camera Cmd=%Xh, CCCmd=%Xh, CCSubCmd=%Xh` — hierarchical dispatch

## Mode Pages

### Mode Page Classes
FlexColor.dll defines mode page classes for structured SCSI MODE SENSE/SELECT:
- `CModePageDeviceID` — Device Identification page (page 0x83)
- `CModePageDeviceID2` — Extended Device ID
- `CModePageScannerStatus` — Scanner Status page

### Mode Page vtable (from Ghidra decompilation)
The `CModePage` base class (at vtable `CModePage::vftable`) provides:
- Constructor: sets vtable pointer, initializes page buffer
- Destructor: `FUN_70301410` — frees page buffer, optionally self-deletes
- Page buffer at `this+0x20` offset
- Page code/length at specific offsets within the buffer

### Mode Page Buffer Layout (from `mp_rw.c` decompilation)
```
offset 0x0B: 4-byte field (masked to 0 in one function)
offset 0x13: 4-byte field (set to 0xFFFFFFFF)
offset 0x17: 4-byte field (set to 0xFFFFFFFF)
offset 0x1F: 4-byte field (set to 0xFFFFFFFF)
```

These are SCSI mode page parameter fields (page code, page length, and
vendor-specific parameters).

## Scanner Parameters (Mode Page Contents)

From FlexColor.dll string references, mode pages carry:

| Parameter | Description |
|-----------|-------------|
| `CCDType` | CCD sensor model |
| `CCDWidth` | Active sensor width (pixels) |
| `CCDHeight` | Active sensor height (lines) |
| `CCDOrientation` | Sensor mounting (0°/180°) |
| `CCDSerialNumber` | Sensor serial |
| `ADCGain` | Analog gain setting |
| `ADCOffset` | Analog offset setting |
| `ExposureTime` | Integration time |
| `ExposeFromBack` | Exposure triggered by back |
| `FastCameraExpose` | Fast exposure mode |
| `WhiteBalance` | White balance setting |
| `RemoteExposure` | Remote trigger enabled |

## SBP-2 / FireWire Transport (Alternative)

The `7Sbp` and `+Sbp` string references in FlexColor.dll indicate SBP-2
(Serial Bus Protocol) support for FireWire-connected scanners:

- SBP-2 wraps SCSI CDBs inside 1394 transactions
- The ARM firmware (OSCodeCC.bin) implements the full SBP-2 target via the
  "Lynx" FireWire link FPGA
- CSR (Configuration and Status Register) space is used for device discovery
- Async packet DMA transfers scan data

## Debug Interface

FlexColor.dll includes a SCSI debug dialog:
- `.?AVCDlgScsiDbg@@` — `CDlgScsiDbg` class
- Allows manual CDB construction and sending
- Displays SRB status and sense data

## Summary

| Aspect | Implementation |
|--------|---------------|
| Host transport | DeviceIoControl → scsiscan.sys or direct SPTI |
| Bridge DLL | HasDeviceLink64.dll (SCSIScanClient/Server) |
| CDB format | Standard SCSI + vendor extensions (cccmd/ccsubcmd) |
| Standard opcodes | INQUIRY (0x12), MODE SENSE (0x1A/0x5A), MODE SELECT (0x15/0x55), READ 10 (0x28) |
| Vendor commands | Temperature, lighting, EEPROM, status, reset |
| Async model | Overlapped I/O with events, SRB_STATUS_PENDING polling |
| Alt transport | SBP-2 over FireWire (1394) via Lynx FPGA |
| Mode pages | DeviceID (0x83), ScannerStatus, vendor calibration pages |