"""Check the license archive and the notices in a built Windows EXE or macOS app."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "licenses"


def check_archive() -> None:
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"License checksum mismatch: {name}")


def check_bundle(path: Path) -> None:
    files: dict[str, bytes] = {}
    if path.suffix == ".app":
        folder = path / "Contents" / "Resources" / "licenses"
        for item in folder.rglob("*"):
            if item.is_file():
                files[item.relative_to(folder).as_posix()] = item.read_bytes()
    else:
        from PyInstaller.archive.readers import CArchiveReader  # type: ignore[import-untyped]

        archive = CArchiveReader(str(path))
        for key in archive.toc:
            name = key.replace("\\", "/")
            if name.startswith("licenses/"):
                files[name.removeprefix("licenses/")] = archive.extract(key)

    required = {
        "HDRpush/LICENSE", "HDRpush/LICENSE-NOTICE.md", "Python/LICENSE.txt",
        "Roboto/LICENSE", "tcl/license.terms", "tk/license.terms", "OpenSSL/LICENSE.txt",
    }
    if path.suffix != ".app":
        required.update({"zlib/LICENSE", "zlib-ng/LICENSE.md", "libffi/LICENSE"})
    missing = sorted(name for name in required if not files.get(name, b"").strip())
    for owner in ("customtkinter", "tifffile", "numpy", "httpx", "lightroom-py", "pillow"):
        if not any(
            key.lower().startswith(owner + "/")
            and Path(key).name.upper().startswith(("LICENSE", "COPYING"))
            and data.strip()
            for key, data in files.items()
        ):
            missing.append(owner)
    if missing:
        raise SystemExit(f"Missing license notices: {', '.join(missing)}")
    print(f"Checked {len(files)} bundled notice files.")


if __name__ == "__main__":
    check_archive()
    if len(sys.argv) > 1:
        check_bundle(Path(sys.argv[1]))
