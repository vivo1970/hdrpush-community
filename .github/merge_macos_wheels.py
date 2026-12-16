"""Combine matching wheel libraries in an isolated CI venv before PyInstaller runs."""

import subprocess
import sys
import sysconfig
from importlib.metadata import distributions
from pathlib import Path
from tempfile import TemporaryDirectory


def merge() -> None:
    if sys.platform != "darwin" or sys.prefix == sys.base_prefix:
        raise SystemExit("Requires a disposable macOS venv")
    site = Path(sysconfig.get_path("platlib"))
    libs = {}
    packages = set()
    for dist in distributions(path=[str(site)]):
        for entry in dist.files or []:
            if entry.suffix not in {".so", ".dylib"}:
                continue
            path = site / entry
            if not path.resolve().is_relative_to(site.resolve()):
                raise ValueError(path)
            architectures = subprocess.check_output(["lipo", path, "-archs"], text=True).split()
            if "arm64" not in architectures:
                libs[entry] = path
                packages.add(f"{dist.name}=={dist.version}")

    if not packages:
        return
    with TemporaryDirectory() as tmp:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-deps", "--no-compile",
             "--only-binary=:all:", "--platform", "macosx_15_0_arm64",
             "--target", tmp, *sorted(packages)], check=True,
        )
        for entry, intel in libs.items():
            arm = Path(tmp) / entry
            if not arm.is_file():
                raise FileNotFoundError(f"No matching ARM library for {entry}")
            merged = intel.with_name(intel.name + ".merged")
            subprocess.run(["lipo", "-create", intel, arm, "-output", merged], check=True)
            subprocess.run(["lipo", merged, "-verify_arch", "arm64", "x86_64"], check=True)
            merged.replace(intel)
        print(f"Merged {len(libs)} libraries for Intel and Apple Silicon")


if __name__ == "__main__":
    merge()
