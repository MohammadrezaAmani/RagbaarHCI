from __future__ import annotations

import os
import time
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ragbaarhci.ui import RagbaarWindow


class RagbaarWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self) -> RagbaarWindow:
        window = RagbaarWindow()
        window.show()
        self.app.processEvents()
        return window

    def close_window(self, window: RagbaarWindow) -> None:
        window.close()
        deadline = time.monotonic() + 3.0
        while window._thread.isRunning() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertFalse(window._thread.isRunning())

    def test_starts_as_edge_orb_and_expands_with_vertical_volume(self) -> None:
        window = self.make_window()
        try:
            self.assertEqual(window.size().width(), 50)
            self.assertEqual(window.size().height(), 50)
            self.assertEqual(window._edge, "left")
            self.assertFalse(window._brand_pixmap.isNull())
            self.assertEqual(window._orb.accessibleName(), "Ragbaar controls")

            window._expand()
            self.app.processEvents()
            self.assertTrue(window._controls.isVisible())
            self.assertEqual(window._volume_slider.orientation(), Qt.Orientation.Vertical)
            self.assertEqual(window._volume_capsule.size().width(), 56)
            self.assertEqual(window._volume_capsule.size().height(), 132)
            self.assertEqual(window._toggle_button.toolTip(), "Start listening")
            self.assertEqual(window._volume_value.text(), "100%")

            window._volume_slider.setValue(42)
            self.app.processEvents()
            self.assertEqual(window._volume_value.text(), "42%")
            deadline = time.monotonic() + 1.0
            while window._worker._music.volume_percent != 42 and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertEqual(window._worker._music.volume_percent, 42)
        finally:
            self.close_window(window)

    def test_top_edge_uses_horizontal_volume_and_settings_surface(self) -> None:
        window = self.make_window()
        try:
            window._edge = "top"
            window._layout_for_edge()
            window._expanded = False
            window._expand()
            self.app.processEvents()
            self.assertEqual(window._volume_slider.orientation(), Qt.Orientation.Horizontal)
            self.assertEqual(window._volume_capsule.size().width(), 150)
            self.assertEqual(window._volume_capsule.size().height(), 50)

            window._toggle_settings()
            self.app.processEvents()
            self.assertTrue(window._settings.isVisible())
            self.assertEqual(window._settings.tempo_slider.minimum(), 50)
            self.assertEqual(window._settings.tempo_slider.maximum(), 120)
            self.assertEqual(
                [window._settings.instrument_selector.itemText(index)
                 for index in range(window._settings.instrument_selector.count())],
                ["Upright Piano", "Electric Piano", "Sweep Pad", "Electric Guitar", "Violin", "Bass Guitar"],
            )
            self.assertEqual(window._settings.status_text.text(), "Paused")
            self.assertEqual(window._settings.trigger_text.text(), "No active triggers")
        finally:
            self.close_window(window)


if __name__ == "__main__":
    unittest.main()
