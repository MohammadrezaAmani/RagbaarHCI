from __future__ import annotations

import signal
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QCloseEvent, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ragbaarhci.input_capture import CapturedInput, InputCapture
from ragbaarhci.music_playback import MusicPlayback


class CaptureWorker(QObject):
    """Own the listeners on a Qt worker thread, keeping the UI responsive."""

    event_received = Signal(str, str, str, str)
    status_changed = Signal(str, bool)
    stopped = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._capture = InputCapture()
        self._music = MusicPlayback()
        self._health_timer = QTimer(self)
        self._health_timer.setInterval(500)
        self._health_timer.timeout.connect(self._check_health)

    @Slot(int)
    def set_tempo(self, bpm: int) -> None:
        self._music.set_tempo(bpm)

    @Slot(int)
    def set_instrument(self, selection: int) -> None:
        self._music.set_instrument(selection)

    @Slot(int)
    def set_volume(self, percent: int) -> None:
        self._music.set_volume(percent)

    @Slot()
    def start_listening(self) -> None:
        try:
            self._capture.start(self._on_captured_event)
        except Exception as error:
            active = self._capture.running
            if active:
                self._health_timer.start()
            self.status_changed.emit(str(error), active)
            return

        self._health_timer.start()
        self.status_changed.emit("Listening · starting Pop909 instruments", True)
        try:
            self._music.start(
                lambda message: self.status_changed.emit(message, self._capture.running)
            )
        except Exception as error:
            self.status_changed.emit(f"Listening · sound unavailable: {error}", True)

    @Slot()
    def stop_listening(self) -> None:
        self._health_timer.stop()
        errors: list[str] = []
        try:
            self._capture.stop()
        except Exception as error:
            errors.append(f"input listener error: {error}")
        try:
            self._music.stop()
        except Exception as error:
            errors.append(f"music worker error: {error}")

        active = self._capture.running
        if active:
            self._health_timer.start()
        message = "; ".join(errors) if errors else "Listening paused"
        self.status_changed.emit(message, active)

    @Slot()
    def shutdown(self) -> None:
        self._health_timer.stop()
        errors: list[str] = []
        try:
            self._capture.stop()
        except Exception as error:
            errors.append(f"input listener error: {error}")
        try:
            self._music.stop()
        except Exception as error:
            errors.append(f"music worker error: {error}")
        if errors:
            self.status_changed.emit(f"Shutdown: {'; '.join(errors)}", False)
        self.stopped.emit()

    def _on_captured_event(self, captured: CapturedInput) -> None:
        self.event_received.emit(
            captured.summary,
            captured.identifier,
            captured.action,
            captured.event_class,
        )
        self._music.submit(captured)

    @Slot()
    def _check_health(self) -> None:
        try:
            self._capture.check_health()
        except Exception as error:
            self._health_timer.stop()
            try:
                self._capture.stop()
            except Exception as stop_error:
                error = RuntimeError(f"{error}; cleanup also failed: {stop_error}")
            try:
                self._music.stop()
            except Exception as stop_error:
                error = RuntimeError(f"{error}; music cleanup also failed: {stop_error}")
            active = self._capture.running
            if active:
                self._health_timer.start()
            self.status_changed.emit(f"Listening unavailable: {error}", active)


class RagbaarWindow(QWidget):
    start_requested = Signal()
    stop_requested = Signal()
    shutdown_requested = Signal()
    tempo_requested = Signal(int)
    instrument_requested = Signal(int)
    volume_requested = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._listening = False
        self._listening_requested = False
        self._shutdown_requested = False
        self._allow_close = False
        self._details_expanded = False
        self._drag_offset: QPoint | None = None

        self.setWindowTitle("RagbaarHCI")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(390, 224)
        self._build_ui()
        self._apply_style()
        self._install_drag_targets()
        self.move(80, 80)

        self._thread = QThread(self)
        self._worker = CaptureWorker()
        self._worker.moveToThread(self._thread)
        self.start_requested.connect(self._worker.start_listening)
        self.stop_requested.connect(self._worker.stop_listening)
        self.tempo_requested.connect(self._worker.set_tempo)
        self.instrument_requested.connect(self._worker.set_instrument)
        self.volume_requested.connect(self._worker.set_volume)
        self.shutdown_requested.connect(self._worker.shutdown)
        self._worker.event_received.connect(self._show_event)
        self._active_triggers: dict[str, str] = {}
        self._trigger_expirations: dict[str, float] = {}
        self._trigger_timer = QTimer(self)
        self._trigger_timer.setInterval(100)
        self._trigger_timer.timeout.connect(self._expire_triggers)
        self._trigger_timer.start()
        self._worker.status_changed.connect(self._set_status)
        self._worker.stopped.connect(
            self._thread.quit,
            Qt.ConnectionType.DirectConnection,
        )
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._finish_close)
        self._thread.start()

    def _build_ui(self) -> None:
        self._surface = QFrame(self)
        self._surface.setObjectName("surface")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self._surface)

        surface_layout = QVBoxLayout(self._surface)
        surface_layout.setContentsMargins(18, 15, 18, 17)
        surface_layout.setSpacing(12)

        self._title_bar = QWidget()
        title_layout = QHBoxLayout(self._title_bar)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(8)

        self._brand_mark = QLabel("R")
        self._brand_mark.setObjectName("brandMark")
        self._brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._brand = QLabel("RAGBAAR")
        self._brand.setObjectName("brand")
        self._subtitle = QLabel("HCI")
        self._subtitle.setObjectName("subtitle")
        title_layout.addWidget(self._brand_mark)
        title_layout.addWidget(self._brand)
        title_layout.addWidget(self._subtitle)
        title_layout.addStretch(1)

        self._collapse_button = self._make_control_button("−", "Collapse overlay")
        self._collapse_button.clicked.connect(self._collapse)
        self._close_button = self._make_control_button("×", "Close RagbaarHCI")
        self._close_button.setObjectName("closeButton")
        self._close_button.clicked.connect(self.close)
        title_layout.addWidget(self._collapse_button)
        title_layout.addWidget(self._close_button)
        surface_layout.addWidget(self._title_bar)

        self._details = QWidget()
        details_layout = QVBoxLayout(self._details)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(8)

        self._status_row = QHBoxLayout()
        self._status_row.setSpacing(8)
        self._status_dot = QLabel("●")
        self._status_dot.setObjectName("statusDot")
        self._status_text = QLabel("Paused")
        self._status_text.setObjectName("statusText")
        self._status_row.addWidget(self._status_dot)
        self._status_row.addWidget(self._status_text)
        self._status_row.addStretch(1)
        details_layout.addLayout(self._status_row)

        tempo_row = QHBoxLayout()
        tempo_row.setSpacing(9)
        tempo_heading = QLabel("TEMPO")
        tempo_heading.setObjectName("eyebrow")
        self._tempo_slider = QSlider(Qt.Orientation.Horizontal)
        self._tempo_slider.setRange(
            MusicPlayback.minimum_tempo_bpm,
            MusicPlayback.maximum_tempo_bpm,
        )
        self._tempo_slider.setValue(MusicPlayback.default_tempo_bpm)
        self._tempo_slider.setSingleStep(1)
        self._tempo_slider.setPageStep(5)
        self._tempo_slider.setTickInterval(20)
        self._tempo_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self._tempo_slider.setAccessibleName("Tempo in beats per minute")
        self._tempo_slider.setToolTip("Adjust the generated music tempo")
        self._tempo_slider.valueChanged.connect(self._update_tempo_label)
        self._tempo_slider.valueChanged.connect(self.tempo_requested)
        self._tempo_value = QLabel(f"{MusicPlayback.default_tempo_bpm} BPM")
        self._tempo_value.setObjectName("tempoValue")
        self._tempo_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        tempo_row.addWidget(tempo_heading)
        tempo_row.addWidget(self._tempo_slider, 1)
        tempo_row.addWidget(self._tempo_value)
        surface_layout.addLayout(tempo_row)

        volume_row = QHBoxLayout()
        volume_row.setSpacing(9)
        volume_heading = QLabel("VOLUME")
        volume_heading.setObjectName("eyebrow")
        self._volume_slider = QSlider(Qt.Orientation.Horizontal)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setValue(100)
        self._volume_slider.setSingleStep(1)
        self._volume_slider.setPageStep(5)
        self._volume_slider.setAccessibleName("RagbaarHCI output volume")
        self._volume_slider.setToolTip("Adjust RagbaarHCI playback volume")
        self._volume_slider.valueChanged.connect(self._update_volume_label)
        self._volume_slider.valueChanged.connect(self.volume_requested)
        self._volume_value = QLabel("100%")
        self._volume_value.setObjectName("tempoValue")
        self._volume_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        volume_row.addWidget(volume_heading)
        volume_row.addWidget(self._volume_slider, 1)
        volume_row.addWidget(self._volume_value)
        surface_layout.addLayout(volume_row)

        self._event_card = QFrame()
        self._event_card.setObjectName("eventCard")
        event_layout = QVBoxLayout(self._event_card)
        event_layout.setContentsMargins(13, 10, 13, 11)
        event_layout.setSpacing(5)
        triggers_heading = QLabel("ACTIVE TRIGGERS")
        triggers_heading.setObjectName("eyebrow")
        self._event_text = QLabel("No active triggers")
        self._event_text.setObjectName("eventText")
        self._event_text.setWordWrap(True)
        event_layout.addWidget(triggers_heading)
        event_layout.addWidget(self._event_text)
        details_layout.addWidget(self._event_card)
        self._privacy = QLabel("Key IDs only · no typed text stored")
        self._privacy.setObjectName("privacy")
        details_layout.addWidget(self._privacy)
        surface_layout.addWidget(self._details)
        self._details.hide()

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self._more_button = QPushButton("⌄ More")
        self._more_button.setObjectName("moreButton")
        self._more_button.setToolTip("Show status and active triggers")
        self._more_button.clicked.connect(self._toggle_details)
        footer.addWidget(self._more_button)
        self._instrument_selector = QComboBox()
        self._instrument_selector.setObjectName("instrumentSelector")
        self._instrument_selector.setFixedWidth(132)
        self._instrument_selector.setAccessibleName("Generated instrument")
        self._instrument_selector.setToolTip("Choose the sound used for generated notes")
        for name, _engine_index, _preset in MusicPlayback.instrument_options:
            self._instrument_selector.addItem(name)
        self._instrument_selector.currentIndexChanged.connect(self.instrument_requested)
        footer.addWidget(self._instrument_selector)
        footer.addStretch(1)
        self._toggle_button = QPushButton("Start listening")
        self._toggle_button.setObjectName("toggleButton")
        self._toggle_button.clicked.connect(self._toggle_listening)
        footer.addWidget(self._toggle_button)
        surface_layout.addLayout(footer)

        self._collapsed = QWidget(self)
        self._collapsed.setObjectName("collapsed")
        compact_layout = QHBoxLayout(self._collapsed)
        compact_layout.setContentsMargins(9, 7, 9, 7)
        compact_layout.setSpacing(7)
        self._compact_mark = QLabel("R")
        self._compact_mark.setObjectName("compactMark")
        self._compact_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._compact_dot = QLabel("●")
        self._compact_dot.setObjectName("compactDot")
        compact_layout.addWidget(self._compact_mark)
        compact_layout.addWidget(self._compact_dot)
        self._expand_button = QPushButton("↗")
        self._expand_button.setObjectName("expandButton")
        self._expand_button.setToolTip("Expand overlay")
        self._expand_button.clicked.connect(self._expand)
        compact_layout.addWidget(self._expand_button)
        self._collapsed.hide()

    @staticmethod
    def _make_control_button(text: str, tooltip: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("windowControl")
        button.setFixedSize(27, 27)
        button.setToolTip(tooltip)
        return button

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QWidget { color: #e8edf5; font-family: 'Segoe UI'; }
            QFrame#surface, QWidget#collapsed {
                background-color: rgba(19, 25, 35, 244);
                border: 1px solid rgba(105, 126, 153, 110);
                border-radius: 16px;
            }
            QLabel#brandMark, QLabel#compactMark {
                background: #83e0b1; color: #14251e; border-radius: 9px;
                font-size: 15px; font-weight: 800;
            }
            QLabel#brandMark { min-width: 29px; max-width: 29px; min-height: 29px; max-height: 29px; }
            QLabel#compactMark { min-width: 33px; max-width: 33px; min-height: 33px; max-height: 33px; }
            QLabel#brand { font-size: 13px; font-weight: 800; letter-spacing: 1px; }
            QLabel#subtitle, QLabel#eyebrow, QLabel#privacy { color: #8b98aa; }
            QLabel#subtitle { font-size: 11px; font-weight: 700; }
            QLabel#eyebrow { font-size: 9px; font-weight: 700; letter-spacing: 1px; }
            QLabel#statusText { color: #a9b5c4; font-size: 11px; }
            QLabel#statusDot, QLabel#compactDot { color: #738094; font-size: 12px; }
            QLabel#tempoValue { color: #e8edf5; font-size: 11px; font-weight: 700; min-width: 55px; }
            QLabel#eventText { color: #edf2f8; font-size: 13px; font-weight: 600; }
            QLabel#privacy { font-size: 10px; }
            QFrame#eventCard {
                background-color: rgba(255, 255, 255, 9);
                border: 1px solid rgba(130, 150, 177, 35); border-radius: 10px;
            }
            QPushButton#windowControl {
                background: rgba(255, 255, 255, 12); border: 0;
                border-radius: 8px; color: #b9c3d0; font-size: 17px;
            }
            QPushButton#windowControl:hover { background: rgba(255, 255, 255, 24); }
            QPushButton#closeButton:hover { background: #b74750; color: white; }
            QPushButton#toggleButton {
                background: #83e0b1; border: 0; border-radius: 9px;
                color: #14251e; font-size: 11px; font-weight: 700;
                padding: 9px 13px;
            }
            QPushButton#toggleButton:hover { background: #9aebc2; }
            QPushButton#toggleButton:disabled { background: #53665d; color: #c2cec8; }
            QPushButton#moreButton {
                background: rgba(255, 255, 255, 12); border: 0; border-radius: 8px;
                color: #b9c3d0; font-size: 10px; font-weight: 600; padding: 8px 10px;
            }
            QPushButton#moreButton:hover { background: rgba(255, 255, 255, 24); color: #e8edf5; }
            QComboBox#instrumentSelector {
                background: rgba(255, 255, 255, 12); border: 1px solid rgba(130, 150, 177, 35);
                border-radius: 8px; color: #e8edf5; font-size: 10px; padding: 7px 8px;
            }
            QComboBox#instrumentSelector::drop-down { border: 0; width: 20px; }
            QComboBox#instrumentSelector QAbstractItemView {
                background: #202a38; color: #e8edf5; selection-background-color: #365846;
                border: 1px solid rgba(130, 150, 177, 70);
            }
            QPushButton#expandButton {
                background: transparent; border: 0; color: #dce5ef;
                font-size: 16px; font-weight: 700; min-width: 24px; min-height: 28px;
            }
            QPushButton#expandButton:hover { color: #83e0b1; }
            QSlider::groove:horizontal {
                background: rgba(255, 255, 255, 28); height: 4px; border-radius: 2px;
            }
            QSlider::sub-page:horizontal { background: #83e0b1; border-radius: 2px; }
            QSlider::add-page:horizontal { background: rgba(255, 255, 255, 15); border-radius: 2px; }
            QSlider::handle:horizontal {
                background: #83e0b1; width: 12px; margin: -5px 0; border-radius: 6px;
            }
            QSlider::handle:horizontal:hover { background: #a1f0c8; }
            QSlider::handle:horizontal:pressed { background: #d0ffe6; }
            """
        )

    def _install_drag_targets(self) -> None:
        self._drag_targets = (
            self._title_bar,
            self._brand_mark,
            self._brand,
            self._subtitle,
            self._collapsed,
            self._compact_mark,
            self._compact_dot,
        )
        for widget in self._drag_targets:
            widget.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched in self._drag_targets:
            if event.type() == QEvent.Type.MouseButtonPress:
                mouse_event = event
                if isinstance(mouse_event, QMouseEvent) and mouse_event.button() == Qt.MouseButton.LeftButton:
                    self._drag_offset = mouse_event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    return True
            elif event.type() == QEvent.Type.MouseMove and self._drag_offset is not None:
                mouse_event = event
                if isinstance(mouse_event, QMouseEvent) and mouse_event.buttons() & Qt.MouseButton.LeftButton:
                    self.move(mouse_event.globalPosition().toPoint() - self._drag_offset)
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self._drag_offset = None
        return super().eventFilter(watched, event)

    @Slot()
    def _toggle_listening(self) -> None:
        if self._listening_requested:
            self._listening_requested = False
            self._toggle_button.setText("Pausing…")
            self._toggle_button.setEnabled(False)
            self.stop_requested.emit()
        else:
            self._listening_requested = True
            self._toggle_button.setText("Starting…")
            self._toggle_button.setEnabled(False)
            self.start_requested.emit()

    @Slot(int)
    def _update_tempo_label(self, bpm: int) -> None:
        self._tempo_value.setText(f"{bpm} BPM")

    @Slot(int)
    def _update_volume_label(self, percent: int) -> None:
        self._volume_value.setText(f"{percent}%")

    @Slot(str, bool)
    def _set_status(self, message: str, listening: bool) -> None:
        self._listening = listening
        self._listening_requested = listening
        if not listening:
            self._active_triggers.clear()
            self._trigger_expirations.clear()
            self._render_active_triggers()
        self._status_text.setText(message)
        active_color = "#83e0b1" if listening else "#738094"
        self._status_dot.setStyleSheet(f"color: {active_color};")
        self._compact_dot.setStyleSheet(f"color: {active_color};")
        self._toggle_button.setEnabled(True)
        self._toggle_button.setText("Pause listening" if listening else "Start listening")

    @Slot(str, str, str, str)
    def _show_event(self, summary: str, identifier: str, action: str, event_class: str) -> None:
        if not self._listening:
            return
        now = time.monotonic()
        if action == "release":
            self._active_triggers.pop(identifier, None)
            self._trigger_expirations.pop(identifier, None)
        elif action == "onset" or action == "pulse":
            if event_class.startswith("mousemove_"):
                label = f"Mouse {event_class.removeprefix('mousemove_')}"
            elif event_class.startswith("scroll_"):
                label = f"Scroll {event_class.removeprefix('scroll_')}"
            else:
                label = summary.partition(" ·")[0]
            self._active_triggers[identifier] = label
            if action == "pulse":
                self._trigger_expirations[identifier] = now + 0.30
            elif event_class.startswith("mousemove"):
                self._trigger_expirations[identifier] = now + 0.45
            else:
                self._trigger_expirations.pop(identifier, None)
        elif action == "hold" and identifier == "mouse_move":
            self._trigger_expirations[identifier] = now + 0.45
        self._render_active_triggers()

    @Slot()
    def _expire_triggers(self) -> None:
        now = time.monotonic()
        expired = [key for key, deadline in self._trigger_expirations.items() if deadline <= now]
        for key in expired:
            self._trigger_expirations.pop(key, None)
            self._active_triggers.pop(key, None)
        if expired:
            self._render_active_triggers()

    def _render_active_triggers(self) -> None:
        labels = list(dict.fromkeys(self._active_triggers.values()))
        self._event_text.setText(" · ".join(labels) if labels else "No active triggers")

    @Slot()
    def _toggle_details(self) -> None:
        self._details_expanded = not self._details_expanded
        self._details.setVisible(self._details_expanded)
        self._more_button.setText("^ Less" if self._details_expanded else "⌄ More")
        self._more_button.setToolTip(
            "Hide status and active triggers"
            if self._details_expanded
            else "Show status and active triggers"
        )
        self._surface.layout().invalidate()
        self._surface.layout().activate()
        self.layout().invalidate()
        self.layout().activate()
        if self._surface.isVisible():
            height = 314 if self._details_expanded else 224
            self.setFixedSize(390, height)
            self._surface.setGeometry(self.rect())

    @Slot()
    def _collapse(self) -> None:
        self._surface.hide()
        self.setFixedSize(104, 62)
        self._collapsed.setGeometry(self.rect())
        self._collapsed.show()
        self._collapsed.raise_()

    @Slot()
    def _expand(self) -> None:
        self._collapsed.hide()
        self.setFixedSize(390, 314 if self._details_expanded else 224)
        self._surface.show()

    @Slot()
    def _finish_close(self) -> None:
        self._allow_close = True
        self.close()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._allow_close:
            event.accept()
            return
        if not self._shutdown_requested:
            self._shutdown_requested = True
            self.setEnabled(False)
            self.shutdown_requested.emit()
        event.ignore()


def run() -> int:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("RagbaarHCI")
    app.setQuitOnLastWindowClosed(True)
    window = RagbaarWindow()
    interrupt_timer = QTimer(app)
    interrupt_timer.setInterval(100)
    interrupt_timer.timeout.connect(lambda: None)
    previous_sigint_handler = signal.getsignal(signal.SIGINT)

    def handle_sigint(_signum: int, _frame: object) -> None:
        window.close()

    signal.signal(signal.SIGINT, handle_sigint)
    interrupt_timer.start()
    window.show()
    try:
        return app.exec()
    finally:
        interrupt_timer.stop()
        signal.signal(signal.SIGINT, previous_sigint_handler)
