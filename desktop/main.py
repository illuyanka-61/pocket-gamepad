"""
PocketGamepad — Desktop Application Entry Point
Milestone 4: Controller Input Processing

This is the main entry point to start the Windows desktop application.
It parses command-line arguments, configures logging, sets up signal handlers
for graceful shutdown, initializes the authoritative controller state and
input validator, and launches either the GUI status window or console mode.
"""

import argparse
import logging
import signal
import sys
import time

from .app_state import AppStateManager, ReceiverState
from .controller_state import ControllerStateManager
from .input_processor import InputProcessor
from .server import ReceiverServer


def configure_logging(level_name: str = "INFO") -> None:
    """
    Configures clean, understandable console logging with timestamps.
    """
    numeric_level = getattr(logging.LogLevels if hasattr(logging, "LogLevels") else logging, level_name.upper(), logging.INFO)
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
        description="PocketGamepad — Windows Desktop Receiver (Milestone 4)",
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


def run_console_mode(server: ReceiverServer, state_manager: AppStateManager, auto_start: bool = True) -> int:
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

    # Register OS signal handlers for clean exit
    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, handle_signal)

    if auto_start:
        if not server.start():
            logger.error("Failed to start receiver server. Exiting.")
            return 1

    try:
        while not stop_requested:
            time.sleep(0.2)
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received.")
    finally:
        server.stop()
        logger.info("Application shut down cleanly.")

    return 0


def main() -> int:
    """
    Main application orchestration routine.
    """
    args = parse_arguments()
    configure_logging(args.log_level)
    logger = logging.getLogger("PocketGamepad.Main")

    logger.info("==========================================")
    logger.info("PocketGamepad Desktop Receiver (Milestone 4)")
    logger.info("==========================================")

    # 1. Initialize State Managers and Input Processor
    state_manager = AppStateManager(default_host=args.host, default_port=args.port)
    controller_state = ControllerStateManager()
    input_processor = InputProcessor()

    # 2. Initialize Receiver Server
    server = ReceiverServer(
        state_manager=state_manager,
        host=args.host,
        port=args.port,
        controller_state=controller_state,
        input_processor=input_processor,
    )

    # 3. Choose between GUI mode and Console mode
    if args.console:
        return run_console_mode(server, state_manager, auto_start=not args.no_auto_start)

    # GUI Mode (Tkinter)
    try:
        from .ui import DesktopStatusWindow
        app = DesktopStatusWindow(
            server,
            state_manager,
            controller_state=controller_state,
            auto_start=not args.no_auto_start,
        )
        app.run()
        return 0
    except ImportError as e:
        logger.warning("Tkinter is not available on this system (%s). Falling back to console mode.", e)
        return run_console_mode(server, state_manager, auto_start=not args.no_auto_start)
    except Exception as e:
        logger.error("Unexpected error in desktop application: %s", e, exc_info=True)
        server.stop()
        return 1


if __name__ == "__main__":
    sys.exit(main())
