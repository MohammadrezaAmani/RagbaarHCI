from __future__ import annotations

import os
import signal
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QEvent, QMimeData, QObject,
    QParallelAnimationGroup, QPoint, QPropertyAnimation, QRect, QSize, QThread,
    QTimer, Qt, Signal, Slot,
)
from PySide6.QtGui import (
    QAction, QCloseEvent, QColor, QCursor, QDrag, QIcon, QImageReader, QLinearGradient,
    QMouseEvent, QPainter, QPainterPath, QPalette, QPixmap,
)
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QDialog, QFrame, QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel, QLayout, QLayoutItem,
    QButtonGroup, QComboBox, QMenu, QPushButton, QRadioButton,
    QSlider, QSystemTrayIcon, QToolTip, QVBoxLayout, QWidget,
)

from ragbaarhci.design_tokens import COLORS, SPACING, stylesheet
from ragbaarhci.input_capture import CapturedInput, InputCapture
from ragbaarhci.music_playback import JuceMidiOutputBridge, MusicPlayback


class CaptureWorker(QObject):
    """Own the listeners on a Qt worker thread, keeping the UI responsive."""

    event_received = Signal(str, str, str, str)
    status_changed = Signal(str, bool)
    shutdown_failed = Signal(str, bool)
    midi_outputs_changed = Signal(object, str)
    stopped = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._capture = InputCapture()
        self._music = MusicPlayback()
        self.global_input_supported = self._capture.global_listeners_supported
        # Set by the window: Wayland sessions hear nothing through global
        # hooks even when the listeners technically start.
        self.pad_preferred = False
        self._health_timer = QTimer(self)
        self._health_timer.setInterval(500)
        self._health_timer.timeout.connect(self._check_health)

    @Slot(int)
    def set_tempo(self, bpm: int) -> None:
        self._music.set_tempo(bpm)

    @Slot(str, int)
    def set_trigger_assignment(self, source: str, selection: int) -> None:
        self._music.set_trigger_assignment(source, selection)

    @Slot(int)
    def set_volume(self, percent: int) -> None:
        self._music.set_volume(percent)

    @Slot(str, str)
    def set_audio_output(self, mode: str, device_identifier: str) -> None:
        self._music.set_output_destination(mode, device_identifier)

    @Slot()
    def list_midi_outputs(self) -> None:
        try:
            devices = JuceMidiOutputBridge.available_devices()
        except Exception as error:
            self.midi_outputs_changed.emit([], str(error))
        else:
            self.midi_outputs_changed.emit(devices, "")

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
        if not self.global_input_supported:
            self.status_changed.emit(
                "Listening · global hooks unavailable — use the input pad", True,
            )
        elif self.pad_preferred:
            self.status_changed.emit(
                "Listening · Wayland blocks global input — use the input pad", True,
            )
        else:
            self.status_changed.emit("Listening · starting Pop909 instruments", True)
        try:
            self._music.start(
                lambda message: self.status_changed.emit(message, self._capture.running)
            )
        except Exception as error:
            self.status_changed.emit(f"Listening · sound unavailable: {error}", True)

    @Slot(str, str, str, str, str)
    def submit_synthetic_event(
        self,
        summary: str,
        source: str,
        action: str,
        identifier: str,
        event_class: str,
    ) -> None:
        """Forward an on-screen input-pad event through the capture pipeline."""
        self._capture.inject(CapturedInput(
            summary=summary,
            source=source,
            action=action,
            identifier=identifier,
            event_class=event_class,
        ))
        self.event_received.emit(summary, identifier, action, event_class)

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

        active = self._capture.running or self._music.running
        if self._capture.running:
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
        active = self._capture.running or self._music.running
        if errors or active:
            if self._capture.running:
                self._health_timer.start()
            message = "; ".join(errors) if errors else "Shutdown incomplete: a worker is still active"
            self.status_changed.emit(f"Shutdown: {message}", active)
            self.shutdown_failed.emit(message, active)
            return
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


class _LogoOrb(QPushButton):
    """Small translucent logo button with a softly dissolved dock-facing edge."""

    def __init__(self, pixmap: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap = pixmap
        self.edge = "left"
        self.setFixedSize(54, 54)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName("RagbaarHCI")
        self.setToolTip("RagbaarHCI")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addEllipse(self.rect().adjusted(1, 1, -1, -1))
        painter.setClipPath(shape)
        if self.edge == "left":
            glass = QLinearGradient(0, 0, self.width(), 0)
        elif self.edge == "right":
            glass = QLinearGradient(self.width(), 0, 0, 0)
        elif self.edge == "top":
            glass = QLinearGradient(0, 0, 0, self.height())
        else:
            glass = QLinearGradient(0, self.height(), 0, 0)
        glass.setColorAt(0.0, QColor(24, 31, 43, 18))
        glass.setColorAt(0.20, QColor(30, 39, 53, 115))
        glass.setColorAt(0.58, QColor(30, 39, 53, 232))
        glass.setColorAt(1.0, QColor(9, 13, 20, 248))
        painter.fillPath(shape, glass)
        painter.setClipping(False)
        painter.setPen(QColor(220, 235, 255, 72))
        painter.drawEllipse(self.rect().adjusted(1, 1, -2, -2))
        if not self._pixmap.isNull():
            logo = self._pixmap.scaled(
                34, 34, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap((self.width() - logo.width()) // 2,
                               (self.height() - logo.height()) // 2, logo)


class _TriggerCard(QFrame):
    mime_type = "application/x-ragbaar-trigger"

    def __init__(self, source: str, title: str, icon: QPixmap) -> None:
        super().__init__()
        self.source = source
        self.title = title
        self.selection: int | None = None
        self.assignment_changed: Callable[[str, int], None] | None = None
        self._drag_start: QPoint | None = None
        self.setObjectName("triggerCard")
        self.setFixedHeight(36)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(f"Drag {title} to an instrument")
        self.setAccessibleName(f"{title} trigger; draggable")
        self._drag_enabled = True
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 4, 10, 4)
        row.setSpacing(8)
        glyph = QLabel()
        glyph.setObjectName("triggerIcon")
        glyph.setFixedSize(20, 20)
        glyph.setPixmap(icon.scaled(
            18, 18, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))
        glyph.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        name = QLabel(title)
        name.setObjectName("triggerTitle")
        name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(glyph)
        row.addWidget(name)
        self.setFixedWidth(row.sizeHint().width())

    def set_drag_enabled(self, enabled: bool) -> None:
        self._drag_enabled = bool(enabled)
        self.setEnabled(self._drag_enabled)
        self.setCursor(
            Qt.CursorShape.OpenHandCursor if self._drag_enabled
            else Qt.CursorShape.ForbiddenCursor
        )
        if self._drag_enabled:
            self.setToolTip(f"Drag {self.title} to an instrument")
            self.setAccessibleName(f"{self.title} trigger; draggable")
        else:
            self.setToolTip("Pause music generation to reassign triggers")
            self.setAccessibleName(f"{self.title} trigger; assignment unavailable while playing")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._drag_enabled and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            not self._drag_enabled
            or self._drag_start is None
            or not event.buttons() & Qt.MouseButton.LeftButton
            or (event.position().toPoint() - self._drag_start).manhattanLength()
            < QApplication.startDragDistance()
        ):
            super().mouseMoveEvent(event)
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(self.mime_type, self.source.encode("utf-8"))
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)
        self._drag_start = None

    def keyPressEvent(self, event) -> None:
        if self.selection is not None and self.assignment_changed is not None:
            if event.key() == Qt.Key.Key_Up:
                self.assignment_changed(self.source, max(0, self.selection - 1))
                event.accept()
                return
            if event.key() == Qt.Key.Key_Down:
                self.assignment_changed(
                    self.source,
                    min(len(MusicPlayback.instrument_options) - 1, self.selection + 1),
                )
                event.accept()
                return
        super().keyPressEvent(event)


class _FlowLayout(QLayout):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setContentsMargins(6, 6, 6, 6)
        self.setSpacing(8)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientations:
        return Qt.Orientations()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        left, top, right, bottom = self.getContentsMargins()
        return size + QSize(left + right, top + bottom)

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        left, top, right, bottom = self.getContentsMargins()
        content = rect.adjusted(left, top, -right, -bottom)
        x = content.x()
        y = content.y()
        line_height = 0
        horizontal_spacing = self.spacing()
        vertical_spacing = self.spacing()

        for item in self._items:
            size = item.sizeHint()
            next_x = x + size.width() + horizontal_spacing
            if line_height and next_x - horizontal_spacing > content.right() + 1:
                x = content.x()
                y += line_height + vertical_spacing
                next_x = x + size.width() + horizontal_spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), size))
            x = next_x
            line_height = max(line_height, size.height())

        return y + line_height + bottom - rect.y()


class _InstrumentDropZone(QFrame):
    def __init__(self, selection: int, assignment_changed) -> None:
        super().__init__()
        self.selection = selection
        self.assignment_changed = assignment_changed
        self.setObjectName("assignmentDropZone")
        self.setAcceptDrops(True)
        self.flow = _FlowLayout(self)
        self.placeholder = QLabel("Drop triggers here")
        self.placeholder.setObjectName("dropHint")

    def _set_drop_active(self, active: bool) -> None:
        self.setProperty("dropActive", active)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(_TriggerCard.mime_type):
            self._set_drop_active(True)
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasFormat(_TriggerCard.mime_type):
            self._set_drop_active(True)
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_drop_active(False)
        event.accept()

    def dropEvent(self, event) -> None:
        self._set_drop_active(False)
        if not event.mimeData().hasFormat(_TriggerCard.mime_type):
            event.ignore()
            return
        source = bytes(event.mimeData().data(_TriggerCard.mime_type)).decode("utf-8")
        self.assignment_changed(source, self.selection)
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()


class _SettingsWindow(QDialog):
    trigger_cards = (
        ("keyboard", "Keyboard", "keyboard.png"),
        ("mouse_move", "Mouse movement", "mouse movement.png"),
        ("scroll", "Scroll", "mouse scroll.png"),
        ("mouse_click", "Mouse click", "mouse click.png"),
        ("accompaniment", "Accompaniment", "Accomp.png"),
    )
    instrument_titles = (
        "Piano (CH1)", "Bass (CH2)", "Violin (CH3)", "Elec Guitar (CH4)",
        "Sweep Pad (CH5)", "Elec Piano (CH6)",
    )
    instrument_icons = (
        "piano.png", "bass.png", "violin.png", "elec-guitar.png", "pad.png",
        "elec-piano.png",
    )

    def __init__(self, parent: RagbaarWindow, close_icon: QPixmap) -> None:
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("Ragbaar settings")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("settingsWindow")
        self.setMinimumWidth(750)
        self.setStyleSheet(stylesheet())
        self._icon_set = Path(__file__).resolve().parent / "assets" / "icons" / "set"
        self.trigger_assignments = dict(MusicPlayback.default_trigger_assignments)
        self._assignment_enabled = True
        self._cards = {
            source: _TriggerCard(
                source, title, parent._load_tinted_pixmap(self._icon_set / icon_name),
            )
            for source, title, icon_name in self.trigger_cards
        }
        for card in self._cards.values():
            card.assignment_changed = self._assignment_dropped
        self._drop_zones: list[_InstrumentDropZone] = []

        surface = QFrame(self)
        surface.setObjectName("surface")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(surface)
        layout = QVBoxLayout(surface)
        layout.setContentsMargins(
            SPACING["panel"],
            14,
            SPACING["panel"],
            14,
        )
        layout.setSpacing(0)

        header = QHBoxLayout()
        title = QLabel("RAGBAARHCI / SETTINGS")
        title.setObjectName("brand")
        header.addWidget(title)
        header.addStretch(1)
        dismiss = QPushButton()
        dismiss.setObjectName("windowControl")
        dismiss.setIcon(QIcon(close_icon))
        dismiss.setIconSize(QSize(16, 16))
        dismiss.setFixedSize(30, 30)
        dismiss.setAccessibleName("Close settings")
        dismiss.clicked.connect(self.hide)
        header.addWidget(dismiss)
        layout.addLayout(header)

        self.privacy_notice = QLabel(
            "Typed text is never read or saved. Input stays on your device—not online."
        )
        self.privacy_notice.setObjectName("privacyNotice")
        self.privacy_notice.setWordWrap(True)
        self.privacy_notice.setAccessibleName("Global input monitoring privacy notice")
        layout.addWidget(self.privacy_notice)

        self.tempo_slider = QSlider(Qt.Orientation.Horizontal)
        self.tempo_slider.setRange(MusicPlayback.minimum_tempo_bpm,
                                  MusicPlayback.maximum_tempo_bpm)
        self.tempo_slider.setValue(MusicPlayback.default_tempo_bpm)
        self.tempo_slider.setAccessibleName("Tempo in beats per minute")
        self.tempo_value = QLabel(f"{MusicPlayback.default_tempo_bpm} BPM")
        self.tempo_value.setObjectName("controlValue")
        self.tempo_value.setFixedWidth(64)
        self.tempo_value.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.tempo_slider.setFixedHeight(24)
        self.tempo_slider.valueChanged.connect(
            lambda value: self.tempo_value.setText(f"{value} BPM")
        )
        self.tempo_slider.valueChanged.connect(parent.tempo_requested)
        tempo_section = QVBoxLayout()
        tempo_section.setContentsMargins(0, 20, 0, 0)
        tempo_section.setSpacing(0)
        self._add_field(tempo_section, "TEMPO", self.tempo_slider, self.tempo_value)
        layout.addLayout(tempo_section)

        assignment_heading = QLabel("INSTRUMENT ASSIGNMENT")
        assignment_heading.setObjectName("eyebrow")
        self.assignment_table = QFrame()
        self.assignment_table.setObjectName("assignmentTable")
        table_layout = QVBoxLayout(self.assignment_table)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(0)
        self._instrument_identities: list[QWidget] = []
        for selection, (instrument_title, instrument_icon) in enumerate(
            zip(self.instrument_titles, self.instrument_icons)
        ):
            table_layout.addWidget(self._make_instrument_row(
                selection, instrument_title, instrument_icon,
            ))
        identity_width = max(identity.sizeHint().width() for identity in self._instrument_identities)
        for identity in self._instrument_identities:
            identity.setFixedWidth(identity_width)
        assignment_section = QVBoxLayout()
        assignment_section.setContentsMargins(0, 20, 0, 0)
        assignment_section.setSpacing(8)
        assignment_section.addWidget(assignment_heading)
        assignment_section.addWidget(self.assignment_table)
        layout.addLayout(assignment_section)
        self._render_assignment_cards()

        midi_output_heading = QLabel("CHOOSE MIDI OUTPUT")
        midi_output_heading.setObjectName("eyebrow")
        self.internal_output_radio = QRadioButton("RagbaarHCI internal Audio Engine")
        self.external_output_radio = QRadioButton("External")
        self.internal_output_radio.setAccessibleName("RagbaarHCI internal Audio Engine")
        self.external_output_radio.setAccessibleName("External MIDI output")
        self.output_mode_group = QButtonGroup(self)
        self.output_mode_group.setExclusive(True)
        self.output_mode_group.addButton(self.internal_output_radio)
        self.output_mode_group.addButton(self.external_output_radio)
        self.internal_output_radio.setChecked(True)
        output_choices = QHBoxLayout()
        output_choices.setContentsMargins(0, 0, 0, 0)
        output_choices.setSpacing(18)
        output_choices.addWidget(self.internal_output_radio)
        output_choices.addWidget(self.external_output_radio)
        output_choices.addStretch(1)
        self.midi_output_combo = QComboBox()
        self.midi_output_combo.setObjectName("instrumentSelector")
        self.midi_output_combo.addItem("Select a MIDI output…", "")
        self.midi_output_combo.setAccessibleName("External MIDI output device")
        self.midi_output_combo.setEnabled(False)
        self.midi_output_status = QLabel("Internal audio engine selected")
        self.midi_output_status.setObjectName("privacy")
        output_section = QVBoxLayout()
        output_section.setContentsMargins(0, 20, 0, 0)
        output_section.setSpacing(8)
        output_section.addWidget(midi_output_heading)
        output_section.addLayout(output_choices)
        output_section.addWidget(self.midi_output_combo)
        output_section.addWidget(self.midi_output_status)
        layout.addLayout(output_section)
        self.output_mode = "internal"
        self.midi_output_identifier = ""
        self._output_controls_enabled = True
        self._midi_output_count = 0
        self.internal_output_radio.toggled.connect(
            lambda checked: checked and self._choose_output_mode("internal")
        )
        self.external_output_radio.toggled.connect(
            lambda checked: checked and self._choose_output_mode("external")
        )
        self.midi_output_combo.currentIndexChanged.connect(
            self._midi_output_selected
        )

        self.status_heading = QLabel("ENGINE STATUS")
        self.status_heading.setObjectName("eyebrow")
        self.status_text = QLabel("Paused")
        self.status_text.setObjectName("statusText")
        self.status_text.setWordWrap(True)
        layout.addWidget(self.status_heading)
        layout.addWidget(self.status_text)
        self.status_heading.hide()
        self.status_text.hide()

        trigger_heading = QLabel("ACTIVE TRIGGERS")
        trigger_heading.setObjectName("eyebrow")
        self.trigger_text = QLabel("No active triggers")
        self.trigger_text.setObjectName("eventText")
        self.trigger_text.setWordWrap(True)
        trigger_section = QVBoxLayout()
        trigger_section.setContentsMargins(0, 20, 0, 0)
        trigger_section.setSpacing(8)
        trigger_section.addWidget(trigger_heading)
        trigger_section.addWidget(self.trigger_text)
        layout.addLayout(trigger_section)

    def set_assignment_enabled(self, enabled: bool) -> None:
        self._assignment_enabled = bool(enabled)
        for card in self._cards.values():
            card.set_drag_enabled(self._assignment_enabled)
        for zone in self._drop_zones:
            zone.setEnabled(self._assignment_enabled)

    def set_output_controls_enabled(self, enabled: bool) -> None:
        self._output_controls_enabled = bool(enabled)
        self.internal_output_radio.setEnabled(self._output_controls_enabled)
        self.external_output_radio.setEnabled(self._output_controls_enabled)
        self.midi_output_combo.setEnabled(
            self._output_controls_enabled
            and self.output_mode == "external"
            and self._midi_output_count > 0
        )

    def _choose_output_mode(self, mode: str) -> None:
        self.output_mode = mode
        if mode == "internal":
            self.midi_output_status.setText("Internal audio engine selected")
            self.parent().audio_output_requested.emit("internal", "")
            self.set_output_controls_enabled(self._output_controls_enabled)
            return

        self.midi_output_status.setText("Looking for MIDI outputs…")
        self.parent().audio_output_requested.emit(
            "external", self.midi_output_identifier,
        )
        self.parent().midi_outputs_requested.emit()
        self.set_output_controls_enabled(self._output_controls_enabled)

    def _midi_output_selected(self, index: int) -> None:
        identifier = self.midi_output_combo.itemData(index)
        if not identifier:
            return
        self.midi_output_identifier = str(identifier)
        self.midi_output_status.setText(
            f"MIDI output: {self.midi_output_combo.itemText(index)}"
        )
        self.parent().audio_output_requested.emit(
            "external", self.midi_output_identifier,
        )

    def set_midi_outputs(self, devices: list[tuple[str, str]], error: str = "") -> None:
        previous_identifier = self.midi_output_identifier
        self.midi_output_combo.blockSignals(True)
        self.midi_output_combo.clear()
        self.midi_output_combo.addItem("Select a MIDI output…", "")
        selected_index = 0
        for name, identifier in devices:
            self.midi_output_combo.addItem(name, identifier)
            if identifier == previous_identifier:
                selected_index = self.midi_output_combo.count() - 1
        self.midi_output_combo.setCurrentIndex(selected_index)
        self.midi_output_combo.blockSignals(False)
        self._midi_output_count = len(devices)

        if selected_index == 0 and previous_identifier:
            self.midi_output_identifier = ""
        if error:
            self.midi_output_status.setText("MIDI output detection is unavailable")
        elif not devices:
            self.midi_output_status.setText("No MIDI outputs detected")
        elif selected_index == 0:
            self.midi_output_status.setText("Choose a MIDI output")
        else:
            self.midi_output_status.setText(
                f"MIDI output: {self.midi_output_combo.currentText()}"
            )
            if self.output_mode == "external":
                self._midi_output_selected(selected_index)

        if self.output_mode == "external" and not self.midi_output_identifier:
            self.parent().audio_output_requested.emit("external", "")
        self.set_output_controls_enabled(self._output_controls_enabled)

    def _make_instrument_row(
        self, selection: int, title: str, icon: str,
    ) -> QFrame:
        row = QFrame()
        row.setObjectName("instrumentRow")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(12, 6, 10, 6)
        row_layout.setSpacing(8)
        identity = QWidget(row)
        identity_layout = QHBoxLayout(identity)
        identity_layout.setContentsMargins(0, 0, 0, 0)
        identity_layout.setSpacing(9)
        glyph = QLabel()
        glyph.setObjectName("instrumentIcon")
        glyph.setFixedSize(26, 26)
        instrument_pixmap = self.parent()._load_tinted_pixmap(self._icon_set / icon)
        glyph.setPixmap(instrument_pixmap.scaled(
            24, 24, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))
        name = QLabel(title)
        name.setObjectName("instrumentTitle")
        if selection == MusicPlayback.accompaniment_instrument:
            name.setToolTip("Generated accompaniment is assigned to Elec Piano by default")
        identity_layout.addWidget(glyph)
        identity_layout.addWidget(name, 1)
        self._instrument_identities.append(identity)
        zone = _InstrumentDropZone(selection, self._assignment_dropped)
        zone.setAccessibleName(f"{title} instrument assignment drop area")
        row_layout.addWidget(identity)
        row_layout.addWidget(zone, 1)
        self._drop_zones.append(zone)
        return row

    def _assignment_dropped(self, source: str, selection: int) -> None:
        if not self._assignment_enabled:
            return
        if self.trigger_assignments.get(source) == selection:
            return
        self.trigger_assignments[source] = selection
        self._render_assignment_cards()
        self.parent().assignment_requested.emit(source, selection)

    def _render_assignment_cards(self) -> None:
        for zone in self._drop_zones:
            while zone.flow.count():
                item = zone.flow.takeAt(0)
                if item is None:
                    break
                widget = item.widget()
                if widget is not None and widget is not zone.placeholder:
                    widget.hide()
        grouped: dict[int, list[_TriggerCard]] = {}
        for source, selection in self.trigger_assignments.items():
            card = self._cards[source]
            card.selection = selection
            grouped.setdefault(selection, []).append(card)
        for selection, zone in enumerate(self._drop_zones):
            cards = grouped.get(selection, [])
            if not cards:
                zone.flow.addWidget(zone.placeholder)
                zone.placeholder.show()
            else:
                zone.placeholder.hide()
                for card in cards:
                    card.setParent(zone)
                    zone.flow.addWidget(card)
                    card.show()

    @staticmethod
    def _add_field(layout: QVBoxLayout, title: str, control: QWidget,
                   value: QLabel | None = None) -> None:
        heading = QLabel(title)
        heading.setObjectName("eyebrow")
        heading.setFixedWidth(64)
        heading.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SPACING["control"])
        row.addWidget(heading)
        row.addWidget(control, 1)
        if value is not None:
            row.addWidget(value)
        layout.addLayout(row)


class _InfoWindow(QDialog):
    def __init__(self, parent: RagbaarWindow, close_icon: QPixmap) -> None:
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("RagbaarHCI info")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("infoWindow")
        self.setMinimumWidth(460)
        self.setStyleSheet(stylesheet())

        surface = QFrame(self)
        surface.setObjectName("surface")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(surface)
        layout = QVBoxLayout(surface)
        layout.setContentsMargins(SPACING["panel"], 14, SPACING["panel"], 14)
        layout.setSpacing(0)

        header = QHBoxLayout()
        title = QLabel("RAGBAARHCI / INFO")
        title.setObjectName("brand")
        header.addWidget(title)
        header.addStretch(1)
        self.dismiss_button = QPushButton()
        self.dismiss_button.setObjectName("windowControl")
        self.dismiss_button.setIcon(QIcon(close_icon))
        self.dismiss_button.setIconSize(QSize(16, 16))
        self.dismiss_button.setFixedSize(30, 30)
        self.dismiss_button.setAccessibleName("Close info")
        self.dismiss_button.clicked.connect(self.hide)
        header.addWidget(self.dismiss_button)
        layout.addLayout(header)

        link_color = COLORS["accent"]
        info_lines = (
            (
                "Creator: Poripouria",
                (
                    f'Creator: <a href="https://github.com/poripouria" '
                    f'style="color:{link_color};">Poripouria</a>'
                ),
            ),
            (
                "Repo: https://github.com/poripouria/RagbaarHCI",
                (
                    f'Repo: <a href="https://github.com/poripouria/RagbaarHCI" '
                    f'style="color:{link_color};">'
                    "https://github.com/poripouria/RagbaarHCI</a>"
                ),
            ),
            (
                "Main Project: Ragbaar",
                (
                    f'Main Project: <a href="https://github.com/poripouria/RagbaarNet" '
                    f'style="color:{link_color};">Ragbaar</a>'
                ),
            ),
            (
                "Version: RagbaarHCI v0.1.0-alpha",
                "Version: RagbaarHCI v0.1.0-alpha",
            ),
        )
        details = QVBoxLayout()
        details.setContentsMargins(0, 20, 0, 0)
        details.setSpacing(10)
        self.info_labels: list[QLabel] = []
        for accessible_name, rich_text in info_lines:
            line = QLabel(rich_text)
            line.setObjectName("infoText")
            line.setTextFormat(Qt.TextFormat.RichText)
            line.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            line.setOpenExternalLinks(True)
            line.setWordWrap(True)
            line.setAccessibleName(accessible_name)
            self.info_labels.append(line)
            details.addWidget(line)
        layout.addLayout(details)


class _InputPadWindow(QDialog):
    """On-screen stand-in for global input hooks.

    Emits the same coarse event records as the global listeners, so the music
    engine is unchanged. This keeps RagbaarHCI playable on Wayland-only or
    headless-restricted sessions where global hooks are blocked, and doubles
    as a manual performance pad on any platform.
    """

    synthetic_input = Signal(str, str, str, str, str)

    rose_layout = (
        ("NW", "N", "NE"),
        ("W", None, "E"),
        ("SW", "S", "SE"),
    )
    hold_repeat_ms = 280
    scroll_repeat_ms = 230
    key_count = 6

    def __init__(self, parent: "RagbaarWindow", close_icon: QPixmap) -> None:
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("RagbaarHCI input pad")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("inputPadWindow")
        self.setMinimumWidth(560)
        self.setStyleSheet(stylesheet())

        self._repeat_timer = QTimer(self)
        self._repeat_timer.timeout.connect(self._repeat_hold)
        self._repeat_target: tuple[str, str] | None = None

        surface = QFrame(self)
        surface.setObjectName("surface")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(surface)
        layout = QVBoxLayout(surface)
        layout.setContentsMargins(SPACING["panel"], 14, SPACING["panel"], 14)
        layout.setSpacing(SPACING["section"])

        header = QHBoxLayout()
        title = QLabel("RAGBAARHCI / INPUT PAD")
        title.setObjectName("padTitle")
        header.addWidget(title)
        header.addStretch(1)
        dismiss = QPushButton()
        dismiss.setObjectName("windowControl")
        dismiss.setIcon(QIcon(close_icon))
        dismiss.setIconSize(QSize(16, 16))
        dismiss.setFixedSize(30, 30)
        dismiss.setAccessibleName("Close input pad")
        dismiss.clicked.connect(self.hide)
        header.addWidget(dismiss)
        layout.addLayout(header)

        hint = QLabel(
            "Press-and-hold to play. Mirrors global keyboard, mouse, click, and "
            "scroll triggers when session hooks are unavailable (e.g. Wayland)."
        )
        hint.setObjectName("padHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        body = QHBoxLayout()
        body.setSpacing(SPACING["window"])

        rose = QGridLayout()
        rose.setSpacing(SPACING["tight"])
        for row, row_directions in enumerate(self.rose_layout):
            for column, direction in enumerate(row_directions):
                if direction is None:
                    center = QLabel("•")
                    center.setObjectName("padHint")
                    center.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    rose.addWidget(center, row, column)
                    continue
                rose.addWidget(self._make_direction_button(direction), row, column)
        movement_card = QFrame()
        movement_card.setObjectName("controlPanel")
        movement_layout = QVBoxLayout(movement_card)
        movement_layout.setContentsMargins(SPACING["control"], SPACING["control"], SPACING["control"], SPACING["control"])
        movement_layout.setSpacing(SPACING["control"])
        movement_title = QLabel("MOVEMENT / GESTURE")
        movement_title.setObjectName("eyebrow")
        movement_layout.addWidget(movement_title)
        movement_layout.addLayout(rose)
        body.addWidget(movement_card)

        triggers = QVBoxLayout()
        triggers.setSpacing(SPACING["section"])

        click_row = QHBoxLayout()
        click_row.setSpacing(SPACING["control"])
        for label, identifier, event_class in (
            ("LEFT", "mouse_left", "click_left"),
            ("RIGHT", "mouse_right", "click_right"),
        ):
            click_row.addWidget(self._make_trigger_button(
                label, "mouse_click", identifier, event_class,
                f"{label.title()} click · press",
                f"{label.title()} click · release",
            ))
        triggers.addLayout(click_row)

        scroll_row = QHBoxLayout()
        scroll_row.setSpacing(SPACING["control"])
        for label, direction in (("SCROLL ▲", "up"), ("SCROLL ▼", "down")):
            scroll_row.addWidget(self._make_scroll_button(label, direction))
        triggers.addLayout(scroll_row)

        keyboard_row = QHBoxLayout()
        keyboard_row.setSpacing(SPACING["control"])
        for index in range(1, self.key_count + 1):
            keyboard_row.addWidget(self._make_key_button(index), stretch=1)
        triggers.addLayout(keyboard_row)
        triggers.addStretch(1)

        trigger_card = QFrame()
        trigger_card.setObjectName("controlPanel")
        trigger_layout = QVBoxLayout(trigger_card)
        trigger_layout.setContentsMargins(SPACING["control"], SPACING["control"], SPACING["control"], SPACING["control"])
        trigger_layout.setSpacing(SPACING["section"])
        trigger_title = QLabel("KEYS / CLICK / SCROLL")
        trigger_title.setObjectName("eyebrow")
        trigger_layout.addWidget(trigger_title)
        trigger_layout.addLayout(triggers)
        body.addWidget(trigger_card, stretch=1)

        layout.addLayout(body)

    def _emit_event(
        self,
        source: str,
        action: str,
        identifier: str,
        event_class: str,
        summary: str,
    ) -> None:
        self.synthetic_input.emit(summary, source, action, identifier, event_class)

    def _make_direction_button(self, direction: str) -> QPushButton:
        button = QPushButton(direction)
        button.setObjectName("padButton")
        button.setFixedSize(52, 44)
        button.setAccessibleName(f"Mouse movement {direction}")
        button.pressed.connect(lambda direction=direction: self._start_movement(direction))
        button.released.connect(lambda direction=direction: self._stop_movement(direction))
        return button

    def _start_movement(self, direction: str) -> None:
        self._repeat_target = ("mouse_move", f"mousemove_{direction}")
        self._emit_event(
            "mouse_move", "onset", "mouse_move", f"mousemove_{direction}",
            f"Mouse movement · {direction}",
        )
        self._repeat_timer.start(self.hold_repeat_ms)

    def _stop_movement(self, direction: str) -> None:
        if self._repeat_target and self._repeat_target[1] == f"mousemove_{direction}":
            self._repeat_timer.stop()
            self._repeat_target = None
            self._emit_event(
                "mouse_move", "release", "mouse_move", f"mousemove_{direction}",
                "Mouse movement · stop",
            )

    def _repeat_hold(self) -> None:
        if self._repeat_target is None:
            self._repeat_timer.stop()
            return
        source, event_class = self._repeat_target
        self._emit_event(source, "hold", "mouse_move", event_class, "Mouse movement · hold")

    def _make_trigger_button(
        self,
        label: str,
        source: str,
        identifier: str,
        event_class: str,
        press_summary: str,
        release_summary: str,
    ) -> QPushButton:
        button = QPushButton(label)
        button.setObjectName("padButton")
        button.setMinimumHeight(44)
        button.setAccessibleName(label)
        button.pressed.connect(lambda: self._emit_event(
            source, "onset", identifier, event_class, press_summary,
        ))
        button.released.connect(lambda: self._emit_event(
            source, "release", identifier, event_class, release_summary,
        ))
        return button

    def _make_scroll_button(self, label: str, direction: str) -> QPushButton:
        button = QPushButton(label)
        button.setObjectName("padButton")
        button.setMinimumHeight(44)
        button.setAccessibleName(f"Scroll {direction}")
        button.pressed.connect(lambda: self._start_scroll(direction))
        button.released.connect(lambda: self._stop_scroll(direction))
        return button

    def _start_scroll(self, direction: str) -> None:
        self._emit_event(
            "scroll", "pulse", f"scroll_{direction}", f"scroll_{direction}",
            f"Scroll {direction}",
        )

    def _stop_scroll(self, direction: str) -> None:
        self._emit_event(
            "scroll", "release", f"scroll_{direction}", f"scroll_{direction}",
            f"Scroll {direction} · stop",
        )

    def _make_key_button(self, index: int) -> QPushButton:
        button = QPushButton(f"KEY {index}")
        button.setObjectName("padKey")
        button.setMinimumHeight(44)
        button.setAccessibleName(f"Input pad key {index}")
        button.pressed.connect(lambda: self._emit_event(
            "keyboard", "onset", f"pad_key_{index}", "keyboard_activity",
            "Keyboard activity",
        ))
        button.released.connect(lambda: self._emit_event(
            "keyboard", "release", f"pad_key_{index}", "keyboard_activity",
            "Keyboard activity",
        ))
        return button


class RagbaarWindow(QWidget):
    start_requested = Signal()
    stop_requested = Signal()
    shutdown_requested = Signal()
    tempo_requested = Signal(int)
    assignment_requested = Signal(str, int)
    audio_output_requested = Signal(str, str)
    midi_outputs_requested = Signal()
    volume_requested = Signal(int)

    ORB_SIZE = 54
    GLOW_EXTENT = 24
    CONTROL_GAP = 9
    EDGE_GAP = 9
    CORNER_CLEARANCE = 75
    STARTUP_ICON_DELAY_MS = 320

    def __init__(self) -> None:
        super().__init__()
        self._listening = False
        self._listening_requested = False
        self._startup_pending = False
        self._startup_ready = False
        self._startup_started_at = 0.0
        self._shutdown_requested = False
        self._shutdown_retry_required = False
        self._allow_close = False
        self._edge = "right"
        self._drag_offset: QPoint | None = None
        self._drag_start: QPoint | None = None
        self._expanded = False

        # Wayland sessions cannot host the frameless edge-docked overlay:
        # programmatic positioning, window dragging, and global input hooks are
        # all blocked, so switch to a normal always-expanded window with the
        # on-screen input pad. RAGBAAR_WINDOWED=1 forces it anywhere.
        self._windowed_mode = (
            os.environ.get("RAGBAAR_WINDOWED", "").strip().lower() in ("1", "true", "yes")
            or QApplication.platformName().lower() == "wayland"
            or os.environ.get("XDG_SESSION_TYPE", "").strip().lower() == "wayland"
        )
        if self._windowed_mode:
            self._edge = "free"  # horizontal dock layout for the panel window
            palette = self.palette()
            palette.setColor(QPalette.ColorRole.Window, QColor(COLORS["window"]))
            palette.setColor(QPalette.ColorRole.Base, QColor(COLORS["window"]))
            self.setPalette(palette)
            self.setAutoFillBackground(True)

        self.setWindowTitle("RagbaarHCI")
        if self._windowed_mode:
            self.setWindowFlags(Qt.WindowType.Window)
        else:
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        icons_dir = Path(__file__).resolve().parent / "assets" / "icons"
        app_icon = self._load_asset_pixmap(icons_dir / "RagbaarIcon.png", 256)
        self.setWindowIcon(QIcon(app_icon))
        self._brand_pixmap = self._load_asset_pixmap(
            icons_dir / "RagbaarLogo White.png", 256,
        )
        icon_set = icons_dir / "set"
        self._dock_icons = {
            name: self._load_tinted_pixmap(icon_set / f"{name}.png")
            for name in ("close", "minimize", "pause", "play", "settings", "volume")
        }
        self._dock_icons["settings_active"] = self._load_tinted_pixmap(
            icon_set / "settings.png", QColor(COLORS["accent"]),
        )
        self._dock_icons["input_pad"] = self._load_tinted_pixmap(
            icon_set / "keyboard.png",
        )
        self._dock_icons["input_pad_active"] = self._load_tinted_pixmap(
            icon_set / "keyboard.png", QColor(COLORS["accent"]),
        )
        self._volume_icons = {
            "off": self._load_tinted_pixmap(icon_set / "volume - off.png"),
            "mid": self._load_tinted_pixmap(icon_set / "volume - mid.png"),
            "main": self._load_tinted_pixmap(icon_set / "volume.png"),
        }
        self._active_triggers: dict[str, str] = {}
        self._trigger_expirations: dict[str, float] = {}
        self._leave_timer = QTimer(self)
        self._leave_timer.setSingleShot(True)
        self._leave_timer.setInterval(220)
        self._leave_timer.timeout.connect(self._collapse)
        self._build_ui()
        self._startup_timer = QTimer(self)
        self._startup_timer.setSingleShot(True)
        self._startup_timer.timeout.connect(self._finish_startup_transition)
        self._apply_style()
        self._position_collapsed(initial=True)
        self._tray_menu = QMenu(self)
        self._tray_menu.setObjectName("trayMenu")
        self._tray_play_action = QAction("Start music", self)
        self._tray_play_action.triggered.connect(
            lambda _checked=False: self._toggle_listening()
        )
        self._tray_menu.addAction(self._tray_play_action)
        self._info_action = QAction("Info", self)
        self._info_action.triggered.connect(
            lambda _checked=False: self._show_info()
        )
        self._tray_menu.addAction(self._info_action)
        self._tray_menu.addSeparator()
        self._exit_action = QAction("Exit", self)
        self._exit_action.triggered.connect(self.close)
        self._tray_menu.addAction(self._exit_action)
        tray_icon = self._load_asset_pixmap(icons_dir / "RagbaarIcon_Icon.png", 256)
        self._tray_icon = QSystemTrayIcon(QIcon(tray_icon), self)
        self._tray_icon.setToolTip("RagbaarHCI")
        self._tray_icon.activated.connect(self._handle_tray_activation)
        # Windowed/Wayland sessions and desktops without a system tray
        # would only print D-Bus errors; keep the icon hidden there.
        if not self._windowed_mode and QSystemTrayIcon.isSystemTrayAvailable():
            self._tray_icon.show()
        self._refresh_tray_action()

        self._thread = QThread(self)
        self._worker = CaptureWorker()
        self._worker.pad_preferred = self._windowed_mode
        self._worker.moveToThread(self._thread)
        self.start_requested.connect(self._worker.start_listening)
        self.stop_requested.connect(self._worker.stop_listening)
        self.tempo_requested.connect(self._worker.set_tempo)
        self.assignment_requested.connect(self._worker.set_trigger_assignment)
        self.audio_output_requested.connect(self._worker.set_audio_output)
        self.midi_outputs_requested.connect(self._worker.list_midi_outputs)
        self._worker.midi_outputs_changed.connect(self._settings.set_midi_outputs)
        self._input_pad.synthetic_input.connect(self._worker.submit_synthetic_event)
        self.volume_requested.connect(self._worker.set_volume)
        self.shutdown_requested.connect(self._worker.shutdown)
        self._worker.event_received.connect(self._show_event)
        self._trigger_timer = QTimer(self)
        self._trigger_timer.setInterval(100)
        self._trigger_timer.timeout.connect(self._expire_triggers)
        self._trigger_timer.start()
        self._worker.status_changed.connect(self._set_status)
        self._worker.shutdown_failed.connect(self._shutdown_failed)
        self._worker.stopped.connect(self._thread.quit, Qt.ConnectionType.DirectConnection)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._finish_close)
        self._thread.start()

    @staticmethod
    def _load_asset_pixmap(path: Path, max_dimension: int) -> QPixmap:
        reader = QImageReader(str(path))
        source_size = reader.size()
        if not source_size.isEmpty():
            reader.setScaledSize(source_size.scaled(
                QSize(max_dimension, max_dimension), Qt.AspectRatioMode.KeepAspectRatio,
            ))
        return QPixmap.fromImage(reader.read())

    @classmethod
    def _load_tinted_pixmap(
        cls, path: Path, tint: QColor | None = None,
    ) -> QPixmap:
        source = cls._load_asset_pixmap(path, 128)
        if source.isNull():
            return source
        tinted = QPixmap(source.size())
        tinted.fill(Qt.GlobalColor.transparent)
        painter = QPainter(tinted)
        painter.drawPixmap(0, 0, source)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(
            tinted.rect(), tint if tint is not None else QColor(255, 255, 255, 255),
        )
        painter.end()
        return tinted

    def _build_ui(self) -> None:
        self.setStyleSheet(stylesheet())
        self._root = QGridLayout(self)
        self._root.setContentsMargins(
            self.GLOW_EXTENT, self.GLOW_EXTENT,
            self.GLOW_EXTENT, self.GLOW_EXTENT,
        )
        self._root.setSpacing(self.CONTROL_GAP)

        self._orb = _LogoOrb(self._brand_pixmap, self)
        self._orb.edge = "right"
        self._orb_glow = QGraphicsDropShadowEffect(self._orb)
        self._orb_glow.setOffset(0, 0)
        self._orb_glow.setBlurRadius(0)
        self._orb_glow.setColor(QColor(139, 226, 183, 220))
        self._orb.setGraphicsEffect(self._orb_glow)
        self._orb_glow_timer = QTimer(self)
        self._orb_glow_timer.setSingleShot(True)
        self._orb_glow_timer.setInterval(700)
        self._orb_glow_timer.timeout.connect(self._start_orb_glow)
        self._orb_glow_timer.start()
        self._orb_glow_animation = QPropertyAnimation(
            self._orb_glow, b"blurRadius", self,
        )
        self._orb_glow_animation.setStartValue(0)
        self._orb_glow_animation.setEndValue(18)
        self._orb_glow_animation.setDuration(900)
        self._orb_glow_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._controls = QWidget(self)
        self._controls.setObjectName("dockControls")
        self._controls_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self._controls)
        self._controls_layout.setContentsMargins(0, 0, 0, 0)
        self._controls_layout.setSpacing(8)

        self._volume_capsule = QFrame(self._controls)
        self._volume_capsule.setObjectName("volumeCapsule")
        self._volume_layout = QBoxLayout(
            QBoxLayout.Direction.LeftToRight, self._volume_capsule,
        )
        self._volume_layout.setContentsMargins(6, 6, 6, 6)
        self._volume_layout.setSpacing(7)
        self._volume_icon = QLabel()
        self._volume_icon.setObjectName("volumeIcon")
        self._volume_icon.setAccessibleName("Playback volume")
        self._volume_icon.setFixedSize(18, 18)
        self._volume_slider = QSlider(Qt.Orientation.Horizontal)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setValue(100)
        self._volume_slider.setSingleStep(1)
        self._volume_slider.setPageStep(5)
        self._volume_slider.setAccessibleName("RagbaarHCI output volume")
        self._volume_slider.setToolTip("Adjust Ragbaar playback volume")
        self._volume_slider.valueChanged.connect(self.volume_requested)
        self._volume_slider.valueChanged.connect(self._update_volume_icon)
        self._update_volume_icon(self._volume_slider.value())
        self._volume_layout.addWidget(self._volume_icon)
        self._volume_layout.addWidget(self._volume_slider, 1)

        self._toggle_button = self._make_icon_button(
            self._dock_icons["play"], "play/pause",
        )
        self._toggle_button.setAccessibleName("Start music")
        self._toggle_button.setToolTip("play/pause")
        self._toggle_button.setProperty("loading", False)
        self._toggle_button.clicked.connect(self._toggle_listening)
        self._settings_button = self._make_icon_button(
            self._dock_icons["settings"], "settings",
        )
        self._settings_button.clicked.connect(self._toggle_settings)
        self._input_pad_button = self._make_icon_button(
            self._dock_icons["input_pad"], "on-screen input pad",
        )
        self._input_pad_button.clicked.connect(self._toggle_input_pad)
        self._minimize_button = self._make_icon_button(
            self._dock_icons["minimize"], "minimize to tray", size=25,
        )
        self._minimize_button.clicked.connect(self._minimize_to_tray)
        self._close_button = self._make_icon_button(
            self._dock_icons["close"], "exit", size=25,
        )
        self._close_button.clicked.connect(self.close)
        self._window_actions = QWidget(self)
        self._window_actions.setFixedSize(50, 50)
        window_actions_layout = QGridLayout(self._window_actions)
        window_actions_layout.setContentsMargins(0, 0, 0, 0)
        window_actions_layout.setSpacing(0)
        window_actions_layout.addWidget(self._close_button, 0, 1)
        window_actions_layout.addWidget(self._minimize_button, 1, 0)
        self._controls_layout.addWidget(self._volume_capsule)
        self._controls_layout.addWidget(self._toggle_button)
        self._controls_layout.addWidget(self._settings_button)
        self._controls_layout.addWidget(self._input_pad_button)
        self._controls.hide()
        self._window_actions.hide()

        self._root.addWidget(self._orb, 0, 0)
        self._root.addWidget(self._controls, 0, 1)
        self._root.addWidget(self._window_actions, 0, 2)

        self._controls_opacity = QGraphicsOpacityEffect(self._controls)
        self._controls_opacity.setOpacity(0.0)
        self._controls.setGraphicsEffect(self._controls_opacity)
        self._controls_opacity_animation = QPropertyAnimation(
            self._controls_opacity, b"opacity", self,
        )
        self._controls_geometry_animation = QPropertyAnimation(
            self._controls, b"geometry", self,
        )
        self._controls_animation = QParallelAnimationGroup(self)
        self._controls_opacity_animation.setDuration(230)
        self._controls_opacity_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._controls_geometry_animation.setDuration(300)
        self._controls_geometry_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._controls_animation.addAnimation(self._controls_opacity_animation)
        self._controls_animation.addAnimation(self._controls_geometry_animation)
        self._snap_animation = QPropertyAnimation(self, b"pos", self)
        self._snap_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._settings = _SettingsWindow(self, self._dock_icons["close"])
        self._settings.installEventFilter(self)
        self._info_window = _InfoWindow(self, self._dock_icons["close"])
        self._info_window.installEventFilter(self)
        self._input_pad = _InputPadWindow(self, self._dock_icons["close"])
        self._input_pad.installEventFilter(self)
        self._tooltip_targets = (
            self._orb, self._volume_slider, self._toggle_button,
            self._settings_button, self._input_pad_button,
            self._minimize_button, self._close_button,
        )
        for target in self._tooltip_targets:
            target.installEventFilter(self)
        self._drag_targets = (self._orb,)

    @staticmethod
    def _make_icon_button(
        icon_pixmap: QPixmap, tooltip: str, size: int = 50,
    ) -> QPushButton:
        button = QPushButton()
        button.setIcon(QIcon(icon_pixmap))
        icon_size = 13 if size == 25 else 23
        button.setIconSize(QSize(icon_size, icon_size))
        button.setObjectName("dockButton")
        button.setFixedSize(size, size)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        return button

    def _apply_style(self) -> None:
        self.setStyleSheet(stylesheet())
        self._settings.setStyleSheet(stylesheet())

    @Slot()
    def _start_orb_glow(self) -> None:
        self._orb_glow_animation.start()

    @Slot(int)
    def _update_volume_icon(self, percent: int) -> None:
        if percent < 20:
            icon_name = "off"
        elif percent < 60:
            icon_name = "mid"
        else:
            icon_name = "main"

        self._volume_icon.setPixmap(self._volume_icons[icon_name].scaled(
            18, 18, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def _layout_for_edge(self) -> None:
        vertical_controls = self._edge in ("left", "right")
        self._root.removeWidget(self._orb)
        self._root.removeWidget(self._controls)
        self._root.removeWidget(self._window_actions)
        if vertical_controls:
            self._controls_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self._controls_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self._volume_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self._volume_capsule.setFixedSize(50, 132)
            self._volume_slider.setOrientation(Qt.Orientation.Vertical)
            self._volume_slider.setFixedSize(24, 70)
        else:
            self._controls_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self._controls_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            self._volume_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self._volume_capsule.setFixedSize(150, 50)
            self._volume_slider.setOrientation(Qt.Orientation.Horizontal)
            self._volume_slider.setMinimumWidth(0)
            self._volume_slider.setMaximumWidth(16777215)
            self._volume_slider.setFixedHeight(24)
        while self._volume_layout.count():
            item = self._volume_layout.takeAt(0)
            del item
        if vertical_controls:
            self._volume_layout.addStretch(1)
            self._volume_layout.addWidget(
                self._volume_icon, 0, Qt.AlignmentFlag.AlignHCenter,
            )
            self._volume_layout.addWidget(
                self._volume_slider, 0, Qt.AlignmentFlag.AlignHCenter,
            )
            self._volume_layout.addStretch(1)
        else:
            self._volume_layout.addWidget(
                self._volume_icon, 0, Qt.AlignmentFlag.AlignVCenter,
            )
            self._volume_layout.addWidget(self._volume_slider, 1)

        self._root.invalidate()
        self._root.activate()
        self.adjustSize()
        screen = self._available_geometry()
        anchor = self._orb.mapToGlobal(QPoint(0, 0))
        if vertical_controls:
            extent = self._controls.sizeHint().height() + self.CONTROL_GAP
            action_extent = self._window_actions.height() + self.CONTROL_GAP
            above = anchor.y() - screen.top()
            below = screen.bottom() - (anchor.y() + self.ORB_SIZE - 1)
            if above >= extent and below >= action_extent:
                before = True
            elif below >= extent and above >= action_extent:
                before = False
            else:
                before = above > below

            column = 0 if self._edge == "left" else 1
            if before:
                self._controls_layout.setDirection(QBoxLayout.Direction.BottomToTop)
                self._root.addWidget(self._controls, 0, column, Qt.AlignmentFlag.AlignHCenter)
                self._root.addWidget(self._orb, 1, column, Qt.AlignmentFlag.AlignHCenter)
                self._root.addWidget(self._window_actions, 2, column, Qt.AlignmentFlag.AlignHCenter)
            else:
                self._controls_layout.setDirection(QBoxLayout.Direction.TopToBottom)
                self._root.addWidget(self._window_actions, 0, column, Qt.AlignmentFlag.AlignHCenter)
                self._root.addWidget(self._orb, 1, column, Qt.AlignmentFlag.AlignHCenter)
                self._root.addWidget(self._controls, 2, column, Qt.AlignmentFlag.AlignHCenter)
        else:
            extent = self._controls.sizeHint().width() + self.CONTROL_GAP
            action_extent = self._window_actions.width() + self.CONTROL_GAP
            left = anchor.x() - screen.left()
            right = screen.right() - (anchor.x() + self.ORB_SIZE - 1)
            left_pair_fits = left >= extent and right >= action_extent
            right_pair_fits = right >= extent and left >= action_extent
            if left_pair_fits and right_pair_fits:
                before = left > right
                actions_opposite = True
            elif left_pair_fits:
                before = True
                actions_opposite = True
            elif right_pair_fits:
                before = False
                actions_opposite = True
            elif left >= extent:
                before = True
                actions_opposite = False
            elif right >= extent:
                before = False
                actions_opposite = False
            else:
                before = left > right
                actions_opposite = False

            orb_row = 0 if self._edge == "top" else 1
            other_row = 1 - orb_row
            if before:
                self._controls_layout.setDirection(QBoxLayout.Direction.RightToLeft)
                self._root.addWidget(self._controls, orb_row, 0, Qt.AlignmentFlag.AlignVCenter)
                self._root.addWidget(self._orb, orb_row, 1, Qt.AlignmentFlag.AlignVCenter)
                if actions_opposite:
                    self._root.addWidget(self._window_actions, orb_row, 2, Qt.AlignmentFlag.AlignVCenter)
                else:
                    self._root.addWidget(self._window_actions, other_row, 1, Qt.AlignmentFlag.AlignHCenter)
            else:
                self._controls_layout.setDirection(QBoxLayout.Direction.LeftToRight)
                if actions_opposite:
                    self._root.addWidget(self._window_actions, orb_row, 0, Qt.AlignmentFlag.AlignVCenter)
                    self._root.addWidget(self._orb, orb_row, 1, Qt.AlignmentFlag.AlignVCenter)
                    self._root.addWidget(self._controls, orb_row, 2, Qt.AlignmentFlag.AlignVCenter)
                else:
                    self._root.addWidget(self._orb, orb_row, 0, Qt.AlignmentFlag.AlignVCenter)
                    self._root.addWidget(self._controls, orb_row, 1, Qt.AlignmentFlag.AlignVCenter)
                    self._root.addWidget(self._window_actions, other_row, 0, Qt.AlignmentFlag.AlignHCenter)
        self._orb.edge = self._edge
        self._orb.update()
        self._controls.setVisible(self._expanded)
        self._window_actions.setVisible(self._expanded and not self._windowed_mode)
        self._root.invalidate()
        self._root.activate()

    def enterEvent(self, event) -> None:
        if self._windowed_mode:
            super().enterEvent(event)
            return
        self._leave_timer.stop()
        self._expand()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._windowed_mode:
            super().leaveEvent(event)
            return
        self._leave_timer.start()
        super().leaveEvent(event)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched in getattr(self, "_tooltip_targets", ()):
            if event.type() == QEvent.Type.Enter:
                tooltip = watched.toolTip()
                if tooltip:
                    QToolTip.showText(QCursor.pos(), tooltip, watched, watched.rect(), 3000)
            elif event.type() == QEvent.Type.Leave:
                QToolTip.hideText()
        settings = getattr(self, "_settings", None)
        info_window = getattr(self, "_info_window", None)
        if watched in (settings, info_window) and event.type() == QEvent.Type.Enter:
            self._leave_timer.stop()
        elif watched in (settings, info_window) and event.type() == QEvent.Type.Leave:
            self._leave_timer.start()
        elif settings is not None and watched is settings and event.type() == QEvent.Type.Hide:
            self._set_settings_indicator(False)
        if watched is self._orb:
            if event.type() == QEvent.Type.MouseButtonPress:
                if self._windowed_mode:
                    return False
                mouse_event = event
                if isinstance(mouse_event, QMouseEvent) and mouse_event.button() == Qt.MouseButton.LeftButton:
                    point = mouse_event.globalPosition().toPoint()
                    orb_anchor = self._orb.mapToGlobal(QPoint(0, 0))
                    self._drag_offset = point - orb_anchor
                    self._drag_start = point
                    self._close_for_drag(orb_anchor)
                    self._orb.setCursor(Qt.CursorShape.ClosedHandCursor)
                    return True
            elif event.type() == QEvent.Type.MouseMove and self._drag_offset is not None:
                mouse_event = event
                if isinstance(mouse_event, QMouseEvent) and mouse_event.buttons() & Qt.MouseButton.LeftButton:
                    orb_position = mouse_event.globalPosition().toPoint() - self._drag_offset
                    self.move(orb_position - self._orb.pos())
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease and self._drag_offset is not None:
                mouse_event = event
                point = mouse_event.globalPosition().toPoint()
                moved = self._drag_start is not None and (point - self._drag_start).manhattanLength() > 5
                self._drag_offset = None
                self._drag_start = None
                self._orb.setCursor(Qt.CursorShape.OpenHandCursor)
                if moved:
                    self._snap_to_nearest_edge(point)
                else:
                    self._expand()
                return True
        return super().eventFilter(watched, event)

    def _available_geometry(self):
        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        return screen.availableGeometry()

    def _position_collapsed(self, initial: bool = False, anchor: QPoint | None = None) -> None:
        if initial and self._windowed_mode:
            # Always-expanded panel: size to content and center best-effort
            # (compositors on Wayland place the window themselves if they
            # refuse programmatic positioning).
            self._expanded = True
            self._controls.show()
            self._window_actions.hide()
            self._layout_for_edge()
            self._resize_layout()
            self._controls_opacity.setOpacity(1.0)
            screen = QApplication.primaryScreen().availableGeometry()
            self.adjustSize()
            self.move(
                screen.center().x() - self.width() // 2,
                screen.center().y() - self.height() // 2,
            )
            return
        if anchor is None and not initial:
            anchor = self._orb.mapToGlobal(QPoint(0, 0))
        self._expanded = False
        self._controls.hide()
        self._window_actions.hide()
        self._resize_layout()
        if initial:
            screen = QApplication.primaryScreen().availableGeometry()
            self.move(
                screen.right() - self.ORB_SIZE + 1 - self.GLOW_EXTENT,
                screen.center().y() - self.ORB_SIZE // 2 - self.GLOW_EXTENT,
            )
        elif anchor is not None:
            self.move(anchor - self._orb.pos())

    def _edge_position(self, screen) -> QPoint:
        anchor = self._orb.mapToGlobal(QPoint(0, 0))
        orb_x = max(screen.left(), min(anchor.x(), screen.right() - self.ORB_SIZE + 1))
        orb_y = max(screen.top(), min(anchor.y(), screen.bottom() - self.ORB_SIZE + 1))
        clearance = self.CORNER_CLEARANCE
        if self._edge in ("left", "right"):
            clearance = min(clearance, max(0, (screen.height() - self.ORB_SIZE) // 2))
            orb_y = max(
                screen.top() + clearance,
                min(orb_y, screen.bottom() - self.ORB_SIZE + 1 - clearance),
            )
            if self._edge == "left":
                orb_x = screen.left()
            else:
                orb_x = screen.right() - self.ORB_SIZE + 1
        else:
            clearance = min(clearance, max(0, (screen.width() - self.ORB_SIZE) // 2))
            orb_x = max(
                screen.left() + clearance,
                min(orb_x, screen.right() - self.ORB_SIZE + 1 - clearance),
            )
            if self._edge == "top":
                orb_y = screen.top()
            else:
                orb_y = screen.bottom() - self.ORB_SIZE + 1
        return QPoint(orb_x, orb_y) - self._orb.pos()

    def _place_at_edge(self, screen) -> None:
        self.move(self._edge_position(screen))

    def _resize_layout(self) -> None:
        self._root.invalidate()
        self._root.activate()
        self.adjustSize()

    def _expand(self) -> None:
        if self._shutdown_requested or self._expanded:
            return
        if self._snap_animation.state() != QAbstractAnimation.State.Stopped:
            target = self._snap_animation.endValue()
            self._snap_animation.stop()
            if isinstance(target, QPoint):
                self.move(target)
        self._leave_timer.stop()
        was_visible = self._controls.isVisible()
        start_global = QRect(
            self._controls.mapToGlobal(QPoint(0, 0)), self._controls.size(),
        ) if was_visible else None
        anchor = self._orb.mapToGlobal(QPoint(0, 0))
        start_opacity = self._controls_opacity.opacity() if was_visible else 0.0

        self._expanded = True
        self._layout_for_edge()
        self._resize_layout()
        self.move(anchor - self._orb.pos())
        end_geometry = self._controls.geometry()
        if start_global is None:
            start_geometry = QRect(self._orb.pos(), QSize(self.ORB_SIZE, self.ORB_SIZE))
        else:
            start_geometry = QRect(
                self.mapFromGlobal(start_global.topLeft()), start_global.size(),
            )
        self._controls_animation.stop()
        self._controls.setGeometry(start_geometry)
        self._controls.show()
        self._controls_opacity.setOpacity(start_opacity)
        bounce = QEasingCurve(QEasingCurve.Type.OutBack)
        bounce.setOvershoot(1.08)
        self._controls_geometry_animation.setDuration(300)
        self._controls_geometry_animation.setEasingCurve(bounce)
        self._controls_geometry_animation.setStartValue(start_geometry)
        self._controls_geometry_animation.setEndValue(end_geometry)
        self._controls_opacity_animation.setStartValue(start_opacity)
        self._controls_opacity_animation.setEndValue(1.0)
        self._controls_animation.start()

    def _collapse(self) -> None:
        if (
            self._windowed_mode
            or not self._expanded
            or self._settings.isVisible()
            or self._info_window.isVisible()
        ):
            return
        self._expanded = False
        anchor = self._orb.mapToGlobal(QPoint(0, 0))
        self._controls_animation.stop()
        self._controls_geometry_animation.setDuration(220)
        self._controls_geometry_animation.setEasingCurve(QEasingCurve.Type.InCubic)
        self._controls_opacity_animation.setDuration(220)
        self._controls_opacity_animation.setEasingCurve(QEasingCurve.Type.InCubic)
        self._controls_geometry_animation.setStartValue(self._controls.geometry())
        self._controls_geometry_animation.setEndValue(
            QRect(self._orb.pos(), QSize(self.ORB_SIZE, self.ORB_SIZE)),
        )
        self._controls_opacity_animation.setStartValue(self._controls_opacity.opacity())
        self._controls_opacity_animation.setEndValue(0.0)
        self._controls_animation.start()
        QTimer.singleShot(230, lambda: self._finish_collapse(anchor))

    def _finish_collapse(self, anchor: QPoint | None = None) -> None:
        if self._expanded:
            return
        self._position_collapsed(anchor=anchor)

    def _close_for_drag(self, anchor: QPoint) -> None:
        self._leave_timer.stop()
        self._snap_animation.stop()
        self._settings.hide()
        self._info_window.hide()
        self._controls_animation.stop()
        self._controls_opacity.setOpacity(0.0)
        self._position_collapsed(anchor=anchor)

    def _snap_to_nearest_edge(self, global_point: QPoint) -> None:
        screen = QApplication.screenAt(global_point) or QApplication.primaryScreen()
        bounds = screen.availableGeometry()
        distances = {
            "left": abs(global_point.x() - bounds.left()),
            "right": abs(bounds.right() - global_point.x()),
            "top": abs(global_point.y() - bounds.top()),
            "bottom": abs(bounds.bottom() - global_point.y()),
        }
        self._edge = min(distances, key=lambda edge: distances[edge])
        self._expanded = False
        self._controls.hide()
        self._window_actions.hide()
        self._layout_for_edge()
        self._resize_layout()
        target = self._edge_position(bounds)
        start = self.pos()
        distance = (target - start).manhattanLength()
        self._snap_animation.stop()
        self._snap_animation.setDuration(max(180, min(420, int(distance * 1.4))))
        self._snap_animation.setStartValue(start)
        self._snap_animation.setEndValue(target)
        self._snap_animation.start()

    @Slot()
    def _toggle_listening(self) -> None:
        if self._shutdown_retry_required:
            return
        if self._listening_requested:
            self._listening_requested = False
            self._startup_pending = False
            self._startup_ready = False
            self._startup_timer.stop()
            self._toggle_button.setEnabled(False)
            self._set_startup_indicator(False)
            self._refresh_tray_action()
            self.stop_requested.emit()
        else:
            if (
                self._settings.output_mode == "external"
                and not self._settings.midi_output_identifier
            ):
                self._settings.midi_output_status.setText(
                    "Select an external MIDI output before starting"
                )
                if self._settings._midi_output_count == 0:
                    self.midi_outputs_requested.emit()
                return
            self._listening_requested = True
            self._startup_pending = True
            self._startup_ready = False
            self._startup_started_at = time.monotonic()
            self._startup_timer.stop()
            self._toggle_button.setIcon(QIcon(self._dock_icons["play"]))
            self._set_startup_indicator(True)
            self._toggle_button.setEnabled(False)
            self._settings.set_assignment_enabled(False)
            self._refresh_tray_action()
            if (
                self._worker.pad_preferred or not self._worker.global_input_supported
            ) and not self._input_pad.isVisible():
                self._toggle_input_pad()
            self.start_requested.emit()

    @Slot()
    def _minimize_to_tray(self) -> None:
        if self._windowed_mode:
            self._leave_timer.stop()
            self._settings.hide()
            self._info_window.hide()
            self.showMinimized()
            return
        anchor = self._orb.mapToGlobal(QPoint(0, 0))
        self._leave_timer.stop()
        self._settings.hide()
        self._info_window.hide()
        self._controls_animation.stop()
        self._position_collapsed(anchor=anchor)
        self._tray_icon.show()
        self.hide()

    @Slot()
    def _restore_from_tray(self) -> None:
        self._tray_menu.hide()
        self.show()
        self.raise_()
        self.activateWindow()

    @Slot(QSystemTrayIcon.ActivationReason)
    def _handle_tray_activation(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._restore_from_tray()
        elif reason == QSystemTrayIcon.ActivationReason.Context:
            self._tray_menu.popup(QCursor.pos())

    @Slot()
    def _toggle_settings(self) -> None:
        if self._settings.isVisible():
            self._settings.hide()
            self._set_settings_indicator(False)
            return
        self._position_auxiliary_window(self._settings)
        self._settings.show()
        self._settings.raise_()
        self._set_settings_indicator(True)
        self._leave_timer.stop()

    @Slot()
    def _toggle_input_pad(self) -> None:
        if self._input_pad.isVisible():
            self._input_pad.hide()
            self._set_input_pad_indicator(False)
            return
        self._position_auxiliary_window(self._input_pad)
        self._input_pad.show()
        self._input_pad.raise_()
        self._set_input_pad_indicator(True)
        self._leave_timer.stop()

    def _position_auxiliary_window(self, window: QDialog) -> None:
        window.adjustSize()
        bounds = self._available_geometry()
        frame = self.frameGeometry()
        if self._edge in ("left", "right"):
            x = frame.right() + self.EDGE_GAP if self._edge == "left" else frame.left() - window.width() - self.EDGE_GAP
            y = max(bounds.top(), min(frame.center().y() - window.height() // 2,
                                      bounds.bottom() - window.height() + 1))
        else:
            x = max(bounds.left(), min(frame.center().x() - window.width() // 2,
                                       bounds.right() - window.width() + 1))
            y = frame.bottom() + self.EDGE_GAP if self._edge == "top" else frame.top() - window.height() - self.EDGE_GAP
        x = max(bounds.left(), min(x, bounds.right() - window.width() + 1))
        y = max(bounds.top(), min(y, bounds.bottom() - window.height() + 1))
        window.move(x, y)

    @Slot()
    def _show_info(self) -> None:
        if not self.isVisible():
            self._restore_from_tray()
        self._position_auxiliary_window(self._info_window)
        self._info_window.show()
        self._info_window.raise_()
        self._leave_timer.stop()

    def _set_settings_indicator(self, active: bool) -> None:
        icon_name = "settings_active" if active else "settings"
        state_text = "Close settings" if active else "settings"
        self._settings_button.setIcon(QIcon(self._dock_icons[icon_name]))
        self._settings_button.setToolTip(state_text)
        self._settings_button.setAccessibleName(state_text)
        self._settings_button.setProperty("active", bool(active))
        self._settings_button.style().unpolish(self._settings_button)
        self._settings_button.style().polish(self._settings_button)
        self._settings_button.update()

    def _set_input_pad_indicator(self, active: bool) -> None:
        icon_name = "input_pad_active" if active else "input_pad"
        state_text = "Close input pad" if active else "on-screen input pad"
        self._input_pad_button.setIcon(QIcon(self._dock_icons[icon_name]))
        self._input_pad_button.setToolTip(state_text)
        self._input_pad_button.setAccessibleName(state_text)
        self._input_pad_button.setProperty("active", bool(active))
        self._input_pad_button.style().unpolish(self._input_pad_button)
        self._input_pad_button.style().polish(self._input_pad_button)
        self._input_pad_button.update()

    def _refresh_tray_action(self) -> None:
        if self._listening_requested:
            text = "Pause music"
        else:
            text = "Start music"
        if self._startup_pending:
            text = "Starting music…"
        self._tray_play_action.setText(text)
        self._tray_play_action.setEnabled(self._toggle_button.isEnabled())

    @Slot(str, bool)
    def _set_status(self, message: str, listening: bool) -> None:
        self._listening = listening
        self._listening_requested = listening
        self._settings.set_assignment_enabled(not listening)
        self._settings.set_output_controls_enabled(not listening)
        self._settings.status_text.setText(message)
        if "sound unavailable" in message.lower() and not self._settings.isVisible():
            # The audio failure detail lives in Settings; surface it instead
            # of failing silently (silent-failure reports are impossible to
            # debug from the dock alone).
            self._toggle_settings()

        if not listening:
            self._startup_timer.stop()
            self._startup_pending = False
            self._startup_ready = False
            self._set_startup_indicator(False)
            self._toggle_button.setIcon(QIcon(self._dock_icons["play"]))
            self._toggle_button.setAccessibleName("Start music")
            self._toggle_button.setEnabled(True)
            self._refresh_tray_action()
            self._active_triggers.clear()
            self._trigger_expirations.clear()
            self._render_active_triggers()
            return

        startup_complete = (
            message.startswith("Music started")
            or "sound unavailable" in message.lower()
        )
        if self._startup_pending:
            if startup_complete:
                self._startup_ready = True
                elapsed_ms = int((time.monotonic() - self._startup_started_at) * 1000)
                remaining_ms = max(0, self.STARTUP_ICON_DELAY_MS - elapsed_ms)
                if remaining_ms == 0:
                    self._finish_startup_transition()
                else:
                    self._startup_timer.start(remaining_ms)
            return

        self._set_startup_indicator(False)
        self._toggle_button.setIcon(QIcon(self._dock_icons["pause"]))
        self._toggle_button.setAccessibleName("Pause music")
        self._toggle_button.setEnabled(True)
        self._refresh_tray_action()

    def _set_startup_indicator(self, loading: bool) -> None:
        self._toggle_button.setProperty("loading", loading)
        if loading:
            self._toggle_button.setAccessibleName("Loading music instruments")
        self._toggle_button.setToolTip("play/pause")
        self._toggle_button.style().unpolish(self._toggle_button)
        self._toggle_button.style().polish(self._toggle_button)
        self._toggle_button.update()

    @Slot()
    def _finish_startup_transition(self) -> None:
        if not self._startup_pending or not self._startup_ready:
            return
        self._startup_pending = False
        self._set_startup_indicator(False)
        self._toggle_button.setIcon(QIcon(self._dock_icons["pause"]))
        self._toggle_button.setAccessibleName("Pause music")
        self._toggle_button.setEnabled(True)
        self._refresh_tray_action()

    @Slot(str, str, str, str)
    def _show_event(self, summary: str, identifier: str, action: str, event_class: str) -> None:
        if not self._listening:
            return
        now = time.monotonic()
        if action == "release":
            self._active_triggers.pop(identifier, None)
            self._trigger_expirations.pop(identifier, None)
        elif action in ("onset", "pulse"):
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
        self._settings.trigger_text.setText(" · ".join(labels) if labels else "No active triggers")

    @Slot(str, bool)
    def _shutdown_failed(self, message: str, active: bool) -> None:
        self._shutdown_requested = False
        self._shutdown_retry_required = True
        self.setEnabled(True)
        self._toggle_button.setEnabled(False)
        self._settings.status_heading.show()
        self._settings.status_text.setText(f"Shutdown incomplete: {message}")
        self._settings.status_text.show()
        self._settings.show()
        if active:
            self._settings.status_text.setToolTip("Monitoring or audio worker still active; close again to retry shutdown.")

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
