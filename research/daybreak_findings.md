# FlexColor FCRP static RE findings

All addresses are VAs for image base `0x70000000`.

## Result

There is no client TCP byte sequence in `FlexColor.dll.orig` that reaches a
Scan3f handler, the CEvent parser, or `CTaskServerSaveFrom3f`.  The CNDK
socket receive path works, but its normal-message virtual target is an empty
`ret`.  The DLL also contains a complete CEvent callback path, but no
in-module TCP path invokes it.  The requested end-to-end template therefore
does not exist for this binary as shipped.

The 52-byte template in Q2 is the exact *would-be* CNDK carrier: it parses as
a CNDK type-11 buffer holding a valid `CEventScan3fRequest`, but it stops at
the empty normal-message handler.  It is included to make the negative result
reproducible and to distinguish it from a field/framing error.

## Q1 — two separate call graphs

### Actual TCP graph

The supplied receive chain ends in this normal-message operation:

```text
OnReceive -> 0x703e5a90 -> 0x703e7120 -> 0x703e6bb0 -> 0x703e6860
          -> 0x703e6400 -> 0x703e5b90
                                |
                                | id not -4, -3, or -2
                                v
                 [mgr->vtable + 0x0c](mgr, &CNDKMessage, user)
                                |
                                v
                    0x7072459c[3] = 0x703d2b50 -> ret
```

`0x703e5baa`–`0x703e5bb3` loads and calls virtual offset `+0x0c`.
`0x703d2b50` contains only `ret`.  There is no subsequent CEvent
construction, buffer extraction, or callback.  Thus every ordinary/positive
CNDK message is consumed before it can become a CEvent.

The special messages are independent of CEvent parsing:

* `-4` enters the error/disconnect path at `0x703e5bee`–`0x703e5bf2`.
* `-2` calls `0x703e53e0` at `0x703e5bba`.
* `-3` reads the first raw element dword at `0x703e5bc8`–`0x703e5bd0`, calls
  imported `GetTickCount`, subtracts that dword, and invokes manager virtual
  offset `+0x14` at `0x703e5bd6`–`0x703e5be5`.  This is the dynamic-evidence
  join/set-user-id operation, not an application Logon CEvent.

### The dormant CEvent graph

The Dlg does register itself as a `CEventParser`, but through a global:

1. `0x704ea2a7` obtains `dlg+0x74`; `0x704ea2ae` temporarily assigns the
   abstract `CEventParser` vtable; `0x704ea2b4` stores that address in global
   `0x70a3caac`; and `0x704ea2c9` installs Dlg vtable `0x7072474c`.
   This is not the `CWindowMessageQueue`.
2. Server setup writes callback address `0x703d2220` into the connection
   configuration record at `0x704e8f29`, then constructs the server via
   `0x703d4440` at `0x704e8f52`.
3. The callback/dispatcher `0x703d2220` requires a non-null buffer,
   `size > 0`, and global parser (`0x703d224b`–`0x703d2268`).  It calls
   parser virtual slot 2 (`0x703d2277`–`0x703d2289`) and then calls the real
   parse-and-instantiate factory `0x703d94d0` at `0x703d2291`–`0x703d2296`.
4. `0x703d94d0` requires `size >= 0x13`, parses the common header through
   `0x703d8d60`, selects a constructor from `0x703d9b58`, and routes the
   resulting event through dispatch table `0x703d2850`
   (`0x703d950b`–`0x703d957c`, `0x703d22bd`–`0x703d22c7`).

The relevant direct-call xrefs in `.text` are:

| Target | Direct in-module callers |
|---|---|
| `0x703d8e00` (base-only ParseEvent) | none |
| `0x703d7530` (CEventHeader buffer ctor) | `0x703d8e58` only |
| `0x703d8ea0` (numeric, no-buffer factory) | `0x7010773c`, `0x70177f55`, `0x704e7dae` |
| `0x703d94d0` (buffer parser/factory) | `0x703d2296` only |
| `0x703d2220` | wrapper `0x703d2211` only |

So `0x703d7530` is not a hidden socket decoder: its only direct caller is
the base-only `0x703d8e00` at `0x703d8e58`, and `0x703d8e00` has no direct
in-module caller.  `CFCRPConnection` is not a `CEventParser`: its vtable is
`0x70723dd4` with destructor `0x703d28d0`, while its copy constructor merely
copies connection state (`0x703d28f0`).  The only literal reference to
`0x703d2220` is the setup write at `0x704e8f29`; `0x703e5b90` never calls it.

This does not exclude an external module or a runtime-patched vtable calling
`0x703d2220`.  It does prove there is no such bridge inside the supplied DLL,
and the supplied live observation confirms that the `ret` target is active.

## Q2 — CEventScan3fRequest

### Wire type is `0x13`, not `0x15`

The parser's wire-to-class table proves that raw header `eventType=0x13`
(19) is `CEventScan3fRequest`:

* Entry 19 of `0x703d9b58` is `0x703d999e`, which calls constructor
  `0x703dfd00` at `0x703d99ba`–`0x703d99c0`.
* `0x703dfd00` installs vtable `0x70725578`, whose RTTI descriptor is
  `.?AVCEventScan3fRequest@@`, and stores `0x13` into header type byte `+0x15`
  at `0x703dfd68` and `0x703dfdb0`–`0x703dfdc5`.
* Entry 21 calls `0x703dc590` at `0x703d994e`–`0x703d9955`; its vtable
  `0x707252b8` is `CEventProgressRequest` and default type `0x15`
  (`0x703dc5f4`, `0x703dc648`).

The enum-name ordering quoted in the brief therefore does not describe this
parser's wire-to-class table.  Use the table/RTTI result for client bytes.

### Decoded object layout

`0x703dfd00` calls parser `0x703dbfe0`.  That routine parses the 19-byte
common header with `0x703d8d60`, then advances to `buffer+0x13` and reads:

| Wire offset | Encoding | Object offset | Static description |
|---:|---|---:|---|
| `0x00` | raw LE `u32` | `+0x04` | `userId` |
| `0x04` | raw LE `u32` | `+0x08` | `numElems` |
| `0x08` | `u8` | `+0x0c` | `dataType` (normally `0x0b`) |
| `0x09` | raw LE `u32` | `+0x10` | `eventSize` |
| `0x0d` | `u8` | `+0x14` | version |
| `0x0e` | `u8` | `+0x15` | Scan3f request: `0x13` |
| `0x0f` | BE `u32` | `+0x18` | token (`ntohl` in `0x703d8d60`) |
| `0x13`, `0x17`, `0x1b` | three BE `u32`s | `+0x24`, `+0x28`, `+0x2c` | Scan dwords 0–2 |
| `0x1f` onward | four `u16` BE length + byte-string fields | `+0x30`, `+0x4c`, `+0x68`, `+0x84` | Scan strings 0–3 |

The three conversions are at `0x703dc014`, `0x703dc029`, and `0x703dc040`.
The four string reads are at `0x703dc04e`–`0x703dc076`; helper `0x703d84e0`
reads a BE 16-bit count, while serializer `0x703d7ba0` writes `htons(length)`
and exactly the bytes.  This code supplies no semantic names or validation for
the three integers/four strings, so only the neutral names are justified.

The minimum 39-byte event, with all three dwords and all strings empty, is:

```text
ff ff ff ff                         userId = -1, raw LE
01 00 00 00                         numElems = 1, raw LE
0b                                  dataType
27 00 00 00                         eventSize = 39, raw LE
01                                  version
13                                  eventType = Scan3f request
00 00 00 00                         token, BE
00 00 00 00  00 00 00 00  00 00 00 00    three BE u32s
00 00  00 00  00 00  00 00                 four empty BE strings
```

CNDK type 11 is a raw buffer: `0x703e4b34`–`0x703e4bbd` selects it and
`0x703e1f60` writes a LE `u32` length then the bytes.  The exact 52-byte CNDK
carrier (`id=1`, `count=1`, type 11, length `0x27`) is therefore:

```text
01 00 00 00 01 00 00 00 0b 27 00 00 00
ff ff ff ff 01 00 00 00 0b 27 00 00 00 01 13 00 00 00 00
00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00
```

It reaches `0x703e5b90` but then reaches `0x703d2b50` and returns.  It cannot
reach `0x703d2220`, the Scan parser, or a task through TCP.

Even an external direct invocation of `0x703d2220` would not trigger
SaveFrom3f.  Raw type 19 selects `0x703d2850[18] = 0x703d2680`, which invokes
Dlg vtable offset `+0x5c` (slot 23).  Dlg slot 23 is `0x704ead00`; it only
conditionally queues/notifies through `0x704e73d0` and `0x7017cf90`, and does
not call central dispatcher `0x704e8cb0`.

`0x704e7e70` is a separate central routine that builds a Scan3f response and
sends through `0x703d5090` (`0x704e7eca`–`0x704e7f6d`); it has no access to
`[serverMgr+0x1a0c]`.  The task really is created and started:
`0x70438aa0` sets PC task vtable `0x707086dc`, stores it at
`[serverMgr+0x1a0c]`, and starts it at `0x70438c01`–`0x70438c3f`.  Static uses
of that field are only lifecycle accesses at `0x70438391`, `0x70438a38`,
`0x70438c0b`, `0x70438c2b`, and `0x70438c60`, not CNDK/CEvent dispatch.

## Q3 — Logon CEvent and actual TCP admission

Parser-table entry 1 constructs `CEventLogonRequest` at `0x703d9583` and
calls `0x703dd290`.  Its parser `0x703dd4a0` reads, after the common header:

```text
buffer+0x13  u8       logon flag/mode (object +0x24)
buffer+0x14  u16 BE   string byte length
then         bytes    string/name (object +0x28)
```

The flag read is at `0x703dd4c8`–`0x703dd4d7`, string read at
`0x703dd4d8`–`0x703dd4dc`, and serializer at `0x703dd647`–`0x703dd680`.
The size is `0x16 + stringLength` according to `0x703dd690`–`0x703dd6aa`.
No authentication or session-table mutation occurs in this parsing routine.

An empty-name CEvent Logon (22 bytes) is:

```text
ff ff ff ff 01 00 00 00 0b 16 00 00 00 01 01 00 00 00 00 01 00 00
```

The corresponding CNDK carrier is:

```text
01 00 00 00 01 00 00 00 0b 16 00 00 00
ff ff ff ff 01 00 00 00 0b 16 00 00 00 01 01 00 00 00 00 01 00 00
```

Like the Scan carrier, it is swallowed by `0x703d2b50`; it cannot admit a
TCP session.  The TCP-level admission frame is the special CNDK `id=-3`
message, using a non-10/non-11 raw element:

```text
fd ff ff ff                         id = -3, LE
01 00 00 00                         count = 1
00                                  raw element type (0 is one valid choice)
NN NN NN NN                         first raw dword: client nonce/input
00 00 00 00                         second raw dword (not read by 0x703e5b90)
```

At `0x703e5bc8`–`0x703e5bd0`, the first dword is loaded from the element
`+4` field.  The server derives `GetTickCount() - nonce` and passes it to the
manager join virtual at `0x703e5bd6`–`0x703e5be5`; the client does not select
the final server user ID directly.  This is the supplied live-evidence user
bootstrap, but it does not make positive CNDK messages bypass the stub.

## Confidence and open boundary

* High: the reachability result, registration global, CNDK type-11 wrapper,
  Scan wire layout/type correction, Logon layout, and task non-reachability
  are supported by the instructions cited above.
* Medium only for Scan field semantics: the parser establishes three BE
  dwords and four counted strings, but supplies no business names/validation.
* An external module or runtime-patched server vtable could call internal
  `0x703d2220`.  That condition is outside this static DLL; no such bridge or
  SaveFrom3f task route exists in the supplied binary.
