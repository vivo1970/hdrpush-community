# Changelog

All notable changes to HDRpush Community are documented in this file.

## [Unreleased]

### Added

- **Stop while connecting**: Stop is active while HDRpush waits for Lightroom Classic
  and ends the connection attempt within about a second
  (`BundledLightroomBridge.cancel_connection()`).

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