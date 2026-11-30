"""
PocketGamepad — HIDMaestro Subprocess Backend Manager
Milestone 5 (Phase A): Dedicated .NET 10 Helper Process Bridge

Manages the lifecycle of the isolated PocketGamepad.HidMaestroHost child process
over line-delimited stdin/stdout JSON, keeping diagnostic logs separated on stderr.

Key Guarantees:
- Explicitly requests UMDF2 backend and "xbox-360-wired" profile.
- Strictly forbids silent fallback to USB/IP.
- Isolates helper/driver errors so the Python WebSocket server and GUI keep running.
- Sends reset + shutdown commands cleanly on exit and detects unexpected process exit.
"""

import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time
from typing import List, Optional, Sequence, Union

from .backend_interface import (
    BackendStatus,
    GamepadBackend,
    create_neutral_host_payload,
    map_controller_state_to_host_payload,
)

logger = logging.getLogger("PocketGamepad.HidMaestroBackend")
host_logger = logging.getLogger("PocketGamepad.HidMaestroHost")

REQUIRED_BACKEND = "umdf2"
REQUIRED_PROFILE = "xbox-360-wired"


def _default_host_candidates() -> List[str]:
    """Returns candidate paths where the compiled .NET 10 helper binary may live."""
    gamepad_dir = os.path.dirname(os.path.abspath(__file__))
    host_dir = os.path.join(gamepad_dir, "host")
    exe_name = "PocketGamepad.HidMaestroHost.exe"
    return [
        os.path.join(host_dir, "publish", exe_name),
        os.path.join(host_dir, "bin", "Release", "net10.0-windows10.0.26100.0", "win-x64", "publish", exe_name),
        os.path.join(host_dir, "bin", "Release", "net10.0-windows10.0.26100.0", "win-x64", exe_name),
        os.path.join(host_dir, "bin", "Debug", "net10.0-windows10.0.26100.0", "win-x64", exe_name),
        os.path.join(host_dir, exe_name),
    ]


def find_host_executable() -> Optional[str]:
    """Finds an existing compiled PocketGamepad.HidMaestroHost executable, if present."""
    for path in _default_host_candidates():
        if os.path.isfile(path):
            return path
    return None


class HidMaestroBackend(GamepadBackend):
    """
    Controls a virtual Xbox 360 wired controller via the out-of-process
    PocketGamepad.HidMaestroHost helper over stdin/stdout JSON lines.
    """

    def __init__(
        self,
        command: Optional[Union[str, Sequence[str]]] = None,
        init_timeout: float = 5.0,
        shutdown_timeout: float = 2.0,
    ) -> None:
        super().__init__()
        self._explicit_command = command
        self._init_timeout = init_timeout
        self._shutdown_timeout = shutdown_timeout

        self._lock = threading.Lock()
        self._process: Optional[subprocess.Popen] = None
        self._stdout_thread: Optional[threading.Thread] = None
        self._stderr_thread: Optional[threading.Thread] = None
        self._response_queue: queue.Queue = queue.Queue()
        self._closing = False

    @property
    def name(self) -> str:
        return "HIDMaestro 2.x (UMDF2 — Xbox 360 Wired)"

    def _resolve_command(self) -> Optional[List[str]]:
        if self._explicit_command is not None:
            if isinstance(self._explicit_command, str):
                return [self._explicit_command] if os.path.isfile(self._explicit_command) else None
            return list(self._explicit_command)

        found = find_host_executable()
        return [found] if found else None

    def initialize(self) -> bool:
        """
        Starts the helper process and performs an explicit UMDF2 / Xbox 360 handshake.
        Never raises or crashes the caller; returns False cleanly if unavailable.
        """
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return self.status == BackendStatus.ACTIVE

            self._closing = False
            while not self._response_queue.empty():
                try:
                    self._response_queue.get_nowait()
                except queue.Empty:
                    break

        self._set_status(BackendStatus.STARTING, "Starting HIDMaestro UMDF2 host...")

        cmd = self._resolve_command()
        if not cmd:
            msg = (
                "HIDMaestro helper executable not found (Phase A driverless mode). "
                "Desktop receiver continues in monitoring mode."
            )
            logger.info(msg)
            self._set_status(BackendStatus.UNAVAILABLE, msg)
            return False

        # Force UMDF2 explicitly in process environment and prevent fallback
        child_env = os.environ.copy()
        child_env["HM_BACKEND"] = REQUIRED_BACKEND

        creationflags = 0
        if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
            # Avoid flashing a second terminal window when running GUI mode
            if not (len(cmd) >= 2 and "python" in os.path.basename(cmd[0]).lower()):
                creationflags = subprocess.CREATE_NO_WINDOW

        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                bufsize=1,
                env=child_env,
                creationflags=creationflags,
            )
        except OSError as err:
            msg = f"Failed to launch HIDMaestro helper: {err}"
            logger.warning(msg)
            self._set_status(BackendStatus.UNAVAILABLE, msg)
            return False

        with self._lock:
            self._process = proc
            self._stdout_thread = threading.Thread(
                target=self._read_stdout_loop,
                args=(proc,),
                name="HidMaestroStdoutReader",
                daemon=True,
            )
            self._stderr_thread = threading.Thread(
                target=self._read_stderr_loop,
                args=(proc,),
                name="HidMaestroStderrReader",
                daemon=True,
            )
            self._stdout_thread.start()
            self._stderr_thread.start()

        # Perform strict init handshake requiring UMDF2 + xbox-360-wired + no USB/IP fallback
        init_cmd = {
            "type": "init",
            "backend": REQUIRED_BACKEND,
            "profile": REQUIRED_PROFILE,
            "allowUsbipFallback": False,
        }
        if not self._write_json_line(init_cmd):
            self._cleanup_process(mark_status=BackendStatus.ERROR, detail="Failed to send init command to helper.")
            return False

        try:
            response = self._wait_for_init_result(timeout=self._init_timeout)
        except TimeoutError:
            self._cleanup_process(
                mark_status=BackendStatus.UNAVAILABLE,
                detail="Timed out waiting for HIDMaestro helper initialization.",
            )
            return False

        if response is None:
            self._cleanup_process(
                mark_status=BackendStatus.UNAVAILABLE,
                detail="HIDMaestro helper exited before finishing initialization.",
            )
            return False

        if not response.get("ok", False):
            reason = str(response.get("reason") or "UMDF2 backend unavailable.")
            resp_status = str(response.get("status", "unavailable")).lower()
            target_status = BackendStatus.ERROR if resp_status == "error" else BackendStatus.UNAVAILABLE
            logger.warning("HIDMaestro helper reported %s: %s", resp_status, reason)
            self._cleanup_process(mark_status=target_status, detail=reason)
            return False

        actual_backend = str(response.get("backend", "")).lower()
        actual_profile = str(response.get("profile", "")).lower()
        if actual_backend != REQUIRED_BACKEND:
            err_msg = (
                f"Security policy violation: helper reported backend '{actual_backend}' "
                f"instead of required '{REQUIRED_BACKEND}'. Refusing silent fallback."
            )
            logger.error(err_msg)
            self._cleanup_process(mark_status=BackendStatus.ERROR, detail=err_msg)
            return False

        if actual_profile != REQUIRED_PROFILE:
            err_msg = f"Helper reported unexpected profile '{actual_profile}' (expected '{REQUIRED_PROFILE}')."
            logger.error(err_msg)
            self._cleanup_process(mark_status=BackendStatus.ERROR, detail=err_msg)
            return False

        self._set_status(BackendStatus.ACTIVE, "HIDMaestro UMDF2 active (Xbox 360 Wired)")
        logger.info("HIDMaestro UMDF2 backend initialized (%s).", REQUIRED_PROFILE)
        return True

    def _wait_for_init_result(self, timeout: float) -> Optional[dict]:
        """Waits on the stdout queue for an 'init_result' message or stream EOF."""
        end_time = time.monotonic() + timeout
        while True:
            remaining = end_time - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Helper init handshake timed out.")
            try:
                item = self._response_queue.get(timeout=remaining)
            except queue.Empty as err:
                raise TimeoutError("Helper init handshake timed out.") from err

            if item is None:
                return None  # Stream closed
            if item.get("type") == "init_result":
                return item

    def update_state(self, state: dict) -> None:
        if self.status != BackendStatus.ACTIVE:
            return

        payload = map_controller_state_to_host_payload(state)
        message = {"type": "update", **payload}
        if not self._write_json_line(message):
            logger.warning("Lost communication with HIDMaestro helper during state update.")
            self._cleanup_process(
                mark_status=BackendStatus.ERROR,
                detail="Lost communication with HIDMaestro helper.",
            )

    def reset(self) -> None:
        """Attempts to force the helper controller to neutral state safely."""
        with self._lock:
            proc = self._process
        if proc is None or proc.poll() is not None:
            return

        neutral = create_neutral_host_payload()
        self._write_json_line({"type": "update", **neutral})
        self._write_json_line({"type": "reset"})

    def close(self) -> None:
        """Resets controls, sends shutdown, and disposes the child process cleanly."""
        with self._lock:
            self._closing = True
            proc = self._process

        if proc is not None and proc.poll() is None:
            self.reset()
            self._write_json_line({"type": "shutdown"})

        self._cleanup_process(mark_status=BackendStatus.CLOSED, detail="HIDMaestro backend stopped.")

    def _write_json_line(self, payload: dict) -> bool:
        line = json.dumps(payload, separators=(",", ":")) + "\n"
        with self._lock:
            proc = self._process
            if proc is None or proc.poll() is not None or proc.stdin is None:
                return False
            try:
                proc.stdin.write(line)
                proc.stdin.flush()
                return True
            except (BrokenPipeError, OSError, ValueError) as err:
                logger.debug("Helper stdin write failed: %s", err)
                return False

    def _read_stdout_loop(self, proc: subprocess.Popen) -> None:
        """Reads protocol JSON lines exclusively from stdout."""
        assert proc.stdout is not None
        try:
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError as err:
                    logger.warning("Malformed JSON protocol line from helper stdout: %s (%s)", line, err)
                    continue

                if not isinstance(msg, dict):
                    continue

                msg_type = msg.get("type")
                if msg_type == "init_result":
                    self._response_queue.put(msg)
                elif msg_type == "error":
                    reason = str(msg.get("reason", "Unknown helper error"))
                    logger.error("HIDMaestro helper reported runtime error: %s", reason)
                    if self.status == BackendStatus.ACTIVE:
                        self._set_status(BackendStatus.ERROR, reason)
                elif msg_type == "ack":
                    pass
                else:
                    self._response_queue.put(msg)
        except Exception as err:
            logger.debug("Helper stdout reader stopped: %s", err)
        finally:
            self._response_queue.put(None)
            # If helper terminated unexpectedly while active, surface clean error without crashing app
            with self._lock:
                unexpected = not self._closing and self._process is proc
            if unexpected and self.status == BackendStatus.ACTIVE:
                logger.warning("HIDMaestro helper process terminated unexpectedly.")
                self._set_status(
                    BackendStatus.ERROR,
                    "HIDMaestro helper exited unexpectedly; desktop receiver remains active.",
                )

    def _read_stderr_loop(self, proc: subprocess.Popen) -> None:
        """Forwards diagnostic logs written by the helper to stderr."""
        assert proc.stderr is not None
        try:
            for raw_line in proc.stderr:
                text = raw_line.rstrip()
                if text:
                    host_logger.info("[Helper] %s", text)
        except Exception:
            pass

    def _cleanup_process(self, mark_status: BackendStatus, detail: str) -> None:
        with self._lock:
            self._closing = True
            proc = self._process
            stdout_t = self._stdout_thread
            stderr_t = self._stderr_thread
            self._process = None
            self._stdout_thread = None
            self._stderr_thread = None

        if proc is not None:
            try:
                if proc.stdin and not proc.stdin.closed:
                    proc.stdin.close()
            except Exception:
                pass

            if proc.poll() is None:
                try:
                    proc.wait(timeout=self._shutdown_timeout)
                except subprocess.TimeoutExpired:
                    logger.warning("HIDMaestro helper did not exit in %.1fs; terminating.", self._shutdown_timeout)
                    proc.terminate()
                    try:
                        proc.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=1.0)

            current = threading.current_thread()
            for reader in (stdout_t, stderr_t):
                if reader is not None and reader is not current and reader.is_alive():
                    reader.join(timeout=0.5)

            for stream in (proc.stdout, proc.stderr):
                try:
                    if stream and not stream.closed:
                        stream.close()
                except Exception:
                    pass

        self._set_status(mark_status, detail)
