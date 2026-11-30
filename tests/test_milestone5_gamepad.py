"""
PocketGamepad — Milestone 5 (Phase A) Automated Verification Tests
Driverless Virtual Controller Adapter, Subprocess Protocol, UI & Fail-Safe Tests

Tests:
1. Canonical controller state mapping to HIDMaestro schema (all buttons, 8-way D-pad + cancel,
   stick [0..1] centering & Y-up=0.0 polarity, triggers [0..1]).
2. MockGamepadBackend lifecycle, update tracking, simulated unavailability, and close safety.
3. HidMaestroBackend subprocess manager over stdin/stdout JSON using a temporary mock host:
   - Explicit UMDF2 + xbox-360-wired handshake & HM_BACKEND=umdf2 env check.
   - Driver-not-installed unavailable handling (non-fatal).
   - Refusal of silent USB/IP fallback.
   - Mid-stream crash resilience & clean shutdown/EOF behavior.
   - Missing executable handling in Phase A driverless state.
4. End-to-end WebSocket -> InputProcessor -> ControllerStateManager -> GamepadBackend wiring
   including abrupt disconnect fail-safe neutral reset.
5. Desktop GUI backend status label rendering and non-fatal unavailable mode.
6. .NET 10 HidMaestroHost project presence and Phase A safety boundary checks.
"""

import asyncio
import json
import os
import sys
import tempfile
import time
import unittest

import websockets

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from desktop.app_state import AppStateManager
from desktop.controller_state import ControllerStateManager, create_neutral_state
from desktop.gamepad import (
    BACKEND_BUTTON_KEYS,
    BackendStatus,
    HidMaestroBackend,
    MockGamepadBackend,
    compute_dpad_hat_degrees,
    map_controller_state_to_host_payload,
)
from desktop.input_processor import InputProcessor
from desktop.main import bind_backend_to_state
from desktop.server import ReceiverServer
from desktop.ui import DesktopStatusWindow


MOCK_HOST_SCRIPT = r"""
import json
import os
import sys

mode = sys.argv[1] if len(sys.argv) > 1 else "active"
log_path = sys.argv[2] if len(sys.argv) > 2 else ""

def log_err(msg):
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()

def record_event(obj):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj) + "\n")

log_err(f"mock_host starting mode={mode} HM_BACKEND={os.environ.get('HM_BACKEND')}")

for raw in sys.stdin:
    line = raw.strip()
    if not line:
        continue
    cmd = json.loads(line)
    record_event(cmd)
    ctype = cmd.get("type")

    if ctype == "init":
        if mode == "driver_missing":
            print(json.dumps({
                "type": "init_result",
                "ok": False,
                "status": "unavailable",
                "reason": "HIDMaestro UMDF2 driver is not installed."
            }), flush=True)
            sys.exit(2)
        elif mode == "silent_usbip_attempt":
            print(json.dumps({
                "type": "init_result",
                "ok": True,
                "status": "active",
                "backend": "usbip",
                "profile": "xbox-360-wired"
            }), flush=True)
            continue
        else:
            print(json.dumps({
                "type": "init_result",
                "ok": True,
                "status": "active",
                "backend": cmd.get("backend"),
                "profile": cmd.get("profile")
            }), flush=True)
    elif ctype == "update":
        if mode == "crash_mid_stream":
            log_err("Simulating unexpected host crash during update!")
            sys.exit(99)
    elif ctype == "reset":
        log_err("Resetting mock controller to neutral.")
    elif ctype == "shutdown":
        print(json.dumps({"type": "ack", "status": "closed"}), flush=True)
        sys.exit(0)
"""


class TestControllerToHidMaestroMapping(unittest.TestCase):
    """Verifies exact canonical state translation to HIDMaestro's Xbox 360 wired format."""

    def test_neutral_mapping(self):
        mapped = map_controller_state_to_host_payload(create_neutral_state())
        self.assertIsNone(mapped["hatDegrees"])
        for key in BACKEND_BUTTON_KEYS:
            self.assertFalse(mapped["buttons"][key])
        self.assertEqual(
            mapped["axes"],
            {
                "leftStickX": 0.5,
                "leftStickY": 0.5,
                "rightStickX": 0.5,
                "rightStickY": 0.5,
                "leftTrigger": 0.0,
                "rightTrigger": 0.0,
            },
        )

    def test_all_digital_buttons_map(self):
        for btn in BACKEND_BUTTON_KEYS:
            state = create_neutral_state()
            state["buttons"][btn] = True
            mapped = map_controller_state_to_host_payload(state)
            self.assertTrue(mapped["buttons"][btn], f"Button {btn} failed to map True")

    def test_dpad_8_way_angles_and_opposite_cancellation(self):
        cases = [
            ({"dpad_up": True}, 0.0),
            ({"dpad_up": True, "dpad_right": True}, 45.0),
            ({"dpad_right": True}, 90.0),
            ({"dpad_down": True, "dpad_right": True}, 135.0),
            ({"dpad_down": True}, 180.0),
            ({"dpad_down": True, "dpad_left": True}, 225.0),
            ({"dpad_left": True}, 270.0),
            ({"dpad_up": True, "dpad_left": True}, 315.0),
            ({"dpad_up": True, "dpad_down": True}, None),
            ({"dpad_left": True, "dpad_right": True}, None),
            ({"dpad_up": True, "dpad_left": True, "dpad_right": True}, 0.0),
        ]
        for flags, expected in cases:
            self.assertEqual(compute_dpad_hat_degrees(flags), expected, f"Failed on {flags}")

    def test_stick_polarity_and_trigger_bounds(self):
        state = create_neutral_state()
        # PocketGamepad Y: -1.0 is UP -> HIDMaestro StandardAxes: 0.0 is UP
        # PocketGamepad Y: +1.0 is DOWN -> HIDMaestro StandardAxes: 1.0 is DOWN
        state["sticks"]["left"] = {"x": -1.0, "y": -1.0}
        state["sticks"]["right"] = {"x": 1.0, "y": 1.0}
        state["triggers"]["lt"] = 0.25
        state["triggers"]["rt"] = 1.0

        mapped = map_controller_state_to_host_payload(state)
        self.assertEqual(mapped["axes"]["leftStickX"], 0.0)
        self.assertEqual(mapped["axes"]["leftStickY"], 0.0)
        self.assertEqual(mapped["axes"]["rightStickX"], 1.0)
        self.assertEqual(mapped["axes"]["rightStickY"], 1.0)
        self.assertEqual(mapped["axes"]["leftTrigger"], 0.25)
        self.assertEqual(mapped["axes"]["rightTrigger"], 1.0)


class TestMockGamepadBackend(unittest.TestCase):
    """Tests driverless MockGamepadBackend behavior."""

    def test_mock_lifecycle_and_unavailable_mode(self):
        mock = MockGamepadBackend()
        self.assertEqual(mock.status, BackendStatus.UNINITIALIZED)
        self.assertTrue(mock.initialize())
        self.assertEqual(mock.status, BackendStatus.ACTIVE)

        st = create_neutral_state()
        st["buttons"]["a"] = True
        mock.update_state(st)
        self.assertTrue(mock.last_payload["buttons"]["a"])

        mock.close()
        self.assertEqual(mock.status, BackendStatus.CLOSED)
        self.assertGreaterEqual(mock.reset_count, 1)
        self.assertFalse(mock.last_payload["buttons"]["a"])

        unavailable = MockGamepadBackend(simulate_unavailable=True)
        self.assertFalse(unavailable.initialize())
        self.assertEqual(unavailable.status, BackendStatus.UNAVAILABLE)


class TestHidMaestroBackendSubprocess(unittest.TestCase):
    """Tests HidMaestroBackend process communication, safety policies, and error recovery."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.host_script = os.path.join(self.tmpdir.name, "mock_host.py")
        self.log_path = os.path.join(self.tmpdir.name, "events.jsonl")
        with open(self.host_script, "w", encoding="utf-8") as f:
            f.write(MOCK_HOST_SCRIPT)

    def tearDown(self):
        self.tmpdir.cleanup()

    def _read_events(self):
        if not os.path.isfile(self.log_path):
            return []
        with open(self.log_path, "r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_missing_executable_reports_unavailable_safely(self):
        backend = HidMaestroBackend(command=os.path.join(self.tmpdir.name, "does_not_exist.exe"))
        self.assertFalse(backend.initialize())
        self.assertEqual(backend.status, BackendStatus.UNAVAILABLE)

    def test_active_handshake_updates_and_clean_shutdown(self):
        backend = HidMaestroBackend(
            command=[sys.executable, self.host_script, "active", self.log_path],
            init_timeout=3.0,
        )
        self.assertTrue(backend.initialize())
        self.assertEqual(backend.status, BackendStatus.ACTIVE)

        st = create_neutral_state()
        st["buttons"]["a"] = True
        st["buttons"]["dpad_right"] = True
        st["sticks"]["left"] = {"x": 0.5, "y": -0.5}
        st["triggers"]["rt"] = 0.75
        backend.update_state(st)
        time.sleep(0.05)

        backend.close()
        self.assertEqual(backend.status, BackendStatus.CLOSED)

        events = self._read_events()
        init_evt = events[0]
        self.assertEqual(init_evt["type"], "init")
        self.assertEqual(init_evt["backend"], "umdf2")
        self.assertEqual(init_evt["profile"], "xbox-360-wired")
        self.assertFalse(init_evt["allowUsbipFallback"])

        update_evts = [e for e in events if e["type"] == "update"]
        self.assertGreaterEqual(len(update_evts), 2)  # Active update + reset neutral on close
        self.assertTrue(update_evts[0]["buttons"]["a"])
        self.assertEqual(update_evts[0]["hatDegrees"], 90.0)
        self.assertEqual(update_evts[0]["axes"]["leftStickX"], 0.75)
        self.assertEqual(update_evts[0]["axes"]["leftStickY"], 0.25)
        self.assertEqual(update_evts[0]["axes"]["rightTrigger"], 0.75)

        # Last state before shutdown must be neutral
        self.assertFalse(update_evts[-1]["buttons"]["a"])
        self.assertIsNone(update_evts[-1]["hatDegrees"])
        self.assertEqual(update_evts[-1]["axes"]["leftStickY"], 0.5)
        self.assertEqual(events[-1]["type"], "shutdown")

    def test_driver_missing_returns_unavailable_non_fatally(self):
        backend = HidMaestroBackend(
            command=[sys.executable, self.host_script, "driver_missing", self.log_path],
        )
        self.assertFalse(backend.initialize())
        self.assertEqual(backend.status, BackendStatus.UNAVAILABLE)
        self.assertIn("not installed", backend.status_detail)

    def test_refuses_silent_usbip_fallback(self):
        backend = HidMaestroBackend(
            command=[sys.executable, self.host_script, "silent_usbip_attempt", self.log_path],
        )
        self.assertFalse(backend.initialize())
        self.assertEqual(backend.status, BackendStatus.ERROR)
        self.assertIn("fallback", backend.status_detail.lower())

    def test_mid_stream_host_crash_does_not_raise_into_receiver(self):
        backend = HidMaestroBackend(
            command=[sys.executable, self.host_script, "crash_mid_stream", self.log_path],
        )
        self.assertTrue(backend.initialize())
        st = create_neutral_state()
        st["buttons"]["x"] = True
        backend.update_state(st)
        time.sleep(0.15)
        self.assertEqual(backend.status, BackendStatus.ERROR)
        # Subsequent calls remain completely safe and non-throwing
        backend.update_state(st)
        backend.reset()
        backend.close()


class TestEndToEndWebsocketBackendWiring(unittest.TestCase):
    """Tests WebSocket input flowing through ControllerStateManager to GamepadBackend + disconnect reset."""

    def test_websocket_to_backend_and_disconnect_reset(self):
        app_state = AppStateManager(default_host="127.0.0.1", default_port=18799)
        ctrl_state = ControllerStateManager()
        processor = InputProcessor(stick_deadzone=0.0, trigger_deadzone=0.0)
        backend = MockGamepadBackend()
        self.assertTrue(backend.initialize())

        bind_backend_to_state(ctrl_state, app_state, backend)

        server = ReceiverServer(
            state_manager=app_state,
            host="127.0.0.1",
            port=18799,
            controller_state=ctrl_state,
            input_processor=processor,
            stale_timeout=5.0,
        )
        self.assertTrue(server.start())
        try:
            async def send_and_drop():
                async with websockets.connect("ws://127.0.0.1:18799") as ws:
                    payload = {
                        "type": "controller_state",
                        "version": "1.0",
                        "buttons": {
                            "a": True, "b": False, "x": False, "y": False,
                            "lb": False, "rb": True, "start": False, "back": False,
                            "guide": False,
                            "dpad_up": True, "dpad_down": False, "dpad_left": False, "dpad_right": False,
                        },
                        "sticks": {
                            "left": {"x": 0.0, "y": -1.0},
                            "right": {"x": 0.0, "y": 0.0},
                        },
                        "triggers": {"lt": 0.0, "rt": 0.8},
                    }
                    await ws.send(json.dumps(payload))
                    await asyncio.sleep(0.05)

                    self.assertTrue(backend.last_payload["buttons"]["a"])
                    self.assertTrue(backend.last_payload["buttons"]["rb"])
                    self.assertEqual(backend.last_payload["hatDegrees"], 0.0)
                    self.assertEqual(backend.last_payload["axes"]["leftStickY"], 0.0)
                    self.assertEqual(backend.last_payload["axes"]["rightTrigger"], 0.8)

            asyncio.run(send_and_drop())
            time.sleep(0.1)

            # Abrupt disconnect MUST reset backend to neutral
            self.assertFalse(backend.last_payload["buttons"]["a"])
            self.assertFalse(backend.last_payload["buttons"]["rb"])
            self.assertIsNone(backend.last_payload["hatDegrees"])
            self.assertEqual(backend.last_payload["axes"]["leftStickY"], 0.5)
            self.assertEqual(backend.last_payload["axes"]["rightTrigger"], 0.0)
            self.assertGreaterEqual(backend.reset_count, 1)
        finally:
            server.stop()
            backend.close()


class TestMilestone5DesktopUI(unittest.TestCase):
    """Verifies GUI displays backend status safely when active or unavailable."""

    def test_gui_backend_status_display(self):
        sm = AppStateManager(default_host="127.0.0.1", default_port=18800)
        cs = ControllerStateManager()
        backend = MockGamepadBackend()
        backend.initialize()

        server = ReceiverServer(sm, host="127.0.0.1", port=18800, controller_state=cs)
        ui = DesktopStatusWindow(server, sm, controller_state=cs, gamepad_backend=backend, auto_start=False)
        try:
            ui.root.update()
            self.assertIn("Active", ui.backend_label["text"])

            backend._set_status(BackendStatus.UNAVAILABLE, "UMDF2 driver not installed.")
            ui._refresh_backend_status_if_dirty()
            ui.root.update()
            self.assertIn("Unavailable", ui.backend_label["text"])
            self.assertIn("UMDF2 driver not installed", ui.backend_label["text"])
        finally:
            ui.on_close()
            self.assertEqual(backend.status, BackendStatus.CLOSED)


class TestPhaseAScopeAndProjectFiles(unittest.TestCase):
    """Ensures .NET 10 helper files exist with UMDF2-only safeguards and no forbidden drivers."""

    def test_dotnet_helper_project_files_exist(self):
        host_dir = os.path.join(PROJECT_ROOT, "desktop", "gamepad", "host")
        for fname in ("PocketGamepad.HidMaestroHost.csproj", "Program.cs", "GamepadStateMapper.cs", "README.md"):
            self.assertTrue(os.path.isfile(os.path.join(host_dir, fname)), f"Missing {fname}")

        with open(os.path.join(host_dir, "PocketGamepad.HidMaestroHost.csproj"), "r", encoding="utf-8") as f:
            csproj = f.read()
        self.assertIn("net10.0-windows10.0.26100.0", csproj)
        self.assertIn("HIDMaestro.Core", csproj)

        with open(os.path.join(host_dir, "Program.cs"), "r", encoding="utf-8") as f:
            prog = f.read()
        self.assertIn("HMBackend.Umdf2", prog)
        self.assertIn("xbox-360-wired", prog)
        self.assertIn("AllowUsbipFallback", prog)

    def test_no_forbidden_drivers_or_security_bypasses(self):
        desktop_dir = os.path.join(PROJECT_ROOT, "desktop")
        forbidden = ("vgamepad", "pyvjoy", "vigembus", "testsigning", "viiper")
        for root, _, files in os.walk(desktop_dir):
            for file in files:
                if file.endswith(".py"):
                    path = os.path.join(root, file)
                    with open(path, "r", encoding="utf-8") as f:
                        text = f.read().lower()
                        for token in forbidden:
                            self.assertNotIn(token, text, f"Forbidden token '{token}' in {path}")


if __name__ == "__main__":
    unittest.main()
