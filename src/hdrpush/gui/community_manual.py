"""Community Lightroom controls and per-photo measurements."""

import csv
import logging
import re
import sys
import webbrowser
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from queue import Empty, Queue
from tempfile import NamedTemporaryFile
from threading import Event as ThreadEvent
from threading import Lock, Thread
from time import monotonic
from tkinter import Event, StringVar, filedialog, messagebox, ttk
from tkinter.font import Font
from typing import Literal

import customtkinter as ctk  # type: ignore[import-untyped]

from hdrpush.bridge.base import (
    Bridge,
    BridgeError,
    ConnectionStatus,
    DevelopValues,
    SelectedPhoto,
)
from hdrpush.bridge.bundled import (
    CONNECTION_STOPPED,
    PLUGIN_NOT_RUNNING,
    PLUGIN_RECONNECT_TIMEOUT_S,
    BundledLightroomBridge,
    ConnectionAttempt,
)
from hdrpush.bridge.lightroom_py import PLUGIN_ENABLE_HINT, PLUGIN_INSTALLED
from hdrpush.config import HDR_LIMIT_MAX_EV, HDR_LIMIT_MIN_EV, Settings
from hdrpush.engine.export import temporary_hdr_tiff
from hdrpush.engine.zonemeter import ZONE_NAMES, ZoneAnalysis, analyze_image
from hdrpush.gui.action_button import (
    APPLY_COLORS,
    CONNECT_COLORS,
    MEASURE_COLORS,
    UTILITY_COLORS,
    LibraryActions,
    action_button,
)
from hdrpush.gui.tooltip import Tooltip
from hdrpush.modes.fixed import ManualMode
from hdrpush.numeric import format_float, parse_float_safe
from hdrpush.version import COMMUNITY_VERSION

logger = logging.getLogger(__name__)

_MUTED = ("#4e5e70", "#a9b5c5")
_GREEN = ("#146c4a", "#71ddb1")
_RED = ("#a32530", "#ff9ba5")
_ORANGE = ("#a64905", "#ffae6d")
_YELLOW = ("#806000", "#f7d154")
_HDR_WARNING = "Warning: >4,0 EV requires monitors up to ~3200 nits. Proceed?"
_CHECKED = "☑"
_UNCHECKED = "☐"
_MIXED = "⊟"
_CONNECT_GRACE_S = 20.0
_ACTIVITY_IDLE = "#ffffff"
_ACTIVITY_RUNNING = "#ff606b"
_STOP_COLORS = ("#a32530", "#831c25")
_FILE_HEADINGS = {
    "id": "ID",
    "filename": "Filename",
    "whites": "Whites",
    "highlights": "Highlights",
    "blacks": "Blacks",
    "hdr_limit": "HDR Limit (EV)",
    "status": "Status",
}
_ZONE_HEADINGS = {"zone": "Zone", "pixels": "Pixels(%)"}
_APPLY_INTERRUPTED_TEXT = (
    "Operation interrupted. Check image developing values in Lightroom classic "
    "of the already processed files."
)
_BAD_CONNECTION_TEXT = (
    "BAD - Not Connected.\n"
    f"{PLUGIN_ENABLE_HINT}\n"
    "Then click 'Connect to Lightroom Classic' again."
)
_QUICK_HELP = (
    "1. Click 'Connect to Lightroom Classic'. If the connection fails, check the plug-in. "
    f"{PLUGIN_ENABLE_HINT} It starts automatically once enabled. Then click "
    "'Connect to Lightroom Classic' again here.\n\n"
    "2. Select images in Lightroom Classic, then in HDRpush click 'Load/Refresh'. "
    "Check the image rows you want to process.\n\n"
    "3. Click 'Measure checked (with quantization)' button and wait until the measure is complete. "
    f"Click a row to see the {len(ZONE_NAMES)} Zones details.\n\n"
    "4. Set your display's HDR headroom (HDR Limit) for the correct HDR visualization on it.\n\n"
    "5. Measurements can also be exported offline via CSV.\n\n"
    "6. If the connection drops or the server hangs, click 'Restart bridge to Lightroom Classic'."
)


def _help_footer() -> list[str]:
    template = Path(__file__).parents[1] / "assets" / "quick_help_footer.txt"
    paths = [template]
    if getattr(sys, "frozen", False):
        paths.insert(0, Path(sys.executable).with_name(template.name))
    for path in paths:
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError):
            logger.warning("Cannot read Quick Help footer from %s", path)
            continue
        if len(lines) == 3:
            return [line.replace("{version}", COMMUNITY_VERSION) for line in lines]
        logger.warning("Expected three lines in %s", path)
    return ["", "", ""]


def _open_footer_link(url: str, _event: Event) -> None:
    webbrowser.open_new_tab(url)



@dataclass
class _TableOrder:
    column: str | None = None
    descending: bool = False

    def toggle(self, column: str, *, initially_descending: bool = False) -> None:
        self.descending = not self.descending if column == self.column else initially_descending
        self.column = column

    def update_headings(self, table: ttk.Treeview, headings: Mapping[str, str]) -> None:
        arrow = "▼" if self.descending else "▲"
        for column, title in headings.items():
            table.heading(column, text=f"{title} {arrow}" if column == self.column else title)

    def reorder(
        self, table: ttk.Treeview, arrival: Iterable[str], key: Callable[[str], float | str | None],
    ) -> None:
        values: list[tuple[str, float | str]] = []
        missing: list[str] = []
        for row in arrival:
            value = key(row)
            if value is None:
                missing.append(row)
            else:
                values.append((row, value))
        values.sort(key=lambda entry: entry[1], reverse=self.descending)
        order = tuple(row for row, _ in values) + tuple(missing)
        if order != table.get_children():
            table.set_children("", *order)


class _Adjustment(ctk.CTkFrame):  # type: ignore[misc]
    def __init__(
        self, parent: ctk.CTkFrame, name: str, button_font: ctk.CTkFont,
        *, default: float = 0.0, hdr: bool = False,
    ) -> None:
        super().__init__(parent, fg_color="transparent")
        self._hdr = hdr
        self._min = HDR_LIMIT_MIN_EV if hdr else -100.0
        self._max = HDR_LIMIT_MAX_EV if hdr else 100.0
        self._default = round(min(self._max, max(self._min, default)), 1 if hdr else 0)
        self._accepted = self._default
        self.grid_columnconfigure(2, weight=1)
        ctk.CTkLabel(self, text=name, width=114, anchor="w").grid(row=0, column=0, padx=(0, 8))
        self._text = StringVar(master=self, value=self._format(self._default))
        self._entry = ctk.CTkEntry(self, textvariable=self._text, width=64, justify="center")
        self._entry.grid(row=0, column=1, padx=(0, 14))
        self._slider = ctk.CTkSlider(
            self, from_=self._min, to=self._max, number_of_steps=70 if hdr else 200,
            command=self._preview,
        )
        self._slider.grid(row=0, column=2, sticky="ew", padx=(0, 14))
        self._slider.set(self._default)
        default_text = f"Default  {self._format(self._default)}"
        self._default_button = ctk.CTkButton(
            self, text=default_text, text_color=_MUTED, fg_color="transparent",
            hover_color=("#e1e8f2", "#2c3544"), font=button_font, width=82, command=self._reset,
        )
        self._default_button.grid(row=0, column=3, sticky="e")
        Tooltip(self._default_button, f"Reset {name} to its default value.")
        self._slider.bind("<Double-Button-1>", self._reset)
        self._slider.bind("<ButtonRelease-1>", self._commit_event)
        self._entry.bind("<Return>", self._commit_event)
        self._entry.bind("<FocusOut>", self._commit_event)

    def _format(self, value: float) -> str:
        return format_float(value, ".1f") if self._hdr else str(round(value))

    def _preview(self, value: float) -> None:
        self._text.set(self._format(value))

    def _commit_event(self, _event: Event) -> None:
        self.get()

    def _reset(self, _event: Event | None = None) -> str:
        self._text.set(self._format(self._default))
        self.get()
        return "break"

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable the slider, entry and reset button together."""
        state = "normal" if enabled else "disabled"
        for control in (self._slider, self._entry, self._default_button):
            if control.cget("state") != state:
                control.configure(state=state)

    def get(self) -> float:
        """Commit entry and slider input, keeping the previous value on cancellation."""
        try:
            value = parse_float_safe(self._text.get()) if self._hdr else int(self._text.get())
        except ValueError:
            value = self._accepted
        if not self._min <= value <= self._max:
            value = self._accepted
        value = round(value, 1 if self._hdr else 0)
        if self._hdr and self._accepted <= 4.0 < value:
            # Commit the old text before the dialog takes focus and fires FocusOut.
            self._preview(self._accepted)
            # Tk accepts the dialog type override even though typeshed fixes it to OK.
            answer = messagebox.showwarning(  # type: ignore[call-arg]
                "HDR Limit", _HDR_WARNING, parent=self, type=messagebox.OKCANCEL,
                default=messagebox.CANCEL,  # type: ignore[arg-type]
            )
            if answer != messagebox.OK:
                value = self._accepted
        self._accepted = value
        self._slider.set(value)
        self._preview(value)
        return value


class CommunityManual(ctk.CTkFrame):  # type: ignore[misc]
    def __init__(
        self, parent: ctk.CTk | ctk.CTkFrame, settings: Settings, bridge: Bridge,
    ) -> None:
        super().__init__(parent, fg_color=("#edf5ef", "#17251d"))
        self._card = ("#f8fcf8", "#23372a")
        self.settings = settings
        self._bridge = bridge
        self._bundled = bridge if isinstance(bridge, BundledLightroomBridge) else None
        self._photos: dict[str, SelectedPhoto] = {}
        self._checked: dict[str, bool] = {}
        self._analyses: dict[str, tuple[int, ZoneAnalysis]] = {}
        self._file_order = _TableOrder()
        self._zone_order = _TableOrder("zone")
        self._file_fit_width: int | None = None
        self._busy = False
        self._operation_in_progress = False
        self._stop_requested = ThreadEvent()
        self._apply_interrupted = False
        self._checking = False
        self._status_lock = Lock()
        self._ping_failures = 0
        self._connecting = False
        self._connection_revision = 0
        self._connection_deadline = 0.0
        self._connection_clock: str | None = None
        self._connection_ack: str | None = None
        self._connection = ConnectionStatus(False, "waiting")
        self._last_connected: str | None = None
        self._confirmed_module: str | None = None
        self._last_module: tuple[str, tuple[str, str]] | None = None
        self._last_bridge_running: tuple[bool, bool] | None = None
        self._last_message: str | None = None
        self._messages: Queue[Callable[[], None]] = Queue()
        self._button_font = ctk.CTkFont(size=12, weight="bold")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._build_connection()
        self._build_adjustments()
        self._build_actions()
        self._build_workspace()
        self._connect()
        self._poll_timer = self.after(40, self._poll)
        self._status_timer = self.after(1000, self._check_status)

    def _build_connection(self) -> None:
        header = ctk.CTkFrame(self, fg_color=self._card)
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(8, 4))
        header.grid_columnconfigure(0, weight=1)
        toolbar = ctk.CTkFrame(header, width=984, height=39, fg_color="transparent")
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew")
        toolbar.grid_propagate(False)
        toolbar.grid_columnconfigure(0, weight=1)
        self._connect_button = action_button(
            toolbar, "Connect to Lightroom Classic", self._connect,
            "Connect HDRpush to the Lightroom Classic plug-in.", CONNECT_COLORS, width=185,
        )
        self._connect_button.grid(row=0, column=1, sticky="e", padx=(0, 8), pady=(7, 0))
        badges = ctk.CTkFrame(toolbar, width=465, height=28, fg_color="transparent")
        badges.grid(row=0, column=0, sticky="ew", padx=10, pady=(7, 0))
        badges.grid_propagate(False)
        self._server_badge = ctk.CTkLabel(badges, width=102)
        self._server_badge.grid(row=0, column=0, padx=4)
        self._lightroom_badge = ctk.CTkLabel(badges, width=130)
        self._lightroom_badge.grid(row=0, column=1, padx=4)
        self._module_badge = ctk.CTkLabel(badges, text="")
        self._module_badge.grid(row=0, column=2, padx=4)
        Tooltip(self._module_badge, "Please switch to the Library module in Lightroom.")
        self._restart_button = action_button(
            toolbar, "Restart bridge to Lightroom Classic", self._restart,
            "Restart the local Lightroom bridge.", UTILITY_COLORS, width=194,
        )
        self._restart_button.grid(row=0, column=2, sticky="e", padx=(0, 8), pady=(7, 0))
        # Stretch into the button's column without changing the toolbar's column widths.
        self._connection_progress = ctk.CTkProgressBar(toolbar, width=1, height=3, mode="indeterminate")
        tools = ctk.CTkFrame(header, fg_color="transparent")
        tools.grid(row=1, column=1, sticky="ne", padx=(0, 8), pady=(2, 0))
        self._stop_button = action_button(
            tools, "Stop", self._request_stop,
            "Stop after processing the current file, or stop connecting to Lightroom Classic.",
            _STOP_COLORS, width=88,
        )
        self._stop_button.grid(row=0, column=0, padx=(0, 8))
        self._help_button = action_button(
            tools, "? Quick Help", self.show_help,
            "Show connection, measurement, and editing instructions.", UTILITY_COLORS, width=84,
        )
        self._help_button.grid(row=0, column=1)
        self._connection_label = ctk.CTkLabel(header, justify="left", anchor="w", wraplength=540)
        self._connection_label.grid(row=1, column=0, sticky="w", padx=14)
        self._connection_feedback = ctk.CTkFrame(header, fg_color="transparent")
        self._connection_feedback.grid(row=1, column=0, sticky="w", padx=14)
        self._connection_feedback.grid_remove()
        self._connection_phase = ctk.CTkLabel(self._connection_feedback, anchor="w")
        self._connection_phase.grid(row=0, column=0)
        self._connection_elapsed = ctk.CTkLabel(
            self._connection_feedback, width=38, anchor="w", text_color=_MUTED,
        )
        self._connection_elapsed.grid(row=0, column=1, padx=(8, 0))
        ctk.CTkLabel(
            header, text='Tips: Lightroom module shall be "Library" | '
            'Wait some seconds for the establishment of the connection with Lightroom',
            text_color=_MUTED, font=ctk.CTkFont(size=12), height=19,
        ).grid(row=2, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 6))

    def show_help(self) -> None:
        """Show a resizable help dialog with the project link in its footer."""
        parent = self.winfo_toplevel()
        dialog = ctk.CTkToplevel(parent)
        dialog.title("Quick Help")
        dialog.geometry("720x540")
        dialog.minsize(520, 360)
        dialog.transient(parent)
        dialog.grid_columnconfigure(0, weight=1)
        dialog.grid_rowconfigure(0, weight=1)

        instructions = ctk.CTkTextbox(
            dialog, wrap="word", font=ctk.CTkFont(size=14), padx=12, pady=10,
        )
        instructions.grid(row=0, column=0, sticky="nsew", padx=20, pady=(20, 12))
        instructions.insert("1.0", _QUICK_HELP)
        instructions.configure(state="disabled")

        footer = ctk.CTkFrame(dialog, fg_color="transparent")
        footer.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 16))
        footer.grid_columnconfigure(0, weight=1)
        title, author, links = _help_footer()
        ctk.CTkLabel(
            footer, text=title, font=ctk.CTkFont(size=14, weight="bold"), anchor="w",
        ).grid(row=0, column=0, sticky="w")
        details = ctk.CTkTextbox(
            footer, wrap="word", height=60, fg_color="transparent", border_spacing=0,
            font=ctk.CTkFont(size=13), padx=0, pady=0, spacing3=4, cursor="arrow",
        )
        details.grid(row=1, column=0, rowspan=2, sticky="ew")
        text = f"{author}\n{links}"
        details.insert("1.0", text)
        color = "#80beff" if ctk.get_appearance_mode() == "Dark" else "#155a9c"
        for index, match in enumerate(re.finditer(r"https?://[^\s<>]+", text, re.IGNORECASE)):
            url = match.group().rstrip(".,;:!?)]}")
            tag = f"link{index}"
            start = match.start()
            details.tag_add(tag, f"1.0+{start}c", f"1.0+{start + len(url)}c")
            details.tag_config(tag, foreground=color, underline=True)
            details.tag_bind(tag, "<Button-1>", partial(_open_footer_link, url))
            details.tag_bind(tag, "<Enter>", lambda _: details.configure(cursor="hand2"))
            details.tag_bind(tag, "<Leave>", lambda _: details.configure(cursor="arrow"))
        details.configure(state="disabled")
        ctk.CTkButton(footer, text="Close", width=90, command=dialog.destroy).grid(
            row=2, column=1, sticky="e", padx=(12, 0),
        )

        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.after_idle(dialog.grab_set)

    def _build_adjustments(self) -> None:
        controls = ctk.CTkFrame(self, fg_color=self._card)
        controls.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 5))
        controls.grid_columnconfigure(0, weight=1)
        self._whites = _Adjustment(controls, "Whites", self._button_font)
        self._highlights = _Adjustment(controls, "Highlights", self._button_font)
        self._blacks = _Adjustment(controls, "Blacks", self._button_font)
        self._hdr_limit = _Adjustment(
            controls, "HDR Limit (EV)", self._button_font, default=self.settings.hdr_limit_ev, hdr=True,
        )
        self._adjustments = (self._whites, self._highlights, self._blacks, self._hdr_limit)
        for row, control in enumerate(self._adjustments):
            padding = (5 if row == 0 else 2, 5 if row == 3 else 2)
            control.grid(row=row, column=0, sticky="ew", padx=16, pady=padding)
        ctk.CTkLabel(
            controls, text="Tips: Measure uses 8,0 EV temporarily | "
            "Set to the HDR EV Headroom allowed on your display.",
            anchor="w", text_color=_MUTED, height=18,
        ).grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 5))

    def _build_actions(self) -> None:
        actions = ctk.CTkFrame(self, width=984, height=34, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(2, 0))
        actions.grid_propagate(False)
        action_specs = (
            ("Load/Refresh images selected in Lightroom", self._load, 244, CONNECT_COLORS,
             "Load or refresh the images currently selected in Lightroom."),
            ("Measure checked (with quantization)", self._measure, 204, MEASURE_COLORS,
             f"Import selected images and analyzes the {len(ZONE_NAMES)} Zones"),
            ("Apply slider to checked images", self._apply, 160, APPLY_COLORS,
             "Apply the current slider values to the checked images."),
            ("Export Table to CSV", self._export, 128, UTILITY_COLORS,
             "Save the Zone measurements to a CSV file."),
        )
        self._actions: list[ctk.CTkButton] = []
        for column, (text, command, width, colors, tip) in enumerate(action_specs):
            actions.grid_columnconfigure(column, weight=1)
            button = action_button(actions, text, command, tip, colors, width=width, height=34)
            button.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 8, 0))
            self._actions.append(button)
        self.library_actions = LibraryActions(self._actions[1], self._actions[2])

    def _build_workspace(self) -> None:
        split = ctk.CTkFrame(self, fg_color="transparent")
        split.grid(row=3, column=0, sticky="nsew", padx=20, pady=(6, 8))
        split.grid_rowconfigure(0, weight=1)
        split.grid_columnconfigure(0, weight=1)
        files = ctk.CTkFrame(split, fg_color=self._card)
        files.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        files.grid_rowconfigure(1, weight=1)
        files.grid_columnconfigure(0, weight=1)
        self._count = ctk.CTkLabel(files, text="0 of 0 images checked", font=ctk.CTkFont(size=17, weight="bold"))
        self._count.grid(row=0, column=0, sticky="w", padx=14, pady=(8, 4))
        dark = ctk.get_appearance_mode() == "Dark"
        style = ttk.Style(files)
        style.theme_use("clam")
        background = "#1a1f28" if dark else "#f5f7fb"
        foreground = "#eef2f8" if dark else "#192335"
        heading = "#2c3544" if dark else "#e1e8f2"
        self._file_font = Font(root=files, family="Segoe UI", size=15)
        self._file_heading_font = Font(root=files, family="Segoe UI", size=13, weight="bold")
        style.configure(
            "Community.Treeview", background=background, fieldbackground=background,
            foreground=foreground, borderwidth=0, font=self._file_font,
            rowheight=int(self._apply_widget_scaling(30)),
        )
        style.configure(
            "Community.Treeview.Heading", background=heading, foreground=foreground,
            bordercolor=heading, lightcolor=heading, darkcolor=heading, font=self._file_heading_font,
            padding=(3, 5),
        )
        style.map("Community.Treeview.Heading", background=[("active", heading)])
        style.map(
            "Community.Treeview", background=[("selected", MEASURE_COLORS[0])],
            foreground=[("selected", "#ffffff")],
        )
        self._file_list = ttk.Treeview(
            files, columns=tuple(_FILE_HEADINGS),
            selectmode="browse", style="Community.Treeview",
        )
        for column, title in (("#0", f"{_UNCHECKED} All"), *_FILE_HEADINGS.items()):
            anchor: Literal["w", "center"] = "w" if column in ("filename", "status") else "center"
            self._file_list.heading(column, text=title, anchor=anchor)
            self._file_list.column(
                column, width=1, minwidth=1, anchor=anchor, stretch=False,
            )
        self._file_list.heading("#0", command=self._toggle_all_checked)
        for column in _FILE_HEADINGS:
            self._file_list.heading(column, command=partial(self._sort_files, column))
        self._file_list.grid(row=1, column=0, sticky="nsew", padx=(14, 0), pady=(4, 0))
        scroll = ctk.CTkScrollbar(files, command=self._file_list.yview)
        scroll.grid(row=1, column=1, sticky="ns", padx=(2, 8), pady=(4, 0))
        horizontal = ctk.CTkScrollbar(files, orientation="horizontal", command=self._file_list.xview)
        horizontal.grid(row=2, column=0, sticky="ew", padx=(14, 0), pady=(2, 8))
        horizontal.grid_remove()

        def update_horizontal(first: float | str, last: float | str) -> None:
            horizontal.set(first, last)
            if float(first) == 0.0 and float(last) == 1.0:
                horizontal.grid_remove()
            else:
                horizontal.grid()

        self._file_list.configure(yscrollcommand=scroll.set, xscrollcommand=update_horizontal)
        self._file_list.bind("<Configure>", self._fit_file_columns, add="+")
        self._file_list.bind("<Button-1>", self._on_checkbox_click)
        self._file_list.bind("<space>", self._on_checkbox_key)
        self._file_list.bind("<<TreeviewSelect>>", self._on_file_selected)
        self._activity_label = ctk.CTkLabel(
            files, anchor="w", justify="left", text_color=_ACTIVITY_IDLE, text="", wraplength=480,
            font=ctk.CTkFont(weight="bold"), fg_color=("#273742", self._card[1]),
            corner_radius=4, padx=6,
        )
        self._activity_label.grid(row=3, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 8))
        self._activity_label.grid_remove()

        details = ctk.CTkFrame(split, width=220, fg_color=self._card)
        details.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        details.grid_propagate(False)
        details.grid_rowconfigure(2, weight=1)
        details.grid_columnconfigure(0, weight=1)
        quantization = ctk.CTkFrame(details, fg_color="transparent")
        quantization.grid(row=0, column=0, sticky="ew", padx=14, pady=(3, 0))
        quantization.grid_columnconfigure(0, weight=1)
        quantization_label = ctk.CTkLabel(
            quantization, text="Image quantized, longer side (px)", font=ctk.CTkFont(size=12),
            anchor="w", height=19,
        )
        quantization_label.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        self._quantized_value = ctk.CTkLabel(quantization, text="2000 px", width=50, height=18, anchor="e")
        self._quantized_value.grid(row=1, column=1, padx=(8, 0))
        self._quantized_slider = ctk.CTkSlider(
            quantization, from_=1000, to=6000, number_of_steps=10,
            command=lambda value: self._quantized_value.configure(text=f"{round(value)} px"),
        )
        self._quantized_slider.set(2000)
        self._quantized_slider.grid(row=1, column=0, sticky="ew")
        quantization_help = (
            "Resolution used to export the image for measurement (longer side, px). "
            "Higher = slower, more precise. Range 1000-6000 px, default 2000. "
            "The temporary TIFF is discarded after measurement."
        )
        Tooltip(quantization_label, quantization_help)
        Tooltip(self._quantized_slider, quantization_help)
        self._offset = ctk.CTkLabel(details, height=24, font=ctk.CTkFont(size=17, weight="bold"))
        self._offset.grid(row=1, column=0, sticky="w", padx=14, pady=(5, 2))
        Tooltip(
            self._offset,
            "HDR Offset (EV): where the brightest 0.1% of pixels sit relative to the "
            "SDR/HDR boundary at 0 EV (upper limit of Zone IX, lower limit of HDR 1). "
            "Negative = SDR only. Zero or positive = touches/exceeds the boundary (HDR).",
        )
        self._build_zone_table(details, style, background, foreground, heading)
        self._show_analysis(None)

    def _fit_file_columns(self, _event: Event | None = None) -> None:
        width = self._file_list.winfo_width()
        # Showing the horizontal scrollbar changes the table's height only.
        if _event is not None and width == self._file_fit_width:
            return
        # Leave room for the themed Treeview's inset on both sides.
        available = width - max(4, round(self._apply_widget_scaling(4)))
        if available < 1:
            return
        self._file_fit_width = width
        longest_id = max(self._photos, key=len, default="")
        longest_name = max(
            (photo.display_name for photo in self._photos.values()),
            key=self._file_font.measure, default="",
        )
        padding = max(8, round(self._apply_widget_scaling(8)))

        for body_size in range(15, 9, -1):
            self._file_font.configure(size=body_size)
            self._file_heading_font.configure(size=body_size - 2)
            widths = {
                column: max(self._file_heading_font.measure(f"{title} {arrow}") for arrow in ("▲", "▼"))
                for column, title in _FILE_HEADINGS.items()
            }
            widths["#0"] = max(
                self._file_heading_font.measure(f"{mark} All ") for mark in (_CHECKED, _UNCHECKED, _MIXED)
            )
            for column, sample in (
                ("id", longest_id), ("filename", "IMG_0000.CR3"), ("status", "Measured +0,00 EV"),
            ):
                widths[column] = max(widths[column], self._file_font.measure(sample))
            widths["filename"] = max(widths["filename"], min(self._file_font.measure(longest_name), available // 3))
            minimum = sum(widths.values()) + padding * len(widths)
            if minimum <= available:
                break

        spare = max(0, available - minimum)
        name_space = spare * 2 // 3
        for column, column_width in widths.items():
            extra = {"filename": name_space, "status": spare - name_space}.get(column, 0)
            self._file_list.column(column, width=column_width + padding + extra, minwidth=column_width + padding)

    def _build_zone_table(
        self, details: ctk.CTkFrame, style: ttk.Style, background: str, foreground: str, heading: str
    ) -> None:
        table = ctk.CTkFrame(details, fg_color="transparent")
        table.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 3))
        table.grid_columnconfigure(0, weight=1)
        table.grid_rowconfigure(0, weight=1)
        style.configure(
            "Zones.Treeview", background=background, fieldbackground=background,
            foreground=foreground, borderwidth=0, bordercolor=background,
            font=("Segoe UI", 12), rowheight=int(self._apply_widget_scaling(18)),
        )
        style.configure(
            "Zones.Treeview.Heading", background=heading, foreground=foreground,
            bordercolor=heading, lightcolor=heading, darkcolor=heading,
            font=("Segoe UI", 11, "italic"), padding=(6, 2),
        )
        style.map("Zones.Treeview.Heading", background=[("pressed", heading), ("active", heading)])
        self._zone_table = ttk.Treeview(
            table, columns=("zone", "pixels"), show="headings", selectmode="none",
            height=len(ZONE_NAMES), style="Zones.Treeview",
        )
        self._zone_table.heading("zone", anchor="w", command=partial(self._sort_zones, "zone"))
        self._zone_table.heading("pixels", anchor="e", command=partial(self._sort_zones, "pixels"))
        self._zone_order.update_headings(self._zone_table, _ZONE_HEADINGS)
        self._zone_table.column(
            "zone", width=int(self._apply_widget_scaling(85)),
            minwidth=int(self._apply_widget_scaling(70)), anchor="w",
        )
        self._zone_table.column(
            "pixels", width=int(self._apply_widget_scaling(90)),
            minwidth=int(self._apply_widget_scaling(78)), anchor="e",
        )
        self._zone_table.grid(row=0, column=0, sticky="nsew")
        for name in ZONE_NAMES:
            self._zone_table.insert("", "end", iid=name, values=(name, "—"))

        zone_scroll = ctk.CTkScrollbar(table, command=self._zone_table.yview)
        zone_scroll.grid(row=0, column=1, sticky="ns", padx=(2, 0))
        zone_scroll.grid_remove()

        def update_scroll(first: float | str, last: float | str) -> None:
            zone_scroll.set(first, last)
            if float(first) == 0.0 and float(last) == 1.0:
                zone_scroll.grid_remove()
            else:
                zone_scroll.grid()

        self._zone_table.configure(yscrollcommand=update_scroll)

    def _post(self, callback: Callable[[], None]) -> None:
        self._messages.put(callback)

    def _set_activity(self, text: str) -> None:
        self._activity_label.configure(
            text=text, text_color=_ACTIVITY_RUNNING if self._busy else _ACTIVITY_IDLE,
        )
        if text:
            self._activity_label.grid()
        else:
            self._activity_label.grid_remove()

    def _perform(self, text: str, work: Callable[[], str], *, batch: bool = False) -> None:
        if self._busy:
            return
        self._busy = True
        if batch:
            self._stop_requested.clear()
            self._operation_in_progress = True
            self._connection_revision += 1
        self._update_buttons()
        self._set_activity(text)

        def run() -> None:
            message = ""
            try:
                if batch:
                    # Let any probe already in flight finish before Lightroom starts exporting.
                    with self._status_lock:
                        message = work()
                else:
                    message = work()
            except Exception as error:
                logger.exception("Community operation failed")
                message = str(error)
            finally:
                self._post(partial(self._finish, message))

        try:
            Thread(target=run, daemon=True).start()
        except RuntimeError as error:
            if self._connecting:
                self._complete_connection(ConnectionStatus(False, "disconnected", str(error)))
            self._finish(str(error))

    def _finish(self, message: str) -> None:
        if self._operation_in_progress:
            self._operation_in_progress = False
            self.after_cancel(self._status_timer)
            self._check_status()
        self._busy = False
        self._refresh_file_order()
        if self._zone_order.column == "pixels":
            self._refresh_analysis()
        self._set_activity("" if message == PLUGIN_INSTALLED else message)
        self._update_buttons()
        if message == PLUGIN_INSTALLED:
            messagebox.showinfo("Lightroom Classic", message, parent=self)
        if self._apply_interrupted:
            self._apply_interrupted = False
            messagebox.showinfo("Apply", _APPLY_INTERRUPTED_TEXT, parent=self)

    @property
    def connecting(self) -> bool:
        """Indicate whether HDRpush is still connecting to Lightroom Classic."""
        return self._connecting

    def _stoppable(self) -> bool:
        return self._operation_in_progress or (self._connecting and self._bundled is not None)

    def _request_stop(self) -> None:
        if not self._stoppable():
            return
        self._stop_requested.set()
        if self._connecting and self._bundled is not None:
            self._bundled.cancel_connection()
        self._update_stop_button()

    def _update_stop_button(self) -> None:
        active = self._stoppable()
        stopping = active and self._stop_requested.is_set()
        enabled = active and not stopping
        text = "Stopping..." if stopping else "Stop"
        state = "normal" if enabled else "disabled"
        color = _STOP_COLORS[0] if active else UTILITY_COLORS[0]
        if (
            self._stop_button.cget("text") != text
            or self._stop_button.cget("state") != state
            or self._stop_button.cget("fg_color") != color
        ):
            self._stop_button.configure(text=text, state=state, fg_color=color)

    def _poll(self) -> None:
        for _ in range(25):
            try:
                callback = self._messages.get_nowait()
            except Empty:
                break
            callback()
        self._poll_timer = self.after(40, self._poll)

    def _get_status(self, *, periodic: bool = False) -> ConnectionStatus:
        try:
            if self._bundled is not None and not periodic:
                return self._bundled.check_connection()
            return self._bridge.connection_status()
        except Exception as error:
            logger.exception("Could not read the Lightroom connection status")
            return ConnectionStatus(False, "disconnected", str(error))

    def _check_status(self) -> None:
        # Leave time within the five-second UI target for Lightroom to answer the probe.
        interval = 1000 if self._connection.lightroom == "waiting" else 4000
        self._status_timer = self.after(interval, self._check_status)
        if self._operation_in_progress or self._checking or self._connecting:
            return
        self._checking = True
        revision = self._connection_revision

        def run() -> None:
            with self._status_lock:
                if self._operation_in_progress or revision != self._connection_revision:
                    self._post(partial(self._on_checked, revision, self._connection, None))
                    return
                # The plug-in's heartbeat survives an occasional delayed Lua command.
                # Use it for periodic status and let the module read be the only eval.
                status = self._get_status(periodic=True)
                module = (
                    self._read_module(status, periodic=True) if not self._operation_in_progress else None
                )
                self._post(partial(self._on_checked, revision, status, module))

        try:
            Thread(target=run, daemon=True).start()
        except RuntimeError:
            self._checking = False
            logger.exception("Could not check the Lightroom connection")

    def _read_module(self, status: ConnectionStatus, *, periodic: bool = False) -> str | None:
        if status.lightroom == "connected":
            try:
                if self._bundled is not None and periodic:
                    return self._bundled.probe_current_module()
                return self._bridge.get_current_module()
            except BridgeError as error:
                logger.debug("Could not refresh the active Lightroom module: %s", error)
            except Exception:
                logger.exception("Could not read the active Lightroom module")
        return None

    def _on_checked(self, revision: int, status: ConnectionStatus, module: str | None) -> None:
        self._checking = False
        if self._operation_in_progress:
            return
        if revision != self._connection_revision:
            if not self._connecting:
                self.after_cancel(self._status_timer)
                self._check_status()
            return
        if status.lightroom == "connected":
            self._ping_failures = 0
        else:
            self._ping_failures += 1
            if self._connection.lightroom == "disconnected":
                status = replace(status, lightroom="disconnected")
            elif self._ping_failures < 2 or (
                status.lightroom == "waiting" and monotonic() < self._connection_deadline
            ):
                status = replace(status, lightroom="waiting")
            else:
                status = replace(status, lightroom="disconnected")
        if status.lightroom == "disconnected":
            self._confirmed_module = None
        elif module is not None and status.lightroom == "connected":
            self._confirmed_module = module
        self._render_connection(status, self._confirmed_module)

    def _connect(self) -> None:
        if not self._busy and self._connection.lightroom != "connected":
            setup = self._bundled.connect_with_recovery if self._bundled is not None else None
            self._change_connection("Connect", setup)

    def _restart(self) -> None:
        if not self._busy and self._bundled is not None:
            self._change_connection("Restart", self._bundled.restart_connection)

    def _change_connection(
        self, action: Literal["Connect", "Restart"], setup: Callable[[ConnectionAttempt], bool] | None,
    ) -> None:
        waiting = f"Waiting for Lightroom plugin to respond... (up to {PLUGIN_RECONNECT_TIMEOUT_S:g}s)"
        attempt = ConnectionAttempt(
            action, lambda: self._post(partial(self._connection_phase.configure, text=waiting)),
        )
        self._connection_revision += 1
        self._ping_failures = 0
        self._confirmed_module = None
        self._connecting = True
        self._stop_requested.clear()
        self._render_connection(ConnectionStatus(False, "waiting"))
        if self._connection_ack is not None:
            self.after_cancel(self._connection_ack)
            self._connection_ack = None
        self._connection_label.grid_remove()
        self._connection_feedback.grid()
        self._connection_elapsed.grid()
        self._connection_phase.configure(
            text="Starting local server..." if setup is not None else waiting, text_color=_ORANGE,
        )
        self._connection_progress.grid(
            row=1, column=1 if action == "Connect" else 2, padx=(0, 8), sticky="ew",
        )
        self._connection_progress.start()
        self._update_connection_clock(attempt.started)

        def work() -> str:
            attempt.log_start()
            installed = False
            try:
                installed = setup(attempt) if setup is not None else False
            except Exception as error:
                if str(error) == CONNECTION_STOPPED:
                    logger.info("Connecting to Lightroom Classic stopped by the user")
                else:
                    logger.exception("Could not set up the Lightroom connection")
                status = self._get_status()
                state: Literal["connected", "disconnected"] = (
                    "connected" if status.lightroom == "connected" else "disconnected"
                )
                status = replace(status, lightroom=state, detail=str(error))
                if status.lightroom == "connected":
                    attempt.ping_received()
            else:
                # Recovery already got a pong. A second probe can race the next plug-in poll.
                if setup is not None and not installed:
                    status = ConnectionStatus(True, "connected")
                else:
                    status = self._get_status()
            module = self._read_module(status)
            attempt.finish(status, module)
            self._post(partial(self._complete_connection, status, module))
            return PLUGIN_INSTALLED if installed else ""

        self._perform("", work)

    def _update_connection_clock(self, started: float) -> None:
        self._connection_elapsed.configure(text=f"{int(monotonic() - started)}s")
        self._connection_clock = self.after(1000, self._update_connection_clock, started)

    def _show_final_connection_label(self) -> None:
        self._connection_ack = None
        self._connection_feedback.grid_remove()
        self._connection_label.grid()

    def _complete_connection(self, status: ConnectionStatus, module: str | None = None) -> None:
        self._connecting = False
        self._stop_requested.clear()
        self._connection_progress.stop()
        self._connection_progress.grid_remove()
        self._connection_elapsed.grid_remove()
        if self._connection_clock is not None:
            self.after_cancel(self._connection_clock)
            self._connection_clock = None
        self._connection_deadline = monotonic() + _CONNECT_GRACE_S if status.lightroom == "waiting" else 0.0
        self._confirmed_module = module
        self._render_connection(status, module)
        if status.lightroom == "connected":
            self._connection_phase.configure(text="Connected.", text_color=_GREEN)
            self._connection_ack = self.after(650, self._show_final_connection_label)
        else:
            self._show_final_connection_label()

    def _render_connection(self, status: ConnectionStatus, module: str | None = None) -> None:
        self._connection = status
        bridge_state = (status.server_online, self._connecting)
        if self._last_bridge_running != bridge_state:
            server = "Connecting..." if self._connecting else ("Running" if status.server_online else "Off")
            self._server_badge.configure(
                text=f"●  Bridge: {server}",
                text_color=_ORANGE if self._connecting else (_GREEN if status.server_online else _RED),
            )
            self._last_bridge_running = bridge_state
        color = {"connected": _GREEN, "waiting": _ORANGE, "disconnected": _RED}[status.lightroom]
        connection_changed = status.lightroom != self._last_connected
        if connection_changed:
            label = "Connecting..." if status.lightroom == "waiting" else status.lightroom.title()
            self._lightroom_badge.configure(text=f"●  Lightroom: {label}", text_color=color)
            self._last_connected = status.lightroom
        module_color = {"library": _GREEN, "develop": _YELLOW}.get(module or "", _RED)
        module_label = module.title() if module else "Unknown"
        if status.lightroom != "connected":
            module_color = color
            module_label = "Pending" if status.lightroom == "waiting" else "Unavailable"
        if self._last_module != (module_label, module_color):
            self._module_badge.configure(text=f"●  Module: {module_label}", text_color=module_color)
            self._last_module = (module_label, module_color)
            library_available = status.lightroom == "connected" and module == "library"
            self.library_actions.set_library_available(library_available)
        message = {
            "connected": "OK – Connected", "waiting": "Connecting to Lightroom Classic...",
            "disconnected": _BAD_CONNECTION_TEXT,
        }[status.lightroom]
        if status.detail and (
            status.lightroom == "connected"
            or (status.lightroom == "disconnected" and status.detail != PLUGIN_NOT_RUNNING)
        ):
            message += f"\n{status.detail}"
        if message != self._last_message or connection_changed:
            self._connection_label.configure(text=message, text_color=color)
            self._last_message = message
        if connection_changed:
            self._update_buttons()

    def _update_buttons(self) -> None:
        self._update_stop_button()
        connected = self._connection.lightroom == "connected"
        can_load = connected and not self._busy
        can_export = not self._busy and (bool(self._photos) if connected else bool(self._analyses))
        for widget, enabled in (
            (self._connect_button, not connected and not self._busy and not self._connecting),
            (self._restart_button, self._bundled is not None and not self._busy and not self._connecting),
            (self._quantized_slider, can_load),
            (self._actions[0], can_load),
            (self._actions[3], can_export),
        ):
            state = "normal" if enabled else "disabled"
            if widget.cget("state") != state:
                widget.configure(state=state)
        for adjustment in self._adjustments:
            adjustment.set_enabled(can_load)
        self.library_actions.set_ready(can_load and bool(self._photos))

    def _load(self) -> None:
        def work() -> str:
            photos = self._bridge.get_selected_photos()
            self._post(partial(self._populate, photos))
            return f"Loaded {len(photos)} photos." if photos else "No photos selected in Lightroom."

        self._perform("Loading the Lightroom selection…", work)

    def _populate(self, photos: list[SelectedPhoto]) -> None:
        self._photos = {photo.id: photo for photo in photos}
        self._fit_file_columns()
        self._checked = dict.fromkeys(self._photos, True)
        self._analyses.clear()
        self._file_list.delete(*self._file_list.get_children())
        for photo in self._photos.values():
            self._file_list.insert(
                "", "end", iid=photo.id, text=_CHECKED, values=self._row_values(photo, "")
            )
        if photos:
            self._file_list.selection_set(photos[0].id)
            self._file_list.focus(photos[0].id)
        self._refresh_check_header()
        self._show_analysis(None)

    def _on_checkbox_click(self, event: Event) -> str | None:
        if self._file_list.identify_column(event.x) != "#0":
            return None
        if self._file_list.identify_region(event.x, event.y) not in ("tree", "cell"):
            return None
        self._toggle_checked(self._file_list.identify_row(event.y))
        return "break"

    def _on_checkbox_key(self, _event: Event) -> str:
        self._toggle_checked(self._file_list.focus())
        return "break"

    def _toggle_checked(self, photo_id: str) -> None:
        if not self._busy and photo_id in self._checked:
            checked = not self._checked[photo_id]
            self._checked[photo_id] = checked
            self._file_list.item(photo_id, text=_CHECKED if checked else _UNCHECKED)
            self._refresh_check_header()

    def _toggle_all_checked(self) -> None:
        if self._busy or not self._checked:
            return
        checked = not all(self._checked.values())
        for photo_id in self._checked:
            self._checked[photo_id] = checked
            self._file_list.item(photo_id, text=_CHECKED if checked else _UNCHECKED)
        self._refresh_check_header()

    def _refresh_check_header(self) -> None:
        count = sum(self._checked.values())
        total = len(self._checked)
        mark = _CHECKED if total and count == total else _MIXED if count else _UNCHECKED
        self._file_list.heading("#0", text=f"{mark} All")
        self._count.configure(text=f"{count} of {total} images checked")

    def _sort_files(self, column: str) -> None:
        if self._busy:
            return
        self._file_order.toggle(column)
        self._file_order.update_headings(self._file_list, _FILE_HEADINGS)
        self._refresh_file_order()

    def _refresh_file_order(self) -> None:
        column = self._file_order.column
        if column is None:
            return

        def sort_value(photo_id: str) -> float | str | None:
            photo = self._photos[photo_id]
            if column == "id":
                return int(photo_id) if photo_id.isdecimal() else None
            if column == "filename":
                return photo.display_name.casefold()
            if column == "status":
                return str(self._file_list.set(photo_id, "status")).casefold()
            values = photo.develop
            return {
                "whites": values.whites, "highlights": values.highlights,
                "blacks": values.blacks, "hdr_limit": values.hdr_limit_ev,
            }[column]

        self._file_order.reorder(self._file_list, self._photos, sort_value)

    def _sort_zones(self, column: str) -> None:
        if self._busy:
            return
        self._zone_order.toggle(column, initially_descending=column == "pixels")
        self._zone_order.update_headings(self._zone_table, _ZONE_HEADINGS)
        self._refresh_analysis()

    def _checked_photos(self) -> list[SelectedPhoto]:
        photos = [photo for photo_id, photo in self._photos.items() if self._checked[photo_id]]
        if not photos:
            self._set_activity("Please check at least one image.")
        return photos

    def _on_file_selected(self, _event: Event) -> None:
        self._refresh_analysis()

    def _refresh_analysis(self) -> None:
        selection = self._file_list.selection()
        measurement = self._analyses.get(selection[0]) if selection else None
        self._show_analysis(measurement[1] if measurement is not None else None)

    def _show_analysis(self, analysis: ZoneAnalysis | None) -> None:
        offset = format_float(analysis["hdr_offset_ev"], "+.2f") + " EV" if analysis is not None else "—"
        self._offset.configure(text=f"HDR Offset  {offset}")
        for name in ZONE_NAMES:
            value = format_float(analysis["zones"][name], ".2f") if analysis is not None else "—"
            self._zone_table.set(name, "pixels", value)
        if not self._busy:
            if self._zone_order.column == "pixels" and analysis is not None:
                self._zone_order.reorder(self._zone_table, ZONE_NAMES, analysis["zones"].get)
            else:
                order = ZONE_NAMES
                if self._zone_order.column == "zone" and self._zone_order.descending:
                    order = order[::-1]
                if order != self._zone_table.get_children():
                    self._zone_table.set_children("", *order)

    @staticmethod
    def _row_values(photo: SelectedPhoto, status: str) -> tuple[str, ...]:
        def display(value: float | None, spec: str) -> str:
            return "—" if value is None else format_float(value, spec)

        develop = photo.develop
        return (
            photo.id, photo.display_name, display(develop.whites, "g"), display(develop.highlights, "g"),
            display(develop.blacks, "g"), display(develop.hdr_limit_ev, ".1f"), status,
        )

    def _update_photo(
        self, photo_id: str, text: str, measurement: tuple[int, ZoneAnalysis] | None,
        develop: DevelopValues | None = None,
    ) -> None:
        if measurement is None:
            self._analyses.pop(photo_id, None)
        else:
            self._analyses[photo_id] = measurement
        photo = self._photos[photo_id]
        if develop is not None:
            photo = replace(photo, develop=develop)
            self._photos[photo_id] = photo
        self._file_list.item(photo_id, values=self._row_values(photo, text))
        if photo_id in self._file_list.selection():
            self._refresh_analysis()

    def _analyse(self, photo: SelectedPhoto, max_pixels: int) -> ZoneAnalysis:
        with temporary_hdr_tiff(photo.id, self._bridge, max_pixels=max_pixels, full_headroom=True) as path:
            return analyze_image(path)

    def _measure(self) -> None:
        photos = self._checked_photos()
        if not photos:
            return
        max_pixels = round(self._quantized_slider.get())

        def work() -> str:
            measured = 0
            completed = 0
            for index, photo in enumerate(photos, start=1):
                if self._stop_requested.is_set():
                    break
                self._progress(index, len(photos))
                try:
                    analysis = self._analyse(photo, max_pixels)
                except Exception as error:
                    logger.exception("Could not measure photo %s", photo.id)
                    self._post(partial(self._update_photo, photo.id, f"Failed: {error}", None))
                else:
                    self._post_measurement(photo, max_pixels, analysis)
                    measured += 1
                completed = index
            if completed < len(photos):
                return self._log_interruption("Measure", completed, len(photos))
            return f"Measured {measured} of {len(photos)} photos."

        self._perform("Measuring selected photos…", partial(self._bridge.run_in_library, work), batch=True)

    @staticmethod
    def _log_interruption(operation: str, completed: int, total: int) -> str:
        logger.info("%s interrupted: %d completed, %d skipped", operation, completed, total - completed)
        return f"{operation} interrupted after {completed}/{total} images."

    def _progress(self, index: int, total: int) -> None:
        self._post(partial(self._set_activity, f"Processing {index} of {total}…"))

    def _post_measurement(self, photo: SelectedPhoto, max_pixels: int, analysis: ZoneAnalysis) -> None:
        text = f"Measured {format_float(analysis['hdr_offset_ev'], '+.2f')} EV"
        self._post(partial(self._update_photo, photo.id, text, (max_pixels, analysis)))

    def _apply(self) -> None:
        photos = self._checked_photos()
        if not photos:
            return
        whites = int(self._whites.get())
        highlights = int(self._highlights.get())
        blacks = int(self._blacks.get())
        limit = self._hdr_limit.get()
        photo_ids = [photo.id for photo in photos]

        def work() -> str:
            mode = ManualMode(self._bridge)
            applied = 0
            failed = 0
            unreadable = 0
            for index, photo_id in enumerate(photo_ids, start=1):
                if self._stop_requested.is_set():
                    break
                self._progress(index, len(photo_ids))
                single = mode.apply(whites, blacks, [photo_id], highlights=highlights, hdr_limit_ev=limit)
                outcome = single["outcomes"][0]
                applied += len(single["applied"])
                failed += len(single["failed"])
                text = "Applied" if outcome["success"] else f"Failed: {outcome['error']}"
                try:
                    develop = DevelopValues.from_settings(self._bridge.get_develop_settings(photo_id))
                except Exception:
                    logger.exception("Could not read the updated Lightroom values for photo %s", photo_id)
                    develop = DevelopValues()
                    unreadable += 1
                self._post(partial(self._update_photo, photo_id, text, None, develop))
            summary = f"Applied to {applied} photos. Failed: {failed}."
            if unreadable:
                summary += f" Lightroom values unavailable for {unreadable} photos."
            completed = applied + failed
            if completed < len(photo_ids):
                self._apply_interrupted = True
                summary = self._log_interruption("Apply", completed, len(photo_ids)) + " " + summary
            return summary

        self._perform(
            "Applying Lightroom adjustments…",
            partial(self._bridge.run_in_library, work),
            batch=True,
        )

    def _export(self) -> None:
        connected = self._connection.lightroom == "connected"
        measured = dict(self._analyses)
        photos = tuple(photo for photo in self._photos.values() if connected or photo.id in measured)
        if not photos:
            return
        filename = filedialog.asksaveasfilename(
            parent=self, title="Export Table to CSV", defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")], initialfile="HDRpush-zones.csv",
        )
        if not filename:
            return
        max_pixels = round(self._quantized_slider.get())
        destination = Path(filename)

        def work() -> str:
            temporary: Path | None = None
            try:
                with NamedTemporaryFile(
                    mode="w", encoding="utf-8-sig", newline="", dir=destination.parent,
                    delete=False,
                ) as stream:
                    temporary = Path(stream.name)
                    writer = csv.writer(stream, delimiter=";")
                    writer.writerow(["Photo ID", "Filename", "HDR Offset (EV)", *ZONE_NAMES])
                    for index, photo in enumerate(photos, start=1):
                        self._progress(index, len(photos))
                        cached = measured.get(photo.id)
                        if cached is not None and (not connected or cached[0] == max_pixels):
                            analysis = cached[1]
                        else:
                            analysis = self._analyse(photo, max_pixels)
                            self._post_measurement(photo, max_pixels, analysis)
                        writer.writerow([
                            photo.id, photo.filename, format_float(analysis["hdr_offset_ev"], ".2f"),
                            *(format_float(analysis["zones"][name], ".2f") for name in ZONE_NAMES),
                        ])
                temporary.replace(destination)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            return f"Exported {len(photos)} photos to {destination}"

        self._perform("Exporting the measurement table…", work)

    def destroy(self) -> None:
        """Cancel Tk callbacks when the window closes."""
        self.after_cancel(self._status_timer)
        self.after_cancel(self._poll_timer)
        for callback in (self._connection_clock, self._connection_ack):
            if callback is not None:
                self.after_cancel(callback)
        self._connection_progress.stop()
        super().destroy()
