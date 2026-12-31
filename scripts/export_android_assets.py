#!/usr/bin/env python3
"""Export the shared Pop909 model, seed bank, and SoundFonts into the Android project.

The desktop Python app reads pop909_seeds.npz; the native Android app has no
NumPy, so the seed bank is converted to a simple little-endian binary format:

    int32 magic          0x52424752 ("RGBR")
    int32 seed_count
    int32 sequence_length (64)
    int32 frame_size       (176)
    float32 seeds[seed_count * sequence_length * frame_size]

Run from the repository root (or via `make android-assets`).
"""

from __future__ import annotations

import argparse
import json
import shutil
import struct
from pathlib import Path

import numpy as np

MAGIC = 0x52424752


def export_assets(project_root: Path) -> list[Path]:
    assets_music = project_root / "android" / "app" / "src" / "main" / "assets" / "music"
    assets_audio = project_root / "android" / "app" / "src" / "main" / "assets" / "audio"
    assets_licenses = project_root / "android" / "app" / "src" / "main" / "assets" / "licenses"
    for directory in (assets_music, assets_audio, assets_licenses):
        directory.mkdir(parents=True, exist_ok=True)

    source_music = project_root / "ragbaarhci" / "assets" / "music"
    source_audio = project_root / "ragbaarhci" / "assets" / "audio"

    written: list[Path] = []
    for name in ("pop909.onnx", "pianoroll_config.json"):
        destination = assets_music / name
        shutil.copy2(source_music / name, destination)
        written.append(destination)

    with np.load(source_music / "pop909_seeds.npz", allow_pickle=False) as archive:
        seeds = np.asarray(archive["seeds"], dtype="<f4")
    if seeds.ndim != 3 or seeds.shape[1:] != (64, 176):
        raise SystemExit(f"Unexpected seed bank shape: {seeds.shape}")
    seeds_path = assets_music / "pop909_seeds.bin"
    with seeds_path.open("wb") as handle:
        handle.write(struct.pack("<4i", MAGIC, seeds.shape[0], seeds.shape[1], seeds.shape[2]))
        handle.write(seeds.tobytes(order="C"))
    written.append(seeds_path)

    for name in (
        "FreePats-Upright-Piano-KW.sf2",
        "TimGM6mb.sf2",
        "FREEPATS-CC0.txt",
        "TimGM6mb-GPL-2.0.txt",
        "TimGM6mb-NOTICE.txt",
    ):
        destination = assets_audio / name
        shutil.copy2(source_audio / name, destination)
        written.append(destination)

    tinysoundfont_license = (
        project_root / "audio" / "third_party" / "tinysoundfont" / "LICENSE"
    )
    if tinysoundfont_license.is_file():
        destination = assets_licenses / "TinySoundFont-LICENSE.txt"
        shutil.copy2(tinysoundfont_license, destination)
        written.append(destination)

    config = assets_music / "pianoroll_config.json"
    parsed = json.loads(config.read_text(encoding="utf-8"))
    if (
        parsed.get("pitch_lo") != 21
        or parsed.get("num_pitches") != 88
        or parsed.get("num_channels") != 2
        or parsed.get("frame_size") != 176
        or parsed.get("sequence_length") != 64
    ):
        raise SystemExit("The bundled Pop909 piano-roll configuration is unsupported")

    return written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "project_root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1],
    )
    args = parser.parse_args()
    written = export_assets(args.project_root)
    total = sum(path.stat().st_size for path in written)
    for path in written:
        print(f"  {path.relative_to(args.project_root)} ({path.stat().st_size:,} bytes)")
    print(f"Exported {len(written)} files ({total:,} bytes) into the Android project")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
