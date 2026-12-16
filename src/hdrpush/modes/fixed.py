"""Apply fixed white and black levels to selected photos."""

import logging
import math
from collections.abc import Callable
from typing import TypedDict

from hdrpush.bridge.base import HDR_LIMIT_KEY, Bridge, DevelopOutcome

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
    ) -> ManualResult:
        if not -100 <= whites <= 100:
            raise ValueError("Whites must be between -100 and 100")
        if not -100 <= blacks <= 100:
            raise ValueError("Blacks must be between -100 and 100")

        settings: dict[str, object] = {"HDREditMode": 1, "Whites": whites, "Blacks": blacks}
        if highlights is not None:
            if not -100 <= highlights <= 100:
                raise ValueError("Highlights must be between -100 and 100")
            settings["Highlights"] = highlights
        if hdr_limit_ev is not None:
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
