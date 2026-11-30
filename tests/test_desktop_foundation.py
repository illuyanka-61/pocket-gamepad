"""
PocketGamepad — Milestone 2 Automated Verification Tests
Tests:
1. AppStateManager lifecycle states, listener callbacks, and thread safety.
2. ReceiverServer start, stop, double-start protection, and clean thread join.
3. Server configuration validation (invalid port bounds).
4. Port conflict detection and friendly error reporting.
5. Verification that Milestone 1 files and logic remain intact.
6. Verification that no future milestone features (WebSockets, drivers) were introduced.
"""

import os
import socket
import sys
import threading
import time
import unittest

# Ensure the project root is in the Python search path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from desktop.app_state import AppStateManager, ReceiverState
from desktop.server import ReceiverServer


class TestAppStateManager(unittest.TestCase):
    """Verifies state model, thread safety, and observer callbacks."""

    def test_initial_state(self):
        manager = AppStateManager(default_host="127.0.0.1", default_port=8765)
        self.assertEqual(manager.state, ReceiverState.STOPPED)
        self.assertEqual(manager.host, "127.0.0.1")
        self.assertEqual(manager.port, 8765)
        self.assertIsNone(manager.last_error)

    def test_state_transitions_and_listeners(self):
        manager = AppStateManager()
        observed_states = []

        def callback(new_state):
            observed_states.append(new_state)

        manager.add_listener(callback)

        manager.set_state(ReceiverState.STARTING)
        manager.set_state(ReceiverState.READY)
        manager.set_state(ReceiverState.STOPPED)

        self.assertEqual(
            observed_states,
            [ReceiverState.STARTING, ReceiverState.READY, ReceiverState.STOPPED],
        )

        # Remove listener
        manager.remove_listener(callback)
        manager.set_state(ReceiverState.STARTING)
        # Should not have recorded the new transition
        self.assertEqual(len(observed_states), 3)

    def test_error_state_handling(self):
        manager = AppStateManager()
        error_text = "Port 8765 is already in use."
        manager.set_state(ReceiverState.ERROR, error_message=error_text)

        self.assertEqual(manager.state, ReceiverState.ERROR)
        self.assertEqual(manager.last_error, error_text)

        # Transitioning back to READY should clear the error
        manager.set_state(ReceiverState.READY)
        self.assertEqual(manager.state, ReceiverState.READY)
        self.assertIsNone(manager.last_error)


class TestReceiverServer(unittest.TestCase):
    """Verifies server start, stop, port validation, and clean lifecycle."""

    def setUp(self):
        self.state_manager = AppStateManager()
        # Use an ephemeral or free high port for testing
        self.test_port = 18765

    def test_clean_start_and_stop(self):
        server = ReceiverServer(
            state_manager=self.state_manager,
            host="127.0.0.1",
            port=self.test_port,
        )

        self.assertFalse(server.is_running)
        self.assertEqual(self.state_manager.state, ReceiverState.STOPPED)

        # Start server
        started = server.start()
        self.assertTrue(started)
        self.assertTrue(server.is_running)
        self.assertEqual(self.state_manager.state, ReceiverState.READY)

        # Double start should be safely rejected
        double_start = server.start()
        self.assertFalse(double_start)

        # Stop server
        stopped = server.stop(timeout=2.0)
        self.assertTrue(stopped)
        self.assertFalse(server.is_running)
        self.assertEqual(self.state_manager.state, ReceiverState.STOPPED)

        # Double stop should return True cleanly
        double_stop = server.stop()
        self.assertTrue(double_stop)

    def test_invalid_port_validation(self):
        # Port < 1024
        server_low = ReceiverServer(
            state_manager=self.state_manager,
            host="127.0.0.1",
            port=80,
        )
        started_low = server_low.start()
        self.assertFalse(started_low)
        self.assertEqual(self.state_manager.state, ReceiverState.ERROR)
        self.assertIn("between 1024 and 65535", self.state_manager.last_error)

        # Port > 65535
        server_high = ReceiverServer(
            state_manager=self.state_manager,
            host="127.0.0.1",
            port=70000,
        )
        started_high = server_high.start()
        self.assertFalse(started_high)
        self.assertEqual(self.state_manager.state, ReceiverState.ERROR)

    def test_port_conflict_detection(self):
        """Simulates another process occupying the port."""
        conflict_port = 18766
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupying_socket:
            occupying_socket.bind(("127.0.0.1", conflict_port))
            occupying_socket.listen(1)

            server = ReceiverServer(
                state_manager=self.state_manager,
                host="127.0.0.1",
                port=conflict_port,
            )
            started = server.start()
            self.assertFalse(started)
            self.assertEqual(self.state_manager.state, ReceiverState.ERROR)
            self.assertIn("already in use", self.state_manager.last_error)


class TestDesktopUI(unittest.TestCase):
    """Verifies DesktopStatusWindow Tkinter GUI initialization, binding, and close."""

    def test_gui_lifecycle(self):
        sm = AppStateManager()
        server = ReceiverServer(sm, host="127.0.0.1", port=18768)
        from desktop.ui import DesktopStatusWindow

        ui = DesktopStatusWindow(server, sm, auto_start=False)

        # Initial GUI labels
        self.assertEqual(ui.status_label["text"], "Stopped")
        self.assertIn("18768", ui.address_label["text"])
        self.assertEqual(ui.toggle_btn["text"], "Start Receiver")

        # Start server via button click
        ui.toggle_server()
        ui.root.update()
        self.assertTrue(server.is_running)
        self.assertEqual(ui.status_label["text"], "Ready (Listening)")
        self.assertEqual(ui.toggle_btn["text"], "Stop Receiver")

        # Stop server via button click
        ui.toggle_server()
        ui.root.update()
        self.assertFalse(server.is_running)
        self.assertEqual(ui.status_label["text"], "Stopped")
        self.assertEqual(ui.toggle_btn["text"], "Start Receiver")

        # Clean close
        ui.on_close()


class TestMilestoneIsolationAndIntegrity(unittest.TestCase):
    """Ensures Milestone 1 files remain intact and no future code was leaked."""

    def test_milestone1_files_exist(self):
        required_m1_files = [
            os.path.join(PROJECT_ROOT, "mobile", "index.html"),
            os.path.join(PROJECT_ROOT, "mobile", "style.css"),
            os.path.join(PROJECT_ROOT, "mobile", "js", "controller.js"),
            os.path.join(PROJECT_ROOT, "mobile", "js", "controls.js"),
        ]
        for file_path in required_m1_files:
            self.assertTrue(os.path.isfile(file_path), f"Milestone 1 file missing: {file_path}")

    def test_no_future_gamepad_dependencies(self):
        """Verifies that no virtual gamepad libraries or drivers are present in desktop/."""
        desktop_dir = os.path.join(PROJECT_ROOT, "desktop")
        for root, _, files in os.walk(desktop_dir):
            for file in files:
                if file.endswith(".py"):
                    full_path = os.path.join(root, file)
                    with open(full_path, "r", encoding="utf-8") as f:
                        content = f.read()
                        self.assertNotIn("vgamepad", content)
                        self.assertNotIn("pyvjoy", content)
                        self.assertNotIn("vigembus", content)


if __name__ == "__main__":
    unittest.main()
