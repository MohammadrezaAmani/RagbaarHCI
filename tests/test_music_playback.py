from __future__ import annotations

import threading
import time
import unittest
from unittest.mock import patch

import numpy as np

from ragbaarhci.music_playback import MusicPlayback, _MusicInput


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
        self.instrument_selections: list[tuple[int, int]] = []
        self.preset_selections: list[tuple[int, int]] = []
        self.master_volumes: list[float] = []
        self.note_offs: list[tuple[int, int]] = []
        self.first_note = threading.Event()
        self.held_note_on = threading.Event()
        self.held_note_off = threading.Event()
        self.held_note_off_at: float | None = None
        self.note_off_failures_remaining = 0

    def note_on(self, channel: int, note: int, velocity: float) -> bool:
        self.note_ons.append((channel, note, velocity))
        self.first_note.set()
        if channel in (1, 2) and note == 64:
            self.held_note_on.set()
        return True

    def note_off(self, channel: int, note: int) -> bool:
        if self.note_off_failures_remaining:
            self.note_off_failures_remaining -= 1
            return False
        self.note_offs.append((channel, note))
        if channel in (1, 2) and note == 64:
            self.held_note_off_at = time.monotonic()
            self.held_note_off.set()
        return True

    def select_instrument_for_channel(self, channel: int, index: int) -> bool:
        self.instrument_selections.append((channel, index))
        return True

    def select_soundfont_preset_for_channel(self, channel: int, preset: int) -> bool:
        self.preset_selections.append((channel, preset))
        return True

    def set_master_volume(self, volume: float) -> bool:
        self.master_volumes.append(volume)
        return True

    def set_reverb_mix(self, wet_mix: float) -> bool:
        return True

    def all_notes_off(self) -> None:
        pass


class _HeldNoteGenerator:
    def __init__(self) -> None:
        self._frame_count = 0

    def next_frame(self, melody_top_n: int) -> np.ndarray:
        frame = np.zeros(176, dtype=np.float32)
        if melody_top_n:
            pitch = 60 if self._frame_count == 0 else 64
            frame[pitch - 21] = 1.0
        frame[88 + 60 - 21] = 1.0
        self._frame_count += 1
        return frame


class _FixedTriggerGenerator:
    def __init__(self) -> None:
        self._frame_count = 0

    def next_frame(self, melody_top_n: int) -> np.ndarray:
        frame = np.zeros(176, dtype=np.float32)
        if self._frame_count >= 4 and melody_top_n:
            frame[64 - 21] = 1.0
        self._frame_count += 1
        return frame


class MusicPlaybackTests(unittest.TestCase):
    def test_tempo_and_volume_defaults_and_bounds(self) -> None:
        playback = MusicPlayback()

        self.assertEqual(playback.tempo_bpm, 60)
        self.assertEqual(playback.volume_percent, 100)
        self.assertEqual(playback.trigger_assignments, {
            "keyboard": 5,
            "mouse_click": 5,
            "mouse_move": 5,
            "scroll": 5,
            "accompaniment": 0,
        })
        self.assertEqual(MusicPlayback.accompaniment_instrument, 0)
        self.assertEqual(playback.note_release_tail, 0.15)
        self.assertEqual(playback._clock_interval(playback.tempo_bpm), 0.25)
        self.assertAlmostEqual(MusicPlayback._velocity_for("typing_key"), 0.744)
        self.assertLessEqual(MusicPlayback._velocity_for("click_left"), 1.0)

        playback.set_tempo(49)
        self.assertEqual(playback.tempo_bpm, playback.minimum_tempo_bpm)
        playback.set_tempo(120)
        self.assertEqual(playback.tempo_bpm, playback.maximum_tempo_bpm)
        playback.set_tempo(999)
        self.assertEqual(playback.tempo_bpm, playback.maximum_tempo_bpm)

        playback.set_volume(-1)
        self.assertEqual(playback.volume_percent, 0)
        playback.set_volume(55)
        self.assertEqual(playback.volume_percent, 55)
        playback.set_volume(101)
        self.assertEqual(playback.volume_percent, 100)

    def test_output_destination_defaults_internal_and_stores_midi_device(self) -> None:
        playback = MusicPlayback()
        self.assertEqual(playback.output_destination, ("internal", ""))

        playback.set_output_destination("external", " virtual-port ")
        self.assertEqual(playback.output_destination, ("external", "virtual-port"))
        with self.assertRaises(ValueError):
            playback.set_output_destination("unsupported", "")

    def test_trigger_assignments_can_be_changed_or_cleared(self) -> None:
        playback = MusicPlayback()
        playback.set_trigger_assignment("mouse_move", 3)
        self.assertEqual(playback.trigger_assignments["mouse_move"], 3)

        playback.set_trigger_assignment("mouse_move", None)
        self.assertNotIn("mouse_move", playback.trigger_assignments)
        playback.set_trigger_assignment("accompaniment", 4)
        self.assertEqual(playback.trigger_assignments["accompaniment"], 4)
        with self.assertRaises(ValueError):
            playback.set_trigger_assignment("unknown", 0)

    def test_bass_and_dense_instruments_use_arrangement_profiles(self) -> None:
        bass = next(
            index for index, option in enumerate(MusicPlayback.instrument_options)
            if option[0] == "Bass Guitar"
        )
        guitar = next(
            index for index, option in enumerate(MusicPlayback.instrument_options)
            if option[0] == "Electric Guitar"
        )
        violin = next(
            index for index, option in enumerate(MusicPlayback.instrument_options)
            if option[0] == "Violin"
        )

        self.assertEqual(MusicPlayback.instrument_options[bass][1:], (1, 33))
        self.assertEqual(MusicPlayback.instrument_options[4], ("Sweep Pad", 8, 95))
        self.assertEqual(MusicPlayback.instrument_options[5], ("Rhodes Electric Piano", 6, 4))
        self.assertEqual(MusicPlayback._arrange_melody_note(60, bass), 48)
        generated_melody = [68, 70, 72, 73, 75, 77, 80]
        arranged_melody = [
            MusicPlayback._arrange_melody_note(note, bass)
            for note in generated_melody
        ]
        self.assertEqual(arranged_melody, [44, 46, 48, 49, 51, 53, 44])
        self.assertGreater(len(set(arranged_melody)), 1)
        self.assertTrue(all(28 <= note <= 55 for note in arranged_melody))
        self.assertEqual(MusicPlayback._arrange_accompaniment_notes(
            [55, 60, 67], bass
        ), [43, 48, 55])
        arranged_bass_chord = MusicPlayback._arrange_accompaniment_notes(
            [68, 72, 80], bass
        )
        self.assertEqual(arranged_bass_chord, [44, 48])
        self.assertGreater(len(set(arranged_bass_chord)), 1)
        self.assertTrue(all(28 <= note <= 55 for note in arranged_bass_chord))
        self.assertLessEqual(
            len(MusicPlayback._arrange_accompaniment_notes(
                [36, 48, 55, 60, 67, 72], guitar
            )),
            5,
        )
        accompaniment = MusicPlayback._arrange_accompaniment_notes(
            [48, 55, 60, 67, 72], violin
        )
        self.assertLessEqual(len(accompaniment), 2)
        self.assertGreater(MusicPlayback._accompaniment_velocity_for(guitar), 0.15)

    def test_held_key_note_only_ends_on_release(self) -> None:
        playback = MusicPlayback()
        playback.set_trigger_assignment("keyboard", 0)
        audio = _FakeAudio()
        playback._stop_event.clear()
        playback._events.put_nowait(
            _MusicInput("keyboard", "onset", "VK_41", "typing_letter")
        )
        thread = threading.Thread(
            target=playback._play_events,
            args=(_HeldNoteGenerator(), audio),
        )
        thread.start()
        try:
            with patch.object(MusicPlayback, "maximum_key_note_duration", 0.02, create=True):
                self.assertTrue(audio.held_note_on.wait(1.0))
                time.sleep(0.08)
                self.assertNotIn((1, 64), audio.note_offs)
                released_at = time.monotonic()
                playback._events.put_nowait(
                    _MusicInput("keyboard", "release", "VK_41", "typing_letter")
                )
                time.sleep(0.10)
                self.assertNotIn((1, 64), audio.note_offs)
                self.assertTrue(audio.held_note_off.wait(0.6))
                held_note_off_at = audio.held_note_off_at
                self.assertIsNotNone(held_note_off_at)
                if held_note_off_at is not None:
                    self.assertAlmostEqual(held_note_off_at - released_at, 0.15, delta=0.06)
        finally:
            playback._stop_event.set()
            thread.join(1.0)
        self.assertFalse(thread.is_alive())

    def test_press_and_release_in_one_tick_do_not_leave_a_stuck_note(self) -> None:
        playback = MusicPlayback()
        playback.set_trigger_assignment("keyboard", 0)
        audio = _FakeAudio()
        playback._stop_event.clear()
        playback._events.put_nowait(
            _MusicInput("keyboard", "onset", "VK_41", "typing_letter")
        )
        playback._events.put_nowait(
            _MusicInput("keyboard", "release", "VK_41", "typing_letter")
        )
        thread = threading.Thread(
            target=playback._play_events,
            args=(_HeldNoteGenerator(), audio),
        )
        thread.start()
        try:
            self.assertTrue(audio.held_note_off.wait(1.0))
        finally:
            playback._stop_event.set()
            thread.join(1.0)
        self.assertFalse(thread.is_alive())
        self.assertIn((1, 64), audio.note_offs)

    def test_mouse_direction_retrigger_keeps_same_pitch_note_offs(self) -> None:
        playback = MusicPlayback()
        playback.set_trigger_assignment("mouse_move", 0)
        playback.set_tempo(120)
        audio = _FakeAudio()
        audio.note_off_failures_remaining = 1
        playback._stop_event.clear()
        playback._events.put_nowait(
            _MusicInput("mouse_move", "onset", "mouse_move", "mousemove_E")
        )
        thread = threading.Thread(
            target=playback._play_events,
            args=(_FixedTriggerGenerator(), audio),
        )

        with patch.object(MusicPlayback, "mouse_gesture_hold", 0.25), patch.object(
            MusicPlayback, "note_release_tail", 0.01
        ):
            thread.start()
            try:
                self.assertTrue(audio.held_note_on.wait(1.0))
                playback._events.put_nowait(
                    _MusicInput("mouse_move", "onset", "mouse_move", "mousemove_S")
                )
                deadline = time.monotonic() + 1.0
                while len(audio.note_ons) < 2 and time.monotonic() < deadline:
                    time.sleep(0.005)
                self.assertEqual(len(audio.note_ons), 2)

                deadline = time.monotonic() + 1.0
                while len(audio.note_offs) < 2 and time.monotonic() < deadline:
                    time.sleep(0.005)
                self.assertEqual(audio.note_offs, [(1, 64), (1, 64)])
            finally:
                playback._stop_event.set()
                thread.join(1.0)

        self.assertFalse(thread.is_alive())

    def test_mouse_movement_inactivity_releases_note(self) -> None:
        playback = MusicPlayback()
        playback.set_trigger_assignment("mouse_move", 0)
        playback.set_tempo(120)
        audio = _FakeAudio()
        playback._stop_event.clear()
        playback._events.put_nowait(
            _MusicInput("mouse_move", "onset", "mouse_move", "mousemove_E")
        )
        thread = threading.Thread(
            target=playback._play_events,
            args=(_FixedTriggerGenerator(), audio),
        )

        with patch.object(MusicPlayback, "mouse_gesture_hold", 0.08), patch.object(
            MusicPlayback, "note_release_tail", 0.01
        ):
            thread.start()
            try:
                self.assertTrue(audio.held_note_on.wait(1.0))
                self.assertTrue(audio.held_note_off.wait(0.8))
                self.assertIn((1, 64), audio.note_offs)
            finally:
                playback._stop_event.set()
                thread.join(1.0)

        self.assertFalse(thread.is_alive())

    def test_alternating_scroll_directions_release_both_notes(self) -> None:
        playback = MusicPlayback()
        playback.set_trigger_assignment("scroll", 0)
        playback.set_tempo(120)
        audio = _FakeAudio()
        playback._stop_event.clear()
        playback._events.put_nowait(
            _MusicInput("scroll", "pulse", "scroll_up", "scroll_up")
        )
        thread = threading.Thread(
            target=playback._play_events,
            args=(_FixedTriggerGenerator(), audio),
        )

        with patch.object(MusicPlayback, "scroll_hold_timeout", 0.35), patch.object(
            MusicPlayback, "note_release_tail", 0.01
        ):
            thread.start()
            try:
                self.assertTrue(audio.held_note_on.wait(1.0))
                playback._events.put_nowait(
                    _MusicInput("scroll", "pulse", "scroll_down", "scroll_down")
                )
                deadline = time.monotonic() + 1.0
                while len(audio.note_ons) < 2 and time.monotonic() < deadline:
                    time.sleep(0.005)
                self.assertEqual(len(audio.note_ons), 2)

                deadline = time.monotonic() + 1.0
                while len(audio.note_offs) < 2 and time.monotonic() < deadline:
                    time.sleep(0.005)
                self.assertEqual(audio.note_offs, [(1, 64), (1, 64)])
            finally:
                playback._stop_event.set()
                thread.join(1.0)

        self.assertFalse(thread.is_alive())

    def test_scroll_holds_note_until_scroll_activity_times_out(self) -> None:
        playback = MusicPlayback()
        playback.set_trigger_assignment("scroll", 0)
        audio = _FakeAudio()
        playback._stop_event.clear()
        pulse = _MusicInput("scroll", "pulse", "scroll_up", "scroll_up")
        playback._events.put_nowait(pulse)
        thread = threading.Thread(
            target=playback._play_events,
            args=(_HeldNoteGenerator(), audio),
        )
        thread.start()
        try:
            self.assertTrue(audio.held_note_on.wait(1.0))
            self.assertIn((1, 64, 0.576), audio.note_ons)
            time.sleep(0.10)
            playback._events.put_nowait(pulse)
            time.sleep(0.35)
            self.assertNotIn((1, 64), audio.note_offs)
            self.assertTrue(audio.held_note_off.wait(0.8))
            self.assertIn((1, 64), audio.note_offs)
        finally:
            playback._stop_event.set()
            thread.join(1.0)
        self.assertFalse(thread.is_alive())

    def test_model_accompaniment_can_be_assigned_to_sweep_pad(self) -> None:
        playback = MusicPlayback()
        playback.set_trigger_assignment("accompaniment", 4)
        audio = _FakeAudio()
        playback._stop_event.clear()
        thread = threading.Thread(
            target=playback._play_events,
            args=(_FakeGenerator(), audio),
        )
        thread.start()
        try:
            deadline = time.monotonic() + 1.0
            while not any(channel == 5 for channel, _note, _velocity in audio.note_ons):
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.005)
            self.assertIn((5, 60, 0.12), audio.note_ons)
            self.assertIn((5, 8), audio.instrument_selections)
            self.assertIn((5, 95), audio.preset_selections)
        finally:
            playback._stop_event.set()
            thread.join(1.0)
        self.assertFalse(thread.is_alive())

    def test_model_generated_music_starts_without_an_input_trigger(self) -> None:
        playback = MusicPlayback()
        for source in ("keyboard", "mouse_click", "mouse_move", "scroll"):
            playback.set_trigger_assignment(source, 1)
        audio = _FakeAudio()
        playback._stop_event.clear()
        thread = threading.Thread(target=playback._play_events, args=(_FakeGenerator(), audio))
        thread.start()
        try:
            self.assertTrue(audio.first_note.wait(1.0))
            playback.set_volume(42)
            deadline = time.monotonic() + 0.5
            while 0.42 not in audio.master_volumes and time.monotonic() < deadline:
                time.sleep(0.01)
        finally:
            playback._stop_event.set()
            thread.join(1.0)

        self.assertFalse(thread.is_alive())
        self.assertEqual(audio.master_volumes, [1.0, 0.42])
        startup_melody_velocity = next(
            velocity
            for channel, _note, velocity in audio.note_ons
            if channel == 2
        )
        self.assertAlmostEqual(startup_melody_velocity, 0.61008, places=5)
        self.assertIn((1, 60, 0.30), audio.note_ons)
        self.assertEqual(
            audio.instrument_selections,
            [(1, 0), (2, 1), (3, 3), (4, 4), (5, 8), (6, 6)],
        )
        self.assertEqual(
            audio.preset_selections,
            [(2, 33), (3, 40), (4, 27), (5, 95), (6, 4)],
        )
        self.assertEqual(
            MusicPlayback.instrument_options,
            (
                ("Upright Piano", 0, None),
                ("Bass Guitar", 1, 33),
                ("Violin", 3, 40),
                ("Electric Guitar", 4, 27),
                ("Sweep Pad", 8, 95),
                ("Rhodes Electric Piano", 6, 4),
            ),
        )


if __name__ == "__main__":
    unittest.main()
