# HDRpush interaction with Adobe Lightroom Classic

HDRpush Community is a free, independent, open-source application for Adobe
Lightroom Classic. It works only with the desktop "Classic" version of Adobe's
photo development software, not with Adobe Lightroom (cloud).

HDRpush Community uses the Adobe Lightroom Classic SDK, and can therefore act on
files only while Adobe Lightroom Classic is installed and open. HDRpush cannot
launch Lightroom for you.

Communication from HDRpush to Lightroom Classic runs through a plugin called
`lightroom-py-bridge`, installed in Lightroom, which exposes the Lightroom API
to a local Python server*, which is in turn called by HDRpush.

HDRpush is a Lightroom Classic companion. It therefore:

- operates non-destructively, measuring and acting on the file selected in
  Lightroom, whatever its development stage;
- operates on all file types supported by Lightroom Classic, both SDR and HDR -
  best results come from lossless high-bit-depth files, not only capture files
  (RAW, 16-bit TIFF: 16 bits is better than 12) but also files produced otherwise
  (32-bit TIFF);
- lets you keep working in Lightroom Classic's Library module without touching the
  files already checked in HDRpush until its automatic process or measurement
  finishes.

HDRpush operates entirely locally (*) and is perfectly suited for photographers
who want to understand the HDR data of their photos and apply manual adjustments
with surgical precision.

The first time you run HDRpush, it automatically installs the auto-starting
communication plugin in Lightroom Classic.

To remove the plugin, simply delete the `lightroom-py-bridge.lrplugin` folder from
`%APPDATA%\Adobe\Lightroom\Modules\`.

Restarting Lightroom Classic resyncs the Plug-in Manager with the folders and
files on disk.

---

\* Communication between HDRpush and the local Python server uses only the local
loopback address (127.0.0.1) and TCP on port 8765.