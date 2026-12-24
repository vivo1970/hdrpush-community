"""Interface between HDRpush and the Lightroom catalog."""

import logging
import math
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict

logger = logging.getLogger(__name__)

HDR_LIMIT_KEY = "HDRMaxValue"
HDR_MODE_KEY = "HDREditMode"


@dataclass(frozen=True)
class DevelopValues:
    whites: float | None = None
    highlights: float | None = None
    blacks: float | None = None
    hdr_limit_ev: float | None = None
    hdr_on: bool | None = None
    shadows: float | None = None

    @classmethod
    def from_settings(cls, settings: Mapping[str, object]) -> "DevelopValues":
        """Read the table's develop values from a Lightroom develop-settings response."""
        def number(*keys: str) -> float | None:
            for key in keys:
                value = settings.get(key)
                if (
                    isinstance(value, (int, float)) and not isinstance(value, bool)
                    and math.isfinite(value)
                ):
                    return float(value)
            return None

        mode = number(HDR_MODE_KEY)
        return cls(
            number("Whites2012", "Whites"),
            number("Highlights2012", "Highlights"),
            number("Blacks2012", "Blacks"),
            number(HDR_LIMIT_KEY),
            None if mode is None else mode == 1,
            number("Shadows2012", "Shadows"),
        )


@dataclass(frozen=True)
class SelectedPhoto:
    id: str
    filename: str
    copy_name: str = ""
    develop: DevelopValues = DevelopValues()

    @property
    def display_name(self) -> str:
        """The name the photographer sees in Lightroom: File Name, then Copy Name if set."""
        return photo_label(self.filename, self.copy_name)


def photo_label(filename: str, copy_name: str = "") -> str:
    """Name a photo as Lightroom does: ``File Name - Copy Name``, or the file name alone."""
    return f"{filename} - {copy_name}" if copy_name else filename


@dataclass(frozen=True)
class ConnectionStatus:
    server_online: bool
    lightroom: Literal["connected", "waiting", "disconnected"]
    detail: str = ""


class DevelopOutcome(TypedDict):
    id: str
    success: bool
    error: str | None


class BridgeError(Exception):
    """A Lightroom command could not be completed."""


class BridgeTimeoutError(BridgeError):
    """Lightroom did not respond within the command timeout."""


class BridgeNotConnectedError(BridgeError):
    """The Lightroom CLI or its running plug-in could not be reached."""


class Bridge(ABC):
    @abstractmethod
    def ping(self) -> bool:
        """Check whether Lightroom responds."""

    @abstractmethod
    def apply_develop_settings(self, photo_id: str, settings: dict[str, object]) -> None:
        """Apply develop settings to the specified photo."""

    @abstractmethod
    def get_develop_settings(self, photo_id: str) -> dict[str, object]:
        """Return the specified photo's develop settings."""

    @abstractmethod
    def get_selected_photo_ids(self) -> list[str]:
        """Return the IDs selected in Lightroom."""

    def get_current_module(self) -> str:
        """Return Lightroom's active module name."""
        raise BridgeError("Could not verify the active Lightroom Classic module with this bridge.")

    def get_catalog_path(self) -> str:
        """Return the path of the open catalog. Photo IDs are only valid inside it."""
        raise BridgeError("Could not identify the Lightroom Classic catalog with this bridge.")

    def run_in_library(self, work: Callable[[], str]) -> str:
        """Run an Apply or Measure job after verifying the active Lightroom module."""
        module = self.get_current_module()
        if module != "library":
            raise BridgeError(
                f"Lightroom Classic is in {module.title()}. "
                "Switch to the Library module and try again."
            )
        return work()

    def get_selected_photos(self) -> list[SelectedPhoto]:
        """Return the selected photos, display names and Manual control values."""
        photos: list[SelectedPhoto] = []
        for photo_id in self.get_selected_photo_ids():
            settings = self.get_develop_settings(photo_id)
            photos.append(SelectedPhoto(
                photo_id, str(settings.get("filename") or photo_id), str(settings.get("copyName") or ""),
                DevelopValues.from_settings(settings),
            ))
        return photos

    def connection_status(self) -> ConnectionStatus:
        """Get the connection state without making changes to the catalog."""
        if self.ping():
            return ConnectionStatus(True, "connected")
        return ConnectionStatus(False, "disconnected", "Lightroom did not respond.")

    def apply_develop_batch(
        self,
        photo_ids: Sequence[str],
        settings: dict[str, object],
        *,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> list[DevelopOutcome]:
        """Apply settings to a fixed selection, recording an outcome for each photo."""
        ids = tuple(photo_ids)
        outcomes: list[DevelopOutcome] = []
        for index, photo_id in enumerate(ids, start=1):
            if progress_callback is not None:
                progress_callback(index, len(ids))
            try:
                self.apply_develop_settings(photo_id, settings.copy())
            except Exception as error:
                logger.exception("Could not apply develop settings to photo %s", photo_id)
                outcomes.append({"id": photo_id, "success": False, "error": str(error)})
            else:
                outcomes.append({"id": photo_id, "success": True, "error": None})
        return outcomes

    def set_hdr_limit(self, photo_id: str, ev_value: float) -> None:
        """Enable HDR and set the photo's highlight headroom in EV."""
        if not math.isfinite(ev_value):
            raise ValueError("HDR Limit must be a finite EV value")
        self.apply_develop_settings(photo_id, {"HDREditMode": 1, HDR_LIMIT_KEY: ev_value})

    def measure_states(
        self,
        photo_id: str,
        states: Sequence[tuple[str, Mapping[str, float]]],
        output_dir: Path,
        *,
        max_pixels: int | None = None,
        timeout: float = 60.0,
    ) -> list[Path]:
        """Render the photo once per develop state and return one HDR TIFF per state.

        ``states`` is a sequence of ``(name, settings)``; each state is applied on top of
        the photo's current edit, exported, and the original values of every setting used
        are restored afterwards (also when a step fails). HDR editing is switched on and
        switched back off if it was off. Files are ``hdrpush_state_<id>_<n>.tif`` in
        ``output_dir``, in the order of ``states``.

        This default makes one bridge call per step; bridges able to run long scripts
        override it to do the whole sweep in a single call.
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        keys = sorted({key for _name, settings in states for key in settings})
        original = self.get_develop_settings(photo_id)
        restore: dict[str, object] = {}
        for key in keys:
            value = original.get(key, original.get(f"{key}2012"))
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise BridgeError(f"Cannot read the current {key} of photo {photo_id}; photo left untouched")
            restore[key] = value
        hdr_was_on = original.get("HDREditMode") == 1
        paths: list[Path] = []
        try:
            if not hdr_was_on:
                self.apply_develop_settings(photo_id, {"HDREditMode": 1})
            for index, (_name, settings) in enumerate(states, start=1):
                self.apply_develop_settings(photo_id, dict(settings))
                path = output_dir / f"hdrpush_state_{photo_id}_{index}.tif"
                path.unlink(missing_ok=True)
                paths.append(self.export_hdr_tiff(photo_id, path, timeout, max_pixels=max_pixels))
        finally:
            self.apply_develop_settings(photo_id, dict(restore))
            if not hdr_was_on:
                self.apply_develop_settings(photo_id, {"HDREditMode": 0})
        return paths

    def capture_times(self, photo_ids: Sequence[str]) -> dict[str, float]:
        """Capture time of each photo, in seconds; photos without one are left out.

        Only the order matters (time-lapse frames). This default knows no capture times.
        """
        return {}

    def export_hdr_tiff(
        self, photo_id: str, output_path: Path, timeout: float = 60.0,
        *, max_pixels: int | None = None, full_headroom: bool = False,
    ) -> Path:
        """Export the photo as a 32-bit float HDR TIFF (Rec.2020 HDR, uncompressed).

        An optional ``max_pixels`` caps the length of the longest edge.
        With ``full_headroom``, render at an HDR Limit of 8 EV and restore the original limit.
        Returns the path of the exported file, which is ``output_path``.

        Bridges that cannot export keep this default, which reports the limitation.
        """
        raise BridgeError(f"{type(self).__name__} does not support HDR TIFF export")
