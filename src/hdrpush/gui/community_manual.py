"""Community Lightroom controls and per-photo measurements."""

import csv
import logging
import math
import re
import sys
import webbrowser
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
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
    DevelopOutcome,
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
from hdrpush.engine.measurement import (
    DEFAULT_MAX_PIXELS,
    Measurement,
    MeasureOptions,
    measure_photo,
)
from hdrpush.engine.zonemeter import ZONE_NAMES
from hdrpush.gui.action_button import (
    APPLY_COLORS,
    CONNECT_COLORS,
    MEASURE_COLORS,
    UTILITY_COLORS,
    LibraryActions,
    action_button,
)
from hdrpush.gui.tooltip import Tooltip
from hdrpush.modes.fixed import ManualMode, ManualResult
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
_COLUMN_TITLES = {
    "hdr": "HDR",
    "id": "ID",
    "filename": "Filename",
    "whites": "Whites",
    "highlights": "Highlights",
    "shadows": "Shadows",
    "blacks": "Blacks",
    "hdr_limit": "HDR Limit (EV)",
    "status": "Status",
}
ADJUSTMENT_LABEL_WIDTH = 140
_MANUAL_TIP = (
    "Tips: HDR Limit is written only to the images with HDR checked | "
    "Measure renders at 8,0 EV temporarily"
)
_ZONE_HEADINGS = {"zone": "Zone", "previous": "Pixel (previous)", "pixels": "Pixel (actual)"}
"""Zone table columns: the previous measurement of the image, then the actual one (% of pixels)."""
_INTERRUPTED_TEXTS = {
    "Apply": (
        "Operation interrupted. Check image developing values in Lightroom classic "
        "of the already processed files."
    ),
    "Measure": "Measure interrupted. The images after the last one measured were not measured.",
}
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
    "3. The HDR column shows which images are edited in HDR. Click it to change an image, or "
    "its heading to change them all; * marks a change that 'Apply' will write to Lightroom.\n\n"
    "4. Click 'Measure checked images' and wait until the measure is complete. "
    f"Click a row to see the {len(ZONE_NAMES)} Zones details: 'Pixel (actual)' is the latest "
    "measurement, 'Pixel (previous)' the one made before the last Apply. 'Load/Refresh' clears "
    "both. The quantization slider sets the resolution of every measurement.\n\n"
    "5. Set Whites, Highlights, Shadows and Blacks, then your display's HDR headroom "
    "(HDR Limit) for the correct HDR visualization on it. "
    "'Apply' writes it only to the images with HDR checked.\n\n"
    "6. Measurements can also be exported offline via CSV.\n\n"
    "7. If the connection drops or the server hangs, click 'Restart bridge to Lightroom Classic'."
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


class Adjustment(ctk.CTkFrame):  # type: ignore[misc]
    """One numeric control: name, entry, slider and a Default button; double-click resets.

    Every mode uses it, with its own range and decimals, so they all behave the same.
    Above ``warn_above`` the new value has to be confirmed.
    """

    def __init__(
        self, parent: ctk.CTkFrame, name: str, button_font: ctk.CTkFont,
        *, default: float = 0.0, low: float = -100.0, high: float = 100.0, decimals: int = 0,
        steps: int | None = None, warn_above: float | None = None, warning: str = _HDR_WARNING,
        tooltip: str = "",
    ) -> None:
        super().__init__(parent, fg_color="transparent")
        self.name = name
        self._listeners: list[Callable[[float], None]] = []
        self._min = low
        self._max = high
        self._decimals = decimals
        self._warn_above = warn_above
        self._warning = warning
        self._default = self._clamp(default)
        self._accepted = self._default
        self.grid_columnconfigure(2, weight=1)
        label = ctk.CTkLabel(self, text=name, width=ADJUSTMENT_LABEL_WIDTH, anchor="w")
        label.grid(row=0, column=0, padx=(0, 8))
        if tooltip:
            Tooltip(label, tooltip)
        self._text = StringVar(master=self, value=self._format(self._default))
        self._entry = ctk.CTkEntry(self, textvariable=self._text, width=64, justify="center")
        self._entry.grid(row=0, column=1, padx=(0, 14))
        if steps is None:
            steps = max(1, round((high - low) * 10**decimals))
        self._slider = ctk.CTkSlider(
            self, from_=low, to=high, number_of_steps=steps, command=self._preview,
        )
        self._slider.grid(row=0, column=2, sticky="ew", padx=(0, 14))
        self._slider.set(self._default)
        self._default_button = ctk.CTkButton(
            self, text=self._default_text(), text_color=_MUTED, fg_color="transparent",
            hover_color=("#e1e8f2", "#2c3544"), font=button_font, width=96, command=self._reset,
        )
        self._default_button.grid(row=0, column=3, sticky="e")
        Tooltip(self._default_button, f"Reset {name} to its default value.")
        self._slider.bind("<Double-Button-1>", self._reset)
        self._slider.bind("<ButtonRelease-1>", self._commit_event)
        self._entry.bind("<Return>", self._commit_event)
        self._entry.bind("<FocusOut>", self._commit_event)

    def _clamp(self, value: float) -> float:
        return round(min(self._max, max(self._min, value)), self._decimals)

    def _format(self, value: float) -> str:
        return format_float(value, f".{self._decimals}f")

    def _default_text(self) -> str:
        return f"Default  {self._format(self._default)}"

    def _preview(self, value: float) -> None:
        self._text.set(self._format(value))
        for listener in self._listeners:
            listener(round(float(value), self._decimals))

    def on_change(self, listener: Callable[[float], None]) -> None:
        """Call ``listener`` with the shown value while the slider moves and after each commit."""
        self._listeners.append(listener)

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

    def set(self, value: float) -> float:
        """Set a value as if typed in, with the same confirmation; return the accepted value."""
        self._text.set(self._format(value))
        return self.get()

    def set_default(self, value: float, *, reset: bool = False) -> None:
        """Change the default; with ``reset``, show it as the current value too (no prompt)."""
        self._default = self._clamp(value)
        self._default_button.configure(text=self._default_text())
        if reset:
            self._accepted = self._default
            self._slider.set(self._default)
            self._preview(self._default)

    def get(self) -> float:
        """Commit entry and slider input, keeping the previous value on cancellation."""
        try:
            value = parse_float_safe(self._text.get())
        except ValueError:
            value = self._accepted
        if not self._min <= value <= self._max:
            value = self._accepted
        value = round(value, self._decimals)
        if self._warn_above is not None and self._accepted <= self._warn_above < value:
            # Commit the old text before the dialog takes focus and fires FocusOut.
            self._preview(self._accepted)
            # Tk accepts the dialog type override even though typeshed fixes it to OK.
            answer = messagebox.showwarning(  # type: ignore[call-arg]
                self.name, self._warning, parent=self, type=messagebox.OKCANCEL,
                default=messagebox.CANCEL,  # type: ignore[arg-type]
            )
            if answer != messagebox.OK:
                value = self._accepted
        self._accepted = value
        self._slider.set(value)
        self._preview(value)
        return value


def hdr_limit_adjustment(parent: ctk.CTkFrame, button_font: ctk.CTkFont, default: float) -> Adjustment:
    return Adjustment(
        parent, "HDR Limit (EV)", button_font, default=default, low=HDR_LIMIT_MIN_EV,
        high=HDR_LIMIT_MAX_EV, decimals=1, steps=70, warn_above=4.0,
        tooltip="HDR headroom written to the images with HDR checked. Set it to the HDR "
        "headroom of your display.",
    )


@dataclass
class BatchTally:
    """Counts of a Measure or Apply run, and the one message format every mode uses."""

    action: Literal["Measure", "Apply"]
    total: int
    done: int = 0
    failed: int = 0
    skipped: int = 0
    changed: int = 0
    unreadable: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def completed(self) -> int:
        return self.done + self.failed + self.skipped

    @property
    def interrupted(self) -> bool:
        return self.completed < self.total

    def message(self) -> str:
        if self.action == "Measure":
            text = f"Measured {self.done} of {self.total} images."
        else:
            text = f"Applied to {self.done} of {self.total} images, {self.changed} changed."
        if self.failed:
            text += f" Failed: {self.failed}."
        if self.skipped:
            text += f" Skipped (HDR off): {self.skipped}."
        if self.unreadable:
            text += f" Lightroom values unavailable for {self.unreadable} images."
        if self.warnings:
            text += f" Warnings: {'; '.join(sorted(set(self.warnings)))}."
        if self.interrupted:
            text = f"{self.action} interrupted after {self.completed}/{self.total} images. {text}"
        return text


def peak_text(peak_ev: float) -> str:
    """The Status wording of a measured peak, the same in every mode."""
    return f"Peak {format_float(peak_ev, '+.2f')} EV" if math.isfinite(peak_ev) else "Peak: no highlights"


def applied_text(changed: bool, detail: str = "") -> str:
    """The Status wording after Apply, the same in every mode."""
    return ("Applied" if changed else "Unchanged") + (f" · {detail}" if detail else "")


class CommunityManual(ctk.CTkFrame):  # type: ignore[misc]
    """The workspace: connection, photo table and zones, parameters, then the actions.

    The layout follows the work from top to bottom: connect, load the Lightroom selection,
    check the images, set the parameters, then Measure, Apply and Export.
    """

    FILE_COLUMNS: tuple[str, ...] = (
        "hdr", "id", "filename", "whites", "highlights", "shadows", "blacks", "hdr_limit", "status",
    )
    """Data columns of the photo table, in order; the check column ``#0`` comes first."""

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
        self._hdr: dict[str, bool] = {}
        self._analyses: dict[str, Measurement] = {}
        self._previous: dict[str, Measurement] = {}
        """Measurements that Apply or Restore made stale, shown as "Pixel (previous)"."""
        self._file_order = _TableOrder()
        self._zone_order = _TableOrder("zone")
        self._file_fit_width: int | None = None
        self._busy = False
        self._operation_in_progress = False
        self._stop_requested = ThreadEvent()
        self._interrupted: str | None = None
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
        self.grid_rowconfigure(2, weight=1)

        self._build_connection()
        self._build_workspace()
        self._build_parameters()
        self._build_actions()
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
        # The connection text and the tips share one column next to Stop and Quick Help.
        texts = ctk.CTkFrame(header, fg_color="transparent")
        texts.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 4))
        self._connection_label = ctk.CTkLabel(
            texts, justify="left", anchor="w", wraplength=540, height=22,
        )
        self._connection_label.grid(row=0, column=0, sticky="w")
        self._connection_feedback = ctk.CTkFrame(texts, fg_color="transparent")
        self._connection_feedback.grid(row=0, column=0, sticky="w")
        self._connection_feedback.grid_remove()
        self._connection_phase = ctk.CTkLabel(self._connection_feedback, anchor="w", height=22)
        self._connection_phase.grid(row=0, column=0)
        self._connection_elapsed = ctk.CTkLabel(
            self._connection_feedback, width=38, height=22, anchor="w", text_color=_MUTED,
        )
        self._connection_elapsed.grid(row=0, column=1, padx=(8, 0))
        ctk.CTkLabel(
            texts, text='Tips: Lightroom module shall be "Library" | '
            'Wait some seconds for the establishment of the connection with Lightroom',
            text_color=_MUTED, font=ctk.CTkFont(size=12), height=19,
        ).grid(row=1, column=0, sticky="w")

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


    def _build_parameters(self) -> None:
        """The parameters card: the shared HDR Limit with its tip, then the mode's controls.

        HDR Limit comes first: it is usually set once for the display, and the controls below
        it work within it.
        """
        card = ctk.CTkFrame(self, fg_color=self._card)
        card.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 6))
        card.grid_columnconfigure(0, weight=1)
        self._parameters_card = card
        self._hdr_limit = hdr_limit_adjustment(card, self._button_font, self.settings.hdr_limit_ev)
        self._hdr_limit.grid(row=0, column=0, sticky="ew", padx=16, pady=(5, 2))
        self._tip = ctk.CTkLabel(card, text=_MANUAL_TIP, anchor="w", text_color=_MUTED, height=18)
        self._tip.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 4))
        self._mode_area = ctk.CTkFrame(card, fg_color="transparent")
        self._mode_area.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 5))
        self._mode_area.grid_columnconfigure(0, weight=1)
        self._build_adjustments()

    def _build_adjustments(self) -> None:
        """Manual's own controls, in the mode area of the parameters card."""
        controls = ctk.CTkFrame(self._mode_area, fg_color="transparent")
        controls.grid(row=0, column=0, sticky="nsew")
        controls.grid_columnconfigure(0, weight=1)
        self._manual_controls = controls
        self._whites = Adjustment(controls, "Whites", self._button_font)
        self._highlights = Adjustment(controls, "Highlights", self._button_font)
        self._shadows = Adjustment(controls, "Shadows", self._button_font)
        self._blacks = Adjustment(controls, "Blacks", self._button_font)
        self._place_adjustments((self._whites, self._highlights, self._shadows, self._blacks))

    def _place_adjustments(self, adjustments: tuple[Adjustment, ...]) -> None:
        self._manual_adjustments = adjustments
        for row, control in enumerate(adjustments):
            control.grid(row=row, column=0, sticky="ew", pady=2)

    @property
    def _adjustments(self) -> tuple[Adjustment, ...]:
        return (*self._manual_adjustments, self._hdr_limit)

    def _slider_values(self) -> dict[str, int]:
        """Manual's slider values by Lightroom name, read on the Tk thread."""
        return {control.name: int(control.get()) for control in self._manual_adjustments}

    def _build_actions(self) -> None:
        actions = ctk.CTkFrame(self, width=984, height=34, fg_color="transparent")
        actions.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 10))
        actions.grid_propagate(False)
        actions.grid_rowconfigure(0, weight=1)
        self._actions_row = actions
        specs = (
            ("Measure checked images", self._measure, MEASURE_COLORS,
             (f"Measure the peak and the {len(ZONE_NAMES)} Zones of the checked images, at "
              "the quantization set on the right.")),
            ("Apply to checked images", self._apply, APPLY_COLORS,
             "Write the parameters above to the checked images in Lightroom."),
            ("Export Table to CSV", self._export, UTILITY_COLORS,
             "Save the table with the measurements and Zones to a CSV file."),
        )
        buttons = [
            action_button(actions, text, command, tip, colors, width=160, height=34)
            for text, command, colors, tip in specs
        ]
        for button in buttons:
            self._add_action(button)
        self._measure_button, self._apply_button, self._export_button = buttons
        self.library_actions = LibraryActions(self._measure_button)
        self.apply_actions = LibraryActions(self._apply_button)

    def _add_action(self, button: ctk.CTkButton) -> None:
        """Put ``button`` at the end of the action row, with the same width as the others."""
        column = len(self._actions_row.grid_slaves())
        self._actions_row.grid_columnconfigure(column, weight=1, uniform="actions")
        button.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))

    def _build_workspace(self) -> None:
        split = ctk.CTkFrame(self, fg_color="transparent")
        split.grid(row=2, column=0, sticky="nsew", padx=20, pady=(4, 6))
        split.grid_rowconfigure(0, weight=1)
        split.grid_columnconfigure(0, weight=1)
        self._split = split
        files = ctk.CTkFrame(split, fg_color=self._card)
        files.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        files.grid_rowconfigure(1, weight=1)
        files.grid_columnconfigure(0, weight=1)
        # A CTkFrame asks for 200 px until told otherwise; these rows are one control high.
        title = ctk.CTkFrame(files, fg_color="transparent", height=30)
        title.grid(row=0, column=0, columnspan=2, sticky="ew", padx=14, pady=(8, 4))
        title.grid_columnconfigure(1, weight=1)
        self._load_button = action_button(
            title, "Load/Refresh images selected in Lightroom", self._load,
            "Load or refresh the images currently selected in Lightroom.", CONNECT_COLORS,
            width=244, height=30,
        )
        self._load_button.grid(row=0, column=0, sticky="w", padx=(0, 14))
        self._count = ctk.CTkLabel(title, text="0 of 0 images checked", font=ctk.CTkFont(size=17, weight="bold"))
        self._count.grid(row=0, column=1, sticky="w")
        self._title_extras = ctk.CTkFrame(title, fg_color="transparent", width=1, height=30)
        self._title_extras.grid(row=0, column=2, sticky="e")
        self._build_title_extras(self._title_extras)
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
            files, columns=self.FILE_COLUMNS, selectmode="browse", style="Community.Treeview",
        )
        for column, title_text in (("#0", f"{_UNCHECKED} All"), *self._file_headings().items()):
            anchor: Literal["w", "center"] = "w" if column in ("filename", "status") else "center"
            self._file_list.heading(column, text=title_text, anchor=anchor)
            self._file_list.column(
                column, width=1, minwidth=1, anchor=anchor, stretch=False,
            )
        self._file_list.heading("#0", command=self._toggle_all_checked)
        self._file_list.heading("hdr", command=self._toggle_all_hdr)
        for column in self._sortable_headings():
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

        details = ctk.CTkFrame(split, width=310, fg_color=self._card)
        details.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        details.grid_propagate(False)
        details.grid_rowconfigure(2, weight=1)
        details.grid_columnconfigure(0, weight=1)
        quantization = ctk.CTkFrame(details, fg_color="transparent")
        quantization.grid(row=0, column=0, sticky="ew", padx=14, pady=(3, 0))
        quantization.grid_columnconfigure(0, weight=1)
        quantization_font = ctk.CTkFont(size=12)
        quantization_text = "Image quantized, longer side (px)"
        quantization_label = ctk.CTkLabel(
            quantization, text=quantization_text, font=quantization_font, anchor="w", height=19,
        )
        quantization_label.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        self._quantized_value = ctk.CTkLabel(
            quantization, text=f"{DEFAULT_MAX_PIXELS} px", width=50, height=18, anchor="e",
        )
        self._quantized_value.grid(row=1, column=1, padx=(8, 0))
        self._quantized_slider = ctk.CTkSlider(
            quantization, from_=1000, to=6000, number_of_steps=10,
            command=lambda value: self._quantized_value.configure(text=f"{round(value)} px"),
        )
        self._quantized_slider.set(DEFAULT_MAX_PIXELS)
        self._quantized_slider.grid(row=1, column=0, sticky="ew")
        quantization_help = (
            "Resolution of every measurement export (longer side, px): Measure, Export and "
            "the measuring done by Apply. Higher = slower, more precise. Range 1000-6000 px, "
            f"default {DEFAULT_MAX_PIXELS}. The temporary TIFF is discarded after measurement."
        )
        Tooltip(quantization_label, quantization_help)
        Tooltip(self._quantized_slider, quantization_help)
        table_width = self._build_zone_table(details, style, background, foreground, heading)
        # As narrow as the zone table and the quantization label allow: the photo table gets the rest.
        details.configure(width=math.ceil(max(
            self._reverse_widget_scaling(table_width) + 2 * 8 + 4,
            quantization_font.measure(quantization_text) + 2 * 14 + 8,
        )))
        self._show_analysis(None)

    def _build_title_extras(self, frame: ctk.CTkFrame) -> None:
        """Room at the right of the photo table's title, for options of other editions."""

    def _file_headings(self) -> dict[str, str]:
        return {column: _COLUMN_TITLES[column] for column in self.FILE_COLUMNS}

    def _sortable_headings(self) -> dict[str, str]:
        return {column: title for column, title in self._file_headings().items() if column != "hdr"}

    @property
    def max_pixels(self) -> int:
        """The quantization of every measurement export, from the slider."""
        return round(self._quantized_slider.get())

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
        headings = self._file_headings()

        for body_size in range(15, 9, -1):
            self._file_font.configure(size=body_size)
            self._file_heading_font.configure(size=body_size - 2)
            widths = {
                column: max(self._file_heading_font.measure(f"{title} {arrow}") for arrow in ("▲", "▼"))
                for column, title in headings.items()
            }
            widths["#0"] = max(
                self._file_heading_font.measure(f"{mark} All ") for mark in (_CHECKED, _UNCHECKED, _MIXED)
            )
            widths["hdr"] = max(
                self._file_heading_font.measure(f"{mark} HDR ") for mark in (_CHECKED, _UNCHECKED, _MIXED)
            )
            for column, sample in (
                ("id", longest_id), ("filename", "IMG_0000.CR3"), ("status", "Peak +0,00 EV"),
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
    ) -> int:
        """Build the zone table; returns the width of its columns (pixels on screen)."""
        table = ctk.CTkFrame(details, fg_color="transparent")
        table.grid(row=2, column=0, sticky="nsew", padx=8, pady=(6, 3))
        table.grid_columnconfigure(0, weight=1)
        table.grid_rowconfigure(1, weight=1)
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
        peak_font = ("Segoe UI", 12, "bold")
        style.configure(
            "Peak.Treeview", background=background, fieldbackground=background,
            foreground=foreground, borderwidth=0, bordercolor=background,
            font=peak_font, rowheight=int(self._apply_widget_scaling(24)),
        )
        # Peak (EV) of the previous and the actual measurement, in the columns of the zone table.
        self._peak_row = ttk.Treeview(
            table, columns=tuple(_ZONE_HEADINGS), show="", selectmode="none", height=1,
            style="Peak.Treeview",
        )
        self._peak_row.insert("", "end", iid="peak", values=("Peak (EV)", "—", "—"))
        self._peak_row.grid(row=0, column=0, sticky="ew")
        Tooltip(
            self._peak_row,
            "Peak (EV): where the brightest pixels sit (99.9th percentile, or the Peak mode's "
            "percentile) relative to the SDR/HDR boundary at 0 EV (upper limit of Zone IX, "
            "lower limit of HDR 1). Negative = SDR only. Zero or positive = touches/exceeds "
            "the boundary (HDR). Previous: before the last Apply; actual: the latest Measure.",
        )
        self._zone_table = ttk.Treeview(
            table, columns=tuple(_ZONE_HEADINGS), show="headings", selectmode="none",
            height=len(ZONE_NAMES), style="Zones.Treeview",
        )
        # Each column as wide as its widest text: "Zone VIII" and the headings, which also
        # leave room for the sort arrow; a small gap keeps the columns apart.
        row_font = Font(root=table, family="Segoe UI", size=12)
        heading_font = Font(root=table, family="Segoe UI", size=11, slant="italic")
        bold_font = Font(root=table, family="Segoe UI", size=12, weight="bold")
        gap = math.ceil(self._apply_widget_scaling(10))
        widest_values = {"zone": ZONE_NAMES, "previous": ("100,00",), "pixels": ("100,00",)}
        total = 0
        for column, title in _ZONE_HEADINGS.items():
            anchor: Literal["w", "e"] = "w" if column == "zone" else "e"
            peak_sample = "Peak (EV)" if column == "zone" else "+12,34"
            width = gap + max(
                heading_font.measure(f"{title} ▼"), bold_font.measure(peak_sample),
                *(row_font.measure(text) for text in widest_values[column]),
            )
            total += width
            self._zone_table.heading(column, anchor=anchor, command=partial(self._sort_zones, column))
            for tree in (self._zone_table, self._peak_row):
                tree.column(column, width=width, minwidth=width, anchor=anchor, stretch=column == "zone")
        self._zone_order.update_headings(self._zone_table, _ZONE_HEADINGS)
        self._zone_table.grid(row=1, column=0, sticky="nsew")
        for name in ZONE_NAMES:
            self._zone_table.insert("", "end", iid=name, values=(name, "—", "—"))

        zone_scroll = ctk.CTkScrollbar(table, command=self._zone_table.yview)
        zone_scroll.grid(row=1, column=1, sticky="ns", padx=(2, 0))
        zone_scroll.grid_remove()

        def update_scroll(first: float | str, last: float | str) -> None:
            zone_scroll.set(first, last)
            if float(first) == 0.0 and float(last) == 1.0:
                zone_scroll.grid_remove()
            else:
                zone_scroll.grid()

        self._zone_table.configure(yscrollcommand=update_scroll)
        # A table that grows back after a mode change may not report it: check on every resize.
        self._zone_table.bind(
            "<Configure>", lambda _event: self.after_idle(lambda: update_scroll(*self._zone_table.yview())),
            add="+",
        )
        return total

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
        if self._zone_order.column != "zone":
            self._refresh_analysis()
        self._set_activity("" if message == PLUGIN_INSTALLED else message)
        self._update_buttons()
        if message == PLUGIN_INSTALLED:
            messagebox.showinfo("Lightroom Classic", message, parent=self)
        interrupted, self._interrupted = self._interrupted, None
        if interrupted is not None:
            messagebox.showinfo(interrupted, _INTERRUPTED_TEXTS[interrupted], parent=self)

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
            self.apply_actions.set_library_available(library_available)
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
            (self._load_button, can_load),
            (self._export_button, can_export),
        ):
            state = "normal" if enabled else "disabled"
            if widget.cget("state") != state:
                widget.configure(state=state)
        for adjustment in self._adjustments:
            adjustment.set_enabled(can_load)
        self.library_actions.set_ready(can_load and bool(self._photos))
        self.apply_actions.set_ready(can_load and bool(self._photos) and self._can_apply())

    def _can_apply(self) -> bool:
        """Whether the checked images allow Apply; every image does in Manual."""
        return True

    def _load(self) -> None:
        def work() -> str:
            photos = self._bridge.get_selected_photos()
            self._post(partial(self._populate, photos))
            return f"Loaded {len(photos)} images." if photos else "No images selected in Lightroom."

        self._perform("Loading the Lightroom selection…", work)

    def _populate(self, photos: list[SelectedPhoto]) -> None:
        self._photos = {photo.id: photo for photo in photos}
        self._fit_file_columns()
        self._checked = dict.fromkeys(self._photos, True)
        self._hdr = {photo.id: photo.develop.hdr_on is True for photo in photos}
        self._analyses.clear()
        self._previous.clear()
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
        self._update_buttons()

    def _column_at(self, x: int) -> str:
        """The name of the table column at ``x``: ``#0`` for the check column."""
        column = self._file_list.identify_column(x)
        if column == "#0":
            return column
        index = int(column.lstrip("#") or 0) - 1
        columns = self._file_list.cget("columns")
        return str(columns[index]) if 0 <= index < len(columns) else ""

    def _on_checkbox_click(self, event: Event) -> str | None:
        column = self._column_at(event.x)
        if column not in ("#0", "hdr"):
            return None
        if self._file_list.identify_region(event.x, event.y) not in ("tree", "cell"):
            return None
        photo_id = self._file_list.identify_row(event.y)
        if column == "#0":
            self._toggle_checked(photo_id)
        else:
            self._toggle_hdr(photo_id)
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
            self._update_buttons()

    def _toggle_all_checked(self) -> None:
        if self._busy or not self._checked:
            return
        checked = not all(self._checked.values())
        for photo_id in self._checked:
            self._checked[photo_id] = checked
            self._file_list.item(photo_id, text=_CHECKED if checked else _UNCHECKED)
        self._refresh_check_header()
        self._update_buttons()

    def _toggle_hdr(self, photo_id: str) -> None:
        """Change what Apply writes to the image's HDR mode; Lightroom is not touched now."""
        if not self._busy and photo_id in self._hdr:
            self._hdr[photo_id] = not self._hdr[photo_id]
            self._file_list.set(photo_id, "hdr", self._hdr_cell(photo_id))
            self._refresh_check_header()
            self._update_buttons()

    def _toggle_all_hdr(self) -> None:
        if self._busy or not self._hdr:
            return
        hdr = not all(self._hdr.values())
        for photo_id in self._hdr:
            self._hdr[photo_id] = hdr
            self._file_list.set(photo_id, "hdr", self._hdr_cell(photo_id))
        self._refresh_check_header()
        self._update_buttons()

    def _hdr_cell(self, photo_id: str) -> str:
        return self._hdr_text(self._photos[photo_id])

    def _hdr_text(self, photo: SelectedPhoto) -> str:
        """☑/☐ for what Apply will write; ``*`` while it differs from Lightroom."""
        current = photo.develop.hdr_on is True
        wanted = self._hdr.get(photo.id, current)
        return (_CHECKED if wanted else _UNCHECKED) + (" *" if wanted != current else "")

    @staticmethod
    def _mark(values: Iterable[bool]) -> str:
        flags = list(values)
        count = sum(flags)
        return _CHECKED if flags and count == len(flags) else _MIXED if count else _UNCHECKED

    def _refresh_check_header(self) -> None:
        count = sum(self._checked.values())
        total = len(self._checked)
        self._file_list.heading("#0", text=f"{self._mark(self._checked.values())} All")
        self._file_list.heading("hdr", text=f"{self._mark(self._hdr.values())} HDR")
        self._count.configure(text=f"{count} of {total} images checked")

    def _sort_files(self, column: str) -> None:
        if self._busy:
            return
        self._file_order.toggle(column)
        self._file_order.update_headings(self._file_list, self._sortable_headings())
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
            return develop_value(photo.develop, column)

        self._file_order.reorder(self._file_list, self._photos, sort_value)

    def _sort_zones(self, column: str) -> None:
        if self._busy:
            return
        self._zone_order.toggle(column, initially_descending=column != "zone")
        self._zone_order.update_headings(self._zone_table, _ZONE_HEADINGS)
        self._refresh_analysis()

    def _checked_photos(self) -> list[SelectedPhoto]:
        """Checked photos in the order of the table."""
        photos = [
            self._photos[photo_id] for photo_id in self._file_list.get_children()
            if self._checked.get(photo_id)
        ]
        if not photos:
            self._set_activity("Please check at least one image.")
        return photos

    def _on_file_selected(self, _event: Event) -> None:
        self._refresh_analysis()

    def _refresh_analysis(self) -> None:
        selection = self._file_list.selection()
        if selection:
            self._show_analysis(self._analyses.get(selection[0]), self._previous.get(selection[0]))
        else:
            self._show_analysis(None)

    def _show_analysis(self, analysis: Measurement | None, previous: Measurement | None = None) -> None:
        """Show the selected image's actual measurement, and the one before Apply or Restore."""
        self._peak_row.item("peak", values=(
            "Peak (EV)",
            *("—" if m is None else format_float(m.peak_ev, "+.2f") for m in (previous, analysis)),
        ))
        for column, measurement in (("previous", previous), ("pixels", analysis)):
            for name in ZONE_NAMES:
                value = format_float(measurement.zones[name], ".2f") if measurement is not None else "—"
                self._zone_table.set(name, column, value)
        if not self._busy:
            sorted_by = {"previous": previous, "pixels": analysis}.get(self._zone_order.column or "")
            if sorted_by is not None:
                self._zone_order.reorder(self._zone_table, ZONE_NAMES, sorted_by.zones.get)
            else:
                order = ZONE_NAMES
                if self._zone_order.column == "zone" and self._zone_order.descending:
                    order = order[::-1]
                if order != self._zone_table.get_children():
                    self._zone_table.set_children("", *order)

    def _row_values(self, photo: SelectedPhoto, status: str) -> tuple[str, ...]:
        values = []
        for column in self.FILE_COLUMNS:
            if column == "hdr":
                values.append(self._hdr_text(photo))
            elif column == "id":
                values.append(photo.id)
            elif column == "filename":
                values.append(photo.display_name)
            elif column == "status":
                values.append(status)
            else:
                value = develop_value(photo.develop, column)
                spec = ".1f" if column == "hdr_limit" else "g"
                values.append("—" if value is None else format_float(value, spec))
        return tuple(values)

    def _update_photo(
        self, photo_id: str, text: str, measurement: Measurement | None,
        develop: DevelopValues | None = None, *, applied: bool = False,
    ) -> None:
        """Show a photo's row; ``applied`` (after Apply or Restore) moves its actual measurement
        to "Pixel (previous)", where an image not measured again keeps its earlier one."""
        if photo_id not in self._photos:
            return
        if measurement is None:
            stale = self._analyses.pop(photo_id, None)
            if applied and stale is not None:
                self._previous[photo_id] = stale
        else:
            self._analyses[photo_id] = measurement
        photo = self._photos[photo_id]
        if develop is not None:
            photo = replace(photo, develop=develop)
            self._photos[photo_id] = photo
        self._file_list.item(photo_id, values=self._row_values(photo, text))
        if photo_id in self._file_list.selection():
            self._refresh_analysis()

    # ---- Measure --------------------------------------------------------------------

    def _measure_options(self) -> MeasureOptions:
        """What the current mode adds to the measurement; Manual uses the plain one."""
        return MeasureOptions()

    def _measure_status(self, measurement: Measurement) -> str:
        """The Status text of a measured image."""
        return peak_text(measurement.peak_ev)

    def _measure_photo(
        self, photo: SelectedPhoto, max_pixels: int, options: MeasureOptions,
    ) -> Measurement:
        return measure_photo(self._bridge, photo.id, max_pixels, options)

    def _measure(self) -> None:
        photos = self._checked_photos()
        if not photos:
            return
        max_pixels = self.max_pixels
        options = self._measure_options()

        def work() -> tuple[str, list[dict[str, object]]]:
            tally = BatchTally("Measure", len(photos))
            rows: list[dict[str, object]] = []
            for index, photo in enumerate(photos, start=1):
                if self._stop_requested.is_set():
                    break
                self._progress(index, len(photos))
                try:
                    measurement = self._measure_photo(photo, max_pixels, options)
                except Exception as error:
                    logger.exception("Could not measure photo %s", photo.id)
                    self._post(partial(self._update_photo, photo.id, f"Failed: {error}", None))
                    tally.failed += 1
                else:
                    self._post_measurement(photo, measurement)
                    rows.append(measurement_row(photo, measurement))
                    tally.done += 1
            self._note_interruption(tally)
            return tally.message(), rows

        self._run_measure(work, options)

    def _run_measure(
        self, work: Callable[[], tuple[str, list[dict[str, object]]]], options: MeasureOptions,
    ) -> None:
        """Run the Measure ``work``; editions with History and reports wrap it here."""
        self._perform(
            "Measuring the checked images…",
            partial(self._bridge.run_in_library, lambda: work()[0]),
            batch=True,
        )

    def _note_interruption(self, tally: BatchTally) -> None:
        """Worker thread: remember a stopped batch so its end shows the notice."""
        if tally.interrupted:
            self._interrupted = tally.action
            self._log_interruption(tally.action, tally.completed, tally.total)

    @staticmethod
    def _log_interruption(operation: str, completed: int, total: int) -> str:
        logger.info("%s interrupted: %d completed, %d skipped", operation, completed, total - completed)
        return f"{operation} interrupted after {completed}/{total} images."

    def _progress(self, index: int, total: int) -> None:
        self._post(partial(self._set_activity, f"Processing {index} of {total}…"))

    def _post_measurement(self, photo: SelectedPhoto, measurement: Measurement) -> None:
        text = self._measure_status(measurement)
        self._post(partial(self._update_photo, photo.id, text, measurement))

    # ---- Apply ----------------------------------------------------------------------

    def _apply(self) -> None:
        photos = self._checked_photos()
        if not photos:
            return
        job = ApplyJob(
            self._slider_values(), self._hdr_limit.get(),
            [(photo.id, self._hdr.get(photo.id, False)) for photo in photos],
            {photo.id: photo.develop for photo in photos},
        )
        self._run_apply(job)

    def _run_apply(self, job: "ApplyJob") -> None:
        """Run Manual's Apply; editions with History and reports wrap it here."""
        self._perform(
            "Applying Lightroom adjustments…",
            partial(self._bridge.run_in_library, lambda: self._apply_work(job)[0]),
            batch=True,
        )

    def _apply_work(
        self, job: "ApplyJob",
        before_photo: Callable[[str], None] | None = None,
        after_photo: Callable[[DevelopOutcome, DevelopValues], None] | None = None,
    ) -> tuple[str, ManualResult]:
        """Worker thread: write the sliders to each image, rereading what Lightroom kept."""
        mode = ManualMode(self._bridge)
        values = dict(job.values)
        whites, highlights, blacks = values.pop("Whites"), values.pop("Highlights"), values.pop("Blacks")
        result: ManualResult = {"applied": [], "failed": [], "errors": [], "outcomes": []}
        tally = BatchTally("Apply", len(job.targets))
        for index, (photo_id, hdr) in enumerate(job.targets, start=1):
            if self._stop_requested.is_set():
                break
            self._progress(index, len(job.targets))
            if before_photo is not None:
                before_photo(photo_id)
            single = mode.apply(
                whites, blacks, [photo_id], highlights=highlights, hdr_limit_ev=job.hdr_limit,
                hdr=hdr, extra=values,
            )
            result["applied"].extend(single["applied"])
            result["failed"].extend(single["failed"])
            result["errors"].extend(single["errors"])
            result["outcomes"].extend(single["outcomes"])
            outcome = single["outcomes"][0]
            develop = self._reread(photo_id)
            if develop is None:
                tally.unreadable += 1
                develop = DevelopValues()
            if outcome["success"]:
                tally.done += 1
                changed = develop != job.before.get(photo_id)
                tally.changed += changed
                text = applied_text(changed)
            else:
                tally.failed += 1
                text = f"Failed: {outcome['error']}"
            self._post(partial(self._update_photo, photo_id, text, None, develop, applied=True))
            if after_photo is not None:
                after_photo(outcome, develop)
        self._note_interruption(tally)
        return tally.message(), result

    def _reread(self, photo_id: str) -> DevelopValues | None:
        """Worker thread: the image's values as Lightroom has them now."""
        try:
            return DevelopValues.from_settings(self._bridge.get_develop_settings(photo_id))
        except Exception:
            logger.exception("Could not read the updated Lightroom values for photo %s", photo_id)
            return None

    # ---- Export ---------------------------------------------------------------------

    def _export(self) -> None:
        connected = self._connection.lightroom == "connected"
        measured = dict(self._analyses)
        photos = tuple(
            self._photos[photo_id] for photo_id in self._file_list.get_children()
            if connected or photo_id in measured
        )
        if not photos:
            return
        filename = filedialog.asksaveasfilename(
            parent=self, title="Export Table to CSV", defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")], initialfile="HDRpush-zones.csv",
        )
        if not filename:
            return
        max_pixels = self.max_pixels
        options = self._measure_options()
        statuses = {photo.id: str(self._file_list.set(photo.id, "status")) for photo in photos}
        hdr = {photo.id: self._hdr.get(photo.id, False) for photo in photos}
        destination = Path(filename)
        develop_columns = [
            column for column in self.FILE_COLUMNS if column in _DEVELOP_FIELDS
        ]

        def work() -> str:
            results: list[tuple[SelectedPhoto, Measurement]] = []
            for index, photo in enumerate(photos, start=1):
                self._progress(index, len(photos))
                cached = measured.get(photo.id)
                if cached is not None and (not connected or cached.max_pixels == max_pixels):
                    measurement = cached
                else:
                    measurement = self._measure_photo(photo, max_pixels, options)
                    self._post_measurement(photo, measurement)
                results.append((photo, measurement))
            extras = list(dict.fromkeys(name for _, m in results for name in m.extra))
            temporary: Path | None = None
            try:
                with NamedTemporaryFile(
                    mode="w", encoding="utf-8-sig", newline="", dir=destination.parent,
                    delete=False,
                ) as stream:
                    temporary = Path(stream.name)
                    writer = csv.writer(stream, delimiter=";")
                    writer.writerow([
                        "Photo ID", "File", "HDR", *(_COLUMN_TITLES[c] for c in develop_columns),
                        "Status", "Quantization (px)", "Peak (EV)", "Percentile",
                        *extras, *ZONE_NAMES,
                    ])
                    for photo, m in results:
                        writer.writerow([
                            photo.id, photo.display_name, "on" if hdr[photo.id] else "off",
                            *(_develop_text(photo.develop, c) for c in develop_columns),
                            statuses.get(photo.id, ""), m.max_pixels,
                            _csv_number(m.peak_ev), _csv_number(m.percentile), *(_csv_number(m.extra.get(name)) for name in extras),
                            *(format_float(m.zones[name], ".2f") for name in ZONE_NAMES),
                        ])
                temporary.replace(destination)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            return f"Exported {len(results)} images to {destination}"

        # Measuring renders in Lightroom, which needs the Library module like Measure.
        remeasure = connected and any(
            photo.id not in measured or measured[photo.id].max_pixels != max_pixels for photo in photos
        )
        self._perform(
            "Exporting the measurement table…",
            partial(self._bridge.run_in_library, work) if remeasure else work,
        )

    def destroy(self) -> None:
        """Cancel Tk callbacks when the window closes."""
        self.after_cancel(self._status_timer)
        self.after_cancel(self._poll_timer)
        for callback in (self._connection_clock, self._connection_ack):
            if callback is not None:
                self.after_cancel(callback)
        self._connection_progress.stop()
        super().destroy()


@dataclass(frozen=True)
class ApplyJob:
    """What Manual's Apply writes, captured on the Tk thread."""

    values: Mapping[str, int]
    hdr_limit: float
    targets: list[tuple[str, bool]]
    """``(photo ID, HDR)`` of each checked image, in table order."""
    before: Mapping[str, DevelopValues]


_DEVELOP_FIELDS = {
    "whites": "whites", "highlights": "highlights", "shadows": "shadows", "blacks": "blacks",
    "hdr_limit": "hdr_limit_ev",
}


def develop_value(develop: DevelopValues, column: str) -> float | None:
    value: float | None = getattr(develop, _DEVELOP_FIELDS[column])
    return value


def _develop_text(develop: DevelopValues, column: str) -> str:
    """A develop value as the table shows it: sliders as integers, HDR Limit with one decimal."""
    value = develop_value(develop, column)
    return "" if value is None else format_float(value, ".1f" if column == "hdr_limit" else "g")


def _csv_number(value: float | None) -> str:
    if value is None:
        return ""
    if not math.isfinite(value):
        return "-inf" if value < 0 else "inf"
    return format_float(value, ".2f")


def measurement_row(photo: SelectedPhoto, measurement: Measurement) -> dict[str, object]:
    """A measured image as a report row."""
    develop = photo.develop
    return {
        "id": photo.id, "filename": photo.display_name,
        "whites_before": develop.whites, "whites": develop.whites,
        "highlights_before": develop.highlights, "highlights": develop.highlights,
        "hdr_limit_before": develop.hdr_limit_ev, "peak_final": measurement.peak_ev,
        **measurement.extra,
    }
