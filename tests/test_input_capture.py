from __future__ import annotations

import unittest
from unittest.mock import patch

from ragbaarhci.input_capture import InputCapture


class InputCaptureGestureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.capture = InputCapture()
        self.events = []
        self.capture._callback = self.events.append

    def test_continuous_mouse_direction_is_a_single_held_gesture(self) -> None:
        with patch("ragbaarhci.input_capture.time.monotonic", side_effect=[1.0, 1.1, 1.2, 1.3]):
            self.capture._on_mouse_move(0, 0)
            self.capture._on_mouse_move(20, 0)
            self.capture._on_mouse_move(40, 0)
            self.capture._on_mouse_move(60, 0)

        self.assertEqual([event.action for event in self.events], ["onset", "hold", "hold"])
        self.assertEqual(self.events[0].event_class, "mousemove_E")

    def test_direction_change_requires_two_samples(self) -> None:
        with patch(
            "ragbaarhci.input_capture.time.monotonic",
            side_effect=[1.0, 1.1, 1.2, 1.3, 1.4],
        ):
            self.capture._on_mouse_move(0, 0)
            self.capture._on_mouse_move(20, 0)
            self.capture._on_mouse_move(20, 20)
            self.capture._on_mouse_move(20, 40)
            self.capture._on_mouse_move(20, 60)

        onsets = [event for event in self.events if event.action == "onset"]
        self.assertEqual([event.event_class for event in onsets], ["mousemove_E", "mousemove_S"])

    def test_same_direction_after_idle_starts_a_new_gesture(self) -> None:
        with patch(
            "ragbaarhci.input_capture.time.monotonic",
            side_effect=[1.0, 1.1, 1.6],
        ):
            self.capture._on_mouse_move(0, 0)
            self.capture._on_mouse_move(20, 0)
            self.capture._on_mouse_move(40, 0)

        onsets = [event for event in self.events if event.action == "onset"]
        self.assertEqual(len(onsets), 2)
        self.assertEqual([event.event_class for event in onsets], ["mousemove_E", "mousemove_E"])

    def test_scroll_is_emitted_as_a_pulse(self) -> None:
        with patch("ragbaarhci.input_capture.time.monotonic", return_value=1.0):
            self.capture._on_mouse_scroll(100, 100, 0, 1)

        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0].source, "scroll")
        self.assertEqual(self.events[0].action, "pulse")
        self.assertEqual(self.events[0].identifier, "scroll_up")


if __name__ == "__main__":
    unittest.main()
