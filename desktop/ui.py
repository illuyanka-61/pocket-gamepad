"""
PocketGamepad — Desktop Status Window (Tkinter GUI)
Milestone 4: Controller Input Processing

This module provides the Windows desktop status window displaying:
1. Connection status, local Wi-Fi WebSocket URL, client IP, and test messages.
2. Live authoritative controller state: pressed digital buttons, Left/Right
   joystick positions (numeric + visual canvas), and LT/RT trigger bars.

For Beginners:
- Thread-Safe Coalescing: Network packets can arrive from the phone up to ~60
  times per second on a background thread. Instead of asking Tkinter to redraw
  on every single packet, we store the latest snapshot behind a thread lock and
  let Tkinter repaint up to ~30 times per second only when the state changed.
  This keeps the desktop UI snappy and responsive without blocking networking.
"""

import logging
import queue
import threading
import tkinter as tk
from typing import Dict, Optional

from .app_state import AppStateManager, ReceiverState
from .controller_state import ALL_DIGITAL_BUTTONS, ControllerStateManager, create_neutral_state
from .gamepad import BackendStatus, GamepadBackend
from .server import ReceiverServer

logger = logging.getLogger("PocketGamepad.UI")

# Human-friendly short labels and accent colors for button badges
BUTTON_DISPLAY_META = {
    "a": ("A", "#22c55e"),
    "b": ("B", "#ef4444"),
    "x": ("X", "#3b82f6"),
    "y": ("Y", "#eab308"),
    "lb": ("LB", "#38bdf8"),
    "rb": ("RB", "#38bdf8"),
    "back": ("BACK", "#94a3b8"),
    "start": ("START", "#94a3b8"),
    "guide": ("XBOX", "#22c55e"),
    "dpad_up": ("UP", "#38bdf8"),
    "dpad_down": ("DOWN", "#38bdf8"),
    "dpad_left": ("LEFT", "#38bdf8"),
    "dpad_right": ("RIGHT", "#38bdf8"),
}


class DesktopStatusWindow:
    """
    Tkinter GUI window to monitor receiver state, connected phone status,
    and live controller input state.
    """

    def __init__(
        self,
        server: ReceiverServer,
        state_manager: AppStateManager,
        controller_state: Optional[ControllerStateManager] = None,
        gamepad_backend: Optional[GamepadBackend] = None,
        auto_start: bool = True,
    ):
        self.server = server
        self.state_manager = state_manager
        self.controller_state = controller_state or server.controller_state
        self.gamepad_backend = gamepad_backend
        self.auto_start = auto_start

        self.root = tk.Tk()
        self.root.title("PocketGamepad — Desktop Receiver")
        self.root.geometry("560x720")
        self.root.minsize(500, 660)
        self.root.configure(bg="#12141a")

        # Color scheme matching the PocketGamepad dark aesthetic
        self.colors = {
            "bg": "#12141a",
            "card_bg": "#1c202a",
            "surface": "#252b38",
            "border": "#2d3342",
            "text": "#f1f5f9",
            "subtext": "#94a3b8",
            "muted": "#475569",
            "green": "#22c55e",
            "red": "#ef4444",
            "amber": "#f59e0b",
            "blue": "#38bdf8",
            "gray": "#64748b",
            "btn_bg": "#252b38",
            "btn_active": "#323a4b",
        }

        self._ui_queue: queue.Queue = queue.Queue()
        self._controller_lock = threading.Lock()
        self._latest_controller_snapshot: dict = create_neutral_state()
        self._controller_dirty = True
        self._backend_dirty = True
        self._is_closing = False

        # Controller widget references populated in _build_widgets
        self.button_badges: Dict[str, tk.Label] = {}
        self.stick_canvases: Dict[str, dict] = {}
        self.trigger_widgets: Dict[str, dict] = {}
        self.controller_summary_label: Optional[tk.Label] = None
        self.backend_label: Optional[tk.Label] = None

        self._build_widgets()
        self._register_callbacks()
        self._schedule_queue_poll()

        # Handle window 'X' close button gracefully
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_widgets(self) -> None:
        """Constructs the connection card and live controller state visualizers."""
        # Top Header
        header_frame = tk.Frame(self.root, bg=self.colors["bg"], pady=10)
        header_frame.pack(fill=tk.X, padx=16)

        tk.Label(
            header_frame,
            text="PocketGamepad Receiver",
            font=("Segoe UI", 14, "bold"),
            fg=self.colors["text"],
            bg=self.colors["bg"],
        ).pack(anchor="w")

        tk.Label(
            header_frame,
            text="Milestone 5 (Phase A): Virtual Controller Integration",
            font=("Segoe UI", 9),
            fg=self.colors["subtext"],
            bg=self.colors["bg"],
        ).pack(anchor="w")

        # Card 1: Connection & Receiver Status
        conn_card = tk.Frame(
            self.root,
            bg=self.colors["card_bg"],
            highlightbackground=self.colors["border"],
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        conn_card.pack(fill=tk.X, padx=16, pady=(0, 8))

        top_row = tk.Frame(conn_card, bg=self.colors["card_bg"])
        top_row.pack(fill=tk.X)

        status_col = tk.Frame(top_row, bg=self.colors["card_bg"])
        status_col.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            status_col,
            text="RECEIVER STATUS",
            font=("Segoe UI", 8, "bold"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        ).pack(anchor="w")
        self.status_label = tk.Label(
            status_col,
            text="Stopped",
            font=("Segoe UI", 11, "bold"),
            fg=self.colors["gray"],
            bg=self.colors["card_bg"],
        )
        self.status_label.pack(anchor="w")

        addr_col = tk.Frame(top_row, bg=self.colors["card_bg"])
        addr_col.pack(side=tk.RIGHT, anchor="e")
        tk.Label(
            addr_col,
            text="PHONE WEBSOCKET ADDRESS",
            font=("Segoe UI", 8, "bold"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        ).pack(anchor="e")
        display_ip = self.server.local_ip if self.server.host == "0.0.0.0" else self.server.host
        self.address_label = tk.Label(
            addr_col,
            text=f"ws://{display_ip}:{self.server.port}",
            font=("Consolas", 10, "bold"),
            fg=self.colors["blue"],
            bg=self.colors["card_bg"],
        )
        self.address_label.pack(anchor="e")

        tk.Frame(conn_card, height=1, bg=self.colors["border"]).pack(fill=tk.X, pady=6)

        info_row = tk.Frame(conn_card, bg=self.colors["card_bg"])
        info_row.pack(fill=tk.X)

        client_col = tk.Frame(info_row, bg=self.colors["card_bg"])
        client_col.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            client_col,
            text="CONNECTED PHONE CLIENT",
            font=("Segoe UI", 8, "bold"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        ).pack(anchor="w")
        self.client_label = tk.Label(
            client_col,
            text="None (Awaiting phone connection)",
            font=("Segoe UI", 9),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        )
        self.client_label.pack(anchor="w")

        msg_col = tk.Frame(info_row, bg=self.colors["card_bg"])
        msg_col.pack(side=tk.RIGHT, anchor="e")
        tk.Label(
            msg_col,
            text="LATEST TEST MESSAGE",
            font=("Segoe UI", 8, "bold"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        ).pack(anchor="e")
        self.message_label = tk.Label(
            msg_col,
            text="No messages received yet",
            font=("Segoe UI", 9, "italic"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
            wraplength=220,
            justify="right",
        )
        self.message_label.pack(anchor="e")

        self.error_label = tk.Label(
            conn_card,
            text="",
            font=("Segoe UI", 8),
            fg=self.colors["red"],
            bg=self.colors["card_bg"],
            wraplength=490,
            justify="left",
        )
        self.error_label.pack(anchor="w", pady=(2, 0))

        tk.Frame(conn_card, height=1, bg=self.colors["border"]).pack(fill=tk.X, pady=6)

        backend_row = tk.Frame(conn_card, bg=self.colors["card_bg"])
        backend_row.pack(fill=tk.X)
        tk.Label(
            backend_row,
            text="VIRTUAL CONTROLLER BACKEND",
            font=("Segoe UI", 8, "bold"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        ).pack(anchor="w")
        self.backend_label = tk.Label(
            backend_row,
            text="Disabled (Monitoring Only)",
            font=("Segoe UI", 9, "bold"),
            fg=self.colors["gray"],
            bg=self.colors["card_bg"],
            wraplength=500,
            justify="left",
        )
        self.backend_label.pack(anchor="w")

        # Card 2: Live Controller State Monitor
        ctrl_card = tk.Frame(
            self.root,
            bg=self.colors["card_bg"],
            highlightbackground=self.colors["border"],
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        ctrl_card.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 6))

        ctrl_header = tk.Frame(ctrl_card, bg=self.colors["card_bg"])
        ctrl_header.pack(fill=tk.X)
        tk.Label(
            ctrl_header,
            text="LIVE CONTROLLER STATE",
            font=("Segoe UI", 8, "bold"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        ).pack(side=tk.LEFT)

        self.controller_summary_label = tk.Label(
            ctrl_header,
            text="Neutral (No Active Inputs)",
            font=("Consolas", 8, "bold"),
            fg=self.colors["gray"],
            bg=self.colors["card_bg"],
        )
        self.controller_summary_label.pack(side=tk.RIGHT)

        # Digital Buttons Grid (2 compact rows)
        btn_section = tk.Frame(ctrl_card, bg=self.colors["card_bg"], pady=6)
        btn_section.pack(fill=tk.X)

        row1_buttons = ("a", "b", "x", "y", "lb", "rb", "back", "start", "guide")
        row2_buttons = ("dpad_up", "dpad_down", "dpad_left", "dpad_right")

        for row_keys in (row1_buttons, row2_buttons):
            row_frame = tk.Frame(btn_section, bg=self.colors["card_bg"])
            row_frame.pack(fill=tk.X, pady=2)
            for key in row_keys:
                short_text, _ = BUTTON_DISPLAY_META[key]
                lbl = tk.Label(
                    row_frame,
                    text=short_text,
                    font=("Segoe UI", 8, "bold"),
                    fg=self.colors["subtext"],
                    bg=self.colors["surface"],
                    width=5 if len(short_text) <= 4 else 6,
                    pady=4,
                    highlightbackground=self.colors["border"],
                    highlightthickness=1,
                )
                lbl.pack(side=tk.LEFT, padx=3)
                self.button_badges[key] = lbl

        tk.Frame(ctrl_card, height=1, bg=self.colors["border"]).pack(fill=tk.X, pady=8)

        # Analog Sticks & Triggers Area
        analog_row = tk.Frame(ctrl_card, bg=self.colors["card_bg"])
        analog_row.pack(fill=tk.BOTH, expand=True)

        # Left Stick + Right Stick Visualizers
        self._build_stick_widget(analog_row, "left", "LEFT STICK (LS)").pack(
            side=tk.LEFT, expand=True, padx=4
        )
        self._build_stick_widget(analog_row, "right", "RIGHT STICK (RS)").pack(
            side=tk.LEFT, expand=True, padx=4
        )

        # Analog Triggers (LT & RT)
        trig_frame = tk.Frame(analog_row, bg=self.colors["card_bg"], padx=8)
        trig_frame.pack(side=tk.RIGHT, fill=tk.Y, expand=True)
        self._build_trigger_widget(trig_frame, "lt", "LEFT TRIGGER (LT)")
        self._build_trigger_widget(trig_frame, "rt", "RIGHT TRIGGER (RT)")

        # Bottom Button Frame
        bottom_frame = tk.Frame(self.root, bg=self.colors["bg"], pady=10)
        bottom_frame.pack(fill=tk.X, padx=16)

        self.toggle_btn = tk.Button(
            bottom_frame,
            text="Start Receiver",
            font=("Segoe UI", 10, "bold"),
            fg=self.colors["text"],
            bg=self.colors["btn_bg"],
            activebackground=self.colors["btn_active"],
            activeforeground="#fff",
            relief="flat",
            padx=16,
            pady=6,
            cursor="hand2",
            command=self.toggle_server,
        )
        self.toggle_btn.pack(side=tk.RIGHT)

    def _build_stick_widget(self, parent: tk.Widget, stick_key: str, title: str) -> tk.Frame:
        """Creates a circular canvas stick visualizer and X/Y numeric readout."""
        frame = tk.Frame(parent, bg=self.colors["card_bg"])

        tk.Label(
            frame,
            text=title,
            font=("Segoe UI", 8, "bold"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        ).pack(pady=(0, 4))

        size = 92
        center = size // 2
        canvas = tk.Canvas(
            frame,
            width=size,
            height=size,
            bg="#151821",
            highlightthickness=1,
            highlightbackground=self.colors["border"],
        )
        canvas.pack()

        # Outer circular boundary and crosshairs
        canvas.create_oval(6, 6, size - 6, size - 6, outline=self.colors["muted"], width=1.5)
        canvas.create_line(center, 6, center, size - 6, fill="#262c3a", dash=(2, 2))
        canvas.create_line(6, center, size - 6, center, fill="#262c3a", dash=(2, 2))

        dot_radius = 7
        dot = canvas.create_oval(
            center - dot_radius,
            center - dot_radius,
            center + dot_radius,
            center + dot_radius,
            fill=self.colors["blue"],
            outline="#ffffff",
            width=1,
        )

        coord_label = tk.Label(
            frame,
            text="X: +0.00  Y: +0.00",
            font=("Consolas", 8),
            fg=self.colors["text"],
            bg=self.colors["card_bg"],
        )
        coord_label.pack(pady=(4, 0))

        self.stick_canvases[stick_key] = {
            "canvas": canvas,
            "dot": dot,
            "label": coord_label,
            "center": center,
            "travel": 32,
            "dot_radius": dot_radius,
        }
        return frame

    def _build_trigger_widget(self, parent: tk.Widget, trig_key: str, title: str) -> None:
        """Creates a horizontal trigger progress bar and numeric value readout."""
        box = tk.Frame(parent, bg=self.colors["card_bg"], pady=6)
        box.pack(fill=tk.X)

        top = tk.Frame(box, bg=self.colors["card_bg"])
        top.pack(fill=tk.X)
        tk.Label(
            top,
            text=title,
            font=("Segoe UI", 8, "bold"),
            fg=self.colors["subtext"],
            bg=self.colors["card_bg"],
        ).pack(side=tk.LEFT)
        val_lbl = tk.Label(
            top,
            text="0.00",
            font=("Consolas", 9, "bold"),
            fg=self.colors["blue"],
            bg=self.colors["card_bg"],
        )
        val_lbl.pack(side=tk.RIGHT)

        bar_width = 160
        bar_height = 14
        canvas = tk.Canvas(
            box,
            width=bar_width,
            height=bar_height,
            bg="#151821",
            highlightthickness=1,
            highlightbackground=self.colors["border"],
        )
        canvas.pack(fill=tk.X, pady=(3, 0))
        fill_rect = canvas.create_rectangle(0, 0, 0, bar_height, fill=self.colors["green"], width=0)

        self.trigger_widgets[trig_key] = {
            "canvas": canvas,
            "rect": fill_rect,
            "label": val_lbl,
            "width": bar_width,
            "height": bar_height,
        }

    def _schedule_queue_poll(self) -> None:
        """Periodically checks connection queue, controller snapshot, and backend status (~30 FPS)."""
        self._drain_ui_queue()
        self._refresh_controller_display_if_dirty()
        self._refresh_backend_status_if_dirty()
        if not self._is_closing:
            try:
                self.root.after(33, self._schedule_queue_poll)
            except Exception:
                pass

    def _drain_ui_queue(self) -> None:
        """Applies all pending connection state updates from the thread-safe queue."""
        try:
            while not self._ui_queue.empty():
                state = self._ui_queue.get_nowait()
                self._update_ui_state(state)
        except Exception:
            pass

    def _register_callbacks(self) -> None:
        """Subscribes to connection lifecycle, controller input, and backend status."""
        self.state_manager.add_listener(self._on_state_changed_threadsafe)
        self.controller_state.add_listener(self._on_controller_state_changed)
        if self.gamepad_backend is not None:
            self.gamepad_backend.add_status_listener(self._on_backend_status_changed)

    def _on_backend_status_changed(self, _status: BackendStatus, _detail: str) -> None:
        with self._controller_lock:
            self._backend_dirty = True

    def _refresh_backend_status_if_dirty(self) -> None:
        should_refresh = False
        with self._controller_lock:
            if self._backend_dirty:
                self._backend_dirty = False
                should_refresh = True

        if not should_refresh or self.backend_label is None:
            return

        if self.gamepad_backend is None:
            self.backend_label.config(text="Disabled (Monitoring Only)", fg=self.colors["gray"])
            return

        status = self.gamepad_backend.status
        detail = self.gamepad_backend.status_detail
        status_colors = {
            BackendStatus.ACTIVE: self.colors["green"],
            BackendStatus.STARTING: self.colors["amber"],
            BackendStatus.UNAVAILABLE: self.colors["amber"],
            BackendStatus.ERROR: self.colors["red"],
            BackendStatus.CLOSED: self.colors["gray"],
            BackendStatus.UNINITIALIZED: self.colors["gray"],
        }
        color = status_colors.get(status, self.colors["subtext"])
        label_text = f"{status.value} — {self.gamepad_backend.name}"
        if detail and status in (BackendStatus.UNAVAILABLE, BackendStatus.ERROR):
            label_text = f"{status.value} — {detail}"
        self.backend_label.config(text=label_text, fg=color)

    def _on_state_changed_threadsafe(self, new_state: ReceiverState) -> None:
        """Safely queues connection state changes for the Tkinter main thread."""
        self._ui_queue.put(new_state)
        if threading.current_thread() is threading.main_thread():
            self._drain_ui_queue()

    def _on_controller_state_changed(self, snapshot: dict) -> None:
        """
        Called from the WebSocket thread when controller inputs change.
        Uses coalesced latest-snapshot storage so high-rate packets never flood Tkinter.
        """
        with self._controller_lock:
            self._latest_controller_snapshot = snapshot
            self._controller_dirty = True

    def _refresh_controller_display_if_dirty(self) -> None:
        """Redraws controller widgets only when a new state snapshot is waiting."""
        snapshot: Optional[dict] = None
        with self._controller_lock:
            if self._controller_dirty:
                snapshot = self._latest_controller_snapshot
                self._controller_dirty = False

        if snapshot is not None:
            self._render_controller_state(snapshot)

    def _render_controller_state(self, state: dict) -> None:
        """Updates button highlights, joystick canvas dots, and trigger bars."""
        buttons = state.get("buttons", {})
        pressed_names = []

        for key in ALL_DIGITAL_BUTTONS:
            lbl = self.button_badges.get(key)
            if not lbl:
                continue
            is_pressed = bool(buttons.get(key, False))
            short_text, accent = BUTTON_DISPLAY_META[key]
            if is_pressed:
                pressed_names.append(short_text)
                lbl.config(
                    bg=accent,
                    fg="#0b0e14",
                    highlightbackground="#ffffff",
                )
            else:
                lbl.config(
                    bg=self.colors["surface"],
                    fg=self.colors["subtext"],
                    highlightbackground=self.colors["border"],
                )

        # Update analog sticks
        sticks = state.get("sticks", {})
        sticks_active = False
        for stick_key in ("left", "right"):
            widget = self.stick_canvases.get(stick_key)
            if not widget:
                continue
            coords = sticks.get(stick_key, {"x": 0.0, "y": 0.0})
            x = float(coords.get("x", 0.0))
            y = float(coords.get("y", 0.0))
            if x != 0.0 or y != 0.0:
                sticks_active = True

            cx = widget["center"] + (x * widget["travel"])
            cy = widget["center"] + (y * widget["travel"])
            r = widget["dot_radius"]
            widget["canvas"].coords(widget["dot"], cx - r, cy - r, cx + r, cy + r)
            dot_color = self.colors["green"] if (x != 0.0 or y != 0.0) else self.colors["blue"]
            widget["canvas"].itemconfig(widget["dot"], fill=dot_color)
            widget["label"].config(text=f"X: {x:+.2f}  Y: {y:+.2f}")

        # Update analog triggers
        triggers = state.get("triggers", {})
        triggers_active = False
        for trig_key in ("lt", "rt"):
            widget = self.trigger_widgets.get(trig_key)
            if not widget:
                continue
            val = float(triggers.get(trig_key, 0.0))
            if val > 0.0:
                triggers_active = True
            fill_w = val * widget["width"]
            widget["canvas"].coords(widget["rect"], 0, 0, fill_w, widget["height"])
            widget["label"].config(
                text=f"{val:.2f}",
                fg=self.colors["green"] if val > 0.0 else self.colors["blue"],
            )

        # Update summary label
        if self.controller_summary_label:
            if pressed_names:
                self.controller_summary_label.config(
                    text=f"Pressed: {', '.join(pressed_names)}",
                    fg=self.colors["green"],
                )
            elif sticks_active or triggers_active:
                self.controller_summary_label.config(
                    text="Analog Input Active",
                    fg=self.colors["blue"],
                )
            else:
                self.controller_summary_label.config(
                    text="Neutral (No Active Inputs)",
                    fg=self.colors["gray"],
                )

    def _update_ui_state(self, state: ReceiverState) -> None:
        """Updates connection labels, client info, and start/stop button text."""
        state_colors = {
            ReceiverState.STOPPED: self.colors["gray"],
            ReceiverState.STARTING: self.colors["amber"],
            ReceiverState.READY: self.colors["green"],
            ReceiverState.CONNECTED: self.colors["green"],
            ReceiverState.DISCONNECTED: self.colors["amber"],
            ReceiverState.ERROR: self.colors["red"],
        }

        color = state_colors.get(state, self.colors["text"])
        self.status_label.config(text=state.value, fg=color)

        if state in (ReceiverState.READY, ReceiverState.CONNECTED, ReceiverState.DISCONNECTED):
            self.toggle_btn.config(text="Stop Receiver", bg="#3a2024", activebackground="#4f262c")
        else:
            self.toggle_btn.config(
                text="Start Receiver",
                bg=self.colors["btn_bg"],
                activebackground=self.colors["btn_active"],
            )

        client = self.state_manager.client_info
        if client:
            self.client_label.config(text=f"Phone connected: {client}", fg=self.colors["green"])
        else:
            self.client_label.config(text="None (Awaiting phone connection)", fg=self.colors["subtext"])

        last_msg = self.state_manager.last_message
        if last_msg:
            msg_content = last_msg.get("message", str(last_msg))
            self.message_label.config(
                text=f'"{msg_content}"',
                fg=self.colors["text"],
                font=("Segoe UI", 9, "bold"),
            )
        else:
            self.message_label.config(
                text="No messages received yet",
                fg=self.colors["subtext"],
                font=("Segoe UI", 9, "italic"),
            )

        last_error = self.state_manager.last_error
        if last_error:
            self.error_label.config(text=f"Error: {last_error}")
        else:
            self.error_label.config(text="")

    def toggle_server(self) -> None:
        """Starts or stops the receiver based on current status."""
        if self.server.is_running:
            self.server.stop()
        else:
            self.server.start()
        self._drain_ui_queue()
        self._refresh_controller_display_if_dirty()

    def run(self) -> None:
        """Starts the Tkinter event loop."""
        logger.info("Opening desktop status window...")
        if self.auto_start:
            self.root.after(100, self.server.start)

        self.root.mainloop()

    def on_close(self) -> None:
        """Called when the user clicks 'X' or closes the window."""
        logger.info("Closing desktop status window...")
        self._is_closing = True
        self.state_manager.remove_listener(self._on_state_changed_threadsafe)
        self.controller_state.remove_listener(self._on_controller_state_changed)
        if self.gamepad_backend is not None:
            self.gamepad_backend.remove_status_listener(self._on_backend_status_changed)
        if self.server.is_running:
            self.server.stop()
        if self.gamepad_backend is not None:
            try:
                self.gamepad_backend.close()
            except Exception as err:
                logger.warning("Error closing gamepad backend on exit: %s", err)
        self.root.destroy()
