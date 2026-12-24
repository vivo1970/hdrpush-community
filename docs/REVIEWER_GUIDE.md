# Adobe review guide for HDRpush Community 1.1

**Windows 11 x64 (25H2 or 26H2) · English interface · Free, open source**

## What to review

HDRpush is a standalone companion application for Adobe Lightroom Classic. The Windows EXE contains the Python runtime, a local bridge server and the lightroom-py Lua plug-in. The HDRpush window opens outside Lightroom. Look for **lightroom-py bridge** in Lightroom's Plug-in Manager. There is no HDRpush CEP panel or UXP panel.

- [Windows release and checksum](https://github.com/vivo1970/hdrpush-community/releases/tag/v1.1) · [Direct EXE download](https://github.com/vivo1970/hdrpush-community/releases/download/v1.1/HDRpush-Community-1.1.exe)
- [Source at v1.1](https://github.com/vivo1970/hdrpush-community/tree/v1.1) · [Release notes](https://github.com/vivo1970/hdrpush-community/blob/v1.1/CHANGELOG.md)
- [Compatibility](COMPATIBILITY.md) · [Privacy](../PRIVACY.md) · [Security](../SECURITY.md) · [Terms](../TERMS.md)
- Review contact: [info@andreavivoda.com](mailto:info@andreavivoda.com)

No HDRpush login, purchase, trial code or remote service is required. Reviewers supply their own licensed Lightroom Classic installation. The experimental Mac build is outside this Windows review.

## Prepare a safe test

Use Lightroom Classic 16.0.1 if available. Use a disposable catalog with three different locally available test images, preferably RAW, with no confidential metadata. Avoid synchronized production catalogs. Enable HDR editing on the three test images. Set HDR Limit to 4.0 EV and record the original Whites, Highlights, Shadows and Blacks. Disable automatic synchronization of edits between photos. Do not switch catalogs or edit the test photos during a batch.

## Install and connect

1. Verify the download using [the checksum instructions](../SECURITY.md#verify-the-windows-download). For the installer ZIP, check the ZIP hash, extract it, run Setup as the current user and launch HDRpush Community from Start. Alternatively launch the portable EXE.
2. On a clean profile, check for `%APPDATA%\Adobe\Lightroom\Modules\lightroom-py-bridge.lrplugin\Info.lua`. A pre-existing bridge may skip the first-install notification.
3. Restart Lightroom Classic. In **File → Plug-in Manager**, select **lightroom-py bridge**, enable it if necessary and click **Done**.
4. Open **Library** and click **Connect to Lightroom Classic** if needed. Allow the initial connection attempt to complete. Confirm the bridge is running, Lightroom is connected and Module shows Library. The top-level HDRpush window contains manual controls and two tables.

## Functional checks

| Test | Action | Expected result |
|---|---|---|
| Selection | Select three photos in Library. In HDRpush click **Load/Refresh images selected in Lightroom**. Uncheck the second row and note its filename. Sort by filename. | Three rows load. The same photo remains unchecked after sorting. |
| Module guard | Switch Lightroom to Develop, wait for the next successful status update, then return to Library. | Measure and Apply become unavailable outside Library and available again on return. |
| Measurement | Choose 2000 px and click **Measure checked images**. Select each measured row. | Only checked rows are measured. Peak and 18 percentages appear. The percentages total 100.00%. Exact values depend on the files. Check that the original HDR Limit is restored in Lightroom. |
| Apply | In Library set Whites to 10, Highlights to 0, Shadows to 0, Blacks to -10 and HDR Limit to 2.3 EV. Click **Apply to checked images**. | Verify the two checked photos in Lightroom individually. All five values should match. The unchecked photo retains its previous settings. Return to Library. |
| CSV | After checking the edits, reload the selection and click **Export Table to CSV**. Save to a private test folder. | When connected, all loaded rows are eligible, including unchecked rows. The export can trigger measurements. Expect a UTF-8 BOM, semicolon delimiters, decimal commas, Photo ID, File, HDR, development values, status, quantization, Peak and 18 zone columns. |
| Stop | With all three rows checked, start Measure again. Press **Stop** while the first file is processing. | The current file finishes. Remaining files are skipped if the request arrived in time. The status shows the interruption. An interrupted Apply additionally displays a warning and keeps completed edits. |
| Help | Open **? Quick Help**. | Instructions, product information and a project link are visible. |

## If a check fails

Record the failing step, time, Lightroom version, three status indicators and exact message. Wait for any export to finish before restarting the bridge. See [Support](../SUPPORT.md) for redaction and reporting instructions. Do not send the catalog, photos or bridge token.

## Clean up

Close HDRpush. Remove test exports and the disposable catalog according to your normal procedures. Follow [Remove HDRpush](../SUPPORT.md#remove-hdrpush). Leave any pre-existing shared bridge intact. If the test used an existing catalog, verify its development settings before resuming work.
