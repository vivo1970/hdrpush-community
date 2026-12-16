"""Main CustomTkinter window."""

import ctypes
import logging
import os
import sys
from io import BytesIO
from pathlib import Path
from tkinter import PhotoImage, TclError

import customtkinter as ctk  # type: ignore[import-untyped]
from PIL import Image, ImageOps

from hdrpush.bridge.base import Bridge, BridgeError
from hdrpush.bridge.bundled import BundledLightroomBridge
from hdrpush.config import Settings
from hdrpush.gui.tab_manual import ManualTab
from hdrpush.version import COMMUNITY_VERSION

logger = logging.getLogger(__name__)


class HDRpushApp(ctk.CTk):  # type: ignore[misc]
    def __init__(self, *, bridge: Bridge | None = None) -> None:
        super().__init__()
        # lightroom-py uses Rich to print JSON. Keep Windows paths on a single line.
        os.environ["COLUMNS"] = "4096"
        self.settings = Settings()
        self.bridge = bridge if bridge is not None else BundledLightroomBridge()
        ctk.set_default_color_theme("green")
        self.title(f"HDRpush Community v{COMMUNITY_VERSION}")
        self.minsize(800, 560)
        self.resizable(True, True)
        self.geometry("1024x768")
        self.manual_tab = ManualTab(self, self.settings, self.bridge)
        self.manual_tab.pack(fill="both", expand=True)
        self._set_window_icon()
        if sys.platform == "win32":
            self.after_idle(self._set_caption_color)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _set_caption_color(self) -> None:
        """Tint the native title bar on Windows versions supporting caption colors."""
        try:
            get_root = ctypes.windll.user32.GetAncestor
            get_root.restype = ctypes.c_void_p
            hwnd = get_root(ctypes.c_void_p(self.winfo_id()), 2)  # GA_ROOT
            red, green, blue = 40, 90, 50
            color = ctypes.c_uint32(red | (green << 8) | (blue << 16))
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), 35, ctypes.byref(color), ctypes.sizeof(color),
            )
        except (AttributeError, OSError):
            pass

    def _set_window_icon(self) -> None:
        assets = Path(__file__).resolve().parents[1] / "assets"
        logo = assets / "logo.png"
        try:
            with Image.open(logo) as source, BytesIO() as data:
                image = ImageOps.exif_transpose(source)
                image.thumbnail((64, 64), Image.Resampling.LANCZOS)
                image.save(data, format="PNG")
                self._window_icon = PhotoImage(master=self, data=data.getvalue())
            if sys.platform == "win32":
                # Clear the bitmap through CustomTkinter so its delayed default icon is skipped.
                self.iconbitmap("")
            self.iconphoto(True, self._window_icon)
        except (OSError, TclError):
            logger.warning("Could not load the HDRpush window icon from %s", logo, exc_info=True)

    def destroy(self) -> None:
        """Close the app and dispose of any Lightroom worker it owns."""
        bridge = getattr(self, "bridge", None)
        if isinstance(bridge, BundledLightroomBridge):
            try:
                bridge.close()
            except (BridgeError, OSError):
                logger.exception("Could not stop the Lightroom bridge worker")
        super().destroy()


def main() -> None:
    HDRpushApp().mainloop()
