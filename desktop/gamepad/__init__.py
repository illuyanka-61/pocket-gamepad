"""
PocketGamepad — Virtual Controller Backend Package
Milestone 5 (Phase A): HIDMaestro UMDF2 Adapter Layer
"""

from .backend_interface import (
    BACKEND_BUTTON_KEYS,
    BackendStatus,
    GamepadBackend,
    GamepadBackendError,
    compute_dpad_hat_degrees,
    create_neutral_host_payload,
    map_controller_state_to_host_payload,
)
from .hidmaestro_backend import HidMaestroBackend, REQUIRED_BACKEND, REQUIRED_PROFILE
from .mock_backend import MockGamepadBackend

__all__ = [
    "BACKEND_BUTTON_KEYS",
    "BackendStatus",
    "GamepadBackend",
    "GamepadBackendError",
    "HidMaestroBackend",
    "MockGamepadBackend",
    "REQUIRED_BACKEND",
    "REQUIRED_PROFILE",
    "compute_dpad_hat_degrees",
    "create_neutral_host_payload",
    "map_controller_state_to_host_payload",
]
