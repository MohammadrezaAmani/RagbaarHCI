from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from ragbaarhci.music_playback import Pop909Generator


class _RejectRandom:
    def random(self, size: int) -> np.ndarray:
        return np.ones(size, dtype=np.float64)


class Pop909GeneratorTests(unittest.TestCase):
    def _sampler(self, previous_pitches: tuple[int, ...] = ()) -> Pop909Generator:
        generator = object.__new__(Pop909Generator)
        generator._seed = np.zeros((Pop909Generator.sequence_length, 176), dtype=np.float32)
        generator._seed[-1, 88 + np.asarray(previous_pitches, dtype=np.int64)] = 1.0
        generator._rng = _RejectRandom()
        return generator

    def test_silent_sample_preserves_up_to_two_previous_accompaniment_pitches(self) -> None:
        generator = self._sampler((7, 21, 39))
        probabilities = np.full(88, 0.5, dtype=np.float32)

        selected = generator._sample_accompaniment(probabilities)

        self.assertEqual(set(selected.tolist()), {7, 21})

    def test_silent_sample_without_previous_notes_uses_top_two_probabilities(self) -> None:
        generator = self._sampler()
        probabilities = np.linspace(0.01, 0.39, 88, dtype=np.float32)

        selected = generator._sample_accompaniment(probabilities)

        self.assertEqual(set(selected.tolist()), {86, 87})

    def test_model_generates_a_binary_polyphonic_frame(self) -> None:
        assets = Path(__file__).resolve().parents[1] / "ragbaarhci" / "assets" / "music"
        generator = Pop909Generator(assets)
        frame = generator.next_frame(melody_top_n=2)

        self.assertEqual(frame.shape, (176,))
        self.assertTrue(np.isin(frame, (0.0, 1.0)).all())
        self.assertLessEqual(int(frame[:88].sum()), 2)
        self.assertGreater(int(frame[88:].sum()), 0)

        for _ in range(8):
            frame = generator.next_frame(melody_top_n=2)
            self.assertGreater(int(frame[88:].sum()), 0)


if __name__ == "__main__":
    unittest.main()
