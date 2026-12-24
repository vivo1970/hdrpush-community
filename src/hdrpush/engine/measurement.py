"""The one measurement every mode uses: an HDR export of the photo, then its luminance.

Measure, Export, and the measuring done while a mode searches for its values all go
through :func:`measure_photo`, so a better measuring process only has to replace it here.
The export renders at the full 8 EV headroom (the photo's HDR Limit is put back afterwards)
and its longer side is capped at the quantization chosen in the window.
"""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from hdrpush.bridge.base import Bridge
from hdrpush.engine.export import temporary_hdr_tiff
from hdrpush.engine.zonemeter import analyze_luminance, read_luminance

DEFAULT_MAX_PIXELS = 2000
PEAK_PERCENTILE = 99.9
Luminance = npt.NDArray[np.float64]
Extra = Callable[[Luminance], Mapping[str, float]]
"""Further values computed on the same luminance; they appear in Status and in the CSV."""


@dataclass(frozen=True)
class MeasureOptions:
    """What a mode adds to the shared measurement."""

    percentile: float = PEAK_PERCENTILE
    extra: Extra | None = None
    parameters: Mapping[str, object] = field(default_factory=dict)
    """The values that define ``extra``, e.g. a threshold, for reports and History."""


@dataclass(frozen=True)
class Measurement:
    max_pixels: int
    hdr_offset_ev: float
    """log2 of the 99.9th percentile of linear Y: the brightest 0.1% against 0 EV."""
    zones: Mapping[str, float]
    peak_ev: float
    """log2 of linear Y at ``percentile``; equal to ``hdr_offset_ev`` at 99.9."""
    percentile: float = PEAK_PERCENTILE
    extra: Mapping[str, float] = field(default_factory=dict)


def ev(value: float) -> float:
    return math.log2(value) if value > 0 else -math.inf


def analyse_luminance(
    luminance: Luminance, max_pixels: int, options: MeasureOptions = MeasureOptions(),
) -> Measurement:
    """Measure luminance sorted by :func:`read_luminance`."""
    if not 0.0 <= options.percentile <= 100.0:
        raise ValueError("percentile must be between 0 and 100")
    zones = analyze_luminance(luminance)
    if options.percentile == PEAK_PERCENTILE:
        peak = zones["hdr_offset_ev"]
    else:
        peak = ev(float(np.percentile(luminance, options.percentile)))
    extra = dict(options.extra(luminance)) if options.extra is not None else {}
    return Measurement(
        max_pixels, zones["hdr_offset_ev"], zones["zones"], peak, options.percentile, extra,
    )


def measure_photo(
    bridge: Bridge, photo_id: str, max_pixels: int = DEFAULT_MAX_PIXELS,
    options: MeasureOptions = MeasureOptions(),
) -> Measurement:
    """Export ``photo_id`` as Lightroom renders it now, at full headroom, and measure it."""
    with temporary_hdr_tiff(photo_id, bridge, max_pixels=max_pixels, full_headroom=True) as path:
        return analyse_luminance(read_luminance(path), max_pixels, options)
