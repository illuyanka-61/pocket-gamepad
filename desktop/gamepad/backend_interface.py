"""
PocketGamepad — Virtual Controller Backend Interface & State Mapper
Milestone 5 (Phase A): HIDMaestro Integration Foundation

This module defines the abstract GamepadBackend contract and pure mapping helpers
that translate PocketGamepad's canonical controller state into the target backend's
normalized coordinate format.

For Beginners:
- Adapter Pattern: Putting a small abstract interface (GamepadBackend) between our
  ControllerStateManager and Windows-specific controller drivers ensures that our
  WebSocket server, validation logic, and GUI never depend on one specific driver.
- Coordinate Translation: PocketGamepad represents sticks in [-1.0, 1.0] (with
  negative Y = up) and D-pad directions as 4 separate booleans. HIDMaestro's
  StandardAxes helper expects [0.0, 1.0] centered at 0.5 (with 0.0 = up), and
  D-pad as a compass angle in degrees (or null/None when centered). All of that
  conversion stays cleanly inside this adapter layer.
"""

from abc import ABC, abstractmethod
from enum import Enum
import logging
import threading
from typing import Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("PocketGamepad.Gamepad")


class BackendStatus(Enum):
    """Lifecycle states for the desktop virtual controller backend."""
    UNINITIALIZED = "Not Initialized"
    STARTING = "Starting..."
    ACTIVE = "Active"
    UNAVAILABLE = "Unavailable"
    ERROR = "Error"
    CLOSED = "Stopped"


class GamepadBackendError(RuntimeError):
    """Raised when a backend encounters an explicit configuration or runtime failure."""


# Maps signed D-pad vector (dx, dy) to compass degrees (0 = North/Up clockwise)
_DPAD_VECTOR_TO_DEGREES: Dict[Tuple[int, int], Optional[float]] = {
    (0, 0): None,
    (0, 1): 0.0,
    (1, 1): 45.0,
    (1, 0): 90.0,
    (1, -1): 135.0,
    (0, -1): 180.0,
    (-1, -1): 225.0,
    (-1, 0): 270.0,
    (-1, 1): 315.0,
}

# Digital non-D-pad button keys forwarded directly
BACKEND_BUTTON_KEYS = (
    "a",
    "b",
    "x",
    "y",
    "lb",
    "rb",
    "start",
    "back",
    "guide",
)


def _clamp(value: float, minimum: float, maximum: float) -> float:
    clamped = max(minimum, min(maximum, float(value)))
    return 0.0 if clamped == 0.0 else clamped


def compute_dpad_hat_degrees(buttons: dict) -> Optional[float]:
    """
    Converts four independent D-pad booleans into an 8-way compass angle
    in degrees (0.0 = Up, 90.0 = Right, 180.0 = Down, 270.0 = Left), or None
    if centered/released. Opposing simultaneous keys cancel safely.
    """
    dx = (1 if buttons.get("dpad_right", False) else 0) - (
        1 if buttons.get("dpad_left", False) else 0
    )
    dy = (1 if buttons.get("dpad_up", False) else 0) - (
        1 if buttons.get("dpad_down", False) else 0
    )
    return _DPAD_VECTOR_TO_DEGREES.get((dx, dy))


def map_controller_state_to_host_payload(state: dict) -> dict:
    """
    Translates PocketGamepad's canonical state dictionary into the normalized
    HIDMaestro host command schema:
      - Digital buttons: booleans for a/b/x/y/lb/rb/start/back/guide
      - D-pad: hatDegrees in [0.0..315.0] or None when neutral
      - Sticks: [0.0, 1.0] centered at 0.5 (Y: 0.0 = Up, 1.0 = Down)
      - Triggers: [0.0, 1.0] (0.0 = Released, 1.0 = Full pull)
    """
    raw_buttons = state.get("buttons", {})
    raw_sticks = state.get("sticks", {})
    raw_triggers = state.get("triggers", {})

    left_stick = raw_sticks.get("left", {})
    right_stick = raw_sticks.get("right", {})

    lx = _clamp(left_stick.get("x", 0.0), -1.0, 1.0)
    ly = _clamp(left_stick.get("y", 0.0), -1.0, 1.0)
    rx = _clamp(right_stick.get("x", 0.0), -1.0, 1.0)
    ry = _clamp(right_stick.get("y", 0.0), -1.0, 1.0)

    lt = _clamp(raw_triggers.get("lt", 0.0), 0.0, 1.0)
    rt = _clamp(raw_triggers.get("rt", 0.0), 0.0, 1.0)

    mapped_buttons = {key: bool(raw_buttons.get(key, False)) for key in BACKEND_BUTTON_KEYS}

    return {
        "buttons": mapped_buttons,
        "hatDegrees": compute_dpad_hat_degrees(raw_buttons),
        "axes": {
            "leftStickX": round(0.5 + (lx * 0.5), 4),
            "leftStickY": round(0.5 + (ly * 0.5), 4),
            "rightStickX": round(0.5 + (rx * 0.5), 4),
            "rightStickY": round(0.5 + (ry * 0.5), 4),
            "leftTrigger": round(lt, 4),
            "rightTrigger": round(rt, 4),
        },
    }


def create_neutral_host_payload() -> dict:
    """Returns a guaranteed neutral mapped host payload (sticks=0.5, triggers=0.0)."""
    return map_controller_state_to_host_payload({})


class GamepadBackend(ABC):
    """
    Abstract base contract for replaceable Windows virtual controller backends.
    """

    def __init__(self) -> None:
        self._status: BackendStatus = BackendStatus.UNINITIALIZED
        self._status_detail: str = "Not initialized"
        self._status_lock = threading.Lock()
        self._status_listeners: List[Callable[[BackendStatus, str], None]] = []

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name of this backend."""

    @property
    def status(self) -> BackendStatus:
        with self._status_lock:
            return self._status

    @property
    def status_detail(self) -> str:
        with self._status_lock:
            return self._status_detail

    def _set_status(self, new_status: BackendStatus, detail: str = "") -> None:
        listeners: List[Callable[[BackendStatus, str], None]] = []
        with self._status_lock:
            if self._status == new_status and self._status_detail == detail:
                return
            self._status = new_status
            self._status_detail = detail
            listeners = list(self._status_listeners)

        for cb in listeners:
            try:
                cb(new_status, detail)
            except Exception as err:
                logger.warning("Backend status listener failed: %s", err)

    def add_status_listener(self, callback: Callable[[BackendStatus, str], None]) -> None:
        with self._status_lock:
            if callback not in self._status_listeners:
                self._status_listeners.append(callback)

    def remove_status_listener(self, callback: Callable[[BackendStatus, str], None]) -> None:
        with self._status_lock:
            if callback in self._status_listeners:
                self._status_listeners.remove(callback)

    @abstractmethod
    def initialize(self) -> bool:
        """
        Initializes the backend and attaches the virtual controller.
        Must return True on success, or False if unavailable (never crashing the app).
        """

    @abstractmethod
    def update_state(self, state: dict) -> None:
        """Applies a canonical controller state dictionary to the backend."""

    @abstractmethod
    def reset(self) -> None:
        """Immediately forces all controls to neutral on the backend."""

    @abstractmethod
    def close(self) -> None:
        """Resets controls to neutral and disposes all virtual devices cleanly."""
