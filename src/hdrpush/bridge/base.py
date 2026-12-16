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


@dataclass(frozen=True)
class DevelopValues:
    whites: float | None = None
    highlights: float | None = None
    blacks: float | None = None
    hdr_limit_ev: float | None = None

    @classmethod
    def from_settings(cls, settings: Mapping[str, object]) -> "DevelopValues":
        """Read the four Manual controls from a Lightroom develop-settings response."""
        def number(*keys: str) -> float | None:
            for key in keys:
                value = settings.get(key)
                if (
                    isinstance(value, (int, float)) and not isinstance(value, bool)
                    and math.isfinite(value)
                ):
                    return float(value)
            return None

        return cls(
            number("Whites2012", "Whites"),
            number("Highlights2012", "Highlights"),
            number("Blacks2012", "Blacks"),
            number(HDR_LIMIT_KEY),
        )


@dataclass(frozen=True)
class SelectedPhoto:
    id: str
    filename: str
    copy_name: str = ""
    develop: DevelopValues = DevelopValues()

    @property
    def display_name(self) -> str:
        """Distinguish Lightroom virtual copies that share the same filename."""
        return f"{self.filename} ({self.copy_name})" if self.copy_name else self.filename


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
                photo_id, str(settings.get("filename") or photo_id),
                develop=DevelopValues.from_settings(settings),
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
