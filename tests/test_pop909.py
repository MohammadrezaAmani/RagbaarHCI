from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from ragbaarhci.music_playback import Pop909Generator


class Pop909GeneratorTests(unittest.TestCase):
    def test_model_generates_a_binary_polyphonic_frame(self) -> None:
        assets = Path(__file__).resolve().parents[1] / "ragbaarhci" / "assets" / "music"
        generator = Pop909Generator(assets)
        frame = generator.next_frame(melody_top_n=2)

        self.assertEqual(frame.shape, (176,))
        self.assertTrue(np.isin(frame, (0.0, 1.0)).all())
        self.assertLessEqual(int(frame[:88].sum()), 2)


if __name__ == "__main__":
    unittest.main()
