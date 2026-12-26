"""One-time export of RagbaarNet's Pop909 checkpoint and compact seed bank.

This utility needs PyTorch and ONNX only for development-time conversion. The
installed desktop app uses ONNX Runtime and does not need PyTorch or the full
Pop909 dataset.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn


class _Pop909LSTM(nn.Module):
    def __init__(self, frame_size: int, hidden_sizes: list[int], dropout: float) -> None:
        super().__init__()
        self.lstm1 = nn.LSTM(frame_size, hidden_sizes[0], batch_first=True)
        self.lstm2 = nn.LSTM(hidden_sizes[0], hidden_sizes[1], batch_first=True)
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(hidden_sizes[1], frame_size)

    def forward(self, frames: torch.Tensor) -> torch.Tensor:
        frames, _ = self.lstm1(frames)
        frames, _ = self.lstm2(frames)
        return self.fc(self.dropout(frames[:, -1, :]))


def export_assets(checkpoint_path: Path, dataset_path: Path, config_path: Path,
                  output_dir: Path, seed_count: int = 48) -> None:
    if seed_count < 1:
        raise ValueError("seed_count must be positive")

    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    frame_size = int(checkpoint["frame_size"])
    sequence_length = 64
    model = _Pop909LSTM(
        frame_size,
        list(checkpoint["hidden_sizes"]),
        float(checkpoint.get("dropout", 0.1)),
    )
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    output_dir.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros(1, sequence_length, frame_size, dtype=torch.float32)
    torch.onnx.export(
        model,
        (dummy,),
        output_dir / "pop909.onnx",
        input_names=["piano_roll"],
        output_names=["logits"],
        opset_version=17,
        dynamo=False,
    )
    (output_dir / "pianoroll_config.json").write_text(
        config_path.read_text(encoding="utf-8"), encoding="utf-8"
    )

    rolls = np.load(dataset_path, mmap_mode="r")
    if rolls.ndim != 2 or rolls.shape[1] != frame_size or len(rolls) <= sequence_length:
        raise ValueError(f"Unexpected Pop909 dataset shape: {rolls.shape}")

    rng = np.random.default_rng(909)
    seeds: list[np.ndarray] = []
    attempts = 0
    max_attempts = seed_count * 100
    while len(seeds) < seed_count and attempts < max_attempts:
        start = int(rng.integers(0, len(rolls) - sequence_length))
        window = np.asarray(rolls[start:start + sequence_length], dtype=np.uint8)
        if float(window.mean()) > 0.02:
            seeds.append(window)
        attempts += 1

    if not seeds:
        raise ValueError("Could not extract any active seed windows from Pop909")
    while len(seeds) < seed_count:
        seeds.append(seeds[0].copy())
    np.savez_compressed(output_dir / "pop909_seeds.npz", seeds=np.stack(seeds))
    print(f"Wrote ONNX model, config, and {len(seeds)} seed windows to {output_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("ragbaarhci/assets/music"))
    args = parser.parse_args()
    export_assets(args.checkpoint, args.dataset, args.config, args.output)


if __name__ == "__main__":
    main()
