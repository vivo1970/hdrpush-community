# HDRpush Community compatibility

**Public Windows release v1.1 · Package version 1.1.0**

## Choosing a build

| Environment | Evidence and limitations |
|---|---|
| Windows 11, x64 | Target of the [public v1.1 download](https://github.com/vivo1970/hdrpush-community/releases/tag/v1.1). Only Windows 11 25H2 and 26H2 have been tested and are supported. The Windows development environment used Lightroom Classic 16.0.1. Not every Windows and Lightroom combination has been tested. |
| Lightroom Classic 15.x | Expected minimum feature set. Test the specific release before relying on it for production work. |
| Lightroom Classic 16.x | 16.0.1 is the Windows reference version. Other updates require confirmation. |
| Lightroom Classic 14.x or earlier | Outside the supported feature set. The workflow depends on the HDR Limit control introduced in 15.0. |
| macOS Intel | Experimental, separate from the public Windows release. The universal application passed an Intel runner startup and plug-in copy check without Lightroom. |
| macOS Apple Silicon | Experimental. The universal bundle contains ARM64 code. Native execution and communication with Lightroom on Apple Silicon remain unverified. |
| Lightroom cloud, mobile, web, Photoshop alone, Camera Raw alone | Unsupported. The application requires Lightroom Classic and its plug-in interface. |

Use an operating system and hardware configuration supported by your installed Lightroom Classic version. See [Adobe release notes](https://helpx.adobe.com/lightroom-classic/desktop/introduction-to-lightroom-classic/release-notes.html) and [Adobe system requirements](https://helpx.adobe.com/lightroom-classic/system-requirements.html). The minimum SDK number in a bridge manifest does not establish HDR feature compatibility.

## Operational requirements

- The Windows executable includes its Python runtime and the bridge plug-in. Users do not need a separate Python installation or a manual bridge command.
- Lightroom Classic must be running with the correct catalog open and **lightroom-py bridge** enabled. Use the **Library** module for Measure and Apply.
- Permit local loopback communication and writing to the user plug-in and temporary directories. The default bridge port is TCP 8765. Keep original images available and allow sufficient disk space for temporary renders.
- For measurement, use an image with HDR editing enabled and a readable HDR Limit. A source format Lightroom can import may still lack the development or export capability required by a particular operation.
- Apply enables HDR editing and writes all four adjustment values. Test on copies before processing production photographs.

## Interpreting measurements

HDRpush analyzes a temporary HDR Rec. 2020 TIFF rendered by Lightroom at the selected long-side limit, from 1000 to 6000 px in 500 px steps. The default is 2000 px. Smaller source images are not enlarged.

Peak is the base-2 logarithm of the 99.9th percentile of linear luminance relative to SDR reference white. It is not the brightest single pixel or a measurement of the monitor. The table covers 10 SDR zones and 8 HDR bands. Quantization, rendering and development settings can affect the result.

An HDR-capable display is recommended for visual evaluation. The numerical analysis operates on exported image data. If a result is unexpected, record the measurement resolution and follow [Support](../SUPPORT.md).
