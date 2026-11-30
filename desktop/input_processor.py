"""
PocketGamepad — Input Validation, Clamping & Normalization Processor
Milestone 4: Controller Input Processing

This module treats every controller state packet arriving over the network as
untrusted input. Before anything touches the desktop state model, it checks
types, rejects NaN/Infinity/out-of-range/unknown fields, applies circular stick
clamping, and applies configurable dead zones.

For Beginners:
- Never Trust Network Input: Even though our own phone JavaScript clamps numbers,
  a buggy client or unexpected tool on the Wi-Fi network could send malformed
  JSON, negative trigger values, or 'NaN' (Not a Number). Validating here
  protects the rest of the desktop application from crashes or weird behavior.
- Dead Zone: Touchscreens and thumb joints sometimes rest slightly off-center
  (for example at x = 0.02). A small radial dead zone treats tiny accidental
  movements near the center as exact 0.0, then smoothly scales remaining travel
  up to 1.0 so movement feels natural.
"""

import math
from typing import Any, Dict, Tuple

from .controller_state import ALL_DIGITAL_BUTTONS, CORE_DIGITAL_BUTTONS

SUPPORTED_PROTOCOL_VERSIONS = ("1.0",)
ALLOWED_TOP_LEVEL_KEYS = frozenset({"type", "version", "timestamp", "buttons", "sticks", "triggers"})
ALLOWED_STICK_NAMES = frozenset({"left", "right"})
ALLOWED_AXIS_NAMES = frozenset({"x", "y"})
ALLOWED_TRIGGER_NAMES = frozenset({"lt", "rt"})
ALLOWED_BUTTON_SET = frozenset(ALL_DIGITAL_BUTTONS)

# Tiny IEEE-754 floating-point margin permitted at exact bounds before clamping
FLOAT_EPSILON = 1e-5


class InputValidationError(ValueError):
    """Raised when an incoming controller_state payload fails safety validation."""


def clamp_float(value: float, minimum: float, maximum: float) -> float:
    """Clamps a finite float strictly between minimum and maximum and avoids -0.0."""
    clamped = max(minimum, min(maximum, value))
    return 0.0 if clamped == 0.0 else clamped


def _validate_finite_number(value: Any, field_name: str) -> float:
    """Ensures a value is an int or float (never bool), and not NaN or Infinity."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputValidationError(f"Field '{field_name}' must be a numeric value.")

    numeric = float(value)
    if not math.isfinite(numeric):
        raise InputValidationError(f"Field '{field_name}' must be finite (NaN/Infinity rejected).")

    return numeric


class InputProcessor:
    """
    Validates raw controller_state JSON dictionaries and normalizes analog inputs.
    """

    def __init__(self, stick_deadzone: float = 0.05, trigger_deadzone: float = 0.02) -> None:
        if not (0.0 <= stick_deadzone < 0.9):
            raise ValueError("stick_deadzone must be between 0.0 and 0.9")
        if not (0.0 <= trigger_deadzone < 0.9):
            raise ValueError("trigger_deadzone must be between 0.0 and 0.9")

        self.stick_deadzone = stick_deadzone
        self.trigger_deadzone = trigger_deadzone

    def process_stick_axes(self, raw_x: float, raw_y: float) -> Tuple[float, float]:
        """
        Normalizes a pair of validated stick axes [-1.0, 1.0]:
        1. Clamps components to [-1.0, 1.0].
        2. Clamps circular magnitude so diagonals stay within unit circle radius 1.0.
        3. Applies scaled radial dead-zone to eliminate resting jitter smoothly.
        """
        x = clamp_float(raw_x, -1.0, 1.0)
        y = clamp_float(raw_y, -1.0, 1.0)

        magnitude = math.hypot(x, y)
        if magnitude == 0.0:
            return 0.0, 0.0

        # Circular clamping: keep diagonal stick distance within unit radius 1.0
        if magnitude > 1.0:
            x = x / magnitude
            y = y / magnitude
            magnitude = 1.0

        if self.stick_deadzone > 0.0:
            if magnitude < self.stick_deadzone:
                return 0.0, 0.0
            # Rescale [deadzone, 1.0] smoothly back to [0.0, 1.0]
            scaled_mag = (magnitude - self.stick_deadzone) / (1.0 - self.stick_deadzone)
            scale = scaled_mag / magnitude
            x = clamp_float(x * scale, -1.0, 1.0)
            y = clamp_float(y * scale, -1.0, 1.0)

        norm_x = round(x, 4)
        norm_y = round(y, 4)
        return (0.0 if norm_x == 0.0 else norm_x), (0.0 if norm_y == 0.0 else norm_y)

    def process_trigger_value(self, raw_val: float) -> float:
        """
        Normalizes a validated trigger value [0.0, 1.0] and applies trigger dead-zone.
        """
        val = clamp_float(raw_val, 0.0, 1.0)

        if self.trigger_deadzone > 0.0:
            if val < self.trigger_deadzone:
                return 0.0
            val = clamp_float(
                (val - self.trigger_deadzone) / (1.0 - self.trigger_deadzone),
                0.0,
                1.0,
            )

        norm_val = round(val, 4)
        return 0.0 if norm_val == 0.0 else norm_val

    def validate_and_normalize(self, payload: Any) -> dict:
        """
        Validates an untrusted controller_state JSON object and returns a clean,
        canonical normalized state dictionary ready for ControllerStateManager.

        Raises InputValidationError if any structure, key, type, finiteness,
        or range rule is violated.
        """
        if not isinstance(payload, dict):
            raise InputValidationError("Payload must be a JSON object.")

        # Reject unexpected top-level keys
        unknown_top_keys = set(payload.keys()) - ALLOWED_TOP_LEVEL_KEYS
        if unknown_top_keys:
            raise InputValidationError(
                f"Unknown top-level field(s): {', '.join(sorted(unknown_top_keys))}"
            )

        if payload.get("type") != "controller_state":
            raise InputValidationError("Invalid message type; expected 'controller_state'.")

        version = payload.get("version", "1.0")
        if not isinstance(version, str) or version not in SUPPORTED_PROTOCOL_VERSIONS:
            raise InputValidationError(f"Unsupported protocol version: '{version}'.")

        if "timestamp" in payload and payload["timestamp"] is not None:
            _validate_finite_number(payload["timestamp"], "timestamp")

        # Require all three control groups
        for section in ("buttons", "sticks", "triggers"):
            if section not in payload:
                raise InputValidationError(f"Missing required section '{section}'.")

        validated_buttons = self._validate_buttons(payload["buttons"])
        validated_sticks = self._validate_sticks(payload["sticks"])
        validated_triggers = self._validate_triggers(payload["triggers"])

        return {
            "buttons": validated_buttons,
            "sticks": validated_sticks,
            "triggers": validated_triggers,
        }

    def _validate_buttons(self, raw_buttons: Any) -> Dict[str, bool]:
        if not isinstance(raw_buttons, dict):
            raise InputValidationError("Section 'buttons' must be an object.")

        unknown_buttons = set(raw_buttons.keys()) - ALLOWED_BUTTON_SET
        if unknown_buttons:
            raise InputValidationError(
                f"Unknown control(s) in 'buttons': {', '.join(sorted(unknown_buttons))}"
            )

        missing_core = [btn for btn in CORE_DIGITAL_BUTTONS if btn not in raw_buttons]
        if missing_core:
            raise InputValidationError(
                f"Missing required button(s): {', '.join(missing_core)}"
            )

        result: Dict[str, bool] = {}
        for btn in ALL_DIGITAL_BUTTONS:
            if btn not in raw_buttons:
                result[btn] = False  # Optional 'guide' defaults safely to False if omitted
                continue

            val = raw_buttons[btn]
            if not isinstance(val, bool):
                raise InputValidationError(
                    f"Button '{btn}' must be a boolean (true/false), got {type(val).__name__}."
                )
            result[btn] = val

        return result

    def _validate_sticks(self, raw_sticks: Any) -> Dict[str, Dict[str, float]]:
        if not isinstance(raw_sticks, dict):
            raise InputValidationError("Section 'sticks' must be an object.")

        unknown_sticks = set(raw_sticks.keys()) - ALLOWED_STICK_NAMES
        if unknown_sticks:
            raise InputValidationError(
                f"Unknown stick(s): {', '.join(sorted(unknown_sticks))}"
            )

        result: Dict[str, Dict[str, float]] = {}
        for stick_name in ("left", "right"):
            if stick_name not in raw_sticks:
                raise InputValidationError(f"Missing stick '{stick_name}'.")

            stick_obj = raw_sticks[stick_name]
            if not isinstance(stick_obj, dict):
                raise InputValidationError(f"Stick '{stick_name}' must be an object.")

            unknown_axes = set(stick_obj.keys()) - ALLOWED_AXIS_NAMES
            if unknown_axes:
                raise InputValidationError(
                    f"Unknown axis in '{stick_name}' stick: {', '.join(sorted(unknown_axes))}"
                )

            if "x" not in stick_obj or "y" not in stick_obj:
                raise InputValidationError(f"Stick '{stick_name}' must define both 'x' and 'y'.")

            raw_x = _validate_finite_number(stick_obj["x"], f"sticks.{stick_name}.x")
            raw_y = _validate_finite_number(stick_obj["y"], f"sticks.{stick_name}.y")

            if raw_x < (-1.0 - FLOAT_EPSILON) or raw_x > (1.0 + FLOAT_EPSILON):
                raise InputValidationError(
                    f"Field 'sticks.{stick_name}.x' value {raw_x} is out of range [-1.0, 1.0]."
                )
            if raw_y < (-1.0 - FLOAT_EPSILON) or raw_y > (1.0 + FLOAT_EPSILON):
                raise InputValidationError(
                    f"Field 'sticks.{stick_name}.y' value {raw_y} is out of range [-1.0, 1.0]."
                )

            norm_x, norm_y = self.process_stick_axes(raw_x, raw_y)
            result[stick_name] = {"x": norm_x, "y": norm_y}

        return result

    def _validate_triggers(self, raw_triggers: Any) -> Dict[str, float]:
        if not isinstance(raw_triggers, dict):
            raise InputValidationError("Section 'triggers' must be an object.")

        unknown_triggers = set(raw_triggers.keys()) - ALLOWED_TRIGGER_NAMES
        if unknown_triggers:
            raise InputValidationError(
                f"Unknown trigger(s): {', '.join(sorted(unknown_triggers))}"
            )

        result: Dict[str, float] = {}
        for trig_name in ("lt", "rt"):
            if trig_name not in raw_triggers:
                raise InputValidationError(f"Missing trigger '{trig_name}'.")

            raw_val = _validate_finite_number(raw_triggers[trig_name], f"triggers.{trig_name}")
            if raw_val < (0.0 - FLOAT_EPSILON) or raw_val > (1.0 + FLOAT_EPSILON):
                raise InputValidationError(
                    f"Field 'triggers.{trig_name}' value {raw_val} is out of range [0.0, 1.0]."
                )

            result[trig_name] = self.process_trigger_value(raw_val)

        return result
