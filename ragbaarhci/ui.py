from __future__ import annotations

import signal

from PySide6.QtCore import QEvent, QObject, QPoint, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QCloseEvent, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ragbaarhci.input_capture import CapturedInput, InputCapture
from ragbaarhci.music_playback import MusicPlayback


class CaptureWorker(QObject):
    """Own the listeners on a Qt worker thread, keeping the UI responsive."""

    event_received = Signal(str)
    status_changed = Signal(str, bool)
    stopped = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._capture = InputCapture()
        self._music = MusicPlayback()
        self._health_timer = QTimer(self)
        self._health_timer.setInterval(500)
        self._health_timer.timeout.connect(self._check_health)

    @Slot()
    def start_monitoring(self) -> None:
        try:
            self._capture.start(self._on_captured_event)
        except Exception as error:
            active = self._capture.running
            if active:
                self._health_timer.start()
            self.status_changed.emit(str(error), active)
            return

        self._health_timer.start()
        self.status_changed.emit("Monitoring active · starting LSTM audio", True)
        try:
            self._music.start(
                lambda message: self.status_changed.emit(message, self._capture.running)
            )
        except Exception as error:
            self.status_changed.emit(f"Monitoring active · music unavailable: {error}", True)

    @Slot()
    def stop_monitoring(self) -> None:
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
        message = "; ".join(errors) if errors else "Monitoring stopped"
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
        self.event_received.emit(captured.summary)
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
            self.status_changed.emit(f"Capture failed: {error}", active)


class RagbaarWindow(QWidget):
    start_requested = Signal()
    stop_requested = Signal()
    shutdown_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._monitoring = False
        self._monitoring_requested = False
        self._shutdown_requested = False
        self._allow_close = False
        self._drag_offset: QPoint | None = None

        self.setWindowTitle("RagbaarHCI")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(390, 250)
        self._build_ui()
        self._apply_style()
        self._install_drag_targets()
        self.move(80, 80)

        self._thread = QThread(self)
        self._worker = CaptureWorker()
        self._worker.moveToThread(self._thread)
        self.start_requested.connect(self._worker.start_monitoring)
        self.stop_requested.connect(self._worker.stop_monitoring)
        self.shutdown_requested.connect(self._worker.shutdown)
        self._worker.event_received.connect(self._show_event)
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

        self._status_row = QHBoxLayout()
        self._status_row.setSpacing(8)
        self._status_dot = QLabel("●")
        self._status_dot.setObjectName("statusDot")
        self._status_text = QLabel("Monitoring stopped")
        self._status_text.setObjectName("statusText")
        self._status_row.addWidget(self._status_dot)
        self._status_row.addWidget(self._status_text)
        self._status_row.addStretch(1)
        surface_layout.addLayout(self._status_row)

        self._event_card = QFrame()
        self._event_card.setObjectName("eventCard")
        event_layout = QVBoxLayout(self._event_card)
        event_layout.setContentsMargins(13, 10, 13, 11)
        event_layout.setSpacing(5)
        latest = QLabel("LATEST INPUT")
        latest.setObjectName("eyebrow")
        self._event_text = QLabel("Start monitoring to capture input")
        self._event_text.setObjectName("eventText")
        self._event_text.setWordWrap(True)
        event_layout.addWidget(latest)
        event_layout.addWidget(self._event_text)
        surface_layout.addWidget(self._event_card)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self._privacy = QLabel("Key IDs only · no typed text stored")
        self._privacy.setObjectName("privacy")
        footer.addWidget(self._privacy, 1)
        self._toggle_button = QPushButton("Start monitoring")
        self._toggle_button.setObjectName("toggleButton")
        self._toggle_button.clicked.connect(self._toggle_monitoring)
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
            QPushButton#expandButton {
                background: transparent; border: 0; color: #dce5ef;
                font-size: 16px; font-weight: 700; min-width: 24px; min-height: 28px;
            }
            QPushButton#expandButton:hover { color: #83e0b1; }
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
    def _toggle_monitoring(self) -> None:
        if self._monitoring_requested:
            self._monitoring_requested = False
            self._toggle_button.setText("Stopping…")
            self._toggle_button.setEnabled(False)
            self.stop_requested.emit()
        else:
            self._monitoring_requested = True
            self._toggle_button.setText("Starting…")
            self._toggle_button.setEnabled(False)
            self.start_requested.emit()

    @Slot(str, bool)
    def _set_status(self, message: str, monitoring: bool) -> None:
        self._monitoring = monitoring
        self._monitoring_requested = monitoring
        self._status_text.setText(message)
        active_color = "#83e0b1" if monitoring else "#738094"
        self._status_dot.setStyleSheet(f"color: {active_color};")
        self._compact_dot.setStyleSheet(f"color: {active_color};")
        self._toggle_button.setEnabled(True)
        self._toggle_button.setText("Stop monitoring" if monitoring else "Start monitoring")

    @Slot(str)
    def _show_event(self, summary: str) -> None:
        self._event_text.setText(summary)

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
        self.setFixedSize(390, 250)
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
