from __future__ import annotations

import os
import time
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QBoxLayout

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

    def wait_for_animation(self, window: RagbaarWindow) -> None:
        deadline = time.monotonic() + 0.5
        while window._controls_animation.state().value != 0 and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()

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
            self.assertEqual(window._close_button.objectName(), "dockButton")
            self.assertFalse(window._volume_icon.pixmap().isNull())
            for icon in window._dock_icons.values():
                self.assertFalse(icon.isNull())

            orb_position = window._orb.mapToGlobal(window._orb.rect().topLeft())
            window._expand()
            self.app.processEvents()
            self.assertTrue(window._controls.isVisible())
            self.assertEqual(window._orb.mapToGlobal(window._orb.rect().topLeft()), orb_position)
            self.assertEqual(window._root.direction(), QBoxLayout.Direction.TopToBottom)
            self.wait_for_animation(window)
            self.assertTrue(
                window._controls.geometry().bottom() <= window._orb.geometry().top()
                or window._controls.geometry().top() >= window._orb.geometry().bottom()
            )
            self.assertEqual(window._volume_slider.orientation(), Qt.Orientation.Vertical)
            self.assertEqual(window._volume_capsule.size().width(), 50)
            self.assertEqual(window._volume_capsule.size().height(), 132)
            self.assertEqual(window._toggle_button.toolTip(), "Start listening")
            self.assertEqual(window._volume_slider.value(), 100)
            self.assertEqual(
                window._volume_icon.geometry().center().x(),
                window._volume_slider.geometry().center().x(),
            )
            group_top = min(
                window._volume_icon.geometry().top(),
                window._volume_slider.geometry().top(),
            )
            group_bottom = max(
                window._volume_icon.geometry().bottom(),
                window._volume_slider.geometry().bottom(),
            )
            self.assertLessEqual(
                abs((group_top + group_bottom) // 2 - window._volume_capsule.rect().center().y()),
                2,
            )

            window._volume_slider.setValue(42)
            self.app.processEvents()
            self.assertEqual(window._volume_slider.value(), 42)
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
            screen = QApplication.primaryScreen().availableGeometry()
            window.move(screen.right() - 49, screen.top())
            window._layout_for_edge()
            window._expanded = False
            orb_position = window._orb.mapToGlobal(window._orb.rect().topLeft())
            window._expand()
            self.app.processEvents()
            self.assertEqual(window._volume_slider.orientation(), Qt.Orientation.Horizontal)
            self.assertEqual(window._volume_capsule.size().width(), 150)
            self.assertEqual(window._volume_capsule.height(), 50)
            self.assertLessEqual(
                abs(window._volume_icon.geometry().center().y()
                    - window._volume_slider.geometry().center().y()),
                1,
            )
            self.assertEqual(window._orb.mapToGlobal(window._orb.rect().topLeft()), orb_position)
            self.assertEqual(window._root.direction(), QBoxLayout.Direction.LeftToRight)
            self.wait_for_animation(window)
            self.assertLess(window._controls.geometry().right(), window._orb.geometry().left())
            self.assertGreaterEqual(window.frameGeometry().left(), screen.left())
            self.assertLessEqual(window.frameGeometry().right(), screen.right())
            self.assertEqual(window._volume_capsule.height(), window._orb.height())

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
            orb_position = window._orb.mapToGlobal(window._orb.rect().topLeft())
            window._close_for_drag(orb_position)
            self.assertFalse(window._controls.isVisible())
            self.assertFalse(window._settings.isVisible())
            self.assertEqual(window.size().width(), 50)
            self.assertEqual(window._orb.mapToGlobal(window._orb.rect().topLeft()), orb_position)

            window._edge = "bottom"
            window.move(screen.right() - 49, screen.bottom() - 49)
            window._layout_for_edge()
            orb_position = window._orb.mapToGlobal(window._orb.rect().topLeft())
            window._expand()
            self.wait_for_animation(window)
            self.assertEqual(window._volume_capsule.height(), window._orb.height())
            self.assertLess(window._controls.geometry().right(), window._orb.geometry().left())
            self.assertGreaterEqual(window.frameGeometry().left(), screen.left())
            self.assertLessEqual(window.frameGeometry().right(), screen.right())
            self.assertEqual(window._orb.mapToGlobal(window._orb.rect().topLeft()), orb_position)
        finally:
            self.close_window(window)


if __name__ == "__main__":
    unittest.main()
