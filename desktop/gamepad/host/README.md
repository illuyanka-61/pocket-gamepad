# PocketGamepad.HidMaestroHost (.NET 10 Helper Process)

This is the isolated `.NET 10` (`x64`) helper executable for **Milestone 5** that owns the `HIDMaestro 2.x` virtual controller lifecycle (`HMContext(HMBackend.Umdf2)` and `xbox-360-wired`).

## Phase A Status (Current)
- **Not yet compiled or driver-installed** (waiting for explicit user approval in **Phase B** to obtain/install `.NET 10 SDK`, `HIDMaestro.Core.dll`, and the HIDMaestro UMDF2 driver).
- While unbuilt or while the UMDF2 driver is not installed, PocketGamepad's Python receiver safely marks the virtual controller backend as `Unavailable` and continues running the WebSocket server and Tkinter live monitor normally.

## Stdin / Stdout JSON Protocol
- **`stdout`**: Strictly single-line JSON messages (`init_result`, `ack`, `error`).
- **`stderr`**: Human-readable diagnostic logs forwarded into PocketGamepad's logger.
- **`stdin`**: Line-delimited JSON commands from `HidMaestroBackend`:
  1. `init`: `{ "type": "init", "backend": "umdf2", "profile": "xbox-360-wired", "allowUsbipFallback": false }`
  2. `update`: `{ "type": "update", "buttons": {...}, "hatDegrees": null, "axes": {...} }`
  3. `reset`: `{ "type": "reset" }`
  4. `shutdown`: `{ "type": "shutdown" }`

## Fail-Safe Behavior
- Explicitly sets `HM_BACKEND=umdf2` and refuses non-UMDF2 initialization.
- Never silently calls `InstallDriver()` at runtime or falls back to USB/IP.
- On `reset`, `shutdown`, or `stdin` EOF (if the Python parent exits unexpectedly), immediately submits neutral inputs, disposes `HMController`, and disposes `HMContext`.
