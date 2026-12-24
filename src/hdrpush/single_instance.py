"""One HDRpush window at a time, Community or Pro.

Two windows would share the Lightroom bridge: each one restarts the bridge server when it
starts, so a second window drops the first one's connection, possibly in the middle of an
Apply. Community and Pro hold the same lock, so they block each other too.

On Windows the lock is a named mutex; elsewhere an exclusive lock on a file in the user's
temporary folder. The operating system releases both when the process ends, even after a
crash, so the lock is never left stale.
"""

import ctypes
import logging
import sys
import tempfile
from pathlib import Path
from typing import IO

logger = logging.getLogger(__name__)

LOCK_NAME = "HDRpush.Instance"
WINDOW_TITLES = {"HDRpush Pro v": "HDRpush Pro", "HDRpush Community v": "HDRpush Community"}
"""Title prefix of each edition's main window, and the name the message gives it."""
_ERROR_ALREADY_EXISTS = 183
_SW_RESTORE = 9


class InstanceLock:
    def __init__(self, name: str = LOCK_NAME) -> None:
        self.name = name
        self._handle: int | None = None
        self._file: IO[bytes] | None = None

    def acquire(self) -> bool:
        """True when no other HDRpush window runs; True as well when it cannot be told."""
        if sys.platform == "win32":
            return self._acquire_mutex()
        return self._acquire_file()

    def _acquire_mutex(self) -> bool:
        if sys.platform != "win32":
            return True
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel32.CreateMutexW(None, False, f"Local\\{self.name}")
        if not handle:
            logger.warning("Could not create the instance mutex (error %d)", ctypes.get_last_error())
            return True
        if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False
        self._handle = handle
        return True

    def _acquire_file(self) -> bool:
        if sys.platform == "win32":
            return True
        import fcntl

        try:
            file = (Path(tempfile.gettempdir()) / f"{self.name}.lock").open("a+b")
        except OSError:
            logger.warning("Could not open the instance lock file", exc_info=True)
            return True
        try:
            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            file.close()
            return False
        self._file = file
        return True

    def release(self) -> None:
        if self._handle is not None and sys.platform == "win32":
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            kernel32.CloseHandle(self._handle)
            self._handle = None
        if self._file is not None:
            self._file.close()  # closing the file releases its lock
            self._file = None


def bring_running_window_to_front() -> str | None:
    """Restore and raise the open HDRpush window; its edition's name, or None if not found."""
    if sys.platform != "win32":
        return None
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    found: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd: int, _lparam: int) -> bool:
        length = user32.GetWindowTextLengthW(hwnd)
        if not length or not user32.IsWindowVisible(hwnd):
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        for prefix, edition in WINDOW_TITLES.items():
            if title.value.startswith(prefix):
                found.append((hwnd, edition))
                return False
        return True

    user32.EnumWindows(visit, 0)
    if not found:
        return None
    hwnd, edition = found[0]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, _SW_RESTORE)
    user32.SetForegroundWindow(hwnd)
    return edition


def already_running_text(running: str | None) -> str:
    """Why this start stops; ``running`` is the edition whose window was raised, if found."""
    text = (
        f"{running or 'HDRpush'} is already open.\n\n"
        "Only one HDRpush window, Community or Pro, can run at a time: two windows would share "
        "the same Lightroom connection and interrupt each other's operations."
    )
    return f"{text} The open window was brought to the front." if running else text


def show_already_running(title: str) -> None:
    """Raise the open window and tell the user, in a dialog named ``title``, why this start stops."""
    import tkinter
    from tkinter import messagebox

    running = bring_running_window_to_front()
    root = tkinter.Tk()
    root.withdraw()
    try:
        messagebox.showinfo(title, already_running_text(running), parent=root)
    finally:
        root.destroy()
