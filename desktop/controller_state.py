"""
PocketGamepad — Canonical Controller State Model
Milestone 4: Controller Input Processing

This module defines the single authoritative controller state stored on the
Windows desktop receiver. It holds the current status of every digital button,
both analog thumbsticks, and both analog triggers in a thread-safe container.

For Beginners:
- Canonical State: Rather than storing separate variables scattered across files,
  we keep one standard dictionary layout for the entire controller. This makes
  debugging, network synchronization, and future integration straightforward.
- Neutral State: All buttons released (False), both sticks centered (0.0, 0.0),
  and both triggers released (0.0). On any disconnect or error, the receiver
  immediately forces a reset to this safe neutral state so no inputs stay stuck.
- Thread Safety: Because the WebSocket server updates the controller state from
  a background thread while the Tkinter GUI reads it from the main thread,
  every read and write is guarded by a threading.Lock.
"""

import copy
import logging
import threading
import time
from typing import Callable, Dict, List, Optional

logger = logging.getLogger("PocketGamepad.ControllerState")

# Core 12 controls required in all payloads
CORE_DIGITAL_BUTTONS = (
    "a",
    "b",
    "x",
    "y",
    "lb",
    "rb",
    "start",
    "back",
    "dpad_up",
    "dpad_down",
    "dpad_left",
    "dpad_right",
)

# All 13 digital controls present on the mobile interface (includes optional guide)
ALL_DIGITAL_BUTTONS = CORE_DIGITAL_BUTTONS + ("guide",)


def create_neutral_state() -> dict:
    """
    Creates and returns a fresh controller state dictionary in neutral position.
    """
    return {
        "buttons": {btn: False for btn in ALL_DIGITAL_BUTTONS},
        "sticks": {
            "left": {"x": 0.0, "y": 0.0},
            "right": {"x": 0.0, "y": 0.0},
        },
        "triggers": {
            "lt": 0.0,
            "rt": 0.0,
        },
    }


class ControllerStateManager:
    """
    Thread-safe manager holding the desktop's authoritative controller state.
    """

    def __init__(self) -> None:
        self._state: dict = create_neutral_state()
        self._last_updated: Optional[float] = None
        self._packet_count: int = 0
        self._lock = threading.Lock()
        self._listeners: List[Callable[[dict], None]] = []

    def get_state(self) -> dict:
        """Returns a deep copy of the current controller state safely."""
        with self._lock:
            return copy.deepcopy(self._state)

    def get_diagnostics(self) -> dict:
        """Returns update metrics safely for status displays and testing."""
        with self._lock:
            return {
                "packet_count": self._packet_count,
                "last_updated": self._last_updated,
                "is_neutral": self._check_is_neutral_unlocked(),
            }

    def is_neutral(self) -> bool:
        """Returns True if every button is released and all axes/triggers are 0.0."""
        with self._lock:
            return self._check_is_neutral_unlocked()

    def _check_is_neutral_unlocked(self) -> bool:
        """Internal neutral check (must be called while holding self._lock)."""
        if any(self._state["buttons"].values()):
            return False
        for stick_name in ("left", "right"):
            stick = self._state["sticks"][stick_name]
            if stick["x"] != 0.0 or stick["y"] != 0.0:
                return False
        if self._state["triggers"]["lt"] != 0.0 or self._state["triggers"]["rt"] != 0.0:
            return False
        return True

    def update_state(self, normalized_state: dict) -> bool:
        """
        Atomically replaces the authoritative controller state with a validated,
        normalized state dictionary.

        Returns True if the controller values changed compared to the previous state.
        Notifies listeners outside the lock whenever a change occurs.
        """
        listeners_to_notify: List[Callable[[dict], None]] = []
        snapshot: Optional[dict] = None
        changed = False

        with self._lock:
            new_snapshot: Dict[str, dict] = {
                "buttons": {
                    btn: bool(normalized_state["buttons"].get(btn, False))
                    for btn in ALL_DIGITAL_BUTTONS
                },
                "sticks": {
                    "left": {
                        "x": float(normalized_state["sticks"]["left"]["x"]),
                        "y": float(normalized_state["sticks"]["left"]["y"]),
                    },
                    "right": {
                        "x": float(normalized_state["sticks"]["right"]["x"]),
                        "y": float(normalized_state["sticks"]["right"]["y"]),
                    },
                },
                "triggers": {
                    "lt": float(normalized_state["triggers"]["lt"]),
                    "rt": float(normalized_state["triggers"]["rt"]),
                },
            }

            changed = new_snapshot != self._state
            self._state = new_snapshot
            self._packet_count += 1
            self._last_updated = time.time()

            if changed and self._listeners:
                snapshot = copy.deepcopy(self._state)
                listeners_to_notify = list(self._listeners)

        if snapshot is not None:
            self._notify_listeners(listeners_to_notify, snapshot)

        return changed

    def reset_to_neutral(self, reason: str = "manual_reset") -> None:
        """
        Fail-Safe: Immediately releases every button and returns sticks and
        triggers to 0.0. Always notifies listeners if the state was non-neutral.
        """
        listeners_to_notify: List[Callable[[dict], None]] = []
        snapshot: Optional[dict] = None

        with self._lock:
            was_neutral = self._check_is_neutral_unlocked()
            self._state = create_neutral_state()
            self._last_updated = time.time()
            if not was_neutral:
                logger.info("Controller state reset to neutral (%s).", reason)
            else:
                logger.debug("Controller state confirmed neutral (%s).", reason)

            if self._listeners:
                snapshot = copy.deepcopy(self._state)
                listeners_to_notify = list(self._listeners)

        if snapshot is not None:
            self._notify_listeners(listeners_to_notify, snapshot)

    def add_listener(self, callback: Callable[[dict], None]) -> None:
        """Registers a callback invoked whenever controller state changes."""
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[dict], None]) -> None:
        """Unregisters a previously added callback."""
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    @staticmethod
    def _notify_listeners(listeners: List[Callable[[dict], None]], snapshot: dict) -> None:
        for callback in listeners:
            try:
                callback(copy.deepcopy(snapshot))
            except Exception as err:
                logger.warning("Controller state listener error: %s", err)
