# HDRpush Community

**HDR-aware batch analysis and semi-automated tone control for Adobe Lightroom Classic.**

HDRpush Community is a free, open-source application that brings precise HDR
tonal analysis and batch tone control to Adobe Lightroom Classic. Using an extended
18-Zone System, it lets photographers:

- measure the rendered peak (99.9th percentile, in EV);
- map pixel distribution across 18 tonal zones (10 SDR zones + 8 HDR zones);
- apply manual development values (Whites, Highlights, Shadows, Blacks, HDR Limit) to multiple
  images at once;
- export measurement data to an Excel-compatible CSV.

All while maintaining Lightroom's non-destructive workflow, on all the file formats
managed by Adobe Lightroom Classic.

Communication from HDRpush to Lightroom Classic runs through a plugin for Lightroom Classic.
The entire process uses only the local loopback address, ensuring that no data 
is transmitted outside the PC on which both Lightroom and HDRpush are running.

<img width="960" height="746" alt="HDRpush_workflow_demo" src="https://github.com/user-attachments/assets/ea03a3e9-75f0-4b13-8a03-0a3c435fc440" />

## Download HDRpush Community 1.1

| Platform | Download | Status |
| --- | --- | --- |
| Windows 11 x64 (25H2 or 26H2) | [Installer ZIP](https://github.com/vivo1970/hdrpush-community/releases/download/v1.1/HDRpush-Community-1.1-Windows-Setup.zip) or [portable EXE](https://github.com/vivo1970/hdrpush-community/releases/download/v1.1/HDRpush-Community-1.1.exe) | Stable |
| macOS Intel and Apple Silicon | [macOS Universal 2 ZIP](https://github.com/vivo1970/hdrpush-community/releases/download/v1.1/HDRpush-Community-1.1-macOS-universal2.zip) | Experimental |

Windows 11 25H2 and 26H2 are the only tested and supported Windows versions.

All packages include Python and the Lightroom Classic bridge. Check the SHA-256
checksum for your download in the [release notes](https://github.com/vivo1970/hdrpush-community/releases/tag/v1.1).

**Windows.** Extract the installer ZIP and run `HDRpush-Community-1.1-Setup.exe`. Alternatively run `HDRpush-Community-1.1.exe` and follow the [installation guide](docs/installation.md).
Windows SmartScreen may display a warning because the executable is unsigned.

**macOS.** Extract the ZIP on your Mac, move `HDRpush Community.app` to Applications
and open it. macOS may block the app because it lacks Apple Developer ID signing
and notarization. Native Apple Silicon startup and Lightroom Classic integration on macOS still need
testing. Please [report your results](SUPPORT.md) with your Mac model, chip,
macOS version and Lightroom Classic version.

## Requirements

- Windows 11 x64 (25H2 or 26H2) or macOS on Intel or Apple Silicon (experimental)
- Adobe Lightroom Classic (desktop "Classic" version — not Adobe Lightroom cloud)
- An HDR-capable monitor is recommended for HDR editing, but HDRpush measurements
  work on any display

## Quick start

1. Open HDRpush Community. On first launch it automatically installs the
   Lightroom bridge plugin.
2. Close and reopen Adobe Lightroom Classic, go to `File -> Plug-in Manager`,
   select `lightroom-py bridge`, click **Enable** and **Done** (one time only).
3. In Lightroom Classic's **Library** module, select the photos you want to analyze
   or adjust.
4. In HDRpush, click **Load/Refresh images selected in Lightroom**.
5. Use **Measure checked images** to analyze, and
   **Apply to checked images** to apply your values.

<img width="770" height="599" alt="hdrpush_screenshot" src="https://github.com/user-attachments/assets/74ed6498-b0f5-43e4-a9d3-e8bcbf2952d5" />

## Documentation, support and legal information

- [Installation Guide](docs/installation.md)
- [Daily Workflow](docs/daily-workflow.md)
- [Key Functions](docs/key-functions.md)
- [Principles and the 18-Zone System](docs/description.md)
- [Interaction with Adobe Lightroom Classic](docs/interaction.md)
- [FAQ](docs/faq.md)
- [Compatibility](docs/COMPATIBILITY.md)
- [Building from Source](docs/BUILDING.md)
- [Adobe Reviewer Guide](docs/REVIEWER_GUIDE.md)

### Support and policies

- [Support and Troubleshooting](SUPPORT.md)
- [Report a Bug](https://github.com/vivo1970/hdrpush-community/issues/new)
- [Security and Vulnerability Reporting](SECURITY.md)
- [Privacy Policy](PRIVACY.md)
- [Terms of Use](TERMS.md)

## Development and acknowledgements

HDRpush Community was conceived, designed and directed by Andrea Vivoda.
The software was developed with the assistance of artificial intelligence tools, including:
OpenAI Codex — software development, architecture, debugging, testing and distribution.
Anthropic Claude — software development, feature implementation and code analysis.
Project direction, design decisions, functional validation and release approval remain under the responsibility of Andrea Vivoda.

## License

MIT. See [LICENSE](LICENSE), [third-party notices](LICENSE-NOTICE.md) and the
[full license texts](licenses/README.md) for Windows and macOS.
[Download the 1.1 license ZIP](https://github.com/vivo1970/hdrpush-community/releases/download/v1.1/HDRpush-Community-1.1-licenses.zip).

## Legal notice

Free code signing provided by 
[SignPath.io](https://signpath.io/), 
certificate by SignPath Foundation.

HDRpush Community is an independent open-source project. It is **not affiliated with,
endorsed by, or sponsored by Adobe**. "Adobe", "Lightroom", and "Lightroom Classic"
are trademarks of Adobe Inc. To use HDRpush Community, you must have a valid,
legally licensed copy of Adobe Lightroom Classic installed on your computer.

See [DISCLAIMER.md](DISCLAIMER.md) for details.
