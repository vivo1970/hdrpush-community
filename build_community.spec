# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from importlib.metadata import distribution, packages_distributions
from pathlib import Path
from runpy import run_path

from PyInstaller.utils.hooks import collect_data_files
root = Path(os.path.abspath(SPECPATH))
assets = root / "src" / "hdrpush" / "assets"

version = run_path(str(root / "src" / "hdrpush" / "version.py"))["COMMUNITY_VERSION"]
exe_name = f"HDRpush-Community-{version}"
mac = sys.platform == "darwin"
if mac:
    from PIL import Image

    icon = Path(workpath) / "HDRpush.icns"
    with Image.open(assets / "logo.png") as image:
        image.save(icon, format="ICNS")
else:
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
    )

    file_version = (*map(int, version.split(".")), 0, 0)
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=file_version, prodvers=file_version, fileType=1),
        kids=[
            StringFileInfo([StringTable("040904B0", [
                StringStruct("FileDescription", "HDRpush Community"),
                StringStruct("FileVersion", version),
                StringStruct("ProductName", "HDRpush Community"),
                StringStruct("ProductVersion", version),
                StringStruct("OriginalFilename", f"{exe_name}.exe"),
            ])]),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )

plugin_dir = "lightroom/data/lightroom-py-bridge.lrplugin"
plugin_source = distribution("lightroom-py").locate_file(plugin_dir)
if not (plugin_source / "Info.lua").is_file():
    raise SystemExit("Install lightroom-py in the build venv. The packaged plug-in is missing.")

a = Analysis(
    [str(root / "src" / "hdrpush" / "community.py")],
    pathex=[str(root / "src")],
    datas=[
        *collect_data_files("customtkinter"),
        (str(plugin_source), plugin_dir),
        (str(assets / "logo.png"), "hdrpush/assets"),
        (str(assets / "quick_help_footer.txt"), "hdrpush/assets"),
        (str(root / "LICENSE"), "licenses/HDRpush"),
        (str(root / "LICENSE-NOTICE.md"), "licenses/HDRpush"),
        (str(root / "DISCLAIMER.md"), "licenses/HDRpush"),
    ],
    excludes=["hdrpush_pro", "pytest", "PIL.AvifImagePlugin", "PIL._avif"],
)

# Keep the notices for the third-party packages that are actually bundled.
package_owners = packages_distributions()
included = {name.partition(".")[0] for name, *_ in a.pure}
owners = {owner for package in included for owner in package_owners.get(package, ())}
for owner in sorted(owners):
    dist = distribution(owner)
    for item in dist.files or ():
        if not item.parts[0].endswith(".dist-info"):
            continue
        if not (item.parts[1:2] == ("licenses",) or
                item.name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))):
            continue
        # Preserve subdirectories when different libraries use the same filename.
        parts = item.parts[2:] if item.parts[1:2] == ("licenses",) else item.parts[1:]
        source = dist.locate_file(item)
        if source.is_file():
            a.datas.append(("/".join(("licenses", owner, *parts)), str(source), "DATA"))

platform_dir = root / "licenses" / ("macos" if mac else "windows")
python_license = Path(sys.base_prefix) / "LICENSE.txt"
if not python_license.is_file():
    python_license = Path(os.__file__).parent / "LICENSE.txt"
if not python_license.is_file() and mac and sys.version_info[:3] == (3, 12, 10):
    python_license = platform_dir / "Python" / "LICENSE.txt"
if not python_license.is_file():
    raise SystemExit("Missing CPython LICENSE.txt for the build interpreter")
a.datas.append(("licenses/Python/LICENSE.txt", str(python_license), "DATA"))
for folder in [root / "licenses" / "common" / "Roboto", *(
    platform_dir / name for name in ("tcl", "tk", "OpenSSL")
)]:
    for source in folder.iterdir():
        a.datas.append((f"licenses/{folder.name}/{source.name}", str(source), "DATA"))
if not mac:
    a.datas.append(("licenses/zlib-ng/LICENSE.md", str(platform_dir / "zlib-ng/LICENSE.md"), "DATA"))
    for name in ("libffi", "zlib"):
        a.datas.append((f"licenses/{name}/LICENSE", str(platform_dir / name / "LICENSE"), "DATA"))

pyz = PYZ(a.pure)
if mac:
    app_name = "HDRpush Community"
    exe = EXE(
        pyz, a.scripts, [], exclude_binaries=True, name=app_name,
        target_arch=os.environ.get("HDRPUSH_ARCH"),
        console=False, upx=False,
    )
    coll = COLLECT(exe, a.binaries, a.datas, name=app_name, upx=False)
    app = BUNDLE(
        coll, name=f"{app_name}.app", icon=str(icon),
        bundle_identifier="com.andreavivoda.hdrpush.community",
        info_plist={"CFBundleShortVersionString": version, "CFBundleVersion": version},
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=exe_name,
        version=version_info,
        icon=os.path.abspath(assets / "logo.ico"),
        console=False,
        upx=False,
    )
