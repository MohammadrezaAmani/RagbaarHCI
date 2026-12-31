#!/usr/bin/env python3
"""Create a deterministic Portable archive from a PyInstaller build.

Validates the per-platform file manifest, then writes a reproducible ZIP
(fixed timestamps, sorted entries) of the portable directory. On Linux a
``--format tar.gz`` option is available as well.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tarfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

REQUIRED_FILES = {
    "windows": (
        "RagbaarHCI.exe",
        "_internal/PySide6/plugins/platforms/qwindows.dll",
        "_internal/audio/build-msvc/Release/RagbaarAudioBridge.dll",
        "_internal/ragbaarhci/assets/music/pop909.onnx",
        "_internal/ragbaarhci/assets/audio/FreePats-Upright-Piano-KW.sf2",
        "_internal/ragbaarhci/assets/audio/TimGM6mb.sf2",
    ),
    "linux": (
        "RagbaarHCI",
        "_internal/PySide6/Qt/plugins/platforms/libqxcb.so",
        "_internal/audio/build-linux/libRagbaarAudioBridge.so",
        "_internal/ragbaarhci/assets/music/pop909.onnx",
        "_internal/ragbaarhci/assets/audio/FreePats-Upright-Piano-KW.sf2",
        "_internal/ragbaarhci/assets/audio/TimGM6mb.sf2",
    ),
    "macos": (
        "RagbaarHCI.app/Contents/MacOS/RagbaarHCI",
        "RagbaarHCI.app/Contents/Frameworks/audio/build-macos/libRagbaarAudioBridge.dylib",
        "RagbaarHCI.app/Contents/Frameworks/ragbaarhci/assets/music/pop909.onnx",
        "RagbaarHCI.app/Contents/Frameworks/ragbaarhci/assets/audio/FreePats-Upright-Piano-KW.sf2",
        "RagbaarHCI.app/Contents/Frameworks/ragbaarhci/assets/audio/TimGM6mb.sf2",
    ),
}


def detect_platform() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def package_portable(
    source: Path,
    archive_path: Path,
    archive_format: str = "zip",
) -> None:
    source = source.resolve()
    archive_path = archive_path.resolve()
    if not source.is_dir():
        raise FileNotFoundError(f"Portable build directory does not exist: {source}")

    target_platform = detect_platform()
    required_files = REQUIRED_FILES[target_platform]
    missing_files = [
        relative for relative in required_files if not (source / relative).is_file()
    ]
    if missing_files:
        raise FileNotFoundError(
            "Portable build is missing required files: "
            + ", ".join(missing_files)
        )
    if archive_path.is_relative_to(source):
        raise ValueError("The Portable archive must be outside the build directory")
    if archive_path.exists():
        raise FileExistsError(f"Portable archive already exists: {archive_path}")

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    if archive_format == "tar.gz":
        with tarfile.open(archive_path, "w:gz", compresslevel=9, format=tarfile.GNU_FORMAT) as archive:
            for file_path in sorted(path for path in source.rglob("*") if path.is_file()):
                relative_path = Path(source.name, file_path.relative_to(source)).as_posix()
                info = archive.gettarinfo(str(file_path), arcname=relative_path)
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mtime = 315532800  # 1980-01-01, matching the ZIP timestamps
                with file_path.open("rb") as payload:
                    archive.addfile(info, payload)
    else:
        with ZipFile(archive_path, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            for file_path in sorted(path for path in source.rglob("*") if path.is_file()):
                relative_path = Path(source.name, file_path.relative_to(source)).as_posix()
                info = ZipInfo(relative_path, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                info.create_system = 0
                if sys.platform != "win32" and file_path.name == "RagbaarHCI":
                    info.create_system = 3  # Tell ZIP extractors to read Unix permissions.
                    info.external_attr = 0o100755 << 16
                with file_path.open("rb") as source_file, archive.open(
                    info, "w",
                ) as archive_file:
                    shutil.copyfileobj(source_file, archive_file)
    print(f"Packaged {source} -> {archive_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="PyInstaller output directory")
    parser.add_argument("archive", type=Path, help="Output archive path")
    parser.add_argument(
        "--format", choices=("zip", "tar.gz"), default="zip",
        help="Archive format (default: zip)",
    )
    args = parser.parse_args()
    package_portable(args.source, args.archive, args.format)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
