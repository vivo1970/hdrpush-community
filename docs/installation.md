# Installation Guide

## Windows 11 (x64)

Only Windows 11 25H2 and 26H2 have been tested and are supported.

1. Download the installer ZIP from the [1.1 release](https://github.com/vivo1970/hdrpush-community/releases/tag/v1.1).
   Compare the SHA-256 with the release checksum and extract all files.
   Close HDRpush before installing. The installer and app are unsigned.
2. Run HDRpush-Community-1.1-Setup.exe as the current user. Open HDRpush Community
   from the Start menu. Alternatively, download and run the portable EXE directly.
3. **Automatic Setup**: HDRpush will automatically install the required Lightroom
   bridge plugin (if not already installed) and start its background server (no Python installation is
   required).

## Activate the plugin in Lightroom Classic (one time only)

1. Close and reopen Adobe Lightroom Classic (so Lightroom sees the newly installed
   plugin).
2. Go to the top menu: **File -> Plug-in Manager**.
3. In the list, select **lightroom-py bridge**.
4. Click **Enable** and then **Done**.

The plugin will now start automatically at every Lightroom Classic launch.

## Verify the installation

Open HDRpush: it should connect within a few seconds.
<img width="1021" height="180" alt="hdrpush_screenshot_1_start" src="https://github.com/user-attachments/assets/45c0d587-cf7e-4dec-a727-bfbf216771f8" />


If it does not, click **Connect to Lightroom Classic**. The status indicator should turn green.
If it fails, click **Restart bridge to Lightroom Classic**.
<img width="1021" height="150" alt="hdrpush_screenshot_2_connected" src="https://github.com/user-attachments/assets/4be465a5-ef38-4ef1-b142-059d3733685d" />


If the plugin does not start automatically, you can start it manually in Lightroom from
**Library -> Plug-in Extras -> lightroom-py: Start bridge**.

## Firewall

If HDRpush does not communicate with Lightroom Classic, verify your firewall.
Most firewalls do not block communication on the loopback address (127.0.0.1),
but some do. In that case, HDRpush can work correctly if firewall rules are
configured to allow communication for localhost address **127.0.0.1, In/Out,
TCP port 8765**.


## HDRpush communication with Ligtroom Classic

HDRpush uses the lightroom-py bridge plug-in, which is a third-party, MIT-licensed component,
that could be used also by other Lightroom Classic plugin or extensions.
Every time you run HDRpush, it detects if this plugin is not already installed,
and in case it install automatically. That's why the first run starts slower.

## How to remove HDRpush

It is better not to remove the communication lightroom-py bridge plug-in: it can be used by other plugins.

But if you are sure it not used by other plugins or parts in your Lightroom Classic, 
simply you have to delete the lightroom-py-bridge.lrplugin folder from %APPDATA%\Adobe\Lightroom\Modules\.

Restarting Lightroom Classic resyncs the Plug-in Manager with the folders and files on disk.

Uninstall HDRpush Community from Windows Settings > Apps. The uninstaller leaves
the shared Lightroom bridge and user preferences in place. If using the portable
version, close it and delete the downloaded EXE.
