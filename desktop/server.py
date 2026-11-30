"""
PocketGamepad — Desktop Receiver Server
Milestone 4: Controller Input Processing

This module manages the WebSocket server, accepting incoming connections
from the mobile controller on the local network, validating JSON messages
(including live controller_state packets), detecting stale connections,
and resetting controller inputs to neutral on disconnect.
"""

import asyncio
import json
import logging
import socket
import threading
import time
from typing import Optional

import websockets
from websockets.asyncio.server import Server as WSServer

from .app_state import AppStateManager, ReceiverState
from .controller_state import ControllerStateManager
from .input_processor import InputProcessor, InputValidationError

logger = logging.getLogger("PocketGamepad.Server")

MAX_MESSAGE_BYTES = 4096  # Security: 4KB maximum message size limit


def get_local_ip() -> str:
    """
    Detects the computer's primary local network IP address (e.g. 192.168.1.x)
    so the user knows what address to enter on their mobile phone.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            # Connecting a UDP socket to an unreachable external IP causes the OS
            # routing table to select the local network interface IP without sending packets.
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


class ReceiverServer:
    """
    Manages the lifecycle and WebSocket communication of the local receiver server.
    """

    def __init__(
        self,
        state_manager: AppStateManager,
        host: str = "0.0.0.0",
        port: int = 8765,
        controller_state: Optional[ControllerStateManager] = None,
        input_processor: Optional[InputProcessor] = None,
        stale_timeout: float = 6.0,
    ):
        self.state_manager = state_manager
        self.host = host
        self.port = port
        self.local_ip = get_local_ip()

        # Milestone 4 components (defaulted cleanly for backwards compatibility)
        self.controller_state = controller_state or ControllerStateManager()
        self.input_processor = input_processor or InputProcessor()
        self.stale_timeout = stale_timeout

        # Threading and lifecycle synchronization
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._server_thread: Optional[threading.Thread] = None
        self._async_loop: Optional[asyncio.AbstractEventLoop] = None
        self._ws_server: Optional[WSServer] = None
        self._is_running = False
        self._lock = threading.Lock()

        # Update initial address in state manager
        self.state_manager.set_address(self.host, self.port)

    @property
    def is_running(self) -> bool:
        """Returns True if the server is currently active."""
        with self._lock:
            return self._is_running

    def _validate_configuration(self) -> None:
        """
        Validates host address and port number.
        """
        if not (1024 <= self.port <= 65535):
            raise ValueError(
                f"Invalid port {self.port}. Port must be between 1024 and 65535."
            )

        if not self.host or not isinstance(self.host, str):
            raise ValueError("Host address cannot be empty.")

    def _test_port_availability(self) -> None:
        """
        Verifies that the requested host and port can be bound.
        """
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as test_sock:
            test_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                test_sock.bind((self.host, self.port))
            except OSError as err:
                raise OSError(
                    f"Unable to bind to {self.host}:{self.port}. "
                    f"The port is already in use by another application. (Error: {err})"
                ) from err

    def start(self) -> bool:
        """
        Starts the WebSocket receiver in a background thread.
        Returns True if started successfully, False otherwise.
        """
        with self._lock:
            if self._is_running:
                logger.warning("Receiver is already running.")
                return False

            logger.info("Starting PocketGamepad receiver on %s:%d...", self.host, self.port)
            self.state_manager.set_state(ReceiverState.STARTING)

            try:
                self._validate_configuration()
                self._test_port_availability()
            except Exception as err:
                error_msg = str(err)
                logger.error("Startup validation failed: %s", error_msg)
                self.state_manager.set_state(ReceiverState.ERROR, error_message=error_msg)
                return False

            self._stop_event.clear()
            self._ready_event.clear()
            self._server_thread = threading.Thread(
                target=self._run_loop,
                name="ReceiverThread",
                daemon=True,
            )
            self._is_running = True
            self._server_thread.start()

        # Wait until the background thread binds the WebSocket server and transitions to READY or ERROR
        ready = self._ready_event.wait(timeout=3.0)
        if not ready:
            logger.warning("Receiver thread startup timed out waiting for ready state.")

        logger.info(
            "Receiver ready! Phone should connect to: ws://%s:%d (or ws://%s:%d)",
            self.local_ip,
            self.port,
            "127.0.0.1" if self.host == "0.0.0.0" else self.host,
            self.port,
        )
        return True

    def _run_loop(self) -> None:
        """
        Target function for the background thread.
        Sets up the asyncio event loop and runs the WebSocket server.
        """
        logger.debug("Background receiver event loop starting...")
        self._async_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._async_loop)

        try:
            self._async_loop.run_until_complete(self._async_server_runner())
        except Exception as err:
            logger.error("Unexpected error in receiver async loop: %s", err, exc_info=True)
            self.state_manager.set_state(ReceiverState.ERROR, error_message=str(err))
            self._ready_event.set()
        finally:
            try:
                self._async_loop.close()
            except Exception:
                pass
            logger.debug("Background receiver loop exited.")

    async def _async_server_runner(self) -> None:
        """
        Async coroutine that hosts the WebSocket server until stop is requested.
        """
        try:
            # Start the WebSocket server using websockets.serve
            async with websockets.serve(
                self._handle_client,
                self.host,
                self.port,
                max_size=MAX_MESSAGE_BYTES,
            ) as ws_server:
                self._ws_server = ws_server
                self.state_manager.set_state(ReceiverState.READY)
                self._ready_event.set()

                # Monitor the stop event without pegging the CPU
                while not self._stop_event.is_set():
                    await asyncio.sleep(0.1)

                logger.debug("Closing WebSocket listener...")
        except Exception as err:
            logger.error("WebSocket server failed: %s", err)
            self.state_manager.set_state(ReceiverState.ERROR, error_message=str(err))
            self._ready_event.set()
            raise

    async def _handle_client(self, websocket: websockets.ServerConnection) -> None:
        """
        Handles an individual phone client connection.
        Reads incoming JSON messages, validates them, and sends acknowledgments.
        """
        # Determine client address for logging and UI display
        remote_addr = getattr(websocket, "remote_address", ("unknown", 0))
        client_ip = remote_addr[0] if remote_addr else "unknown"
        client_port = remote_addr[1] if remote_addr and len(remote_addr) > 1 else 0
        client_id = f"{client_ip}:{client_port}"

        logger.info("--> Phone connected from %s", client_id)
        # Reconnection safety: always start new session from guaranteed neutral state
        self.controller_state.reset_to_neutral(reason="client_connected")
        self.state_manager.set_client(client_id)
        self.state_manager.set_state(ReceiverState.CONNECTED)

        last_activity = time.monotonic()

        try:
            while not self._stop_event.is_set():
                # Compute timeout for stale-connection detection
                if self.stale_timeout and self.stale_timeout > 0:
                    remaining = self.stale_timeout - (time.monotonic() - last_activity)
                    if remaining <= 0:
                        logger.warning(
                            "Phone %s timed out after %.1fs with no messages; resetting controls.",
                            client_id,
                            self.stale_timeout,
                        )
                        self.controller_state.reset_to_neutral(reason="stale_timeout")
                        await websocket.close(code=1001, reason="Client heartbeat timeout")
                        break
                    wait_slice = min(0.25, remaining)
                else:
                    wait_slice = 0.25

                try:
                    raw_message = await asyncio.wait_for(websocket.recv(), timeout=wait_slice)
                except asyncio.TimeoutError:
                    continue

                # 1. Message size check
                if len(raw_message) > MAX_MESSAGE_BYTES:
                    logger.warning("Message from %s exceeded size limit (%d bytes)", client_id, len(raw_message))
                    error_resp = {"type": "error", "message": f"Message exceeded {MAX_MESSAGE_BYTES} byte limit."}
                    await websocket.send(json.dumps(error_resp))
                    continue

                # 2. JSON validation
                try:
                    data = json.loads(raw_message)
                except json.JSONDecodeError as json_err:
                    logger.warning("Malformed JSON received from %s: %s", client_id, json_err)
                    error_resp = {"type": "error", "message": "Malformed JSON payload."}
                    await websocket.send(json.dumps(error_resp))
                    continue

                if not isinstance(data, dict):
                    logger.warning("Non-object JSON payload received from %s", client_id)
                    error_resp = {"type": "error", "message": "JSON payload must be an object."}
                    await websocket.send(json.dumps(error_resp))
                    continue

                last_activity = time.monotonic()

                # 3. Message routing
                msg_type = data.get("type")

                if msg_type == "controller_state":
                    try:
                        normalized = self.input_processor.validate_and_normalize(data)
                        self.controller_state.update_state(normalized)
                    except InputValidationError as val_err:
                        logger.warning("Rejected invalid controller_state from %s: %s", client_id, val_err)
                        error_resp = {"type": "error", "message": str(val_err)}
                        await websocket.send(json.dumps(error_resp))

                elif msg_type == "hello":
                    # Handshake / identification
                    logger.info("Received hello from %s (client: %s)", client_id, data.get("client", "unknown"))
                    welcome_resp = {
                        "type": "welcome",
                        "server": "PocketGamepad-Desktop",
                        "version": "1.0",
                        "client_ip": client_ip,
                        "server_time": time.time(),
                    }
                    await websocket.send(json.dumps(welcome_resp))

                elif msg_type == "ping":
                    # Latency / keep-alive check
                    client_ts = data.get("timestamp", time.time())
                    pong_resp = {
                        "type": "pong",
                        "client_timestamp": client_ts,
                        "timestamp": client_ts,
                        "server_timestamp": time.time(),
                    }
                    await websocket.send(json.dumps(pong_resp))

                elif msg_type == "test":
                    # Milestone 3 Test Message (preserved for diagnostics)
                    test_text = data.get("message", "(no message text)")
                    logger.info("Received test message from %s: '%s'", client_id, test_text)
                    self.state_manager.set_last_message(data)

                    ack_resp = {
                        "type": "ack",
                        "status": "received",
                        "echo": test_text,
                        "received_at": time.time(),
                    }
                    await websocket.send(json.dumps(ack_resp))

                else:
                    logger.debug("Received unknown message type '%s' from %s", msg_type, client_id)
                    unsupported_resp = {
                        "type": "error",
                        "message": f"Unsupported message type: '{msg_type}'.",
                    }
                    await websocket.send(json.dumps(unsupported_resp))

        except websockets.exceptions.ConnectionClosed as close_err:
            rcvd = getattr(close_err, "rcvd", None)
            sent = getattr(close_err, "sent", None)
            close_code = rcvd.code if rcvd else (sent.code if sent else "unknown")
            close_reason = rcvd.reason if rcvd else (sent.reason if sent else "")
            logger.info("<-- Phone disconnected from %s (Code: %s, Reason: '%s')", client_id, close_code, close_reason)
        except Exception as err:
            logger.error("Error handling client %s: %s", client_id, err, exc_info=True)
        finally:
            logger.info("Client session ended for %s", client_id)
            # Disconnect fail-safe: guarantee all inputs return to neutral
            self.controller_state.reset_to_neutral(reason="client_disconnected")
            self.state_manager.set_client(None)

            # If server is still running, transition back to READY (awaiting next client)
            with self._lock:
                if self._is_running:
                    self.state_manager.set_state(ReceiverState.READY)
                else:
                    self.state_manager.set_state(ReceiverState.STOPPED)

    def stop(self, timeout: float = 2.0) -> bool:
        """
        Gracefully stops the WebSocket server and joins the background thread.
        """
        with self._lock:
            if not self._is_running:
                logger.debug("Receiver is already stopped.")
                return True

            logger.info("Stopping PocketGamepad receiver...")
            self._ready_event.clear()
            self._stop_event.set()
            thread = self._server_thread

        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
            if thread.is_alive():
                logger.warning("Receiver thread did not stop within %.1f seconds.", timeout)

        with self._lock:
            self._is_running = False
            self._server_thread = None
            self._async_loop = None
            self._ws_server = None

        self.controller_state.reset_to_neutral(reason="server_stopped")
        self.state_manager.set_client(None)
        self.state_manager.set_state(ReceiverState.STOPPED)
        logger.info("Receiver stopped cleanly.")
        return True
