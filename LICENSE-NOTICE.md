# Third-party license notices

HDRpush Community is distributed under the [MIT License](LICENSE).
Third-party software retains its own terms. See the [full license archive](licenses/README.md)
for Windows and macOS package notices, nested dependencies, native libraries,
font licenses, provenance and checksums. The table below lists the main components.

| Component | License | Windows | macOS |
| --- | --- | --- | --- |
| customtkinter | MIT | [Text](licenses/windows/customtkinter/LICENSE) | [Text](licenses/macos/customtkinter/LICENSE) |
| tifffile | BSD-3-Clause | [Text](licenses/windows/tifffile/LICENSE) | [Text](licenses/macos/tifffile/LICENSE) |
| numpy | BSD-3-Clause and bundled notices | [Text](licenses/windows/numpy/LICENSE.txt) | [Text](licenses/macos/numpy/LICENSE.txt) |
| httpx | BSD-3-Clause | [Text](licenses/windows/httpx/LICENSE.md) | [Text](licenses/macos/httpx/LICENSE.md) |
| lightroom-py | MIT, copyright 2026 Henry Shen | [Text](licenses/windows/lightroom-py/LICENSE) | [Text](licenses/macos/lightroom-py/LICENSE) |
| pillow | HPND and bundled notices | [Text](licenses/windows/pillow/LICENSE) | [Text](licenses/macos/pillow/LICENSE) |
| Python | PSF and historical licenses | [Text](licenses/windows/Python/LICENSE.txt) | [Text](licenses/macos/Python/LICENSE.txt) |

## Adobe SDK

HDRpush Community uses the Adobe Lightroom Classic SDK indirectly, via the
`lightroom-py` bridge. Per Adobe's Developer Additional Terms:

- HDRpush is not a Developer Software endorsed by Adobe.
- Adobe reserves the right to require changes to HDRpush if it violates
  the SDK terms.
- No Adobe trademarks or logos are used in HDRpush's branding.
- The user must hold a valid, legally licensed copy of Adobe Lightroom Classic.

## Distribution notes

The original 1.0 Windows executable and macOS app contain notices under
`licenses/` at runtime. The [release](https://github.com/vivo1970/hdrpush-community/releases/tag/v1.0)
also provides a separate license ZIP, including the Python text missing from
the original Mac app. Keep the notices with redistributions. For new builds,
review the actual dependencies and retain their license and attribution files.
