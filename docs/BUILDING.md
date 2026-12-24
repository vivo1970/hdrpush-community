# Building HDRpush Community

## Release 1.1

Check out v1.1. Run the Windows or macOS workflow from that tag. The Windows
workflow builds the portable EXE, compiles scripts/community.iss using Inno Setup 6,
checks a silent per-user install and uninstall and packages the installer with
offline instructions. Inspect the workflow artifacts before publishing.

## Historical instructions

**Public release v1.0 and subsequent macOS packaging**

Use a clean checkout of the public repository. All commands below run from the project directory unless stated otherwise. The private Pro project is unnecessary.

## Windows release source

Use Git, PowerShell and 64-bit Python 3.10 or later with Tcl/Tk. Choose a Python version supported by the resolved dependencies. The release environment used Python 3.14 and lightroom-py 0.6.1.

~~~powershell
git clone --branch v1.0 https://github.com/vivo1970/hdrpush-community.git
Set-Location hdrpush-community
git rev-parse HEAD
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[build-exe,dev]" "lightroom-py==0.6.1"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m ruff check --no-cache src
.\.venv\Scripts\python.exe -B -m mypy --strict src
~~~

The expected v1.0 commit is `051eb821f909bf37271a6ac0f0a03177a708e4b3`. If another supported Python is installed, adjust the launcher selector. The tag points to source code. It does not freeze all transitive dependency versions.

## Package and verify on Windows

Close any running copy of the destination EXE. The build replaces the release copy after package checks.

~~~powershell
.\build_community.ps1
Get-FileHash -Algorithm SHA256 .\release\HDRpush-Community-1.0.exe
~~~

The [build script](https://github.com/vivo1970/hdrpush-community/blob/v1.0/build_community.ps1) uses the project virtual environment and [PyInstaller specification](https://github.com/vivo1970/hdrpush-community/blob/v1.0/build_community.spec). It checks required modules, bundled plug-in resources and license notices before copying the executable to `release\`. The intermediate output is in `build\community\`.

A local rebuild can have a different hash from the released EXE. Record your own commit, Python version, dependency versions and checksum. Do not present a modified binary as the official release.

To launch from source, run `.\.venv\Scripts\python.exe -B -m hdrpush`. Launching from source or from the EXE can install or initialize the Lightroom plug-in. Use an isolated test profile and follow the [review guide](REVIEWER_GUIDE.md).

## Experimental macOS build

The original v1.0 tag predates macOS packaging. The [universal build workflow at commit 0808f21](https://github.com/vivo1970/hdrpush-community/blob/0808f21da205828a6a9743db0d58f913f951567a/.github/workflows/macos.yml) documents the separate test build. Do not run that workflow against the original Windows tag.

On a public fork with Actions enabled and the macOS workflow on its default branch, open **Actions → Build Community for macOS → Run workflow** and select **universal2**. The workflow uses a disposable virtual environment on an Intel Mac, prepares matching Intel and ARM libraries, builds the application, checks native binaries and starts the app without Lightroom. The merge helper modifies libraries in that environment. Keep it away from your everyday Python installation.

Download the workflow artifact and extract its outer archive. Preserve the inner application ZIP and extract it on macOS with Archive Utility or `ditto`. The expected app is `HDRpush Community.app`. A passing signature integrity check does not establish Apple Developer ID signing or notarization. Verify both architectures on real Macs with Lightroom before advertising support.

## License checks for 1.0

Use the current Community branch for the corrected packaging. The historical
`v1.0` tag reproduces the original sources and predates these checks.
Run `python scripts/verify_licenses.py` to validate the [notice archive](../licenses/README.md).
The Windows build script and macOS workflow also run this check with the path
to the final EXE or app. Missing required notices stop the build.

If you change Python, native libraries or dependencies, review the notices
and update corresponding upstream texts and checksums before redistribution.
The Mac fallback license is specific to CPython 3.12.10. Other interpreters
must supply their own license. Preserve nested notices in wheel metadata.

## Before distributing your build

Check that the license and third-party notices travel with the package. Verify installation, connection, Measure, restoration of HDR Limit, Apply, CSV and Stop using a disposable catalog. Keep build directories, private credentials, personal photographs and diagnostic logs out of public source archives.
