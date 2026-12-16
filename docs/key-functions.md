# Key Functions

HDRpush Community is a free, open-source companion tool for Adobe Lightroom Classic.
It works only with the desktop "Classic" version of Adobe's photo development
software, not with Adobe Lightroom (cloud). It has been designed to bridge the gap
between your captured files and the world of High Dynamic Range. It works with all
file formats supported by Lightroom Classic, but gives its best with the highest
bit-depth files, such as lossless RAW and TIFF.

While Lightroom excels at editing, it lacks native tools for precise HDR analysis
and for batch application of tonal values - whether standard SDR values or extended
HDR values. HDRpush fills this gap with four core capabilities:

- **18-Zone Zonal Analysis**: Measure the true HDR headroom (in EV) of your images.
  HDRpush maps your image's luminance into an extended 18-Zone System (Ansel Adams'
  10 SDR zones* + Lightroom's 8 HDR zones), giving you a precise map of where your
  highlights and shadows fall. HDRpush can use all 8 EV of HDR space available in
  Lightroom.

- **Batch Measurement & CSV Export**: Select multiple RAW files in Lightroom and
  measure them automatically. Measurement is made on groups of pixels in the same
  Zone: the image is quantized to a scaled copy (up to 6 Mpx on the longer side)
  and percentages are counted to two decimal places. You can also export the data
  to an Excel-compatible CSV file, including the HDR Offset and the percentage of
  pixels in each of the 18 Zones.

- **One-Click Batch Application**: Apply your chosen values to Whites, Highlights,
  Blacks and HDR Limit across an entire selection of photos in one click. Use the
  built-in checkbox system to process only the images you want, saving time and
  ensuring consistency.

- **Smart Quantization**: To ensure lightning-fast measurements without clogging
  your CPU and drive, HDRpush exports temporary TIFFs at a user-defined reduced
  resolution (default: 2000 px) for analysis, keeping your original RAW files
  completely untouched.

---

\* Ansel Adams wrote of 11 Zones, of which 9 carry visible detail on paper:
Zone 0 is pure black and Zone X is pure paper white. Zone XI lies entirely outside
the paper's range. Within SDR, everything beyond the boundary between Zone X and
Zone XI is clipped and carries no detail. HDR splits Adams' Zone X into many HDR
Zones: SMPTE defined 8 EV of HDR (up to 10,000 nits), but on current displays only
about 5 EV can be reached, and only for a fraction of a second.