# Third-party license notices

HDRpush Community depends on the following open-source components. Full
license texts should be included in distribution builds (folder `licenses/`).

| Component     | License      | Copyright                                    |
|---------------|--------------|----------------------------------------------|
| customtkinter | MIT          | (c) Tom Schimansky                           |
| tifffile      | BSD-3-Clause | (c) Christoph Gohlke                         |
| numpy         | BSD-3-Clause | (c) NumPy Developers                         |
| watchdog      | Apache-2.0   | (c) Mickael Schoentgen, Yesudeep Mangalapilly|
| lightroom-py  | MIT          | (c) Henry Shen                               |
| Pillow        | HPND         | (c) Secret Labs AB, Fredrik Lundh            |
| Python        | PSF License  | (c) Python Software Foundation               |

## Adobe SDK

HDRpush Community uses the Adobe Lightroom Classic SDK indirectly, via the
`lightroom-py` bridge. Per Adobe's Developer Additional Terms:

- HDRpush is not a Developer Software endorsed by Adobe.
- Adobe reserves the right to require changes to HDRpush if it violates
  the SDK terms.
- No Adobe trademarks or logos are used in HDRpush's branding.
- The user must hold a valid, legally licensed copy of Adobe Lightroom Classic.

## Distribution notes

When packaging HDRpush Community for distribution:

1. Include the full text of each license in `licenses/`.
2. Do not use Adobe branding in marketing materials without explicit approval.
3. Prefer the MIT-licensed `lightroom-py` over any AGPL-licensed fork.
