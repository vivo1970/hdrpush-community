# HDRpush Community support

**Version 1.0 · Windows**

| What you need | Where to go |
|---|---|
| Installation or first connection | [Installation guide](https://github.com/vivo1970/hdrpush-community/blob/v1.0/docs/installation.md) |
| Usage questions | [Daily workflow](https://github.com/vivo1970/hdrpush-community/blob/v1.0/docs/daily-workflow.md) and [FAQ](https://github.com/vivo1970/hdrpush-community/blob/v1.0/docs/faq.md) |
| Known problems and feature requests | [Search public GitHub Issues](https://github.com/vivo1970/hdrpush-community/issues) |
| Reproducible, non-sensitive bug | [Open a new issue](https://github.com/vivo1970/hdrpush-community/issues/new) |
| Private assistance or privacy request | [info@andreavivoda.com](mailto:info@andreavivoda.com) |
| Suspected vulnerability or exposed data | [Report privately](SECURITY.md#report-a-security-concern) |

Public issues are visible to everyone. Use email if you prefer not to create a GitHub account or if a report contains private information. Never send passwords, tokens or the bridge configuration, even by email.

## Before reporting a problem

1. Check [Compatibility](docs/COMPATIBILITY.md) and confirm that Lightroom **Classic** is running with the correct catalog open.
2. In **File → Plug-in Manager**, verify that **lightroom-py bridge** is enabled. After first installation, restart Lightroom Classic.
3. Switch to **Library**. Wait for the connection attempt to finish. Record the Bridge, Lightroom and Module indicators and the exact message.
4. If disconnected, click **Connect to Lightroom Classic**. If the bridge is unresponsive and no batch is running, try **Restart bridge to Lightroom Classic** once. Do not disable your firewall or open a public port.
5. For a measurement problem, try a single locally available, HDR-enabled test photo at 2000 px. For an Apply problem, use an expendable copy. If edits look wrong, stop the batch and inspect Lightroom before trying again.

## What to include

Search existing issues first. If the same problem is already reported, add any new reproduction details there. Otherwise, use a short title such as “Measure fails on the second checked TIFF”. Copy the following template into an issue or email. Leave out irrelevant fields.

~~~text
HDRpush version and source (release EXE or source commit)
Windows version/build and CPU architecture
Lightroom Classic full version and bridge plug-in version
Time of incident and time zone
Bridge / Lightroom / Module indicators
Steps to reproduce, starting from launch
Expected result
Actual result and exact error text, with private details removed
Frequency and last known working version
File format, approximate megapixels, HDR editing on/off
Number loaded / checked / completed / failed
Measurement long side in pixels
Whites / Highlights / Blacks / HDR Limit before and after, if relevant
What you have already tried
~~~

For layout issues, add display resolution and Windows scaling. For experimental Mac builds, include macOS version, Intel or Apple Silicon, and the build identifier. Do not paste the entire Lightroom System Info report.

## Finding and sharing diagnostics

On Windows, enter `%APPDATA%\HDRpush\logs` in File Explorer. Open the file named `hdrpush_YYYY-MM-DD.log` for the session start date. If a session crossed midnight, also check the preceding date. If no log exists, report that fact.

Share only a short excerpt around the failure. Remove names, usernames, folder paths, filenames, photo IDs, client information, tokens, session IDs and private URLs. Crop screenshots to the relevant controls. Avoid full logs, RAW files, catalogs and unedited CSVs. A security report belongs in private email.

## Remove HDRpush

Close HDRpush and Lightroom Classic. Delete the standalone EXE. If no other tool uses the bridge, remove only `lightroom-py-bridge.lrplugin` from `%APPDATA%\Adobe\Lightroom\Modules\`, then reopen Lightroom. If the bridge was already installed for another tool, consult that tool's instructions before changing it.

See [Privacy](PRIVACY.md#removing-local-data) for logs, temporary files, exported CSVs and shared connection data. Removing the software does not reverse catalog edits.
