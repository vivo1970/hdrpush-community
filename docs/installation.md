# Installation Guide

1. **Download**: Download the `HDRpush-Community-1.0.exe` file from the official
   GitHub Releases page.
2. **Run**: Double-click the executable. Note: because this is a release freely
   compiled from open-source software, Microsoft Windows SmartScreen may show a
   warning. Click "More info" and "Run anyway".
3. **Automatic Setup**: HDRpush will automatically install the required Lightroom
   bridge plugin and start its background server (no Python installation is
   required).

## Activate the plugin in Lightroom Classic (one time only)

1. Close and reopen Adobe Lightroom Classic (so Lightroom sees the newly installed
   plugin).
2. Go to the top menu: **File -> Plug-in Manager**.
3. In the list, select **lightroom-py bridge**.
4. Click **Enable** and then **Done**.

The plugin will now start automatically at every Lightroom Classic launch.

## Verify the installation

Open HDRpush: it should connect within a few seconds. If it does not, click
**Connect to Lightroom Classic**. The status indicator should turn green. If it
fails, click **Restart bridge to Lightroom Classic**.

If the plugin does not start automatically, you can start it manually from
**Library -> Plug-in Extras -> lightroom-py: Start bridge**.

## Firewall

If HDRpush does not communicate with Lightroom Classic, verify your firewall.
Most firewalls do not block communication on the loopback address (127.0.0.1),
but some do. In that case, HDRpush can work correctly if firewall rules are
configured to allow communication for localhost address **127.0.0.1, In/Out,
TCP port 8765**.