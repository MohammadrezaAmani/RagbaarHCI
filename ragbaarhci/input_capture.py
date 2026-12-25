"""Global keyboard and mouse capture, independent of the user interface.

Only key identifiers and event types are emitted. Key character values are
intentionally never read, retained, or passed to the callback.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from pynput import keyboard, mouse

EventCallback = Callable[[str], None]


class InputCapture:
    """Manage pynput listeners and forward privacy-limited event summaries."""

    def __init__(self, mouse_interval: float = 0.08) -> None:
        self._mouse_interval = mouse_interval
        self._last_mouse_sample = 0.0
        self._lock = threading.Lock()
        self._callback: EventCallback | None = None
        self._keyboard_listener: keyboard.Listener | None = None
        self._mouse_listener: mouse.Listener | None = None

    @property
    def running(self) -> bool:
        return self._keyboard_listener is not None or self._mouse_listener is not None

    def start(self, callback: EventCallback) -> None:
        """Start system-wide listeners; raise if either listener cannot start."""
        if self.running:
            raise RuntimeError("A previous input listener is still active or shutting down")

        self._callback = callback
        self._last_mouse_sample = 0.0
        keyboard_listener = keyboard.Listener(
            on_press=self._on_key_press,
            on_release=self._on_key_release,
        )
        mouse_listener = mouse.Listener(
            on_move=self._on_mouse_move,
            on_click=self._on_mouse_click,
        )
        self._keyboard_listener = keyboard_listener
        self._mouse_listener = mouse_listener

        try:
            keyboard_listener.start()
            mouse_listener.start()
            # Surface immediate hook initialization failures during Start rather
            # than reporting success for a listener that already exited.
            keyboard_listener.join(0.05)
            mouse_listener.join(0.05)
            if not keyboard_listener.is_alive() or not mouse_listener.is_alive():
                raise RuntimeError("A Windows input listener exited during startup")
        except Exception as error:
            try:
                self.stop()
            except RuntimeError:
                pass
            raise RuntimeError(
                "Could not start global input capture. Check Windows desktop/session "
                "permissions and that another security policy is not blocking input hooks. "
                f"Details: {error}"
            ) from error

    def check_health(self) -> None:
        """Raise if a listener exited unexpectedly after startup."""
        listeners = (
            ("Keyboard", self._keyboard_listener),
            ("Mouse", self._mouse_listener),
        )
        for name, listener in listeners:
            if listener is not None and not listener.is_alive():
                try:
                    listener.join()
                except Exception as error:
                    raise RuntimeError(f"{name} listener failed: {error}") from error
                raise RuntimeError(f"{name} listener exited unexpectedly")

    def stop(self, timeout: float = 3.0) -> None:
        """Stop listeners and wait for them for at most ``timeout`` seconds."""
        listeners = (
            ("Keyboard", self._keyboard_listener),
            ("Mouse", self._mouse_listener),
        )
        self._callback = None
        errors: list[str] = []
        for name, listener in listeners:
            if listener is not None:
                try:
                    listener.stop()
                except Exception as error:
                    errors.append(f"{name} stop failed: {error}")

        deadline = time.monotonic() + timeout
        for name, listener in listeners:
            if listener is not None and listener.ident is not None:
                try:
                    listener.join(max(0.0, deadline - time.monotonic()))
                except Exception as error:
                    errors.append(f"{name} listener failed: {error}")
                if listener.is_alive():
                    errors.append(f"{name} listener did not stop within {timeout:.1f} seconds")

        if any(listener is not None and listener.is_alive() for _, listener in listeners):
            raise RuntimeError("; ".join(errors))

        self._keyboard_listener = None
        self._mouse_listener = None
        if errors:
            raise RuntimeError("; ".join(errors))

    @staticmethod
    def _key_identifier(key: keyboard.Key | keyboard.KeyCode | None) -> str:
        """Return a non-text identifier without consulting KeyCode.char."""
        if isinstance(key, keyboard.Key):
            return key.name
        if key is None:
            return "UNKNOWN_KEY"
        virtual_key = getattr(key, "vk", None)
        if virtual_key is not None:
            return f"VK_{virtual_key:02X}"
        return "UNKNOWN_KEY"

    def _emit(self, summary: str) -> None:
        callback = self._callback
        if callback is not None:
            callback(summary)

    def _on_key_press(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        self._emit(f"Key {self._key_identifier(key)} · press")

    def _on_key_release(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        self._emit(f"Key {self._key_identifier(key)} · release")

    def _on_mouse_move(self, x: int, y: int) -> None:
        now = time.monotonic()
        with self._lock:
            if now - self._last_mouse_sample < self._mouse_interval:
                return
            self._last_mouse_sample = now
        self._emit(f"Mouse moved · {x}, {y}")

    def _on_mouse_click(
        self,
        x: int,
        y: int,
        button: mouse.Button,
        pressed: bool,
    ) -> None:
        button_name = {
            mouse.Button.left: "Left",
            mouse.Button.right: "Right",
            mouse.Button.middle: "Middle",
        }.get(button)
        if button_name is not None:
            action = "press" if pressed else "release"
            self._emit(f"{button_name} click · {action}")
