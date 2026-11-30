"""
PocketGamepad — Driverless Mock Virtual Controller Backend
Milestone 5 (Phase A): Testing & Driverless Verification

This implementation satisfies the GamepadBackend contract completely in memory,
recording every mapped state update, reset, and lifecycle transition without
requiring Windows drivers, certificates, or .NET runtimes.
"""

import copy
import threading
from typing import List, Optional

from .backend_interface import (
    BackendStatus,
    GamepadBackend,
    create_neutral_host_payload,
    map_controller_state_to_host_payload,
)


class MockGamepadBackend(GamepadBackend):
    """
    Driverless in-memory backend used for automated testing and headless dev work.
    """

    def __init__(self, simulate_unavailable: bool = False) -> None:
        super().__init__()
        self._simulate_unavailable = simulate_unavailable
        self._lock = threading.Lock()
        self.initialized = False
        self.closed = False
        self.reset_count = 0
        self.history: List[dict] = []
        self.last_payload: Optional[dict] = None

    @property
    def name(self) -> str:
        return "Mock Backend (Driverless)"

    def initialize(self) -> bool:
        self._set_status(BackendStatus.STARTING, "Initializing mock controller...")
        if self._simulate_unavailable:
            self._set_status(
                BackendStatus.UNAVAILABLE,
                "Mock backend configured as unavailable.",
            )
            return False

        with self._lock:
            self.initialized = True
            self.closed = False
            self.last_payload = create_neutral_host_payload()

        self._set_status(BackendStatus.ACTIVE, "Mock Xbox 360 controller ready (no driver)")
        return True

    def update_state(self, state: dict) -> None:
        if self.status != BackendStatus.ACTIVE:
            return

        payload = map_controller_state_to_host_payload(state)
        with self._lock:
            self.last_payload = payload
            self.history.append(copy.deepcopy(payload))

    def reset(self) -> None:
        if self.status != BackendStatus.ACTIVE:
            return

        neutral = create_neutral_host_payload()
        with self._lock:
            self.reset_count += 1
            self.last_payload = neutral
            self.history.append(copy.deepcopy(neutral))

    def close(self) -> None:
        if self.status == BackendStatus.ACTIVE:
            self.reset()
        with self._lock:
            self.closed = True
            self.initialized = False
        self._set_status(BackendStatus.CLOSED, "Mock backend closed")
