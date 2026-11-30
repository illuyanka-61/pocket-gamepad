"""
PocketGamepad — Milestone 3 Automated Verification Tests
Phone-to-Laptop Communication (WebSockets)

Tests:
1. Server Lifecycle: Start, ready state, stop, restart capability.
2. Bidirectional Communication: Handshake ('hello' -> 'welcome'), Keepalive ('ping' -> 'pong'),
   Test message exchange ('test' -> 'ack' with echo).
3. Protocol Resilience: Malformed JSON handling, payload size limits (4KB clamp),
   unknown command type rejection without crashing.
4. Disconnect Handling: Clean client disconnect, state reset back to READY, client_info cleared.
5. Mobile & Scope Integrity: mobile/js/connection.js structure, index.html integration,
   and boundary checks (no Milestone 4/5 leaks).
"""

import asyncio
import json
import os
import sys
import threading
import time
import unittest

# Ensure the project root is in the Python search path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import websockets
from desktop.app_state import AppStateManager, ReceiverState
from desktop.server import ReceiverServer, MAX_MESSAGE_BYTES


class TestMilestone3Communication(unittest.TestCase):
    """
    Automated integration tests for Milestone 3 WebSocket communication.
    Uses websockets.connect as an automated client simulating the mobile phone.
    """

    def setUp(self):
        self.state_manager = AppStateManager(default_host="127.0.0.1", default_port=18790)
        self.server = ReceiverServer(
            state_manager=self.state_manager,
            host="127.0.0.1",
            port=18790,
        )
        started = self.server.start()
        self.assertTrue(started, "Server failed to start")
        self.assertEqual(self.state_manager.state, ReceiverState.READY)

    def tearDown(self):
        if self.server.is_running:
            self.server.stop(timeout=2.0)

    def test_handshake_and_state_change(self):
        """Verifies 'hello' handshake, server state transition to CONNECTED, and client_info recording."""
        async def run_client():
            uri = "ws://127.0.0.1:18790"
            async with websockets.connect(uri) as ws:
                # Brief pause for server to register connection
                await asyncio.sleep(0.05)
                self.assertEqual(self.state_manager.state, ReceiverState.CONNECTED)
                self.assertIsNotNone(self.state_manager.client_info)
                self.assertIn("127.0.0.1", self.state_manager.client_info)

                # Send hello
                hello_msg = {"type": "hello", "client": "TestPhone-Android", "version": "1.0"}
                await ws.send(json.dumps(hello_msg))

                # Receive welcome
                raw_resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
                resp = json.loads(raw_resp)
                self.assertEqual(resp.get("type"), "welcome")
                self.assertEqual(resp.get("server"), "PocketGamepad-Desktop")

        asyncio.run(run_client())

    def test_ping_pong_keepalive(self):
        """Verifies 'ping' -> 'pong' keepalive protocol with timestamp preservation."""
        async def run_client():
            uri = "ws://127.0.0.1:18790"
            async with websockets.connect(uri) as ws:
                ping_msg = {"type": "ping", "timestamp": 1700000000}
                await ws.send(json.dumps(ping_msg))

                raw_resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
                resp = json.loads(raw_resp)
                self.assertEqual(resp.get("type"), "pong")
                self.assertEqual(resp.get("timestamp"), 1700000000)

        asyncio.run(run_client())

    def test_test_message_and_echo(self):
        """Verifies 'test' message exchange and last_message recording in state manager."""
        async def run_client():
            uri = "ws://127.0.0.1:18790"
            async with websockets.connect(uri) as ws:
                test_payload = {
                    "type": "test",
                    "message": "Hello from PocketGamepad Automated Test!",
                    "timestamp": 1700000005,
                }
                await ws.send(json.dumps(test_payload))

                raw_resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
                resp = json.loads(raw_resp)
                self.assertEqual(resp.get("type"), "ack")
                self.assertEqual(resp.get("status"), "received")
                self.assertEqual(resp.get("echo"), "Hello from PocketGamepad Automated Test!")

                # Verify desktop state manager stored last message
                last_msg = self.state_manager.last_message
                self.assertIsNotNone(last_msg)
                self.assertEqual(last_msg.get("type"), "test")
                self.assertEqual(last_msg.get("message"), "Hello from PocketGamepad Automated Test!")

        asyncio.run(run_client())

    def test_malformed_json_resilience(self):
        """Verifies sending malformed JSON produces an error response without crashing server."""
        async def run_client():
            uri = "ws://127.0.0.1:18790"
            async with websockets.connect(uri) as ws:
                # Send raw invalid JSON
                await ws.send("This is completely invalid JSON {{{")

                raw_resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
                resp = json.loads(raw_resp)
                self.assertEqual(resp.get("type"), "error")
                self.assertIn("Malformed JSON", resp.get("message", ""))

                # Subsequent valid message should still work cleanly
                ping_msg = {"type": "ping", "timestamp": 999}
                await ws.send(json.dumps(ping_msg))
                pong_raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                pong = json.loads(pong_raw)
                self.assertEqual(pong.get("type"), "pong")

        asyncio.run(run_client())

    def test_oversized_payload_clamping(self):
        """Verifies payloads exceeding MAX_MESSAGE_BYTES (4096) are rejected via WebSocket 1009 frame clamp."""
        async def run_client():
            uri = "ws://127.0.0.1:18790"
            async with websockets.connect(uri) as ws:
                # Construct oversized payload exceeding 4096 bytes
                oversized_data = {"type": "test", "message": "X" * (MAX_MESSAGE_BYTES + 500)}
                await ws.send(json.dumps(oversized_data))

                # Server drops connection with standard WebSocket 1009 (Message Too Big)
                with self.assertRaises(websockets.exceptions.ConnectionClosedError) as ctx:
                    await asyncio.wait_for(ws.recv(), timeout=2.0)
                
                # Check that close code is 1009 (Message Too Big)
                err = ctx.exception
                rcvd = getattr(err, "rcvd", None)
                sent = getattr(err, "sent", None)
                close_code = rcvd.code if rcvd else (sent.code if sent else None)
                self.assertEqual(close_code, 1009)

        asyncio.run(run_client())

    def test_unknown_command_rejection(self):
        """Verifies unrecognized message types receive an informative error."""
        async def run_client():
            uri = "ws://127.0.0.1:18790"
            async with websockets.connect(uri) as ws:
                unknown_cmd = {"type": "secret_door_open", "data": 42}
                await ws.send(json.dumps(unknown_cmd))

                raw_resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
                resp = json.loads(raw_resp)
                self.assertEqual(resp.get("type"), "error")
                self.assertIn("Unsupported message type", resp.get("message", ""))

        asyncio.run(run_client())

    def test_client_disconnect_and_state_reset(self):
        """Verifies state returns to READY and client_info resets to None when client closes."""
        async def run_client():
            uri = "ws://127.0.0.1:18790"
            async with websockets.connect(uri) as ws:
                await asyncio.sleep(0.05)
                self.assertEqual(self.state_manager.state, ReceiverState.CONNECTED)
                self.assertIsNotNone(self.state_manager.client_info)
                # Normal close
                await ws.close()

        asyncio.run(run_client())
        # Give server thread a moment to finalize client session
        time.sleep(0.1)
        self.assertEqual(self.state_manager.state, ReceiverState.READY)
        self.assertIsNone(self.state_manager.client_info)

    def test_server_restart_capability(self):
        """Verifies the receiver can be stopped and restarted without restarting the application."""
        self.assertTrue(self.server.is_running)

        # Stop
        self.server.stop()
        self.assertFalse(self.server.is_running)
        self.assertEqual(self.state_manager.state, ReceiverState.STOPPED)

        # Restart
        restarted = self.server.start()
        self.assertTrue(restarted)
        self.assertTrue(self.server.is_running)
        self.assertEqual(self.state_manager.state, ReceiverState.READY)

        # Verify new connection on restarted server
        async def verify_alive():
            async with websockets.connect("ws://127.0.0.1:18790") as ws:
                await ws.send(json.dumps({"type": "ping", "timestamp": 1}))
                resp = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
                self.assertEqual(resp.get("type"), "pong")

        asyncio.run(verify_alive())


class TestMobileCommunicationIntegrity(unittest.TestCase):
    """Verifies mobile-side script implementation and integration."""

    def test_mobile_connection_js_structure(self):
        conn_path = os.path.join(PROJECT_ROOT, "mobile", "js", "connection.js")
        self.assertTrue(os.path.isfile(conn_path), "mobile/js/connection.js missing")
        with open(conn_path, "r", encoding="utf-8") as f:
            code = f.read()

        # Class and vital methods
        self.assertIn("class ConnectionManager", code)
        self.assertIn("connect(", code)
        self.assertIn("disconnect()", code)
        self.assertIn("sendTestMessage(", code)
        self.assertIn("initConnectionUI()", code)
        self.assertIn("maxReconnectAttempts", code)
        self.assertIn("reconnectDelayMs", code)

    def test_mobile_html_integration(self):
        html_path = os.path.join(PROJECT_ROOT, "mobile", "index.html")
        with open(html_path, "r", encoding="utf-8") as f:
            html = f.read()

        self.assertIn("js/connection.js", html)
        self.assertIn('id="connection-modal"', html)
        self.assertIn('id="btn-connection-toggle"', html)
        self.assertIn('id="status-dot"', html)
        self.assertIn('id="status-text"', html)
        self.assertIn('id="input-server-url"', html)
        self.assertIn('id="btn-modal-test"', html)

    def test_no_milestone_leaks(self):
        """Verifies no Milestone 4 (input mapping) or Milestone 5 (virtual gamepad) code was prematurely written."""
        desktop_dir = os.path.join(PROJECT_ROOT, "desktop")
        for root, _, files in os.walk(desktop_dir):
            for file in files:
                if file.endswith(".py"):
                    full_path = os.path.join(root, file)
                    with open(full_path, "r", encoding="utf-8") as f:
                        content = f.read().lower()
                        self.assertNotIn("vigembus", content)
                        self.assertNotIn("vgamepad", content)
                        self.assertNotIn("pyvjoy", content)
                        # No controller state packet processing yet
                        self.assertNotIn("virtual_gamepad", content)
                        self.assertNotIn("xinput", content)


if __name__ == "__main__":
    unittest.main()
