"""Shared visual tokens and stylesheet for the RagbaarHCI desktop overlay."""

import sys

COLORS = {
    "window": "rgba(15, 20, 28, 248)",
    "panel": "#1a222d",
    "panel_hover": "#202b38",
    "surface_hover": "rgba(255, 255, 255, 18)",
    "surface_pressed": "rgba(255, 255, 255, 28)",
    "border": "#303b49",
    "border_soft": "rgba(137, 157, 182, 48)",
    "accent": "#8be2b7",
    "accent_hover": "#a2edc7",
    "accent_pressed": "#73cda0",
    "accent_text": "#13251d",
    "text_primary": "#edf2f7",
    "text_secondary": "#bac5d2",
    "text_muted": "#8f9dad",
    "text_subtle": "#748396",
    "danger_hover": "#b84e58",
    "focus": "#b1f0d0",
    "selection": "#315541",
    "status_idle": "#8794a4",
}

SPACING = {"tight": 6, "control": 9, "section": 12, "panel": 16, "window": 20}
BORDER_WIDTH = 1
TRIGGER_CARD_RADIUS = 9
DROP_ZONE_RADIUS = TRIGGER_CARD_RADIUS + BORDER_WIDTH
ASSIGNMENT_TABLE_RADIUS = DROP_ZONE_RADIUS + BORDER_WIDTH
RADII = {
    "control": 8,
    "trigger_card": TRIGGER_CARD_RADIUS,
    "drop_zone": DROP_ZONE_RADIUS,
    "assignment_table": ASSIGNMENT_TABLE_RADIUS,
    "button": 10,
    "panel": 14,
    "window": 18,
}
MOTION_MS = {"hover": 130, "press": 90, "component": 170, "panel": 240}

# Per-platform system font stacks; each entry falls through to the next missing one.
FONT_STACKS = {
    "win32": "'Segoe UI', 'Segoe UI Variable', Tahoma, sans-serif",
    "darwin": "'SF Pro Text', 'Helvetica Neue', 'Avenir Next', sans-serif",
    "linux": "'Inter', 'Ubuntu', 'Noto Sans', 'DejaVu Sans', sans-serif",
}
FONT_FAMILY = FONT_STACKS.get(sys.platform, FONT_STACKS["linux"])


def stylesheet() -> str:
    color = COLORS
    radius = RADII
    font = FONT_FAMILY
    return f"""
        QWidget {{
            color: {color['text_primary']};
            font-family: {font};
            font-size: 12px;
        }}
        QFrame#surface, QWidget#collapsed {{
            background-color: {color['window']};
            border: 1px solid {color['border']};
            border-radius: {radius['window']}px;
        }}
        QLabel#brand {{
            color: {color['text_primary']};
            font-size: 14px;
            font-weight: 800;
            letter-spacing: 1px;
        }}
        QLabel#subtitle {{
            color: {color['accent']};
            background: rgba(139, 226, 183, 20);
            border: 1px solid rgba(139, 226, 183, 42);
            border-radius: 7px;
            font-size: 9px;
            font-weight: 800;
            padding: 3px 6px;
        }}
        QLabel#tagline {{ color: {color['text_muted']}; font-size: 11px; }}
        QLabel#eyebrow {{
            color: {color['accent']};
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 1px;
        }}
        QLabel#statusText {{ color: {color['text_secondary']}; font-size: 11px; }}
        QLabel#statusDot, QLabel#compactDot {{ color: {color['status_idle']}; font-size: 12px; }}
        QLabel#controlValue {{
            color: {color['text_primary']};
            font-size: 11px;
            font-weight: 700;
            min-width: 56px;
        }}

        QLabel#eventText {{ color: {color['text_primary']}; font-size: 12px; font-weight: 600; }}
        QLabel#privacy {{ color: {color['text_muted']}; font-size: 10px; }}
        QLabel#privacyNotice {{
            color: {color['text_muted']};
            font-size: 10px;
            font-weight: 600;
        }}
        QLabel#infoText {{ color: {color['text_secondary']}; font-size: 11px; }}
        QFrame#assignmentTable {{
            background: rgba(17, 23, 31, 170);
            border: {BORDER_WIDTH}px solid {color['border_soft']};
            border-radius: {radius['assignment_table']}px;
        }}
        QFrame#instrumentRow {{
            background: transparent;
            border: 0;
            border-bottom: 1px solid {color['border_soft']};
        }}
        QFrame#instrumentRow:last-child {{ border-bottom: 0; }}
        QLabel#instrumentIcon {{ color: {color['accent']}; font-size: 18px; }}
        QLabel#instrumentTitle {{ color: {color['text_secondary']}; font-size: 11px; font-weight: 700; }}
        QFrame#assignmentDropZone {{
            background: rgba(255, 255, 255, 5);
            border: {BORDER_WIDTH}px dashed rgba(137, 157, 182, 90);
            border-radius: {radius['drop_zone']}px;
        }}
        QFrame#assignmentDropZone[dropActive="true"] {{ border-color: {color['accent']}; }}
        QFrame#triggerCard {{
            background: {color['panel']};
            border: {BORDER_WIDTH}px solid {color['border']};
            border-radius: {radius['trigger_card']}px;
        }}
        QFrame#triggerCard:hover {{ background: {color['panel_hover']}; border-color: #526174; }}
        QFrame#triggerCard:focus {{ border: 1px solid {color['focus']}; }}
        QLabel#triggerIcon {{ color: {color['accent']}; font-size: 15px; font-weight: 700; }}
        QLabel#triggerTitle {{ color: {color['text_primary']}; font-size: 10px; font-weight: 600; }}
        QLabel#dropHint {{ color: {color['text_subtle']}; font-size: 10px; padding-left: 6px; }}
        QFrame#controlPanel {{
            background: {color['panel']};
            border: 1px solid {color['border_soft']};
            border-radius: {radius['panel']}px;
        }}
        QFrame#volumeCapsule {{
            background: rgba(22, 29, 40, 238);
            border: 1px solid rgba(167, 189, 215, 68);
            border-radius: 25px;
        }}
        QLabel#volumeIcon {{ color: {color['text_secondary']}; }}
        QFrame#controlSeparator {{ color: {color['border']}; max-height: 1px; }}
        QFrame#eventCard {{
            background: {color['panel']};
            border: 1px solid {color['border_soft']};
            border-radius: {radius['control']}px;
        }}
        QPushButton#windowControl {{
            background: transparent;
            border: 1px solid transparent;
            border-radius: {radius['control']}px;
            color: {color['text_muted']};
            font-size: 17px;
        }}
        QPushButton#windowControl:hover {{
            background: {color['surface_hover']};
            color: {color['text_primary']};
        }}
        QPushButton#windowControl:pressed {{ background: {color['surface_pressed']}; }}
        QPushButton#windowControl:focus {{ border: 1px solid {color['focus']}; }}
        QPushButton#dockButton {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 rgba(49, 61, 78, 230), stop:0.55 rgba(23, 30, 41, 245),
                stop:1 rgba(13, 18, 26, 250));
            border: 1px solid rgba(175, 198, 224, 72);
            border-radius: 25px;
            color: {color['text_primary']};
            font-size: 19px;
            font-weight: 600;
        }}
        QPushButton#dockButton:hover {{
            background: rgba(76, 93, 115, 238);
            border-color: rgba(200, 221, 244, 125);
        }}
        QPushButton#dockButton:pressed {{ background: rgba(106, 127, 150, 235); }}
        QPushButton#dockButton:focus {{ border: 2px solid {color['focus']}; }}
        QPushButton#dockButton[loading="true"] {{
            background: rgba(100, 110, 123, 235);
            border-color: rgba(190, 198, 208, 125);
            color: #f1f3f6;
        }}
        QPushButton#dockButton[loading="true"]:hover {{
            background: rgba(117, 127, 140, 245);
        }}
        QFrame#triggerCard:disabled {{
            background: rgba(73, 82, 94, 150);
            border-color: rgba(137, 149, 165, 60);
        }}
        QFrame#triggerCard:disabled QLabel#triggerIcon {{ color: #8894a2; }}
        QFrame#triggerCard:disabled QLabel#triggerTitle {{ color: #9aa5b2; }}
        QFrame#assignmentDropZone:disabled {{
            background: rgba(38, 45, 54, 100);
            border-color: rgba(112, 124, 140, 45);
        }}
        QMenu#trayMenu {{
            background: {color['panel']};
            border: 1px solid {color['border_soft']};
            color: {color['text_primary']};
            padding: 4px;
        }}
        QMenu#trayMenu::item {{
            border: 1px solid transparent;
            border-radius: 6px;
            text-align: left;
            padding: 5px 10px;
        }}
        QMenu#trayMenu::item:selected {{
            background: {color['surface_hover']};
            border-color: {color['border_soft']};
        }}
        QMenu#trayMenu::separator {{
            height: 1px;
            background: {color['border']};
            margin: 4px 8px;
        }}

        QFrame#volumeCapsule QSlider::groove:vertical {{
            background: #35404d; width: 4px; border-radius: 2px;
        }}
        QFrame#volumeCapsule QSlider::sub-page:vertical {{
            background: #29323e; border-radius: 2px;
        }}
        QFrame#volumeCapsule QSlider::add-page:vertical {{
            background: {color['accent']}; border-radius: 2px;
        }}
        QFrame#volumeCapsule QSlider::handle:vertical {{
            background: {color['accent']}; border: 2px solid {color['panel']};
            width: 13px; height: 13px; margin: 0 -6px; border-radius: 7px;
        }}
        QFrame#volumeCapsule QSlider::handle:vertical:hover {{ background: {color['accent_hover']}; }}
        QFrame#volumeCapsule QSlider::handle:vertical:pressed {{ background: white; }}
        QPushButton#toggleButton {{
            background: {color['accent']};
            border: 1px solid {color['accent']};
            border-radius: {radius['button']}px;
            color: {color['accent_text']};
            font-size: 11px;
            font-weight: 700;
            padding: 9px 13px;
        }}
        QPushButton#toggleButton:hover {{ background: {color['accent_hover']}; border-color: {color['accent_hover']}; }}
        QPushButton#toggleButton:pressed {{ background: {color['accent_pressed']}; border-color: {color['accent_pressed']}; }}
        QPushButton#toggleButton:focus {{ border: 1px solid {color['focus']}; }}
        QPushButton#toggleButton:disabled {{ background: #39483f; border-color: #39483f; color: #c4d1c9; }}
        QPushButton#moreButton {{
            background: transparent;
            border: 1px solid transparent;
            border-radius: {radius['control']}px;
            color: {color['text_secondary']};
            font-size: 10px;
            font-weight: 600;
            padding: 8px 9px;
        }}
        QPushButton#moreButton:hover {{ background: {color['surface_hover']}; color: {color['text_primary']}; }}
        QPushButton#moreButton:pressed {{ background: {color['surface_pressed']}; }}
        QPushButton#moreButton:focus {{ border: 1px solid {color['focus']}; }}
        QPushButton#expandButton {{
            background: transparent;
            border: 1px solid transparent;
            border-radius: {radius['control']}px;
            color: {color['text_secondary']};
            font-size: 15px;
            font-weight: 700;
            min-width: 25px;
            min-height: 28px;
        }}
        QPushButton#expandButton:hover {{ background: {color['surface_hover']}; color: {color['accent']}; }}
        QPushButton#expandButton:pressed {{ background: {color['surface_pressed']}; }}
        QPushButton#expandButton:focus {{ border: 1px solid {color['focus']}; }}
        QRadioButton {{
            color: {color['text_secondary']};
            spacing: 8px;
            font-size: 11px;
        }}
        QRadioButton::indicator {{
            width: 15px; height: 15px;
            border: 1px solid {color['text_muted']};
            border-radius: 8px;
            background: {color['panel']};
        }}
        QRadioButton::indicator:hover {{ border-color: {color['accent']}; }}
        QRadioButton::indicator:checked {{
            border: 1px solid {color['accent']};
            background: {color['accent']};
        }}
        QRadioButton:disabled {{ color: {color['text_subtle']}; }}
        QRadioButton::indicator:disabled {{ border-color: {color['text_subtle']}; }}
        QRadioButton::indicator:checked:disabled {{
            border-color: {color['accent']};
            background: {color['accent']};
        }}
        QComboBox#instrumentSelector {{
            background: {color['panel']};
            border: 1px solid {color['border']};
            border-radius: {radius['control']}px;
            color: {color['text_primary']};
            font-size: 10px;
            padding: 7px 8px;
        }}
        QComboBox#instrumentSelector:hover {{ background: {color['panel_hover']}; border-color: #455365; }}
        QComboBox#instrumentSelector:focus {{ border: 1px solid {color['focus']}; }}
        QComboBox#instrumentSelector:disabled {{ color: {color['text_subtle']}; }}
        QComboBox#instrumentSelector::drop-down {{ border: 0; width: 22px; }}
        QComboBox#instrumentSelector QAbstractItemView {{
            background: {color['panel']};
            color: {color['text_primary']};
            selection-background-color: {color['selection']};
            border: 1px solid {color['border']};
            outline: 0;
            padding: 4px;
        }}
        QSlider::groove:horizontal {{ background: #35404d; height: 4px; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {color['accent']}; border-radius: 2px; }}
        QSlider::add-page:horizontal {{ background: #29323e; border-radius: 2px; }}
        QSlider::handle:horizontal {{
            background: {color['accent']};
            border: 2px solid {color['panel']};
            width: 13px;
            height: 13px;
            margin: -6px 0;
            border-radius: 7px;
        }}
        QSlider::handle:horizontal:hover {{ background: {color['accent_hover']}; }}
        QSlider::handle:horizontal:pressed {{ background: white; }}
        QSlider::handle:horizontal:focus {{ border-color: {color['focus']}; }}
        QSlider::groove:vertical {{ background: #35404d; width: 4px; border-radius: 2px; }}
        QSlider::sub-page:vertical {{ background: {color['accent']}; border-radius: 2px; }}
        QSlider::add-page:vertical {{ background: #29323e; border-radius: 2px; }}
        QSlider::handle:vertical {{
            background: {color['accent']}; border: 2px solid {color['panel']};
            width: 13px; height: 13px; margin: 0 -6px; border-radius: 7px;
        }}

        /* ---- On-screen input pad ---- */
        QLabel#padTitle {{
            color: {color['text_primary']};
            font-size: 13px;
            font-weight: 800;
            letter-spacing: 1px;
        }}
        QLabel#padHint {{ color: {color['text_muted']}; font-size: 10px; }}
        QPushButton#padButton {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 rgba(49, 61, 78, 230), stop:0.55 rgba(23, 30, 41, 245),
                stop:1 rgba(13, 18, 26, 250));
            border: 1px solid rgba(175, 198, 224, 72);
            border-radius: {radius['button']}px;
            color: {color['text_primary']};
            font-size: 12px;
            font-weight: 700;
        }}
        QPushButton#padButton:hover {{
            background: rgba(76, 93, 115, 238);
            border-color: rgba(200, 221, 244, 125);
            color: white;
        }}
        QPushButton#padButton:pressed {{
            background: {color['accent']};
            border-color: {color['accent']};
            color: {color['accent_text']};
        }}
        QPushButton#padButton:checked {{
            background: rgba(139, 226, 183, 36);
            border-color: {color['accent']};
            color: {color['accent']};
        }}
        QPushButton#padButton:focus {{ border: 1px solid {color['focus']}; }}
        QPushButton#padKey {{
            background: {color['panel']};
            border: 1px solid {color['border']};
            border-radius: {radius['button']}px;
            color: {color['text_secondary']};
            font-size: 13px;
            font-weight: 800;
        }}
        QPushButton#padKey:hover {{ background: {color['panel_hover']}; color: white; }}
        QPushButton#padKey:pressed {{
            background: {color['accent']};
            border-color: {color['accent']};
            color: {color['accent_text']};
        }}
        QPushButton#padKey:focus {{ border: 1px solid {color['focus']}; }}
    """
