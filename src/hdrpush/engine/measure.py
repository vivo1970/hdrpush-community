"""Luminance measurements on linear HDR TIFF exports."""

import logging
import math
from pathlib import Path

import numpy as np
import numpy.typing as npt
import tifffile

logger = logging.getLogger(__name__)

DEFAULT_CORRECTION = 1.0013


def _luminance(tiff_path: Path) -> npt.NDArray[np.float32]:
    """Return Y, the mean of the RGB channels, as a flat float32 array."""
    data = np.asarray(tifffile.imread(tiff_path))
    if data.ndim == 3:
        if data.shape[-1] > 4 >= data.shape[0]:  # planar layout (C, H, W)
            data = np.moveaxis(data, 0, -1)
        data = data[..., :3].mean(axis=-1, dtype=np.float32)
    elif data.ndim != 2:
        raise ValueError(f"Unsupported TIFF shape {data.shape} in {tiff_path}")
    return np.asarray(data, dtype=np.float32).reshape(-1)


def _to_ev(value: float) -> float:
    return math.log2(value) if value > 0 else -math.inf


def calcola_percentile_ev(tiff_path: Path, percentile: float, correction: float = 1.0) -> float:
    """EV (log2 of linear Y) at the given percentile; ``-inf`` if it is not positive."""
    if not 0.0 <= percentile <= 100.0:
        raise ValueError("percentile must be between 0 and 100")
    y = _luminance(tiff_path)
    return _to_ev(float(np.percentile(y, percentile)) * correction)


def calcola_picco_ev(
    tiff_path: Path, correction: float = DEFAULT_CORRECTION, percentile: float = 99.9
) -> float:
    """Peak EV: log2 of the corrected 99.9th percentile of Y."""
    return calcola_percentile_ev(tiff_path, percentile, correction)
