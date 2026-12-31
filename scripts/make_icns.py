#!/usr/bin/env python3
"""Generate a macOS .icns icon from the bundled Ragbaar logo PNG.

Uses PySide6 QImage so no extra imaging dependency is needed. The output is a
modern single-member ICNS container with 1024/512/256/128/64/32/16 px PNG
payloads.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

from PySide6.QtGui import QImage


def build_icns(source: Path, destination: Path) -> None:
    base = QImage(str(source))
    if base.isNull():
        raise SystemExit(f"Could not read source image: {source}")

    # OSType -> pixel size mapping for PNG-compressed ICNS members.
    members = (
        (b"ic10", 1024),
        (b"ic09", 512),
        (b"ic08", 256),
        (b"ic07", 128),
        (b"icp6", 64),
        (b"icp5", 32),
        (b"icp4", 16),
    )

    chunks: list[bytes] = []
    for ostype, size in members:
        image = base.scaled(
            size, size,
            aspectMode=QImage.AspectRatioMode.IgnoreAspectRatio,
            transformationMode=QImage.TransformationMode.SmoothTransformation,
        )
        if image.format() != QImage.Format.Format_RGBA8888:
            image = image.convertToFormat(QImage.Format.Format_RGBA8888)
        png_path = destination.with_suffix(f".{ostype.decode()}.png")
        if not image.save(str(png_path), "PNG"):
            raise SystemExit(f"Failed to encode {ostype.decode()} PNG chunk")
        png_bytes = png_path.read_bytes()
        png_path.unlink()
        chunks.append(ostype + struct.pack(">I", len(png_bytes) + 8) + png_bytes)

    body = b"".join(chunks)
    destination.write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + body)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", nargs="?", type=Path,
        default=Path(__file__).resolve().parents[1]
        / "ragbaarhci" / "assets" / "icons" / "RagbaarIcon.png",
    )
    parser.add_argument(
        "destination", nargs="?", type=Path,
        default=Path(__file__).resolve().parents[1] / "build" / "RagbaarHCI.icns",
    )
    args = parser.parse_args()
    args.destination.parent.mkdir(parents=True, exist_ok=True)
    build_icns(args.source, args.destination)
    print(f"Wrote {args.destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
