"""Global input capture with coarse, non-text event records.

KeyCode.char is never read. Key identifiers remain only in the temporary held-key
map needed to pair releases; emitted records use opaque per-press tokens.
"""

from __future__ import annotations

import math
import sys
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

try:
    # pynput needs a desktop backend (X11/Wayland+XWayland, Win32, Cocoa).
    # Importing it on a headless or Wayland-only session raises, so keep it optional
    # and let the UI fall back to the on-screen input pad.
    from pynput import keyboard, mouse
except Exception:  # noqa: BLE001 - any backend failure means "no global hooks"
    keyboard = None  # type: ignore[assignment]
    mouse = None  # type: ignore[assignment]


@dataclass(frozen=True)
class CapturedInput:
    summary: str
    source: str
    action: str
    identifier: str
    event_class: str


EventCallback = Callable[[CapturedInput], None]


class InputCapture:
    """Manage pynput listeners and forward coarse, non-text event summaries.

    When global listeners are unavailable (pynput missing, headless, or a Wayland
    session that blocks X11 hooks), the capture still starts in synthetic mode and
    :meth:`inject` feeds on-screen input events through the same pipeline.
    """

    directions = ("E", "NE", "N", "NW", "W", "SW", "S", "SE")
    minimum_mouse_distance = 18
    direction_confirm_samples = 2
    mouse_gesture_hold = 0.35

    def __init__(self, mouse_interval: float = 0.08) -> None:
        self._mouse_interval = mouse_interval
        self._last_mouse_sample = 0.0
        self._last_scroll_event = 0.0
        self._last_mouse_position: tuple[int, int] | None = None
        self._last_mouse_direction: int | None = None
        self._pending_mouse_direction: int | None = None
        self._pending_mouse_direction_count = 0
        self._lock = threading.Lock()
        self._dispatch_lock = threading.RLock()
        self._lifecycle_lock = threading.RLock()
        self._held_keys: dict[str, str] = {}
        self._accepting_events = False
        self._callback: EventCallback | None = None
        self._keyboard_listener: "keyboard.Listener | None" = None
        self._mouse_listener: "mouse.Listener | None" = None
        self._synthetic_mode = False

    @property
    def global_listeners_supported(self) -> bool:
        """Whether pynput backends for this session could be imported."""
        return keyboard is not None and mouse is not None

    @property
    def running(self) -> bool:
        if self._synthetic_mode:
            return self._accepting_events
        return self._keyboard_listener is not None or self._mouse_listener is not None

    def start(self, callback: EventCallback) -> None:
        """Start system-wide listeners; raise if either listener cannot start."""
        with self._lifecycle_lock:
            self._start_locked(callback)

    def _start_locked(self, callback: EventCallback) -> None:
        if self.running:
            raise RuntimeError("A previous input listener is still active or shutting down")

        with self._lock:
            self._callback = callback
            self._accepting_events = True
            self._held_keys.clear()

        if not self.global_listeners_supported:
            # No global hooks on this session: accept on-screen input only.
            self._synthetic_mode = True
            return

        self._last_mouse_sample = 0.0
        self._last_scroll_event = 0.0
        self._last_mouse_position = None
        self._last_mouse_direction = None
        self._pending_mouse_direction = None
        self._pending_mouse_direction_count = 0
        try:
            keyboard_listener = keyboard.Listener(
                on_press=self._on_key_press,
                on_release=self._on_key_release,
            )
            self._keyboard_listener = keyboard_listener
            mouse_listener = mouse.Listener(
                on_move=self._on_mouse_move,
                on_click=self._on_mouse_click,
                on_scroll=self._on_mouse_scroll,
            )
            self._mouse_listener = mouse_listener
            keyboard_listener.start()
            mouse_listener.start()
            keyboard_listener.join(0.05)
            mouse_listener.join(0.05)
            if not keyboard_listener.is_alive() or not mouse_listener.is_alive():
                raise RuntimeError("A global input listener exited during startup")
        except Exception as error:
            cleanup_error = None
            try:
                self.stop()
            except Exception as stop_error:
                cleanup_error = stop_error
            details = f"Details: {error}"
            if cleanup_error is not None:
                details += f"; listener cleanup failed: {cleanup_error}"
            session_hint = (
                "Headless sessions and most Wayland sessions block global X11 hooks; "
                "use the on-screen input pad instead."
                if sys.platform not in ("win32", "darwin")
                else "Check desktop/session permissions and security policies."
            )
            raise RuntimeError(
                "Could not start global input capture. "
                f"{session_hint} {details}"
            ) from error

    def inject(self, event: CapturedInput) -> None:
        """Forward an on-screen/synthetic event through the normal pipeline."""
        self._emit(event)

    def check_health(self) -> None:
        """Raise if a listener exited unexpectedly after startup."""
        if self._synthetic_mode:
            return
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
        with self._lifecycle_lock:
            self._stop_locked(timeout)

    def _stop_locked(self, timeout: float) -> None:
        listeners = (
            ("Keyboard", self._keyboard_listener),
            ("Mouse", self._mouse_listener),
        )
        with self._dispatch_lock:
            with self._lock:
                self._accepting_events = False
                self._callback = None
                self._held_keys.clear()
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
                try:
                    if listener.is_alive():
                        errors.append(f"{name} listener did not stop within {timeout:.1f} seconds")
                except Exception as error:
                    errors.append(f"{name} listener state check failed: {error}")

        still_active = False
        for name, listener in listeners:
            if listener is None:
                continue
            try:
                still_active = listener.is_alive() or still_active
            except Exception as error:
                errors.append(f"{name} listener state check failed: {error}")
                still_active = True
        if still_active:
            raise RuntimeError("; ".join(errors) or "Listener state could not be verified")

        self._keyboard_listener = None
        self._mouse_listener = None
        self._synthetic_mode = False
        self._held_keys.clear()
        self._last_mouse_position = None
        self._last_mouse_direction = None
        self._pending_mouse_direction = None
        self._pending_mouse_direction_count = 0
        if errors:
            raise RuntimeError("; ".join(errors))

    @staticmethod
    def _key_identifier(key: "keyboard.Key | keyboard.KeyCode | None") -> str:
        """Return a physical key identifier without consulting KeyCode.char."""
        if keyboard is None:
            return "UNKNOWN_KEY"
        if isinstance(key, keyboard.Key):
            return key.name
        if key is None:
            return "UNKNOWN_KEY"
        virtual_key = getattr(key, "vk", None)
        if virtual_key is not None:
            return f"VK_{virtual_key:02X}"
        return "UNKNOWN_KEY"


    def _emit(self, event: CapturedInput) -> None:
        with self._dispatch_lock:
            with self._lock:
                callback = self._callback if self._accepting_events else None
            if callback is not None:
                callback(event)

    def _on_key_press(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        with self._lock:
            if not self._accepting_events:
                return
            key_identifier = self._key_identifier(key)
            if key_identifier in self._held_keys:
                return
            event_identifier = uuid.uuid4().hex
            self._held_keys[key_identifier] = event_identifier

        self._emit(CapturedInput(
            summary="Keyboard activity",
            source="keyboard",
            action="onset",
            identifier=event_identifier,
            event_class="keyboard_activity",
        ))

    def _on_key_release(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        with self._lock:
            if not self._accepting_events:
                return
            key_identifier = self._key_identifier(key)
            event_identifier = self._held_keys.pop(key_identifier, None)
            if event_identifier is None:
                return

        self._emit(CapturedInput(
            summary="Keyboard activity",
            source="keyboard",
            action="release",
            identifier=event_identifier,
            event_class="keyboard_activity",
        ))

    @staticmethod
    def _direction_bucket(dx: int, dy: int) -> int:
        angle = (math.degrees(math.atan2(-dy, dx)) + 360.0) % 360.0
        return math.floor(angle / 45.0 + 0.5) % 8

    def _on_mouse_move(self, x: int, y: int) -> None:
        now = time.monotonic()
        event: CapturedInput | None = None
        with self._lock:
            if not self._accepting_events:
                return
            if now - self._last_mouse_sample < self._mouse_interval:
                return
            if (
                self._last_mouse_direction is not None
                and now - self._last_mouse_sample >= self.mouse_gesture_hold
            ):
                self._last_mouse_direction = None
                self._pending_mouse_direction = None
                self._pending_mouse_direction_count = 0
            self._last_mouse_sample = now
            position = (x, y)
            previous = self._last_mouse_position
            self._last_mouse_position = position
            if previous is None:
                return

            dx = x - previous[0]
            dy = y - previous[1]
            if math.hypot(dx, dy) < self.minimum_mouse_distance:
                if self._last_mouse_direction is not None:
                    event = self._mouse_gesture_event("hold", self._last_mouse_direction)
            else:
                direction = self._direction_bucket(dx, dy)
                if self._last_mouse_direction is None:
                    self._last_mouse_direction = direction
                    self._pending_mouse_direction = None
                    self._pending_mouse_direction_count = 0
                    event = self._mouse_gesture_event("onset", direction)
                elif direction == self._last_mouse_direction:
                    self._pending_mouse_direction = None
                    self._pending_mouse_direction_count = 0
                    event = self._mouse_gesture_event("hold", direction)
                elif direction == self._pending_mouse_direction:
                    self._pending_mouse_direction_count += 1
                    if self._pending_mouse_direction_count >= self.direction_confirm_samples:
                        self._last_mouse_direction = direction
                        self._pending_mouse_direction = None
                        self._pending_mouse_direction_count = 0
                        event = self._mouse_gesture_event("onset", direction)
                    else:
                        event = self._mouse_gesture_event("hold", self._last_mouse_direction)
                else:
                    self._pending_mouse_direction = direction
                    self._pending_mouse_direction_count = 1
                    event = self._mouse_gesture_event("hold", self._last_mouse_direction)

        if event is not None:
            self._emit(event)

    @classmethod
    def _mouse_gesture_event(cls, action: str, direction: int) -> CapturedInput:
        label = cls.directions[direction]
        return CapturedInput(
            summary=f"Mouse movement · {label}",
            source="mouse_move",
            action=action,
            identifier="mouse_move",
            event_class=f"mousemove_{label}",
        )

    def _on_mouse_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        del x, y, dx
        now = time.monotonic()
        with self._lock:
            if not self._accepting_events:
                return
            if now - self._last_scroll_event < self._mouse_interval:
                return
            self._last_scroll_event = now
        direction = "up" if dy > 0 else "down" if dy < 0 else ""
        if direction:
            self._emit(CapturedInput(
                summary=f"Scroll {direction}",
                source="scroll",
                action="pulse",
                identifier=f"scroll_{direction}",
                event_class=f"scroll_{direction}",
            ))

    def _on_mouse_click(
        self,
        x: int,
        y: int,
        button: mouse.Button,
        pressed: bool,
    ) -> None:
        with self._lock:
            if not self._accepting_events:
                return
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
