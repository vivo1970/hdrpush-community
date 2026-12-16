"""HDR TIFF export of a single photo through the Lightroom bridge."""

import logging
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

from hdrpush.bridge.base import Bridge, BridgeError

logger = logging.getLogger(__name__)

EXPORT_TIMEOUT_S = 60.0
EXPORT_MAX_PIXELS = 1500


def esporta_hdr_tiff(
    photo_id: str, output_dir: Path, bridge: Bridge, *,
    max_pixels: int | None = None, full_headroom: bool = False,
) -> Path:
    """Export ``photo_id`` as 32-bit float HDR TIFF and return the file path.

    The file name is deterministic (``hdrpush_export_<photo_id>.tif``) and any
    previous export is removed first so a stale file is never measured.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"hdrpush_export_{photo_id}.tif"
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise BridgeError(f"Could not remove previous export {path}: {error}") from error

    if full_headroom:
        path = bridge.export_hdr_tiff(
            photo_id, path, EXPORT_TIMEOUT_S, max_pixels=max_pixels, full_headroom=True,
        )
    elif max_pixels is None:
        logger.debug("Exporting photo %s to %s", photo_id, path)
        path = bridge.export_hdr_tiff(photo_id, path, EXPORT_TIMEOUT_S)
    else:
        logger.debug("Exporting photo %s to %s with long edge capped at %d px", photo_id, path, max_pixels)
        path = bridge.export_hdr_tiff(photo_id, path, EXPORT_TIMEOUT_S, max_pixels=max_pixels)
    try:
        size = path.stat().st_size
    except OSError as error:
        raise BridgeError(f"Lightroom did not produce the export file {path}") from error
    if size == 0:
        raise BridgeError(f"Lightroom produced an empty export file {path}")
    return path


@contextmanager
def temporary_hdr_tiff(
    photo_id: str, bridge: Bridge, *, max_pixels: int | None = None, full_headroom: bool = False,
) -> Iterator[Path]:
    """Provide an isolated export in a directory with inherited Windows permissions."""
    directory = Path(gettempdir()) / f"hdrpush-measure-{uuid4().hex}"
    directory.mkdir()
    try:
        yield esporta_hdr_tiff(
            photo_id, directory, bridge, max_pixels=max_pixels, full_headroom=full_headroom,
        )
    finally:
        try:
            shutil.rmtree(directory)
        except OSError:
            logger.warning("Could not clean temporary measurement folder %s", directory)
