"""
PocketGamepad — Desktop Application Entry Point
Milestone 5 (Phase A): Virtual Controller Backend Integration

This is the main entry point to start the Windows desktop application.
It parses command-line arguments, configures logging, initializes the
authoritative controller state, input processor, receiver server, and optional
replaceable gamepad backend, and launches either the GUI or console mode.
"""

import argparse
import logging
import signal
import sys
import time
from typing import Optional

from .app_state import AppStateManager, ReceiverState
from .controller_state import ControllerStateManager
from .gamepad import GamepadBackend, HidMaestroBackend, MockGamepadBackend
from .input_processor import InputProcessor
from .server import ReceiverServer


def configure_logging(level_name: str = "INFO") -> None:
    """
    Configures clean, understandable console logging with timestamps.
    """
    numeric_level = getattr(logging, level_name.upper(), logging.INFO)
    log_format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    date_format = "%H:%M:%S"

    logging.basicConfig(
        level=numeric_level,
        format=log_format,
        datefmt=date_format,
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def parse_arguments() -> argparse.Namespace:
    """
    Defines and parses command-line flags for the desktop application.
    """
    parser = argparse.ArgumentParser(
        description="PocketGamepad — Windows Desktop Receiver (Milestone 5 Phase A)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Local network address to bind the receiver (use 0.0.0.0 for local Wi-Fi).",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Port number for the receiver.",
    )

    parser.add_argument(
        "--backend",
        type=str,
        default="hidmaestro",
        choices=["hidmaestro", "mock", "none"],
        help="Gamepad backend adapter to use ('hidmaestro' uses UMDF2 Xbox 360 wired profile).",
    )

    parser.add_argument(
        "--console",
        action="store_true",
        help="Run in terminal console mode without opening the GUI window.",
    )

    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Verbosity level for application logs.",
    )

    parser.add_argument(
        "--no-auto-start",
        action="store_true",
        help="Do not start the server automatically upon launch.",
    )

    return parser.parse_args()


def create_gamepad_backend(backend_name: str) -> Optional[GamepadBackend]:
    """Creates the configured GamepadBackend adapter instance."""
    if backend_name == "hidmaestro":
        return HidMaestroBackend()
    if backend_name == "mock":
        return MockGamepadBackend()
    return None


def bind_backend_to_state(
    controller_state: ControllerStateManager,
    state_manager: AppStateManager,
    gamepad_backend: Optional[GamepadBackend],
) -> None:
    """
    Wires authoritative controller state changes and connection lifecycle resets
    to the gamepad backend without coupling ReceiverServer to any driver.
    """
    if gamepad_backend is None:
        return

    logger = logging.getLogger("PocketGamepad.Main")

    def on_controller_change(snapshot: dict) -> None:
        try:
            gamepad_backend.update_state(snapshot)
        except Exception as err:
            logger.warning("Gamepad backend update error (receiver continues): %s", err)

    def on_connection_change(new_state: ReceiverState) -> None:
        if new_state in (ReceiverState.READY, ReceiverState.STOPPED, ReceiverState.DISCONNECTED, ReceiverState.ERROR):
            try:
                gamepad_backend.reset()
            except Exception as err:
                logger.warning("Gamepad backend reset error: %s", err)

    controller_state.add_listener(on_controller_change)
    state_manager.add_listener(on_connection_change)


def run_console_mode(
    server: ReceiverServer,
    state_manager: AppStateManager,
    gamepad_backend: Optional[GamepadBackend] = None,
    auto_start: bool = True,
) -> int:
    """
    Runs the receiver in terminal console mode with graceful Ctrl+C handling.
    """
    logger = logging.getLogger("PocketGamepad.Main")
    logger.info("Running in console mode. Press Ctrl+C to shut down.")

    stop_requested = False

    def handle_signal(sig, frame):
        nonlocal stop_requested
        if not stop_requested:
            logger.info("Shutdown signal received (Ctrl+C). Cleaning up...")
            stop_requested = True

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, handle_signal)

    if auto_start:
        if not server.start():
            logger.error("Failed to start receiver server. Exiting.")
            if gamepad_backend is not None:
                gamepad_backend.close()
            return 1

    try:
        while not stop_requested:
            time.sleep(0.2)
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received.")
    finally:
        server.stop()
        if gamepad_backend is not None:
            try:
                gamepad_backend.close()
            except Exception as err:
                logger.warning("Error closing gamepad backend: %s", err)
        logger.info("Application shut down cleanly.")

    return 0


def main() -> int:
    """
    Main application orchestration routine.
    """
    args = parse_arguments()
    configure_logging(args.log_level)
    logger = logging.getLogger("PocketGamepad.Main")

    logger.info("====================================================")
    logger.info("PocketGamepad Desktop Receiver (Milestone 5 Phase A)")
    logger.info("====================================================")

    # 1. Initialize State Managers and Input Processor
    state_manager = AppStateManager(default_host=args.host, default_port=args.port)
    controller_state = ControllerStateManager()
    input_processor = InputProcessor()

    # 2. Initialize Virtual Controller Backend safely (non-fatal if unavailable)
    gamepad_backend = create_gamepad_backend(args.backend)
    if gamepad_backend is not None:
        try:
            ok = gamepad_backend.initialize()
            if not ok:
                logger.warning(
                    "Gamepad backend '%s' is unavailable (%s). Continuing in monitoring mode.",
                    gamepad_backend.name,
                    gamepad_backend.status_detail,
                )
        except Exception as err:
            logger.warning("Gamepad backend startup error (%s). Continuing in monitoring mode.", err)

    bind_backend_to_state(controller_state, state_manager, gamepad_backend)

    # 3. Initialize Receiver Server
    server = ReceiverServer(
        state_manager=state_manager,
        host=args.host,
        port=args.port,
        controller_state=controller_state,
        input_processor=input_processor,
    )

    # 4. Choose between GUI mode and Console mode
    if args.console:
        return run_console_mode(
            server,
            state_manager,
            gamepad_backend=gamepad_backend,
            auto_start=not args.no_auto_start,
        )

    # GUI Mode (Tkinter)
    try:
        from .ui import DesktopStatusWindow
        app = DesktopStatusWindow(
            server,
            state_manager,
            controller_state=controller_state,
            gamepad_backend=gamepad_backend,
            auto_start=not args.no_auto_start,
        )
        app.run()
        return 0
    except ImportError as e:
        logger.warning("Tkinter is not available on this system (%s). Falling back to console mode.", e)
        return run_console_mode(
            server,
            state_manager,
            gamepad_backend=gamepad_backend,
            auto_start=not args.no_auto_start,
        )
    except Exception as e:
        logger.error("Unexpected error in desktop application: %s", e, exc_info=True)
        server.stop()
        if gamepad_backend is not None:
            try:
                gamepad_backend.close()
            except Exception:
                pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
