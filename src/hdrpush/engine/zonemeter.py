"""HDR offset and zone distribution for a linear Rec. 2020 TIFF."""

import math
from pathlib import Path
from typing import TypedDict

import numpy as np
import numpy.typing as npt
import tifffile

ZONE_NAMES = (
    "Zone 0", "Zone I", "Zone II", "Zone III", "Zone IV", "Zone V", "Zone VI",
    "Zone VII", "Zone VIII", "Zone IX", "HDR 1", "HDR 2", "HDR 3", "HDR 4",
    "HDR 5", "HDR 6", "HDR 7", "HDR 8",
)


class ZoneAnalysis(TypedDict):
    hdr_offset_ev: float
    zones: dict[str, float]


def _luminance(tiff_path: Path) -> npt.NDArray[np.float64]:
    with tifffile.TiffFile(tiff_path) as tiff:
        page = tiff.pages[0]
        pixels = np.asarray(page.asarray(), dtype=np.float64)
        axes = page.axes
        keyframe = page.keyframe
        rgb = keyframe is not None and keyframe.photometric == tifffile.PHOTOMETRIC.RGB
    if rgb and pixels.ndim == 3 and "S" in axes:
        channels = np.moveaxis(pixels, axes.index("S"), 0)
        red, green, blue = channels[:3]
        # Equivalent to the Rec. 2020 weighted sum and exact for neutral pixels.
        return np.asarray(
            green + 0.2627 * (red - green) + 0.0593 * (blue - green), dtype=np.float64
        ).ravel()
    if not rgb and pixels.ndim == 2:
        return pixels.ravel()
    raise ValueError(f"Unsupported HDR TIFF layout: {axes}, {pixels.shape}")


def read_luminance(tiff_path: Path) -> npt.NDArray[np.float64]:
    """Linear Rec. 2020 luminance Y of every pixel, sorted ascending."""
    luminance = _luminance(tiff_path)
    if not luminance.size or not np.isfinite(luminance).all():
        raise ValueError("The TIFF must contain finite luminance samples")
    luminance.sort()
    return luminance


def analyze_image(tiff_path: Path) -> ZoneAnalysis:
    """Return log2(P99.9 of linear Y) and the pixel percentage in each zone."""
    return analyze_luminance(read_luminance(tiff_path))


def analyze_luminance(luminance: npt.NDArray[np.float64]) -> ZoneAnalysis:
    """:func:`analyze_image` on luminance already read and sorted by :func:`read_luminance`."""
    peak = float(np.percentile(luminance, 99.9))
    # SDR lower bounds are inclusive. HDR 1 starts at 0 EV, and exact positive
    # cutoffs belong to the lower bin (for example, +5 EV belongs to HDR 5).
    sdr = np.searchsorted(luminance, np.exp2(np.arange(-9, 1)), side="left")
    hdr = np.searchsorted(luminance, np.exp2(np.arange(1, 8)), side="right")
    counts = np.diff([0, *sdr, *hdr, luminance.size])
    # Distribute the rounding remainder so the emitted hundredths total 100.00%.
    portions = [divmod(10_000 * int(count), luminance.size) for count in counts]
    hundredths = [whole for whole, _ in portions]
    remaining = 10_000 - sum(hundredths)
    by_remainder = sorted(range(len(portions)), key=lambda index: -portions[index][1])
    for index in by_remainder[:remaining]:
        hundredths[index] += 1
    return {
        "hdr_offset_ev": math.log2(peak) if peak > 0 else -math.inf,
        "zones": {
            name: portion / 100
            for name, portion in zip(ZONE_NAMES, hundredths, strict=True)
        },
    }
