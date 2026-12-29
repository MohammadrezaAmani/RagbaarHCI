from __future__ import annotations

import argparse
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def package_portable(source: Path, archive_path: Path) -> None:
    source = source.resolve()
    archive_path = archive_path.resolve()
    if not source.is_dir():
        raise FileNotFoundError(f"Portable build directory does not exist: {source}")
    required_files = (
        "RagbaarHCI.exe",
        "_internal/PySide6/plugins/platforms/qwindows.dll",
        "_internal/ragbaarhci/assets/music/pop909.onnx",
        "_internal/ragbaarhci/assets/audio/FreePats-Upright-Piano-KW.sf2",
        "_internal/ragbaarhci/assets/audio/TimGM6mb.sf2",
    )
    missing_files = [relative for relative in required_files if not (source / relative).is_file()]
    if missing_files:
        raise FileNotFoundError(
            f"Portable build is missing required files: {', '.join(missing_files)}"
        )
    if archive_path.is_relative_to(source):
        raise ValueError("The Portable archive must be outside the build directory")
    if archive_path.exists():
        raise FileExistsError(f"Portable archive already exists: {archive_path}")

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive_path, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for file_path in sorted(path for path in source.rglob("*") if path.is_file()):
            relative_path = Path(source.name, file_path.relative_to(source)).as_posix()
            info = ZipInfo(relative_path, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.create_system = 0
            with file_path.open("rb") as source_file, archive.open(
                info, "w",
            ) as archive_file:
                shutil.copyfileobj(source_file, archive_file)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a deterministic Portable ZIP.")
    parser.add_argument("source", type=Path, help="PyInstaller COLLECT output directory")
    parser.add_argument("archive", type=Path, help="Output ZIP path")
    args = parser.parse_args()
    package_portable(args.source, args.archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
