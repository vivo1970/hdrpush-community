"""Apply fixed white and black levels to selected photos."""

import logging
import math
from collections.abc import Callable, Mapping
from typing import TypedDict

from hdrpush.bridge.base import HDR_LIMIT_KEY, HDR_MODE_KEY, Bridge, DevelopOutcome

logger = logging.getLogger(__name__)


class ManualResult(TypedDict):
    applied: list[str]
    failed: list[str]
    errors: list[str]
    outcomes: list[DevelopOutcome]


class ManualMode:
    def __init__(self, bridge: Bridge) -> None:
        self._bridge = bridge

    def apply(
        self,
        whites: int,
        blacks: int,
        photo_ids: list[str] | None = None,
        *,
        highlights: int | None = None,
        hdr_limit_ev: float | None = None,
        progress_callback: Callable[[int, int], None] | None = None,
        hdr: bool = True,
        extra: Mapping[str, int] | None = None,
    ) -> ManualResult:
        """Write the sliders; with ``hdr`` off, switch HDR off and leave the HDR Limit alone.

        ``extra`` holds further -100..100 sliders by name, e.g. ``{"Shadows": 10}``.
        """
        if not -100 <= whites <= 100:
            raise ValueError("Whites must be between -100 and 100")
        if not -100 <= blacks <= 100:
            raise ValueError("Blacks must be between -100 and 100")

        settings: dict[str, object] = {HDR_MODE_KEY: 1 if hdr else 0, "Whites": whites, "Blacks": blacks}
        if highlights is not None:
            if not -100 <= highlights <= 100:
                raise ValueError("Highlights must be between -100 and 100")
            settings["Highlights"] = highlights
        for name, value in (extra or {}).items():
            if not -100 <= value <= 100:
                raise ValueError(f"{name} must be between -100 and 100")
            settings[name] = value
        if hdr_limit_ev is not None and hdr:
            if not math.isfinite(hdr_limit_ev):
                raise ValueError("HDR Limit must be a finite EV value")
            settings[HDR_LIMIT_KEY] = hdr_limit_ev
        if photo_ids is None:
            photo_ids = self._bridge.get_selected_photo_ids()

        outcomes = self._bridge.apply_develop_batch(
            photo_ids, settings, progress_callback=progress_callback
        )
        return {
            "applied": [outcome["id"] for outcome in outcomes if outcome["success"]],
            "failed": [outcome["id"] for outcome in outcomes if not outcome["success"]],
            "errors": [
                f"{outcome['id']}: {outcome['error']}"
                for outcome in outcomes if not outcome["success"]
            ] if outcomes else ["No photos selected"],
            "outcomes": outcomes,
        }
