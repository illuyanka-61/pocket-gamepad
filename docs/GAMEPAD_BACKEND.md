# Virtual Gamepad Backend Architecture (Milestone 5 — Phase A)

This document records the **Milestone 5 (Phase A)** implementation architecture using **HIDMaestro 2.x** with the **Windows 11 x64 UMDF2 backend** and **Xbox 360 wired profile** (`xbox-360-wired`).

## 1. Selected Configuration & Strict Boundaries

- **Backend:** HIDMaestro 2.x (`HMBackend.Umdf2` only, `HM_BACKEND=umdf2`)
- **Profile:** `"xbox-360-wired"` (`VID: 0x045E`, `PID: 0x028E`, `"Controller (XBOX 360 For Windows)"`)
- **Prohibited Fallbacks:** USB/IP (`HMBackend.Usbip`), VIIPER, `usbip-win2`, ViGEmBus, and vJoy are explicitly excluded. If UMDF2 is unavailable, PocketGamepad marks the backend `Unavailable` and keeps the WebSocket receiver and GUI fully operational.

## 2. Subprocess Helper Architecture

```text
ControllerStateManager (desktop/controller_state.py)
   │ listener callback
   ▼
desktop/gamepad/hidmaestro_backend.py (HidMaestroBackend)
   │ stdin / stdout: line-delimited JSON
   │ stderr: diagnostic logs -> PocketGamepad logger
   ▼
desktop/gamepad/host/PocketGamepad.HidMaestroHost (.NET 10 x64)
   │ HMContext(HMBackend.Umdf2) -> HMController("xbox-360-wired")
   ▼
HIDMaestro UMDF2 Driver (mshidumdf.sys + HIDMaestro.dll + HMXInput.dll)
```

### Protocol (`stdin` $\rightarrow$ Helper, `stdout` $\rightarrow$ Python)

1. **`init` (`stdin`):**
   ```json
   {"type":"init","backend":"umdf2","profile":"xbox-360-wired","allowUsbipFallback":false}
   ```
2. **`init_result` (`stdout`):**
   ```json
   {"type":"init_result","ok":true,"status":"active","backend":"umdf2","profile":"xbox-360-wired"}
   ```
   Or on missing driver / unbuilt binary:
   ```json
   {"type":"init_result","ok":false,"status":"unavailable","backend":"umdf2","profile":"xbox-360-wired","reason":"..."}
   ```
3. **`update` (`stdin`):**
   ```json
   {
     "type":"update",
     "buttons":{"a":false,"b":false,"x":false,"y":false,"lb":false,"rb":false,"start":false,"back":false,"guide":false},
     "hatDegrees":null,
     "axes":{"leftStickX":0.5,"leftStickY":0.5,"rightStickX":0.5,"rightStickY":0.5,"leftTrigger":0.0,"rightTrigger":0.0}
   }
   ```
4. **`reset` & `shutdown` (`stdin`):** Immediately sets neutral state, disposes `HMController` and `HMContext`, and emits `{"type":"ack","status":"closed"}`.

## 3. Controller-State Mapping (`map_controller_state_to_host_payload`)

- **Digital Buttons:** Mapped to `HMButton` flags (`A`, `B`, `X`, `Y`, `LeftBumper`, `RightBumper`, `Start`, `Back`, `Guide`).
- **D-Pad (4 booleans $\rightarrow$ `hatDegrees`):** Opposing keys cancel cleanly; resulting vector maps to `0.0` (Up), `45.0`, `90.0` (Right), `135.0`, `180.0` (Down), `225.0`, `270.0` (Left), `315.0`, or `null` when centered.
- **Joysticks (`[-1.0, 1.0]` $\rightarrow$ `[0.0, 1.0]` centered at `0.5`):**
  - `value = 0.5 + (axis * 0.5)`
  - Confirmed from `hidmaestro.org` examples: `[HMAxis.Y] = 0.0f` pushes the stick **Up**, `0.5f` centers, and `1.0f` pushes **Down** (matching PocketGamepad's `y = -1.0` Up / `+1.0` Down convention directly).
- **Triggers (`[0.0, 1.0]`):** Direct `leftTrigger` / `rightTrigger` pass-through (`0.0` released, `1.0` full pull).

## 4. Phase A vs. Phase B Boundaries

- **Completed in Phase A:** Python adapter (`desktop/gamepad/`), C# `.NET 10` helper source (`desktop/gamepad/host/`), GUI status display (`desktop/ui.py`), CLI `--backend` wiring (`desktop/main.py`), and driverless automated tests (`tests/test_milestone5_gamepad.py`).
- **Pending Phase B (Requires Explicit User Approval):**
  1. Installing **.NET 10 SDK** (`net10.0-windows10.0.26100.0`) on the Windows 11 laptop (currently only `.NET 9.0.13` Desktop Runtime is present).
  2. Placing/referencing official **HIDMaestro `v2.0.1+`** (`HIDMaestro.Core.dll`) in `desktop/gamepad/host/libs/` and building `PocketGamepad.HidMaestroHost.exe`.
  3. One-time Administrator UAC installation of the **HIDMaestro UMDF2 driver** and local `CN=HIDMaestroTestCert` certificate, followed by manual `joy.cpl` and polarity verification.
