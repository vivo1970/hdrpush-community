"""Short help shown when the pointer rests over a widget."""

from tkinter import Event, Label, Toplevel

import customtkinter as ctk  # type: ignore[import-untyped]


class Tooltip:
    def __init__(self, widget: ctk.CTkButton | ctk.CTkLabel | ctk.CTkSlider, text: str) -> None:
        self._widget = widget
        self._text = text
        self._timer: str | None = None
        self._window: Toplevel | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<Button-1>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _schedule(self, event: Event) -> None:
        self._hide(event)
        self._timer = self._widget.after(450, self._show)

    def _show(self) -> None:
        self._timer = None
        window = Toplevel(self._widget)
        self._window = window
        window.withdraw()
        window.overrideredirect(True)
        x = self._widget.winfo_rootx()
        y = self._widget.winfo_rooty() + self._widget.winfo_height()
        parent = self._widget.winfo_toplevel()
        window.transient(parent)
        if parent.attributes("-topmost"):
            window.attributes("-topmost", True)
        available = parent.winfo_rootx() + parent.winfo_width() - x
        Label(
            window, text=self._text, background="#303947", foreground="#ffffff",
            justify="left", wraplength=max(1, min(270, available - 16)), padx=8, pady=5,
        ).pack()
        window.geometry(f"+{x}+{y}")
        window.deiconify()
        window.lift()

    def _hide(self, _event: Event) -> None:
        if self._timer is not None:
            self._widget.after_cancel(self._timer)
            self._timer = None
        if self._window is not None:
            self._window.destroy()
            self._window = None
