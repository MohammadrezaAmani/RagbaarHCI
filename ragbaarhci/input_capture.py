"""Global keyboard and mouse capture, independent of the user interface.

Only physical key identifiers and event categories are emitted. KeyCode.char is
never read, and typed text is not retained or passed to the music generator.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from pynput import keyboard, mouse


@dataclass(frozen=True)
class CapturedInput:
    summary: str
    source: str
    action: str
    identifier: str
    event_class: str


EventCallback = Callable[[CapturedInput], None]


class InputCapture:
    """Manage pynput listeners and forward privacy-limited event summaries."""

    def __init__(self, mouse_interval: float = 0.08) -> None:
        self._mouse_interval = mouse_interval
        self._last_mouse_sample = 0.0
        self._lock = threading.Lock()
        self._held_keys: set[str] = set()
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
        self._held_keys.clear()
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
        self._held_keys.clear()
        if errors:
            raise RuntimeError("; ".join(errors))

    @staticmethod
    def _key_identifier(key: keyboard.Key | keyboard.KeyCode | None) -> str:
        """Return a physical key identifier without consulting KeyCode.char."""
        if isinstance(key, keyboard.Key):
            return key.name
        if key is None:
            return "UNKNOWN_KEY"
        virtual_key = getattr(key, "vk", None)
        if virtual_key is not None:
            return f"VK_{virtual_key:02X}"
        return "UNKNOWN_KEY"

    @staticmethod
    def _key_class(identifier: str) -> str:
        if identifier.startswith("VK_"):
            try:
                virtual_key = int(identifier[3:], 16)
            except ValueError:
                return "typing_other"
            if 0x41 <= virtual_key <= 0x5A:
                return "typing_letter"
            if 0x30 <= virtual_key <= 0x39 or 0x60 <= virtual_key <= 0x69:
                return "typing_digit"
            return {
                0x08: "typing_delete",
                0x09: "typing_indent",
                0x0D: "typing_newline",
                0x20: "typing_space",
            }.get(virtual_key, "typing_other")

        return {
            "backspace": "typing_delete",
            "tab": "typing_indent",
            "enter": "typing_newline",
            "space": "typing_space",
        }.get(identifier.lower(), "typing_other")

    def _emit(self, event: CapturedInput) -> None:
        callback = self._callback
        if callback is not None:
            callback(event)

    def _on_key_press(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        identifier = self._key_identifier(key)
        with self._lock:
            if identifier in self._held_keys:
                return
            self._held_keys.add(identifier)

        self._emit(CapturedInput(
            summary=f"Key {identifier} · press",
            source="keyboard",
            action="onset",
            identifier=identifier,
            event_class=self._key_class(identifier),
        ))

    def _on_key_release(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        identifier = self._key_identifier(key)
        with self._lock:
            if identifier not in self._held_keys:
                return
            self._held_keys.remove(identifier)

        self._emit(CapturedInput(
            summary=f"Key {identifier} · release",
            source="keyboard",
            action="release",
            identifier=identifier,
            event_class=self._key_class(identifier),
        ))

    def _on_mouse_move(self, x: int, y: int) -> None:
        now = time.monotonic()
        with self._lock:
            if now - self._last_mouse_sample < self._mouse_interval:
                return
            self._last_mouse_sample = now
        self._emit(CapturedInput(
            summary=f"Mouse moved · {x}, {y}",
            source="mouse_move",
            action="pulse",
            identifier="mouse_move",
            event_class="mousemove",
        ))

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
        if button_name is None:
            return

        button_id = button_name.lower()
        action = "onset" if pressed else "release"
        self._emit(CapturedInput(
            summary=f"{button_name} click · {'press' if pressed else 'release'}",
            source="mouse_click",
            action=action,
            identifier=f"mouse_{button_id}",
            event_class=f"click_{button_id}",
        ))
