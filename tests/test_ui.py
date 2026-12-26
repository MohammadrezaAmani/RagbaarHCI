from __future__ import annotations

import os
import time
import unittest

from PySide6.QtWidgets import QApplication

from ragbaarhci.ui import RagbaarWindow


class RagbaarWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def test_details_toggle_and_collapse_restore_selected_size(self) -> None:
        window = RagbaarWindow()
        window.show()
        self.app.processEvents()
        try:
            self.assertEqual(window._tempo_slider.value(), 60)
            self.assertEqual(window._tempo_slider.minimum(), 50)
            self.assertEqual(window._tempo_slider.maximum(), 120)
            self.assertEqual(window._volume_slider.value(), 100)
            self.assertEqual(window._volume_slider.minimum(), 0)
            self.assertEqual(window._volume_slider.maximum(), 100)
            self.assertEqual(window._volume_value.text(), "100%")
            self.assertFalse(window.windowIcon().isNull())
            self.assertFalse(window._brand_mark.pixmap().isNull())
            window._volume_slider.setValue(42)
            self.app.processEvents()
            self.assertEqual(window._volume_value.text(), "42%")
            deadline = time.monotonic() + 1.0
            while window._worker._music.volume_percent != 42 and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertEqual(window._worker._music.volume_percent, 42)
            self.assertEqual(
                [window._instrument_selector.itemText(index)
                 for index in range(window._instrument_selector.count())],
                [
                    "Upright Piano",
                    "Electric Piano",
                    "Sweep Pad",
                    "Electric Guitar",
                    "Violin",
                    "Bass Guitar",
                ],
            )
            self.assertEqual(window.height(), 250)
            self.assertFalse(window._details.isVisible())
            self.assertEqual(window._more_button.text(), "⌄ More")

            window._more_button.click()
            self.app.processEvents()
            self.assertEqual(window.height(), 360)
            self.assertTrue(window._details.isVisible())
            self.assertEqual(window._more_button.text(), "^ Less")

            position = window.pos()
            window._collapse()
            self.app.processEvents()
            self.assertEqual(window.size().width(), 118)
            window._expand_button.click()
            self.app.processEvents()
            self.assertEqual(window.height(), 360)
            self.assertEqual(window.pos(), position)

            window._more_button.click()
            self.app.processEvents()
            self.assertEqual(window.height(), 250)
            self.assertFalse(window._details.isVisible())
        finally:
            window.close()
            deadline = time.monotonic() + 3.0
            while window._thread.isRunning() and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.app.processEvents()
            self.assertFalse(window._thread.isRunning())


if __name__ == "__main__":
    unittest.main()
