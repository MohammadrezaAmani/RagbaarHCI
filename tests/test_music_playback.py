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
        self.instrument_selections: list[int] = []
        self.preset_selections: list[int] = []
        self.first_note = threading.Event()

    def note_on(self, channel: int, note: int, velocity: float) -> bool:
        self.note_ons.append((channel, note, velocity))
        self.first_note.set()
        return True

    def note_off(self, channel: int, note: int) -> bool:
        return True

    def select_instrument(self, index: int) -> bool:
        self.instrument_selections.append(index)
        return True

    def select_soundfont_preset(self, preset: int) -> bool:
        self.preset_selections.append(preset)
        return True

    def all_notes_off(self) -> None:
        pass


class MusicPlaybackTests(unittest.TestCase):
    def test_tempo_defaults_to_60_and_can_change(self) -> None:
        playback = MusicPlayback()

        self.assertEqual(playback.tempo_bpm, 60)
        self.assertEqual(playback._clock_interval(playback.tempo_bpm), 0.25)
        self.assertAlmostEqual(MusicPlayback._velocity_for("typing_key"), 0.744)
        self.assertLessEqual(MusicPlayback._velocity_for("click_left"), 1.0)

        playback.set_tempo(49)
        self.assertEqual(playback.tempo_bpm, playback.minimum_tempo_bpm)
        playback.set_tempo(120)
        self.assertEqual(playback.tempo_bpm, playback.maximum_tempo_bpm)
        playback.set_tempo(999)
        self.assertEqual(playback.tempo_bpm, playback.maximum_tempo_bpm)

    def test_model_generated_music_starts_without_an_input_trigger(self) -> None:
        playback = MusicPlayback()
        playback.set_instrument(2)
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
        self.assertIn((1, 60, 0.744), audio.note_ons)
        self.assertIn((10, 60, 0.30), audio.note_ons)
        self.assertEqual(audio.instrument_selections, [1])
        self.assertEqual(audio.preset_selections, [89])
        self.assertEqual(
            MusicPlayback.instrument_options,
            (
                ("Upright Piano", 0, None),
                ("Electric Piano", 1, 4),
                ("Pad", 1, 89),
                ("Electric Guitar", 1, 27),
            ),
        )


if __name__ == "__main__":
    unittest.main()
