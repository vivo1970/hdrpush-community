# FAQ

**Can I obtain the same results on an image group using only Lightroom, without HDRpush?**

Yes, certainly. But you would have to work manually, one image at a time, adjusting
values as you look at each image. HDRpush shows you the measurements of all the
selected images, then you can select images according to the value table (for
example, grouping by different value ranges), modify values and apply with one click.

**How can I reach the same results without HDRpush?**

Without HDRpush Community, you would act manually:

- Activate HDR
- Set the HDR Limit headroom
- Set each slider value (Whites, Highlights, Blacks), looking only at the histogram

You would do this one image at a time, looking at the histogram (on the green
triangle), or for a batch of files using Lightroom's Auto Sync.

With HDRpush, instead, you can:

- Select the file or the batch of files in Lightroom Classic
- Measure the values of the images
- Set the sliders according to the measured values
- Apply the values in one click
- Optionally, verify the applied values by measuring again

**Does HDRpush work non-destructively on image files?**

Yes. HDRpush works through Lightroom Classic, and therefore acts non-destructively,
as Lightroom Classic always does (as usual, you can restore original values using
the Lightroom Develop module).

HDRpush only enables HDR and changes these 4 values:

- HDR Limit
- Highlights
- Whites
- Blacks

All other development values are left untouched by HDRpush.

**How can I preserve the development values already made in Lightroom Classic, if I use HDRpush?**

If you want to preserve the current values before applying HDRpush slider values, in
Lightroom use the Photo menu -> Create Virtual Copy on the images you want to work
on in HDRpush. It writes no new files to your drive; it simply adds a new set of
metadata inside Lightroom's catalog database, pointing to the exact same original
image file - resulting in 2 images in your catalog.

**What is the correct workflow?**

First, in Lightroom Classic, select images in the Library module; then open HDRpush
and act on them: measure, modify values, apply.

**Can HDRpush work on the already developed images in my Lightroom Classic library?**

Yes, certainly. HDRpush is designed for that. Since it works with the Adobe
Lightroom Classic SDK, it can:

- read the current values for each given image; Lightroom answers with the value
  at the current development stage;
- send values to be written by Lightroom, and they become the actual value for
  each given image, in the non-destructive way Lightroom works.

**Can HDRpush work on the already exported HDR images?**

Yes, but note that the best results are obtained starting from lossless image
files. Even though HDRpush works on all file types supported by Lightroom Classic
(for example, an 8-bit SDR JPG), it is better to work on the files from which you
exported (for example, the RAW files).

**Can I compress the DR of already HDR images, in order to display them on a reduced-DR monitor?**

Yes. HDRpush is very useful if you have many already developed HDR images that
look good on a given headroom display (for example, the monitor of your development
workstation). If you want to export images to be shown on a lower-DR-headroom
display, you can simply measure all the images, detect groups with homogeneous
peak range, and then apply new values with one click for each group.

**Can a firewall block HDRpush?**

Not a network firewall, but a firewall acting at a local level can block
communication. This is a very rare case, possible only if a local firewall has
very restrictive rules, or in an enterprise network where PC security is managed
by enterprise endpoint protection. If HDRpush cannot communicate with Lightroom
Classic, allow, in the firewall, communication for localhost address 127.0.0.1,
In/Out, TCP port 8765.

**How do I remove HDRpush?**

HDRpush is entirely in the EXE file, so you can simply delete the file.

The first time you run HDRpush, it automatically installs the auto-starting
communication plugin in Lightroom Classic. To remove it, simply delete the
`lightroom-py-bridge.lrplugin` folder from `%APPDATA%\Adobe\Lightroom\Modules\`.
Restarting Lightroom Classic resyncs the Plug-in Manager with the folders and
files on disk.