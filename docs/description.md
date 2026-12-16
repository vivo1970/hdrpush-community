# Principles and the 18-Zone System

## From Ansel Adams' 10 Zones (SDR) to 18 Zones with HDR

From Ansel Adams' Zone System we learned where details should be placed: he defined
10 zones* in which we can see information, and these can be traced back to the SDR
domain.

The technological evolution of sensors and development software allows us, by
shooting without overexposing the highlights, to recover a great deal of detail
from the darkest zones.

The technological evolution of displays allows us to show detail in zones where
film could never reach, adding brighter zones - the HDR domain.

Adobe has even begun to account for future displays, allowing work across 8 HDR
zones: far more than most displays currently on the market can show, and beyond
the color depth permitted by almost all image files in common use.

## The distribution of information across the zones of the image

The distribution of information (pixels) across the different zones is relevant
from a **mathematical** point of view - especially in the extreme zones where we
want detail to be visible (this is why we use histograms and other mathematical
representations of pixels).

From an **aesthetic** point of view, what matters is the photographer's empirical
work: manipulating the image values in development software while watching the
result on the image itself.

The two points of view - mathematical and aesthetic-empirical - are complementary,
and they coexist in the digital development workflow.

**HDRpush**, which also works in SDR mode, supports the mathematical side: it shows,
numerically and across many images at once, how many pixels of each image fall in
each Zone. This reveals how many zones are empty, so that - by acting on the
development values - information (pixels) can be moved into those zones too: the
expansion of dynamic range.

## Why knowing the empty zones matters in HDR

Expanding dynamic range is a goal photographers pursue for many images, first in
traditional chemical photography and then in digital photography - even while
staying entirely within SDR representation (not everyone has a good HDR display
and player, and not every development tool handles HDR).

Identifying the **boundary zone** where an image still holds information tells us
whether there is room to expand dynamic range, and how large that room is: all the
information-free space that our display system can show (for SDR, the limit set by
ITU-R BT.2408 is 203 nits).

If we move to HDR image representation (whose 10,000-nit limit is defined by
SMPTE ST 2084), knowing which zones are empty becomes even more useful - within the
limit allowed by the display we are using. That way we know how much we can raise
brightness while staying within that limit: from a good SDR image to a stunning
HDR image.

The usual procedure is to raise brightness in the brightest zones - or, better,
first in the whites (at least according to the naming of development parameters
used by Adobe; other vendors use different names and properties).

HDRpush makes it quick to measure which zones are empty of pixels, so that such
adjustments can be applied to those images.

## Why knowing the boundary zones where many pixels pile up matters in HDR

Quickly knowing - without even looking at the image - how many pixels sit in a
clipping zone (for example, because they are too dark, or because my display is
not bright enough to represent them properly) can make digital development much
faster: for instance, it lets us evaluate how far to change development values
to move information (pixels) back into the interior zones.

---

\* Ansel Adams defined 11 Zones on paper (0-X). Of these, only 9 carry visible
detail: Zone 0 is pure black and Zone X is pure paper white (the brightest tone
paper can hold). This range is what we call **Standard Dynamic Range (SDR)**,
typically stored in 8-bit files. As technology evolved, it became possible to use
more bits per channel and to display higher brightness on screen. Different
standards have since fixed the boundary between SDR and HDR: SDR top reference
white is **100 nits** (ITU-R BT.709; display rendering per BT.1886), while HDR base
reference white is **203 nits** (ITU-R BT.2408), with **SMPTE ST 2084 (PQ)**
extending up to **10,000 nits**. In this light, HDR can be seen as starting by
splitting Adams' Zone X into a series of HDR Zones: in Lightroom and in HDRpush
too, that space is divided into up to **8 HDR steps of 1 EV each**.

**Note**: Ansel Adams' system has 11 Zones (0-X) - Zone X coincides with the
SDR/HDR boundary at HDR 0 EV; Lightroom and HDRpush use 10 SDR Zones (0-IX) plus
8 HDR Zones (HDR 1-8) = 18 Zones in total.