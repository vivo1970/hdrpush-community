param(
    [string]$PythonExe = (Join-Path $PSScriptRoot '.venv\Scripts\python.exe')
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $PSScriptRoot).ProviderPath
$python = (Get-Command -Name $PythonExe -CommandType Application).Source
$timer = [System.Diagnostics.Stopwatch]::StartNew()
$previousPythonPath = $env:PYTHONPATH
$previousNoBytecode = $env:PYTHONDONTWRITEBYTECODE
$previousPyInstallerCache = $env:PYINSTALLER_CONFIG_DIR
Push-Location -LiteralPath $root
try {
    $source = Join-Path $root 'src'
    $env:PYTHONPATH = $source
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $work = Join-Path $root 'build\community'
    $stage = Join-Path $work 'dist'
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $work 'cache'
    & $python -B -c "import PyInstaller"
    if ($LASTEXITCODE -ne 0) { throw 'Install the build dependencies with python -m pip install .[build-exe].' }

    $version = & $python -B -c "from hdrpush.version import COMMUNITY_VERSION; print(COMMUNITY_VERSION)"
    if ($LASTEXITCODE -ne 0 -or -not $version) { throw 'Community version not found.' }
    $exeName = "HDRpush-Community-$version.exe"
    & $python -B -m PyInstaller --noconfirm --distpath $stage --workpath $work build_community.spec
    if ($LASTEXITCODE -ne 0) { throw 'Community build failed.' }

    $built = Join-Path $stage $exeName
    @'
from pathlib import Path
import sys
import types

from PyInstaller.archive.readers import CArchiveReader

archive = CArchiveReader(sys.argv[1])
modules = archive.open_embedded_archive("PYZ.pyz")
required = {
    "hdrpush.engine.measurement", "hdrpush.single_instance",
    "hdrpush.gui.community_manual", "hdrpush.engine.zonemeter",
    "hdrpush.bridge.server_worker", "numpy", "tifffile",
}
if not required <= modules.toc.keys():
    raise SystemExit(f"Missing Community modules: {sorted(required - modules.toc.keys())}")

source = Path("src")
allowed = {
    ".".join(path.relative_to(source).with_suffix("").parts).removesuffix(".__init__")
    for path in (source / "hdrpush").rglob("*.py")
}
embedded = {name for name in modules.toc if name == "hdrpush" or name.startswith("hdrpush.")}
if any(name.split(".")[0] == "hdrpush_pro" for name in modules.toc):
    raise SystemExit("Unexpected private package in Community")
if embedded - allowed:
    raise SystemExit(f"Unexpected HDRpush modules: {sorted(embedded - allowed)}")

forbidden = {
    "CalibrationCurves", "CALIBRATION_PATH", "calibration_curves.json",
    "create_virtual_copies", "import_photo", "misura_patch",
    "hdrpush.logger", "hdrpush.report", "history_tab", "_add_pro_tabs",
}

def verify_code(code: types.CodeType, origin: str) -> None:
    for marker in forbidden:
        if marker in code.co_names or any(
            marker in value for value in code.co_consts if isinstance(value, str)
        ):
            raise SystemExit(f"Forbidden symbol in {origin}: {marker}")
    for value in code.co_consts:
        if isinstance(value, types.CodeType):
            verify_code(value, origin)

for name in embedded:
    code = modules.extract(name)
    if isinstance(code, types.CodeType):
        verify_code(code, name)

data_paths = {name.replace("\\", "/") for name in archive.toc}
plugin = "lightroom/data/lightroom-py-bridge.lrplugin"
required_data = {
    "hdrpush/assets/logo.png", "licenses/HDRpush/LICENSE",
    "licenses/HDRpush/LICENSE-NOTICE.md",
    *(f"{plugin}/{name}" for name in ("Info.lua", "BridgeRunner.lua", "StartBridge.lua")),
}
if not required_data <= data_paths:
    raise SystemExit(f"Missing data files: {sorted(required_data - data_paths)}")
if "community" not in archive.toc:
    raise SystemExit("Missing Community entry point")
print("Verified Community modules, bytecode, assets and license notices.")
'@ | & $python -B - $built
    if ($LASTEXITCODE -ne 0) { throw 'Community archive verification failed.' }

    & $python -B scripts/verify_licenses.py $built
    if ($LASTEXITCODE -ne 0) { throw 'License verification failed.' }

    $release = Join-Path $root 'release'
    New-Item -ItemType Directory -Force -Path $release | Out-Null
    $exe = Join-Path $release $exeName
    Copy-Item -LiteralPath $built -Destination $exe -Force
    $timer.Stop()
    Write-Output ("{0} ({1:N0} bytes), build: {2:N2} seconds" -f $exe,
        (Get-Item -LiteralPath $exe).Length, $timer.Elapsed.TotalSeconds)
}
finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:PYTHONDONTWRITEBYTECODE = $previousNoBytecode
    $env:PYINSTALLER_CONFIG_DIR = $previousPyInstallerCache
    Pop-Location
}
