# Changelog

All notable changes to HDRpush Community are documented in this file.

## [Unreleased]

### Changed

- **Platform**: Windows support is limited to the two tested versions of Windows 11, 25H2 and 26H2.

## [1.1.0] - 2026-12-24

- Windows per-user installer with a Start menu shortcut and uninstaller.
  The portable EXE remains available.

### Added

- **Stop while connecting**: Stop is active while HDRpush waits for Lightroom Classic
  and ends the connection attempt within about a second
  (`BundledLightroomBridge.cancel_connection()`).
- **Bridge**: `get_catalog_path()` returns the path of the catalog open in Lightroom
  Classic, so a tool can check that stored photo IDs belong to that catalog.
- **HDR column**: the photo table shows which images are edited in HDR. Click a cell, or
  the heading for all images, to change it; `*` marks a change that Apply will write.
  Apply switches HDR on or off per image and writes the HDR Limit only to HDR images.
- **Shared measurement** (`hdrpush.engine.measurement`): one export at 8 EV headroom,
  quantized by the slider, gives the peak at a chosen percentile and the zones. Measure
  and Export use it.
- **Shadows** slider next to Whites, Highlights and Blacks, with its own table column, so
  every zone of the extended zone system can be set.
- **Zone table: previous and actual**: the zones of the selected image come in two columns,
  *Pixel (previous)* and *Pixel (actual)*. Measure fills *actual*; at the end of Apply each
  image's measurement moves to *previous* and *actual* is cleared, so measuring again shows
  before and after side by side. *Load/Refresh* clears both. Above the table, *Peak (EV)*
  of both measurements sits in the same columns.
- **One window at a time** (`hdrpush.single_instance`): a second start brings the open
  window to the front, says why and stops. Two windows shared the Lightroom bridge and could
  drop each other's connection during an Apply. HDRpush Pro holds the same lock, so Community
  and Pro block each other too. Windows uses a named mutex, macOS a file lock.

### Changed

- **Layout** follows the work from top to bottom: connection, Load next to the image count,
  the photo table with the zones, the parameters (with HDR Limit last), then Measure,
  Apply and Export.
- **Names** of virtual copies read as in Lightroom: `File Name - Copy Name`.
- **Messages**: Measure and Apply end with the same summary, and an interrupted Measure
  now also shows a notice. Status reads `Peak +x,xx EV`, `Applied` or `Unchanged`.
- **CSV export** adds HDR, the develop values, Status, quantization and peak columns.
- **Peak** replaces "HDR Offset" in the zones panel and the CSV, because it applies to
  SDR images too.

## [1.0.0] - 2026-12-15

### Initial public release

- **Manual mode**: batch application of Whites, Highlights, Blacks and HDR Limit
  to the photos selected in Lightroom Classic.
- **18-Zone measurement**: HDR Offset (P99.9, in EV) and pixel distribution across
  18 tonal zones (10 SDR zones + 8 HDR zones).
- **CSV export**: measurement table for all selected photos, Excel-compatible.
- **Stop** button: interrupts a Measure or Apply batch after the current file.
- **Smart state**: connection and module monitoring (Bridge / Lightroom / Module)
  with automatic disabling of unavailable operations.
- **Quantization slider**: 1000-6000 px (default 2000 px) to trade speed for
  precision during measurement.
- **Standalone Windows executable**: no Python installation required.
- **Auto-install** of the Lightroom bridge plugin on first launch.
- **Community / Pro variants**: the Community edition is free and open-source (MIT).