from __future__ import annotations

import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pynput import keyboard

from ragbaarhci.input_capture import CapturedInput, InputCapture


class _FakeListener:
    def __init__(self, on_press=None, on_release=None, on_move=None, on_click=None, on_scroll=None,
                 *, fail_start=False, ignore_stop=False) -> None:
        self.ident = None
        self.alive = False
        self.fail_start = fail_start
        self.ignore_stop = ignore_stop

    def start(self) -> None:
        if self.fail_start:
            raise RuntimeError("simulated start failure")
        self.ident = 1
        self.alive = True

    def join(self, timeout=None) -> None:
        pass

    def is_alive(self) -> bool:
        return self.alive

    def stop(self) -> None:
        if not self.ignore_stop:
            self.alive = False


class InputCaptureGestureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.capture = InputCapture()
        self.events = []
        self.capture._callback = self.events.append
        self.capture._accepting_events = True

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

    def test_keyboard_events_do_not_emit_key_ids_or_typed_text(self) -> None:
        key = SimpleNamespace(vk=0x41, char="A")
        self.capture._on_key_press(key)
        self.capture._on_key_release(key)

        self.assertEqual(len(self.events), 2)
        self.assertEqual(self.events[0].summary, "Keyboard activity")
        self.assertEqual(self.events[0].event_class, "keyboard_activity")
        self.assertEqual(self.events[0].action, "onset")
        self.assertEqual(self.events[1].action, "release")
        self.assertEqual(self.events[0].identifier, self.events[1].identifier)
        emitted = " ".join(
            f"{event.summary} {event.identifier} {event.event_class}" for event in self.events
        )
        self.assertNotIn("VK_41", emitted)
        self.assertNotIn("Key A", emitted)
        self.assertEqual(self.capture._held_keys, {})

    def test_duplicate_start_is_rejected_and_stop_clears_listeners(self) -> None:
        keyboard_listener = _FakeListener()
        mouse_listener = _FakeListener()
        with (
            patch("ragbaarhci.input_capture.keyboard.Listener", return_value=keyboard_listener),
            patch("ragbaarhci.input_capture.mouse.Listener", return_value=mouse_listener),
        ):
            self.capture.start(self.events.append)
            with self.assertRaisesRegex(RuntimeError, "previous input listener"):
                self.capture.start(self.events.append)
            self.capture.stop()

        self.assertFalse(self.capture.running)
        self.assertFalse(keyboard_listener.is_alive())
        self.assertFalse(mouse_listener.is_alive())

    def test_partial_start_failure_cleans_up_started_listener(self) -> None:
        keyboard_listener = _FakeListener()
        mouse_listener = _FakeListener(fail_start=True)
        with (
            patch("ragbaarhci.input_capture.keyboard.Listener", return_value=keyboard_listener),
            patch("ragbaarhci.input_capture.mouse.Listener", return_value=mouse_listener),
        ):
            with self.assertRaisesRegex(RuntimeError, "Could not start global input capture"):
                self.capture.start(self.events.append)

        self.assertFalse(keyboard_listener.is_alive())
        self.assertFalse(self.capture.running)

    def test_stop_waits_for_inflight_callback_and_blocks_later_events(self) -> None:
        capture = InputCapture()
        callback_started = threading.Event()
        allow_callback_to_finish = threading.Event()
        stop_returned = threading.Event()
        events: list[CapturedInput] = []
        before_stop = CapturedInput(
            "Keyboard activity", "keyboard", "onset", "opaque-before", "keyboard_activity",
        )
        after_stop = CapturedInput(
            "Keyboard activity", "keyboard", "onset", "opaque-after", "keyboard_activity",
        )

        def callback(event: CapturedInput) -> None:
            callback_started.set()
            if not allow_callback_to_finish.wait(2.0):
                raise RuntimeError("test callback release timed out")
            events.append(event)

        capture._callback = callback
        capture._accepting_events = True
        emitter = threading.Thread(target=capture._emit, args=(before_stop,))
        emitter.start()
        self.assertTrue(callback_started.wait(1.0))

        stopper = threading.Thread(target=lambda: (capture.stop(), stop_returned.set()))
        stopper.start()
        self.assertFalse(stop_returned.wait(0.05))
        allow_callback_to_finish.set()
        emitter.join(2.0)
        stopper.join(2.0)

        self.assertFalse(emitter.is_alive())
        self.assertFalse(stopper.is_alive())
        self.assertTrue(stop_returned.is_set())
        capture._emit(after_stop)
        self.assertEqual(events, [before_stop])

    def test_stop_clears_held_key_and_mouse_gesture_state_before_restart(self) -> None:
        key = keyboard.KeyCode.from_vk(0x41)
        events = []
        capture = InputCapture()
        keyboard_listeners = [_FakeListener(), _FakeListener()]
        mouse_listeners = [_FakeListener(), _FakeListener()]
        with (
            patch("ragbaarhci.input_capture.keyboard.Listener", side_effect=keyboard_listeners),
            patch("ragbaarhci.input_capture.mouse.Listener", side_effect=mouse_listeners),
        ):
            capture.start(events.append)
            capture._on_key_press(key)
            capture._last_mouse_position = (10, 20)
            capture._last_mouse_direction = 1
            capture._pending_mouse_direction = 2
            capture._pending_mouse_direction_count = 1
            capture.stop()

            self.assertEqual(capture._held_keys, {})
            self.assertIsNone(capture._last_mouse_position)
            self.assertIsNone(capture._last_mouse_direction)
            self.assertIsNone(capture._pending_mouse_direction)
            self.assertEqual(capture._pending_mouse_direction_count, 0)

            capture.start(events.append)
            capture._on_key_release(key)
            self.assertEqual([event.action for event in events], ["onset"])
            capture.stop()

    def test_stop_timeout_is_reported_and_retry_can_confirm_cleanup(self) -> None:
        keyboard_listener = _FakeListener(ignore_stop=True)
        mouse_listener = _FakeListener()
        with (
            patch("ragbaarhci.input_capture.keyboard.Listener", return_value=keyboard_listener),
            patch("ragbaarhci.input_capture.mouse.Listener", return_value=mouse_listener),
        ):
            self.capture.start(self.events.append)
            with self.assertRaisesRegex(RuntimeError, "did not stop"):
                self.capture.stop(timeout=0.0)
            self.assertTrue(self.capture.running)
            self.assertIsNone(self.capture._callback)
            event_count = len(self.events)
            self.capture._on_key_press(SimpleNamespace(vk=0x42, char="B"))
            self.assertEqual(len(self.events), event_count)
            self.assertEqual(self.capture._held_keys, {})
            keyboard_listener.alive = False
            self.capture.stop()

        self.assertFalse(self.capture.running)

    def test_scroll_is_emitted_as_a_pulse(self) -> None:
        with patch("ragbaarhci.input_capture.time.monotonic", return_value=1.0):
            self.capture._on_mouse_scroll(100, 100, 0, 1)

        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0].source, "scroll")
        self.assertEqual(self.events[0].action, "pulse")
        self.assertEqual(self.events[0].identifier, "scroll_up")


if __name__ == "__main__":
    unittest.main()
