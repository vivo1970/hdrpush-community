# HDRpush Community 1.0 license archive

Choose the platform matching your download. The [Windows](windows/) and
[macOS Universal 2](macos/) directories contain third-party notices extracted
from the [published release](https://github.com/vivo1970/hdrpush-community/releases/tag/v1.0)
and the supplemental texts listed below. Both platforms also use [Roboto](common/Roboto/LICENSE).

The Windows executable and Mac app were packaged separately. The lists differ
because their build environments and native libraries differ. An archived notice
does not by itself establish that the package is loaded at runtime.

## Provenance

The [Windows rebuild of 20 December](https://github.com/vivo1970/hdrpush-community/actions/runs/50690934693)
has SHA-256 `2970f035466af949f5f9257fdcb4ab00e8ec865db64dac219df2360f1572b790`.
Its embedded third-party texts are covered by this archive. The rebuild uses
[OpenSSL 3.5.10](https://github.com/openssl/openssl/blob/openssl-3.5.10/LICENSE.txt),
[Tcl 9.0.5](https://github.com/tcltk/tcl/blob/core-9-0-5/license.terms) and
[Tk 9.0.5](https://github.com/tcltk/tk/blob/core-9-0-5/license.terms), whose license
texts match the earlier versions byte for byte. It also uses zlib-ng.

The original Windows EXE has SHA-256 `1ab0c966cc39024fbe012b73053d930583da06ccbc450885c5bd94a0de2f9614`.
The original macOS ZIP has SHA-256 `eae7e9b0c1be4725b3785d8daa7253600a6085cecacae16f708098cacfde0170`.

Files under each platform come from its embedded `licenses/` directory, except
for the supplements below. The `metadata/` subdirectories preserve additional
wheel notices in their original hierarchy, including NumPy's nested licenses.
See [SHA256SUMS](SHA256SUMS) for file hashes. From this directory, run
`shasum -a 256 -c SHA256SUMS` on macOS or `sha256sum -c SHA256SUMS` on Linux.

## Supplemental upstream notices

The original Mac ZIP lacks a standalone CPython notice. Keep the corresponding
[CPython 3.12.10 license](macos/Python/LICENSE.txt) with that download.
The other supplements cover identified native libraries and fonts.

| Text | Upstream source |
| --- | --- |
| [common/Roboto/LICENSE](common/Roboto/LICENSE) | [googlefonts/roboto main](https://github.com/googlefonts/roboto/blob/main/LICENSE) |
| [macos/OpenSSL/LICENSE.txt](macos/OpenSSL/LICENSE.txt) | [openssl/openssl openssl-3.0.16](https://github.com/openssl/openssl/blob/openssl-3.0.16/LICENSE.txt) |
| [macos/Python/LICENSE.txt](macos/Python/LICENSE.txt) | [python/cpython v3.12.10](https://github.com/python/cpython/blob/v3.12.10/LICENSE) |
| [macos/tcl/license.terms](macos/tcl/license.terms) | [tcltk/tcl core-8-6-16](https://github.com/tcltk/tcl/blob/core-8-6-16/license.terms) |
| [macos/tk/license.terms](macos/tk/license.terms) | [tcltk/tk core-8-6-16](https://github.com/tcltk/tk/blob/core-8-6-16/license.terms) |
| [windows/OpenSSL/LICENSE.txt](windows/OpenSSL/LICENSE.txt) | [openssl/openssl openssl-3.5.7](https://github.com/openssl/openssl/blob/openssl-3.5.7/LICENSE.txt) |
| [windows/libffi/LICENSE](windows/libffi/LICENSE) | [libffi/libffi v3.4.4](https://github.com/libffi/libffi/blob/v3.4.4/LICENSE) |
| [windows/tcl/license.terms](windows/tcl/license.terms) | [tcltk/tcl core-9-0-4](https://github.com/tcltk/tcl/blob/core-9-0-4/license.terms) |
| [windows/tk/license.terms](windows/tk/license.terms) | [tcltk/tk core-9-0-4](https://github.com/tcltk/tk/blob/core-9-0-4/license.terms) |
| [windows/zlib-ng/LICENSE.md](windows/zlib-ng/LICENSE.md) | [zlib-ng 2.2.5](https://github.com/zlib-ng/zlib-ng/blob/2.2.5/LICENSE.md) |
| [windows/zlib/LICENSE](windows/zlib/LICENSE) | [madler/zlib v1.3.2](https://github.com/madler/zlib/blob/v1.3.2/LICENSE) |

## Package notices by platform

| Component | Windows | macOS |
| --- | --- | --- |
| aiohappyeyeballs | [Files](windows/aiohappyeyeballs/) | [Files](macos/aiohappyeyeballs/) |
| aiohttp | [Files](windows/aiohttp/) | [Files](macos/aiohttp/) |
| aiosignal | [Files](windows/aiosignal/) | [Files](macos/aiosignal/) |
| annotated-types | [Files](windows/annotated-types/) | - |
| anyio | [Files](windows/anyio/) | [Files](macos/anyio/) |
| ast_serialize | [Files](windows/ast_serialize/) | - |
| attrs | [Files](windows/attrs/) | [Files](macos/attrs/) |
| certifi | [Files](windows/certifi/) | [Files](macos/certifi/) |
| click | [Files](windows/click/) | [Files](macos/click/) |
| customtkinter | [Files](windows/customtkinter/) | [Files](macos/customtkinter/) |
| darkdetect | [Files](windows/darkdetect/) | [Files](macos/darkdetect/) |
| dnspython | [Files](windows/dnspython/) | - |
| email-validator | [Files](windows/email-validator/) | - |
| exceptiongroup | [Files](windows/exceptiongroup/) | - |
| frozenlist | [Files](windows/frozenlist/) | [Files](macos/frozenlist/) |
| h11 | [Files](windows/h11/) | [Files](macos/h11/) |
| httpcore | [Files](windows/httpcore/) | [Files](macos/httpcore/) |
| httpcore2 | [Files](windows/httpcore2/) | - |
| httpx | [Files](windows/httpx/) | [Files](macos/httpx/) |
| httpx2 | [Files](windows/httpx2/) | - |
| idna | [Files](windows/idna/) | [Files](macos/idna/) |
| libffi | [Files](windows/libffi/) | - |
| librt | [Files](windows/librt/) | - |
| lightroom-py | [Files](windows/lightroom-py/) | [Files](macos/lightroom-py/) |
| markdown-it-py | [Files](windows/markdown-it-py/) | [Files](macos/markdown-it-py/) |
| mdurl | [Files](windows/mdurl/) | [Files](macos/mdurl/) |
| metadata | [Files](windows/metadata/) | [Files](macos/metadata/) |
| multidict | [Files](windows/multidict/) | [Files](macos/multidict/) |
| mypy | [Files](windows/mypy/) | - |
| mypy_extensions | [Files](windows/mypy_extensions/) | - |
| numpy | [Files](windows/numpy/) | [Files](macos/numpy/) |
| OpenSSL | [Files](windows/OpenSSL/) | [Files](macos/OpenSSL/) |
| packaging | [Files](windows/packaging/) | [Files](macos/packaging/) |
| pillow | [Files](windows/pillow/) | [Files](macos/pillow/) |
| propcache | [Files](windows/propcache/) | [Files](macos/propcache/) |
| pydantic | [Files](windows/pydantic/) | - |
| pydantic_core | [Files](windows/pydantic_core/) | - |
| Pygments | [Files](windows/Pygments/) | [Files](macos/Pygments/) |
| pytest | [Files](windows/pytest/) | - |
| Python | [Files](windows/Python/) | [Files](macos/Python/) |
| python-dotenv | [Files](windows/python-dotenv/) | - |
| pywin32 | [Files](windows/pywin32/) | - |
| PyYAML | [Files](windows/PyYAML/) | - |
| rich | [Files](windows/rich/) | [Files](macos/rich/) |
| setuptools | [Files](windows/setuptools/) | - |
| tcl | [Files](windows/tcl/) | [Files](macos/tcl/) |
| tifffile | [Files](windows/tifffile/) | [Files](macos/tifffile/) |
| tk | [Files](windows/tk/) | [Files](macos/tk/) |
| truststore | [Files](windows/truststore/) | - |
| typing-inspection | [Files](windows/typing-inspection/) | - |
| typing_extensions | [Files](windows/typing_extensions/) | [Files](macos/typing_extensions/) |
| yarl | [Files](windows/yarl/) | [Files](macos/yarl/) |
| zlib | [Files](windows/zlib/) | - |
