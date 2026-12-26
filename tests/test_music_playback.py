from __future__ import annotations

import threading
import unittest

import numpy as np

from ragbaarhci.music_playback import MusicPlayback


class _FakeGenerator:
    def next_frame(self, melody_top_n: int) -> np.ndarray:
        frame = np.zeros(176, dtype=np.float32)
        if melody_top_n:
            frame[60 - 21] = 1.0
        frame[88 + 60 - 21] = 1.0
        return frame


class _FakeAudio:
    def __init__(self) -> None:
        self.note_ons: list[tuple[int, int, float]] = []
        self.first_note = threading.Event()

    def note_on(self, channel: int, note: int, velocity: float) -> bool:
        self.note_ons.append((channel, note, velocity))
        self.first_note.set()
        return True

    def note_off(self, channel: int, note: int) -> bool:
        return True

    def all_notes_off(self) -> None:
        pass


class MusicPlaybackTests(unittest.TestCase):
    def test_tempo_defaults_to_80_and_can_change(self) -> None:
        playback = MusicPlayback()

        self.assertEqual(playback.tempo_bpm, 80)
        self.assertEqual(playback._clock_interval(playback.tempo_bpm), 60.0 / 320.0)

        playback.set_tempo(120)
        self.assertEqual(playback.tempo_bpm, 120)
        playback.set_tempo(999)
        self.assertEqual(playback.tempo_bpm, playback.maximum_tempo_bpm)

    def test_model_generated_music_starts_without_an_input_trigger(self) -> None:
        playback = MusicPlayback()
        audio = _FakeAudio()
        playback._stop_event.clear()
        thread = threading.Thread(target=playback._play_events, args=(_FakeGenerator(), audio))
        thread.start()
        try:
            self.assertTrue(audio.first_note.wait(1.0))
        finally:
            playback._stop_event.set()
            thread.join(1.0)

        self.assertFalse(thread.is_alive())
        self.assertIn((1, 60, 0.62), audio.note_ons)
        self.assertIn((10, 60, 0.50), audio.note_ons)


if __name__ == "__main__":
    unittest.main()
