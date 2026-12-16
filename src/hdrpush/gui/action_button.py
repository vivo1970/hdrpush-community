"""Button styling shared by the Lightroom workspaces."""

from collections.abc import Callable

import customtkinter as ctk  # type: ignore[import-untyped]

from hdrpush.gui.tooltip import Tooltip

CONNECT_COLORS = ("#19734f", "#145c40")
MEASURE_COLORS = ("#245fc4", "#1c4d9f")
APPLY_COLORS = ("#08716c", "#095b58")
UTILITY_COLORS = ("#4a505b", "#393e47")


class LibraryActions:
    """Keep Lightroom editing buttons gated by both module and local workspace state."""

    def __init__(self, *buttons: ctk.CTkButton) -> None:
        self._buttons = [(button, button.cget("fg_color")) for button in buttons]
        self._library_available = False
        self._ready = True
        self._enabled: bool | None = None
        self._update()

    def set_library_available(self, available: bool) -> None:
        self._library_available = available
        self._update()

    def set_ready(self, ready: bool) -> None:
        self._ready = ready
        self._update()

    def _update(self) -> None:
        enabled = self._library_available and self._ready
        if self._enabled == enabled:
            return
        self._enabled = enabled
        for button, color in self._buttons:
            button.configure(
                state="normal" if enabled else "disabled",
                fg_color=color if enabled else UTILITY_COLORS[0],
            )


def action_button(
    parent: ctk.CTkFrame,
    text: str,
    command: Callable[[], None],
    tooltip: str,
    colors: tuple[str, str],
    *,
    width: int = 140,
    height: int = 28,
) -> ctk.CTkButton:
    """Create a bold action button with the shared palette and tooltip."""
    button = ctk.CTkButton(
        parent, text=text, command=command, width=width, height=height,
        font=ctk.CTkFont(size=12, weight="bold"), fg_color=colors[0], hover_color=colors[1],
    )
    Tooltip(button, tooltip)
    return button
