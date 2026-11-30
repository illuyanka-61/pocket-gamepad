"""
PocketGamepad — Application State Model
Milestone 2: Python Desktop Receiver Foundation

This module defines the possible states for the desktop receiver and
provides a thread-safe container to track and update the state.

For Beginners:
- An Enum (Enumeration) gives meaningful names to fixed states instead
  of using raw text strings or magic numbers. In C, this is just like 'enum'.
- A Lock (threading.Lock) ensures that if the server thread and the GUI
  thread try to read or change the state at the exact same moment, they
  don't interfere with each other (preventing 'race conditions').
"""

from enum import Enum
import threading
from typing import Callable, List, Optional


class ReceiverState(Enum):
    """
    All valid states the desktop receiver can be in.
    """
    STOPPED = "Stopped"
    STARTING = "Starting..."
    READY = "Ready (Listening)"
    CONNECTED = "Connected"
    DISCONNECTED = "Disconnected"
    ERROR = "Error"


class AppStateManager:
    """
    Thread-safe manager for the desktop application's lifecycle state.
    """

    def __init__(self, default_host: str = "127.0.0.1", default_port: int = 8765):
        # We start in the STOPPED state until the user or system starts the server.
        self._state: ReceiverState = ReceiverState.STOPPED
        self._host: str = default_host
        self._port: int = default_port
        self._last_error: Optional[str] = None
        self._client_info: Optional[str] = None
        self._last_message: Optional[dict] = None

        # Lock to ensure thread-safe state reads and writes
        self._lock = threading.Lock()

        # List of callback functions to notify when state changes
        # e.g., to tell the GUI to update its display
        self._listeners: List[Callable[[ReceiverState], None]] = []

    @property
    def state(self) -> ReceiverState:
        """Returns the current state in a thread-safe manner."""
        with self._lock:
            return self._state

    @property
    def host(self) -> str:
        with self._lock:
            return self._host

    @property
    def port(self) -> int:
        with self._lock:
            return self._port

    @property
    def last_error(self) -> Optional[str]:
        with self._lock:
            return self._last_error

    @property
    def client_info(self) -> Optional[str]:
        """Returns details about the currently connected phone client (e.g. IP:port)."""
        with self._lock:
            return self._client_info

    @property
    def last_message(self) -> Optional[dict]:
        """Returns the most recently received test message."""
        with self._lock:
            return self._last_message

    def set_address(self, host: str, port: int) -> None:
        """Updates the configured host address and port number."""
        with self._lock:
            self._host = host
            self._port = port

    def set_client(self, client_info: Optional[str]) -> None:
        """Sets or clears the connected phone client information."""
        with self._lock:
            self._client_info = client_info

    def set_last_message(self, message: dict) -> None:
        """Stores the most recently received message for diagnostics and UI display."""
        with self._lock:
            self._last_message = message

    def set_state(self, new_state: ReceiverState, error_message: Optional[str] = None) -> None:
        """
        Transitions to a new state and notifies all registered listeners.
        """
        listeners_to_call = []
        with self._lock:
            if self._state == new_state and error_message == self._last_error:
                return  # No change

            self._state = new_state
            if error_message is not None:
                self._last_error = error_message
            elif new_state != ReceiverState.ERROR:
                self._last_error = None

            # Copy the listener list inside the lock
            listeners_to_call = list(self._listeners)

        # Execute callbacks outside the lock to prevent deadlocks
        for callback in listeners_to_call:
            try:
                callback(new_state)
            except Exception as e:
                # Listener failure shouldn't crash the state manager
                print(f"[Warning] State listener failed: {e}")

    def add_listener(self, callback: Callable[[ReceiverState], None]) -> None:
        """
        Registers a callback function that is invoked whenever the state changes.
        """
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[ReceiverState], None]) -> None:
        """Removes a previously registered callback."""
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def get_summary(self) -> dict:
        """
        Returns a dictionary summary of the current state, useful for logging.
        """
        with self._lock:
            return {
                "state": self._state.value,
                "host": self._host,
                "port": self._port,
                "last_error": self._last_error,
                "client": self._client_info,
            }

