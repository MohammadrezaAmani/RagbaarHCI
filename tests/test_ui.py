from __future__ import annotations

import os
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGridLayout, QLabel

from ragbaarhci.design_tokens import BORDER_WIDTH, RADII
from ragbaarhci.ui import CaptureWorker, RagbaarWindow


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
            self.assertEqual(window.size().width(), window.ORB_SIZE + 2 * window.GLOW_EXTENT)
            self.assertEqual(window.size().height(), window.ORB_SIZE + 2 * window.GLOW_EXTENT)
            self.assertEqual(window._edge, "right")
            self.assertFalse(window._brand_pixmap.isNull())
            self.assertEqual(window._orb.accessibleName(), "RagbaarHCI")
            self.assertIn("password fields", window._settings.privacy_notice.text())
            self.assertIn("not saved or sent", window._settings.privacy_notice.text())
            self.assertEqual(
                window._settings.privacy_notice.accessibleName(),
                "Global input monitoring privacy notice",
            )
            self.assertEqual(window._close_button.objectName(), "dockButton")
            self.assertFalse(window._volume_icon.pixmap().isNull())
            self.assertTrue(window._tray_icon.isVisible())
            tray_actions = window._tray_menu.actions()
            self.assertEqual(
                [action.text() for action in tray_actions],
                ["Start music", "", "Exit"],
            )
            self.assertTrue(tray_actions[0].icon().isNull())
            self.assertTrue(tray_actions[2].icon().isNull())
            self.assertFalse(window._settings_button.property("active"))
            for icon in window._dock_icons.values():
                self.assertFalse(icon.isNull())

            orb_position = window._orb.mapToGlobal(window._orb.rect().topLeft())
            window._expand()
            self.app.processEvents()
            self.assertTrue(window._controls.isVisible())
            self.assertEqual(window._orb.mapToGlobal(window._orb.rect().topLeft()), orb_position)
            self.assertIsInstance(window._root, QGridLayout)
            self.wait_for_animation(window)
            self.assertTrue(window._window_actions.isVisible())
            self.assertLessEqual(
                abs(window._orb.geometry().center().x()
                    - window._window_actions.geometry().center().x()),
                2,
            )
            controls_above = window._controls.geometry().bottom() <= window._orb.geometry().top()
            if controls_above:
                self.assertGreaterEqual(
                    window._window_actions.geometry().top(),
                    window._orb.geometry().bottom(),
                )
            else:
                self.assertLessEqual(
                    window._window_actions.geometry().bottom(),
                    window._orb.geometry().top(),
                )
            self.assertTrue(
                window._controls.geometry().bottom() <= window._orb.geometry().top()
                or window._controls.geometry().top() >= window._orb.geometry().bottom()
            )
            self.assertEqual(window._volume_slider.orientation(), Qt.Orientation.Vertical)
            self.assertEqual(window._volume_capsule.size().width(), 50)
            self.assertEqual(window._volume_capsule.size().height(), 132)
            self.assertEqual(window._toggle_button.toolTip(), "play/pause")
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

    def test_tray_play_action_tracks_playback_and_settings_indicator(self) -> None:
        window = self.make_window()
        try:
            window.start_requested.disconnect()
            window.stop_requested.disconnect()
            self.assertEqual(window._tray_play_action.text(), "Start music")
            window._tray_play_action.trigger()
            self.assertEqual(window._tray_play_action.text(), "Starting music…")
            self.assertFalse(window._tray_play_action.isEnabled())

            window._set_status("Music started · 60 BPM", True)
            window._finish_startup_transition()
            self.assertEqual(window._tray_play_action.text(), "Pause music")
            self.assertTrue(window._tray_play_action.isEnabled())
            window._set_status("Listening paused", False)
            self.assertEqual(window._tray_play_action.text(), "Start music")

            window._toggle_settings()
            self.assertTrue(window._settings.isVisible())
            self.assertTrue(window._settings_button.property("active"))
            window._toggle_settings()
            self.assertFalse(window._settings.isVisible())
            self.assertFalse(window._settings_button.property("active"))
            self.assertEqual(RADII["drop_zone"], RADII["trigger_card"] + BORDER_WIDTH)
            self.assertEqual(RADII["assignment_table"], RADII["drop_zone"] + BORDER_WIDTH)
        finally:
            self.close_window(window)

    def test_play_icon_waits_for_generation_readiness_and_short_delay(self) -> None:
        window = self.make_window()
        try:
            window.start_requested.disconnect()
            window.STARTUP_ICON_DELAY_MS = 1000
            window._toggle_listening()
            self.assertTrue(window._toggle_button.property("loading"))
            self.assertFalse(window._toggle_button.isEnabled())
            self.assertEqual(window._toggle_button.accessibleName(), "Loading music instruments")

            window._set_status("Listening · starting Pop909 instruments", True)
            self.assertTrue(window._startup_pending)
            self.assertTrue(window._toggle_button.property("loading"))

            window._set_status("Music started · 60 BPM", True)
            self.assertTrue(window._startup_timer.isActive())
            self.assertTrue(window._toggle_button.property("loading"))
            self.assertFalse(window._toggle_button.isEnabled())

            QTest.qWait(1050)
            self.assertFalse(window._startup_pending)
            self.assertFalse(window._toggle_button.property("loading"))
            self.assertTrue(window._toggle_button.isEnabled())
            self.assertEqual(window._toggle_button.accessibleName(), "Pause music")
            window._set_status("Listening paused", False)
        finally:
            self.close_window(window)

    def test_edge_snap_keeps_action_group_clearance_from_corners(self) -> None:
        window = self.make_window()
        try:
            screen = QApplication.primaryScreen().availableGeometry()
            clearance = window.CORNER_CLEARANCE
            orb_local = window._orb.pos()
            cases = (
                ("left", QPoint(screen.left(), screen.top())),
                ("right", QPoint(screen.right() - window.ORB_SIZE + 1, screen.top())),
                ("top", QPoint(screen.left(), screen.top())),
                ("bottom", QPoint(screen.left(), screen.bottom() - window.ORB_SIZE + 1)),
            )
            for edge, corner_anchor in cases:
                window._edge = edge
                window.move(corner_anchor - orb_local)
                target = window._edge_position(screen)
                snapped_orb = target + orb_local
                if edge == "left":
                    self.assertEqual(snapped_orb.x(), screen.left())
                    self.assertEqual(snapped_orb.y(), screen.top() + clearance)
                elif edge == "right":
                    self.assertEqual(snapped_orb.x(), screen.right() - window.ORB_SIZE + 1)
                    self.assertEqual(snapped_orb.y(), screen.top() + clearance)
                elif edge == "top":
                    self.assertEqual(snapped_orb.x(), screen.left() + clearance)
                    self.assertEqual(snapped_orb.y(), screen.top())
                else:
                    self.assertEqual(snapped_orb.x(), screen.left() + clearance)
                    self.assertEqual(snapped_orb.y(), screen.bottom() - window.ORB_SIZE + 1)
        finally:
            self.close_window(window)

    def test_top_edge_uses_horizontal_volume_and_settings_surface(self) -> None:
        window = self.make_window()
        try:
            window._edge = "top"
            screen = QApplication.primaryScreen().availableGeometry()
            window.move(
                screen.right() - window.ORB_SIZE + 1 - window.GLOW_EXTENT,
                screen.top() - window.GLOW_EXTENT,
            )
            window._layout_for_edge()
            window._expanded = False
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
            self.assertIsInstance(window._root, QGridLayout)
            self.wait_for_animation(window)
            self.assertLess(window._controls.geometry().right(), window._orb.geometry().left())
            self.assertGreater(window._window_actions.geometry().top(), window._orb.geometry().bottom())
            self.assertLessEqual(
                abs(window._window_actions.geometry().center().x()
                    - window._orb.geometry().center().x()),
                2,
            )
            self.assertEqual(window._volume_capsule.height(), 50)

            window._toggle_settings()
            self.app.processEvents()
            self.assertTrue(window._settings.isVisible())
            self.assertTrue(window._settings_button.property("active"))
            self.assertLessEqual(len(window._settings.privacy_notice.text()), 100)
            self.assertTrue(window._settings.internal_output_radio.isChecked())
            self.assertFalse(window._settings.external_output_radio.isChecked())
            self.assertEqual(
                window._settings.internal_output_radio.text(),
                "RagbaarHCI internal Audio Engine",
            )
            self.assertEqual(window._settings.external_output_radio.text(), "External")
            self.assertFalse(window._settings.midi_output_combo.isEnabled())
            self.assertEqual(window._settings.tempo_slider.minimum(), 50)
            self.assertEqual(window._settings.tempo_slider.maximum(), 120)
            settings_labels = [
                label.text() for label in window._settings.findChildren(QLabel)
            ]
            self.assertIn("RAGBAARHCI / SETTINGS", settings_labels)
            self.assertEqual(window._settings.instrument_titles, (
                "Piano (CH1)", "Bass (CH2)", "Violin (CH3)",
                "Elec Guitar (CH4)", "Sweep Pad (CH5)", "Elec Piano (CH6)",
            ))
            self.assertEqual(window._settings.trigger_assignments, {
                "keyboard": 5,
                "mouse_click": 5,
                "mouse_move": 5,
                "scroll": 5,
                "accompaniment": 0,
            })
            self.assertIn("accompaniment", window._settings._cards)
            for card in window._settings._cards.values():
                self.assertFalse(card.findChild(QLabel, "triggerIcon").pixmap().isNull())
            instrument_icons = window._settings.assignment_table.findChildren(
                QLabel, "instrumentIcon",
            )
            self.assertEqual(len(instrument_icons), 6)
            self.assertTrue(all(not icon.pixmap().isNull() for icon in instrument_icons))
            keyboard_card = window._settings._cards["keyboard"]
            movement_card = window._settings._cards["mouse_move"]
            self.assertLess(keyboard_card.width(), movement_card.width())
            electric_piano_zone = window._settings._drop_zones[5]
            self.assertEqual(electric_piano_zone.flow.spacing(), 8)
            self.assertGreater(
                electric_piano_zone.flow.heightForWidth(150),
                electric_piano_zone.flow.heightForWidth(500),
            )
            zone_lefts = []
            title_rights = []
            for zone in window._settings._drop_zones:
                row = zone.parentWidget()
                title = row.findChild(QLabel, "instrumentTitle")
                zone_lefts.append(zone.mapTo(row, QPoint(0, 0)).x())
                title_rights.append(title.mapTo(row, title.rect().topRight()).x())
            self.assertEqual(len(set(zone_lefts)), 1)
            self.assertLessEqual(zone_lefts[0] - max(title_rights), 20)
            click_card = window._settings._cards["mouse_click"]
            card_spacing = (
                click_card.mapTo(electric_piano_zone, QPoint(0, 0)).x()
                - keyboard_card.mapTo(electric_piano_zone, QPoint(0, 0)).x()
                - keyboard_card.width()
            )
            self.assertEqual(card_spacing, 8)
            self.assertTrue(window._settings.status_text.isHidden())
            self.assertEqual(window._settings.status_text.text(), "Paused")
            self.assertEqual(window._settings.trigger_text.text(), "No active triggers")
            with patch(
                "ragbaarhci.ui.JuceMidiOutputBridge.available_devices",
                return_value=[("Virtual MIDI cable", "virtual-id")],
            ):
                window._settings.external_output_radio.setChecked(True)
                deadline = time.monotonic() + 1.0
                while (
                    window._settings.midi_output_combo.count() < 2
                    and time.monotonic() < deadline
                ):
                    self.app.processEvents()
                    time.sleep(0.005)
                self.assertEqual(window._settings.midi_output_combo.count(), 2)
                self.assertEqual(
                    window._settings.midi_output_combo.itemData(1), "virtual-id",
                )
                self.assertTrue(window._settings.midi_output_combo.isEnabled())
                window._settings.midi_output_combo.setCurrentIndex(1)
                self.assertEqual(window._settings.midi_output_identifier, "virtual-id")
            window._settings.internal_output_radio.setChecked(True)
            self.assertFalse(window._settings.midi_output_combo.isEnabled())
            window._set_status("Loading instruments", True)
            self.assertFalse(window._settings.internal_output_radio.isEnabled())
            self.assertFalse(window._settings.external_output_radio.isEnabled())
            self.assertTrue(all(not card.isEnabled() for card in window._settings._cards.values()))
            window._settings._assignment_dropped("mouse_move", 2)
            self.assertEqual(window._settings.trigger_assignments["mouse_move"], 5)
            window._set_status("Listening paused", False)
            self.assertTrue(window._settings.internal_output_radio.isEnabled())
            self.assertTrue(window._settings.external_output_radio.isEnabled())
            self.assertTrue(all(card.isEnabled() for card in window._settings._cards.values()))
            window._settings._assignment_dropped("mouse_move", 2)
            self.assertEqual(window._settings.trigger_assignments["mouse_move"], 2)
            keyboard_card = window._settings._cards["keyboard"]
            keyboard_card.setFocus()
            QTest.keyClick(keyboard_card, Qt.Key.Key_Up)
            self.assertEqual(window._settings.trigger_assignments["keyboard"], 4)
            orb_position = window._orb.mapToGlobal(window._orb.rect().topLeft())
            window._close_for_drag(orb_position)
            self.assertFalse(window._controls.isVisible())
            self.assertFalse(window._settings.isVisible())
            self.assertFalse(window._settings_button.property("active"))
            self.assertEqual(window.size().width(), window.ORB_SIZE + 2 * window.GLOW_EXTENT)
            self.assertEqual(window._orb.mapToGlobal(window._orb.rect().topLeft()), orb_position)

            window._edge = "bottom"
            window.move(
                screen.right() - window.ORB_SIZE + 1 - window.GLOW_EXTENT,
                screen.bottom() - window.ORB_SIZE + 1 - window.GLOW_EXTENT,
            )
            window._layout_for_edge()
            orb_position = window._orb.mapToGlobal(window._orb.rect().topLeft())
            window._expand()
            self.wait_for_animation(window)
            self.assertEqual(window._volume_capsule.height(), 50)
            self.assertLess(window._controls.geometry().right(), window._orb.geometry().left())
            self.assertLess(window._window_actions.geometry().bottom(), window._orb.geometry().top())
            self.assertEqual(window._volume_capsule.height(), 50)
            self.assertEqual(window._orb.mapToGlobal(window._orb.rect().topLeft()), orb_position)
        finally:
            self.close_window(window)


class CaptureWorkerShutdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_failed_listener_shutdown_does_not_signal_completion(self) -> None:
        capture = Mock()
        capture.running = True
        capture.stop.side_effect = RuntimeError("listener still active")
        music = Mock()
        music.running = False
        stopped = []
        failed = []

        with (
            patch("ragbaarhci.ui.InputCapture", return_value=capture),
            patch("ragbaarhci.ui.MusicPlayback", return_value=music),
        ):
            worker = CaptureWorker()
            worker.stopped.connect(lambda: stopped.append(True))
            worker.shutdown_failed.connect(lambda message, active: failed.append((message, active)))
            worker.shutdown()

        self.assertEqual(stopped, [])
        self.assertEqual(failed, [("input listener error: listener still active", True)])
        music.stop.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
