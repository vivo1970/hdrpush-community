# HDRpush Community privacy notice

HDRpush Community runs on your computer alongside Adobe Lightroom Classic. You do not need an HDRpush account. The application does not send photographs, catalog contents, measurements or diagnostic logs to the publisher for any operation. It includes no publisher analytics, advertising or automatic crash reporting.

This notice distinguishes what happens on your computer from what you choose to send when you ask for help. For privacy questions or requests, contact **Andrea Vivoda** at [info@andreavivoda.com](mailto:info@andreavivoda.com).

## What the application processes locally

| Operation | Information used | Purpose and retention |
|---|---|---|
| Connect | Bridge address, port, authentication token, session information, Lightroom and plug-in versions, active module | Establish and monitor a local connection. The bridge profile and plug-in preferences can persist after exit. |
| Load or refresh | Lightroom catalog photo IDs, filenames, virtual copy names when available, development settings | Display the loaded selection and identify the photos to process. The list and measurement cache are held in memory during the session. |
| Measure | A rendered image, which can include identifiable people, sensitive subjects and embedded metadata, and computed luminance statistics | Lightroom exports a temporary 32-bit TIFF. HDRpush calculates the HDR Offset and 18 zone percentages and attempts to remove the temporary folder after each measurement. |
| Apply | Photo IDs, existing settings, requested values, updated settings and operation results | Enable HDR editing and write Whites, Highlights, Blacks and HDR Limit to the catalog. Changes remain in Lightroom until changed or reverted. |
| Export CSV | Photo ID, filename, HDR Offset and percentages for 18 zones | Write a table to a location you select. It remains there until you remove it. |
| Troubleshooting | Timestamps, connection status, timing, operation counts and errors, potentially including photo IDs, paths, filenames or session details | Local diagnostics. HDRpush 1.0 does not automatically purge old logs. |

**Check the whole table before exporting.** In version 1.0, when connected, CSV export covers all loaded photos, including unchecked rows. It may measure photos that lack results at the chosen resolution. Offline export uses cached measurements. To exclude private filenames, load only the intended selection before exporting.

Measurement may temporarily set HDR Limit to 8.0 EV. HDRpush attempts to restore the previous limit after rendering. A crash or concurrent edit can prevent restoration. Lightroom can retain history or synchronize changes according to its own settings.

## Where the data goes

HDRpush communicates with the Lightroom plug-in through a local HTTP bridge. It happens all whithin your PC and nothing goes out of it. Its default address is `127.0.0.1` on TCP port `8765`. The bridge uses a shared token. Treat its configuration and diagnostic files as private. See [Security](SECURITY.md).

HDRpush does not control Lightroom synchronization, operating system backups, shared folders, antivirus products or any cloud storage location you select. Those services may copy data off the computer. Opening a website from Quick Help launches your browser and connects to the website you chose. Downloads and public issues on GitHub are subject to the [GitHub Privacy Statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement). Adobe describes its own processing in the [Adobe Privacy Policy](https://www.adobe.com/privacy/policy.html).

## Removing local data

Close HDRpush and Lightroom Classic before cleaning up. These are the default Windows locations.

- **Logs:** review and remove unneeded files under `%APPDATA%\HDRpush\logs\`. The plug-in can also write its own Lightroom logs.
- **Temporary renders:** if a crash left files behind, inspect `%TEMP%\hdrpush-measure-*` and remove only folders you have identified as leftover HDRpush measurements.
- **CSV files:** delete exports and any copies from the destinations you chose.
- **Plug-in and connection:** follow [the removal steps](SUPPORT.md#remove-hdrpush). The default bridge profile is `%USERPROFILE%\.lightroom\profiles\default\bridge.json`. Check for other applications using it before removing it. Plug-in preferences may also remain in Lightroom.
- **Catalog:** use Lightroom to revert development edits. Deleting the application does not undo them or remove backups.

The publisher cannot remotely retrieve or delete local files for you.

## When you contact support

Sending a report is optional. Email may disclose your address, name, message, technical details and attachments. A public GitHub issue may disclose your username and anything you post to anyone, including search engines. Use [the support checklist](SUPPORT.md) to minimize what you share. Do not send original photographs, catalogs or credentials.

For support correspondence handled by the publisher, the controller is Andrea Vivoda, reachable at the address above. The purposes are answering requests, investigating faults and protecting users. Where the GDPR applies, the legal basis is legitimate interests in supporting and securing the application, subject to your rights and interests. Providing your contact information is voluntary, but a reply requires a way to reach you.

The publisher and the email service provider may process private correspondence. Public reports are hosted by GitHub. The retention rule for private reports is to keep identifiable details only as long as needed to resolve and follow up on the issue, then delete or anonymize them unless needed for legal obligations or claims. Public issues can remain in project history. Removing a post may not remove copies made by others.

## Your choices and rights

Should you have submitted or shared personal data for reporting purposes, you may—depending on the applicable legislation—request access to, rectification, erasure, restriction, or portability of the personal data held by the publisher, object to processing based on legitimate interests and lodge a complaint with a competent data protection authority. Email [info@andreavivoda.com](mailto:info@andreavivoda.com) with enough information to locate the relevant correspondence. For GitHub account data, use GitHub's privacy controls. Do not include identity documents in an initial request.
