"""
PocketGamepad — Milestone 4 Automated Verification Tests
Controller Input Processing, Validation, Normalization, Disconnect Safety & GUI

Tests:
1. Canonical ControllerStateManager (neutral defaults, updates, reset, thread-safe listeners).
2. InputProcessor validation (all 13 digital buttons, sticks, triggers, types, unknown keys).
3. InputProcessor safety (NaN, Infinity, -Infinity, bool-as-number, out-of-range rejection).
4. Analog normalization (circular clamping, Y-axis sign, radial & trigger dead zones).
5. End-to-end live WebSocket streaming (buttons, simultaneous inputs, sticks, triggers).
6. End-to-end disconnect safety (abrupt disconnect & stale heartbeat timeout reset to neutral).
7. Reconnection always starts from a clean neutral state.
8. Live Tkinter Desktop GUI controller state display & reset updates.
9. Strict Milestone 4 scope isolation check.
"""

import asyncio
import copy
import json
import math
import os
import sys
import threading
import time
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import websockets
from desktop.app_state import AppStateManager, ReceiverState
from desktop.controller_state import (
    ALL_DIGITAL_BUTTONS,
    CORE_DIGITAL_BUTTONS,
    ControllerStateManager,
    create_neutral_state,
)
from desktop.input_processor import InputProcessor, InputValidationError
from desktop.server import ReceiverServer
from desktop.ui import DesktopStatusWindow


def make_valid_payload(**overrides) -> dict:
    """Builds a valid neutral controller_state JSON payload with optional overrides."""
    state = create_neutral_state()
    payload = {
        "type": "controller_state",
        "version": "1.0",
        "timestamp": 1700000000.0,
        "buttons": state["buttons"],
        "sticks": state["sticks"],
        "triggers": state["triggers"],
    }
    for key, val in overrides.items():
        payload[key] = val
    return payload


class TestControllerStateManager(unittest.TestCase):
    """Tests canonical desktop controller state model and thread safety."""

    def test_starts_neutral_and_deep_copies(self):
        mgr = ControllerStateManager()
        self.assertTrue(mgr.is_neutral())

        snap = mgr.get_state()
        snap["buttons"]["a"] = True
        snap["sticks"]["left"]["x"] = 0.9
        # Mutating returned snapshot must not affect internal state
        self.assertTrue(mgr.is_neutral())

    def test_update_and_reset_notifications(self):
        mgr = ControllerStateManager()
        observed = []
        mgr.add_listener(lambda st: observed.append(copy.deepcopy(st)))

        target = create_neutral_state()
        target["buttons"]["a"] = True
        target["sticks"]["left"] = {"x": 0.5, "y": -0.75}
        target["triggers"]["rt"] = 0.8

        changed = mgr.update_state(target)
        self.assertTrue(changed)
        self.assertFalse(mgr.is_neutral())
        self.assertEqual(len(observed), 1)
        self.assertTrue(observed[0]["buttons"]["a"])

        # Identical update should not fire duplicate listener callbacks
        changed_again = mgr.update_state(target)
        self.assertFalse(changed_again)
        self.assertEqual(len(observed), 1)

        # Reset returns everything to neutral and notifies listeners
        mgr.reset_to_neutral("test_reset")
        self.assertTrue(mgr.is_neutral())
        self.assertEqual(len(observed), 2)
        self.assertFalse(observed[1]["buttons"]["a"])
        self.assertEqual(observed[1]["sticks"]["left"], {"x": 0.0, "y": 0.0})
        self.assertEqual(observed[1]["triggers"]["rt"], 0.0)


class TestInputProcessor(unittest.TestCase):
    """Tests validation rules, range checks, dead zones, and clamping."""

    def setUp(self):
        self.exact_processor = InputProcessor(stick_deadzone=0.0, trigger_deadzone=0.0)
        self.deadzone_processor = InputProcessor(stick_deadzone=0.10, trigger_deadzone=0.05)

    def test_every_digital_button_individual_press_and_release(self):
        for btn in ALL_DIGITAL_BUTTONS:
            payload = make_valid_payload()
            payload["buttons"][btn] = True
            norm = self.exact_processor.validate_and_normalize(payload)
            self.assertTrue(norm["buttons"][btn], f"Button {btn} failed to register True")

            for other in ALL_DIGITAL_BUTTONS:
                if other != btn:
                    self.assertFalse(norm["buttons"][other])

            # Release
            payload["buttons"][btn] = False
            norm_rel = self.exact_processor.validate_and_normalize(payload)
            self.assertFalse(norm_rel["buttons"][btn], f"Button {btn} failed to release")

    def test_optional_guide_defaults_false_if_omitted(self):
        payload = make_valid_payload()
        del payload["buttons"]["guide"]
        norm = self.exact_processor.validate_and_normalize(payload)
        self.assertIn("guide", norm["buttons"])
        self.assertFalse(norm["buttons"]["guide"])

    def test_simultaneous_buttons_sticks_and_triggers(self):
        payload = make_valid_payload()
        payload["buttons"]["a"] = True
        payload["buttons"]["lb"] = True
        payload["buttons"]["dpad_up"] = True
        payload["buttons"]["start"] = True
        payload["sticks"]["left"] = {"x": -0.45, "y": -0.60}  # Negative Y = Up
        payload["sticks"]["right"] = {"x": 0.30, "y": 0.80}  # Positive Y = Down
        payload["triggers"]["lt"] = 0.25
        payload["triggers"]["rt"] = 0.95

        norm = self.exact_processor.validate_and_normalize(payload)
        self.assertTrue(norm["buttons"]["a"])
        self.assertTrue(norm["buttons"]["lb"])
        self.assertTrue(norm["buttons"]["dpad_up"])
        self.assertTrue(norm["buttons"]["start"])
        self.assertEqual(norm["sticks"]["left"], {"x": -0.45, "y": -0.6})
        self.assertEqual(norm["sticks"]["right"], {"x": 0.3, "y": 0.8})
        self.assertEqual(norm["triggers"]["lt"], 0.25)
        self.assertEqual(norm["triggers"]["rt"], 0.95)

    def test_circular_stick_clamping_and_deadzone(self):
        # Corner diagonal (0.9, 0.9) has magnitude ~1.27 > 1.0 -> must normalize inside unit circle
        payload = make_valid_payload()
        payload["sticks"]["left"] = {"x": 0.9, "y": 0.9}
        norm = self.exact_processor.validate_and_normalize(payload)
        lx = norm["sticks"]["left"]["x"]
        ly = norm["sticks"]["left"]["y"]
        mag = math.hypot(lx, ly)
        self.assertLessEqual(mag, 1.0001)
        self.assertAlmostEqual(mag, 1.0, places=3)

        # Deadzone suppresses small micro-jitter inside threshold (0.10)
        payload["sticks"]["left"] = {"x": 0.05, "y": -0.04}
        payload["triggers"]["lt"] = 0.03
        dz_norm = self.deadzone_processor.validate_and_normalize(payload)
        self.assertEqual(dz_norm["sticks"]["left"], {"x": 0.0, "y": 0.0})
        self.assertEqual(dz_norm["triggers"]["lt"], 0.0)

        # Smooth scaling outside deadzone: (0.55 on 0.10..1.0) -> (0.55-0.10)/0.90 = 0.50
        payload["sticks"]["left"] = {"x": 0.55, "y": 0.0}
        payload["triggers"]["rt"] = 1.0
        dz_scaled = self.deadzone_processor.validate_and_normalize(payload)
        self.assertAlmostEqual(dz_scaled["sticks"]["left"]["x"], 0.5, places=3)
        self.assertEqual(dz_scaled["triggers"]["rt"], 1.0)

    def test_rejects_malformed_structures_and_unknown_controls(self):
        invalid_cases = [
            "not-a-dict",
            ["list"],
            {"type": "wrong_type"},
            make_valid_payload(extra_field=123),
            make_valid_payload(version="9.9"),
            {k: v for k, v in make_valid_payload().items() if k != "buttons"},
            {k: v for k, v in make_valid_payload().items() if k != "sticks"},
            {k: v for k, v in make_valid_payload().items() if k != "triggers"},
        ]
        for bad in invalid_cases:
            with self.assertRaises(InputValidationError):
                self.exact_processor.validate_and_normalize(bad)

        # Unknown button
        p1 = make_valid_payload()
        p1["buttons"]["turbo_macro"] = True
        with self.assertRaises(InputValidationError):
            self.exact_processor.validate_and_normalize(p1)

        # Missing required button
        p2 = make_valid_payload()
        del p2["buttons"]["a"]
        with self.assertRaises(InputValidationError):
            self.exact_processor.validate_and_normalize(p2)

        # Unknown stick
        p3 = make_valid_payload()
        p3["sticks"]["middle"] = {"x": 0.0, "y": 0.0}
        with self.assertRaises(InputValidationError):
            self.exact_processor.validate_and_normalize(p3)

        # Unknown trigger
        p4 = make_valid_payload()
        p4["triggers"]["zt"] = 0.5
        with self.assertRaises(InputValidationError):
            self.exact_processor.validate_and_normalize(p4)

    def test_rejects_invalid_types_nan_infinity_and_out_of_range(self):
        # Non-boolean button values
        for bad_bool in (1, 0, "true", None, 1.0):
            p = make_valid_payload()
            p["buttons"]["a"] = bad_bool
            with self.assertRaises(InputValidationError):
                self.exact_processor.validate_and_normalize(p)

        # Non-numeric, NaN, Infinity, and bool values for sticks
        for bad_num in ("0.5", None, True, False, float("nan"), float("inf"), float("-inf")):
            p_stick = make_valid_payload()
            p_stick["sticks"]["left"]["x"] = bad_num
            with self.assertRaises(InputValidationError):
                self.exact_processor.validate_and_normalize(p_stick)

            p_trig = make_valid_payload()
            p_trig["triggers"]["lt"] = bad_num
            with self.assertRaises(InputValidationError):
                self.exact_processor.validate_and_normalize(p_trig)

        # Out-of-range stick values
        for bad_axis in (-1.5, 1.5, 99.0, -2.0):
            p = make_valid_payload()
            p["sticks"]["right"]["y"] = bad_axis
            with self.assertRaises(InputValidationError):
                self.exact_processor.validate_and_normalize(p)

        # Out-of-range trigger values
        for bad_trig in (-0.1, -1.0, 1.2, 5.0):
            p = make_valid_payload()
            p["triggers"]["rt"] = bad_trig
            with self.assertRaises(InputValidationError):
                self.exact_processor.validate_and_normalize(p)


class TestEndToEndControllerWebSocket(unittest.TestCase):
    """Integration tests over live local WebSocket between simulated phone and desktop receiver."""

    def setUp(self):
        self.app_state = AppStateManager(default_host="127.0.0.1", default_port=18795)
        self.controller_state = ControllerStateManager()
        self.input_processor = InputProcessor(stick_deadzone=0.0, trigger_deadzone=0.0)
        self.server = ReceiverServer(
            state_manager=self.app_state,
            host="127.0.0.1",
            port=18795,
            controller_state=self.controller_state,
            input_processor=self.input_processor,
            stale_timeout=5.0,
        )
        self.assertTrue(self.server.start())
        self.uri = "ws://127.0.0.1:18795"

    def tearDown(self):
        if self.server.is_running:
            self.server.stop(timeout=2.0)

    def test_stream_all_controls_and_disconnect_safety(self):
        async def run_scenario():
            async with websockets.connect(self.uri) as ws:
                # 1. Existing Milestone 3 handshake still works
                await ws.send(json.dumps({"type": "hello", "client": "TestM4"}))
                welcome = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
                self.assertEqual(welcome["type"], "welcome")

                # 2. Press every button, hold simultaneous sticks + triggers
                payload = make_valid_payload()
                for btn in CORE_DIGITAL_BUTTONS:
                    payload["buttons"][btn] = True
                payload["sticks"]["left"] = {"x": -0.75, "y": -0.5}
                payload["sticks"]["right"] = {"x": 0.6, "y": 0.4}
                payload["triggers"]["lt"] = 0.85
                payload["triggers"]["rt"] = 0.45

                await ws.send(json.dumps(payload))
                await asyncio.sleep(0.05)

                desktop_state = self.controller_state.get_state()
                for btn in CORE_DIGITAL_BUTTONS:
                    self.assertTrue(desktop_state["buttons"][btn])
                self.assertEqual(desktop_state["sticks"]["left"], {"x": -0.75, "y": -0.5})
                self.assertEqual(desktop_state["sticks"]["right"], {"x": 0.6, "y": 0.4})
                self.assertEqual(desktop_state["triggers"], {"lt": 0.85, "rt": 0.45})

                # 3. Return sticks & triggers to neutral and release buttons
                neutral_payload = make_valid_payload()
                await ws.send(json.dumps(neutral_payload))
                await asyncio.sleep(0.05)
                self.assertTrue(self.controller_state.is_neutral())

                # 4. Hold inputs again then drop connection abruptly without releasing!
                hold_payload = make_valid_payload()
                hold_payload["buttons"]["a"] = True
                hold_payload["buttons"]["rb"] = True
                hold_payload["sticks"]["left"] = {"x": 1.0, "y": 0.0}
                hold_payload["triggers"]["lt"] = 1.0
                await ws.send(json.dumps(hold_payload))
                await asyncio.sleep(0.05)
                self.assertFalse(self.controller_state.is_neutral())

        asyncio.run(run_scenario())
        # After WebSocket closes, server MUST reset all controls to neutral automatically
        time.sleep(0.1)
        self.assertTrue(self.controller_state.is_neutral())
        self.assertEqual(self.app_state.state, ReceiverState.READY)

        # Reconnecting afterwards must begin in neutral state
        async def verify_reconnect_starts_neutral():
            async with websockets.connect(self.uri) as ws2:
                await asyncio.sleep(0.05)
                self.assertTrue(self.controller_state.is_neutral())
                await ws2.send(json.dumps({"type": "ping", "timestamp": 42}))
                pong = json.loads(await asyncio.wait_for(ws2.recv(), timeout=2.0))
                self.assertEqual(pong["type"], "pong")

        asyncio.run(verify_reconnect_starts_neutral())

    def test_invalid_nan_and_out_of_range_packets_over_websocket_rejected(self):
        async def run_invalid_tests():
            async with websockets.connect(self.uri) as ws:
                # Set a known valid state first (button X pressed)
                valid = make_valid_payload()
                valid["buttons"]["x"] = True
                await ws.send(json.dumps(valid))
                await asyncio.sleep(0.05)
                self.assertTrue(self.controller_state.get_state()["buttons"]["x"])

                # Send raw JSON containing NaN token
                bad_nan_json = (
                    '{"type": "controller_state", "version": "1.0", '
                    '"buttons": ' + json.dumps(valid["buttons"]) + ', '
                    '"sticks": {"left": {"x": 0.0, "y": 0.0}, "right": {"x": 0.0, "y": 0.0}}, '
                    '"triggers": {"lt": NaN, "rt": 0.0}}'
                )
                await ws.send(bad_nan_json)
                err1 = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
                self.assertEqual(err1["type"], "error")
                self.assertIn("NaN", err1["message"])

                # Send out-of-range stick
                bad_range = make_valid_payload()
                bad_range["sticks"]["left"]["x"] = 2.5
                await ws.send(json.dumps(bad_range))
                err2 = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
                self.assertEqual(err2["type"], "error")
                self.assertIn("out of range", err2["message"])

                # Valid state should remain completely untouched by rejected messages
                self.assertTrue(self.controller_state.get_state()["buttons"]["x"])

        asyncio.run(run_invalid_tests())

    def test_stale_connection_timeout_resets_controller(self):
        # Restart server with short stale_timeout for deterministic timeout testing
        self.server.stop()
        fast_timeout_server = ReceiverServer(
            state_manager=self.app_state,
            host="127.0.0.1",
            port=18796,
            controller_state=self.controller_state,
            input_processor=self.input_processor,
            stale_timeout=0.35,
        )
        self.assertTrue(fast_timeout_server.start())
        try:
            async def run_stale_client():
                async with websockets.connect("ws://127.0.0.1:18796") as ws:
                    hold = make_valid_payload()
                    hold["buttons"]["y"] = True
                    hold["triggers"]["rt"] = 0.9
                    await ws.send(json.dumps(hold))
                    await asyncio.sleep(0.05)
                    self.assertFalse(self.controller_state.is_neutral())

                    # Stop sending completely longer than stale_timeout (0.35s)
                    await asyncio.sleep(0.6)

            asyncio.run(run_stale_client())
            time.sleep(0.1)
            self.assertTrue(self.controller_state.is_neutral())
        finally:
            fast_timeout_server.stop()


class TestMilestone4DesktopGUI(unittest.TestCase):
    """Tests live controller state display and neutral reset in Tkinter UI."""

    def test_live_controller_gui_updates_and_resets(self):
        sm = AppStateManager(default_host="127.0.0.1", default_port=18797)
        cs = ControllerStateManager()
        server = ReceiverServer(sm, host="127.0.0.1", port=18797, controller_state=cs)
        ui = DesktopStatusWindow(server, sm, controller_state=cs, auto_start=False)

        try:
            ui.root.update()
            self.assertEqual(ui.controller_summary_label["text"], "Neutral (No Active Inputs)")

            # Simulate incoming controller state from background network thread
            active = create_neutral_state()
            active["buttons"]["a"] = True
            active["buttons"]["lb"] = True
            active["sticks"]["left"] = {"x": 0.5, "y": -0.25}
            active["triggers"]["rt"] = 0.75

            def bg_push():
                cs.update_state(active)

            t = threading.Thread(target=bg_push)
            t.start()
            t.join()

            ui._refresh_controller_display_if_dirty()
            ui.root.update()

            self.assertIn("A", ui.controller_summary_label["text"])
            self.assertIn("LB", ui.controller_summary_label["text"])
            self.assertEqual(ui.stick_canvases["left"]["label"]["text"], "X: +0.50  Y: -0.25")
            self.assertEqual(ui.trigger_widgets["rt"]["label"]["text"], "0.75")

            # Trigger disconnect reset
            cs.reset_to_neutral("test_disconnect")
            ui._refresh_controller_display_if_dirty()
            ui.root.update()

            self.assertEqual(ui.controller_summary_label["text"], "Neutral (No Active Inputs)")
            self.assertEqual(ui.stick_canvases["left"]["label"]["text"], "X: +0.00  Y: +0.00")
            self.assertEqual(ui.trigger_widgets["rt"]["label"]["text"], "0.00")
        finally:
            ui.on_close()


class TestMilestone4BoundaryIntegrity(unittest.TestCase):
    """Ensures no Milestone 5 virtual gamepad libraries or drivers exist in desktop/."""

    def test_no_virtual_gamepad_code_leaked(self):
        desktop_dir = os.path.join(PROJECT_ROOT, "desktop")
        forbidden_tokens = ("vgamepad", "pyvjoy", "vigembus", "virtual_gamepad", "xinput")
        for root, _, files in os.walk(desktop_dir):
            for file in files:
                if file.endswith(".py"):
                    full_path = os.path.join(root, file)
                    with open(full_path, "r", encoding="utf-8") as f:
                        content = f.read().lower()
                        for token in forbidden_tokens:
                            self.assertNotIn(token, content, f"Forbidden token '{token}' found in {full_path}")


if __name__ == "__main__":
    unittest.main()
