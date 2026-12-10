"""Design system: the one place for colours, type and the stylesheet.

Principles (see README, "Interface"):
- Dark cockpit: normal states are quiet; colour appears only for a deviation (amber, red) and for the one
  primary action on a screen (optic blue, the only hue no status uses).
- The microscope image is the brightest, warmest thing on screen; the chrome around it is cool and low-chroma.
- Numbers are instruments: coordinates, loads and pulse numbers use Bahnschrift (Windows' DIN 1451 face).
  Running text uses Segoe UI. Logs and controller dumps use a monospace face.
- Red is reserved for Hold and faults.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

ICONS = (Path(__file__).resolve().parent / "icons").as_posix()

COLORS = {
    # surfaces, darkest to lightest
    "well": "#12171B",      # behind microscope images and plots
    "bg": "#1B2127",        # bench: window ground
    "panel": "#222A31",     # sections
    "raised": "#2C353E",    # buttons, inputs
    "raised_hi": "#36414B",  # hover
    "border": "#3A4550",    # rules and outlines
    # ink
    "text": "#DDE4EA",
    "text_dim": "#8D9AA6",
    "text_faint": "#5F6B76",
    # the one interactive accent
    "optic": "#3D7DBF",
    "optic_hi": "#4F8FD1",
    "optic_ink": "#8DBBE6",  # focus ring, links, plot line
    "optic_dim": "#24425F",  # selected rows
    # status (dark cockpit: shown only when it matters)
    "ok": "#55B776",
    "warn": "#E2A93B",
    "bad": "#E5584F",
    "warn_tint": "#3A3122",
    "bad_tint": "#41262A",
    # hold
    "hold": "#C42B26",
    "hold_hi": "#DA3A33",
    # legacy key kept for code that still reads it
    "panel_alt": "#2C353E",
    "accent_btn": "#2C353E",
    "hold_hover": "#DA3A33",
}

# Colours of things drawn on top of the microscope image. They must read on warm brown stone and grey water.
OVERLAY = {
    "pending": "#00D8F0",   # pulse target not yet fired
    "done": "#5EE08A",
    "skipped": "#F2B84B",
    "reticle": "#FF4B4B",   # crosshair
    "mark": "#FFB000",      # clicked points, disc edge
    "landmark": "#FF8A80",
    "label": "#FFFFFF",
}

# Pulse outcome as ink on the dark UI (table rows, pulse track).
OUTCOME = {"done": COLORS["ok"], "skipped": COLORS["warn"], "pending": COLORS["text"]}

DISPLAY = "Bahnschrift"     # numbers, headings, tabs, buttons
DISPLAY_TIGHT = "Bahnschrift SemiCondensed"
TEXT = "Segoe UI"            # running text
MONO = "Cascadia Mono"       # logs, controller dumps (falls back to Consolas)

SIZES = {
    "font_px": 14,     # body
    "small_px": 12,    # field labels, captions
    "title_px": 15,    # section titles
    "value_px": 17,    # status values
    "readout_px": 48,  # the pulse number
    "button_min_h": 34,
    "hold_min_h": 64,
    "hold_min_w": 180,
    "tab_min_h": 40,
    "radius_section": 6,
    "radius_control": 4,
}


def _family(name: str, fallback: str) -> str:
    try:
        return name if name in QFontDatabase.families() else fallback
    except Exception:  # noqa: BLE001 - no QGuiApplication yet
        return name


def font(role: str = "text", px: int | None = None, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """A QFont for painting code (plots, overlays): role is 'text', 'display' or 'mono'."""
    fam = {"text": TEXT, "display": DISPLAY, "mono": MONO}[role]
    f = QFont(_family(fam, "Consolas" if role == "mono" else "Segoe UI"))
    f.setPixelSize(px or SIZES["font_px"])
    f.setWeight(weight)
    return f


def stylesheet() -> str:
    c, s = COLORS, SIZES
    d = f'"{DISPLAY}", "Segoe UI"'
    dt = f'"{DISPLAY_TIGHT}", "{DISPLAY}", "Segoe UI"'
    t = f'"{TEXT}"'
    m = f'"{MONO}", "Consolas", monospace'
    rs, rc = s["radius_section"], s["radius_control"]
    return f"""
    /* ---------- ground and text ---------- */
    QWidget {{ background: {c['bg']}; color: {c['text']}; font-family: {t}; font-size: {s['font_px']}px;
               selection-background-color: {c['optic_dim']}; selection-color: {c['text']}; }}
    QMainWindow, QTabWidget::pane, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {c['bg']}; border: none; }}
    QLabel {{ background: transparent; }}
    QLabel:disabled {{ color: {c['text_faint']}; }}
    QToolTip {{ background: {c['raised']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 6px 8px; }}

    /* ---------- tabs: the workflow, left to right ---------- */
    QTabWidget::pane {{ border: none; border-top: 1px solid {c['border']}; }}
    QTabBar {{ background: transparent; }}
    QTabBar::tab {{ background: transparent; color: {c['text_dim']}; font-family: {d}; font-size: 15px;
                    padding: 10px 20px 9px 20px; min-height: {s['tab_min_h'] - 20}px; margin-right: 2px;
                    border: none; border-bottom: 3px solid transparent; }}
    QTabBar::tab:hover {{ color: {c['text']}; border-bottom-color: {c['border']}; }}
    QTabBar::tab:selected {{ color: {c['text']}; border-bottom-color: {c['optic']}; }}
    QTabBar::tab:focus {{ color: {c['text']}; }}
    QTabWidget#SubTabs QTabBar::tab {{ font-size: 14px; padding: 7px 14px 6px 14px; min-height: 18px; }}

    /* ---------- sections ---------- */
    QGroupBox {{ background: {c['panel']}; border: none; border-radius: {rs}px;
                 margin-top: 24px; padding: 4px 12px 10px 12px; }}
    QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 2px; top: 2px;
                        padding: 0 0 6px 0; color: {c['text_dim']}; font-family: {d}; font-size: {s['title_px']}px; }}
    QGroupBox QLabel, QGroupBox QCheckBox, QGroupBox QRadioButton {{ background: transparent; }}
    QWidget#Column {{ background: transparent; }}

    /* ---------- buttons ---------- */
    QPushButton {{ background: {c['raised']}; color: {c['text']}; border: 1px solid {c['border']};
                   border-radius: {rc}px; padding: 6px 14px; min-height: {s['button_min_h'] - 14}px;
                   font-family: {d}; font-size: 14px; }}
    QPushButton:hover {{ background: {c['raised_hi']}; }}
    QPushButton:pressed {{ background: {c['panel']}; }}
    QPushButton:focus {{ border-color: {c['optic_ink']}; }}
    QPushButton:disabled {{ color: {c['text_faint']}; background: {c['panel']}; border-color: {c['panel']}; }}
    QPushButton#Primary {{ background: {c['optic']}; border-color: {c['optic']}; color: #FFFFFF;
                           font-size: 16px; font-weight: 600; padding: 8px 22px; min-height: 26px; }}
    QPushButton#Primary:hover {{ background: {c['optic_hi']}; border-color: {c['optic_hi']}; }}
    QPushButton#Primary:disabled {{ background: {c['optic_dim']}; border-color: {c['optic_dim']}; color: {c['text_dim']}; }}
    QPushButton#Quiet {{ background: transparent; border-color: {c['border']}; color: {c['text_dim']}; }}
    QPushButton#Quiet:hover {{ color: {c['text']}; background: {c['raised']}; }}
    QPushButton#Sim {{ background: transparent; border: 1px dashed {c['text_faint']}; color: {c['text_dim']}; }}
    QPushButton#Sim:hover {{ color: {c['text']}; }}

    /* ---------- inputs ---------- */
    QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background: {c['well']}; border: 1px solid {c['border']}; border-radius: {rc}px; padding: 4px 6px;
        min-height: 22px; }}
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {c['optic_ink']}; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {c['text_faint']}; }}
    QSpinBox, QDoubleSpinBox {{ font-family: {d}; }}
    QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
        background: {c['raised']}; border: none; width: 16px; }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover,
    QDoubleSpinBox::down-button:hover {{ background: {c['raised_hi']}; }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{ICONS}/chevron-up.png"); width: 10px; height: 10px; }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{ICONS}/chevron-down.png"); width: 10px; height: 10px; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow {{ image: url("{ICONS}/chevron-down.png"); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {c['raised']}; border: 1px solid {c['border']};
        selection-background-color: {c['optic_dim']}; outline: none; }}
    QPlainTextEdit#Mono {{ font-family: {m}; font-size: 12px; background: {c['well']}; }}

    QCheckBox, QRadioButton {{ spacing: 8px; padding: 3px 0; }}
    QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; background: {c['well']};
        border: 1px solid {c['text_faint']}; }}
    QCheckBox::indicator {{ border-radius: 3px; }}
    QRadioButton::indicator {{ border-radius: 8px; }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {c['text_dim']}; }}
    QCheckBox::indicator:checked {{ background: {c['optic']}; border-color: {c['optic']}; image: url("{ICONS}/check.png"); }}
    QRadioButton::indicator:checked {{ background: {c['optic']}; border: 4px solid {c['well']}; }}
    QCheckBox:focus, QRadioButton:focus {{ color: {c['optic_ink']}; }}

    /* ---------- lists and tables ---------- */
    QListWidget, QTableWidget, QTableView {{ background: {c['well']}; border: 1px solid {c['border']};
        border-radius: {rc}px; gridline-color: {c['panel']}; alternate-background-color: #161C21; outline: none; }}
    QListWidget::item {{ padding: 4px 6px; }}
    QListWidget::item:selected, QTableWidget::item:selected {{ background: {c['optic_dim']}; color: {c['text']}; }}
    QListWidget::item:hover {{ background: {c['panel']}; }}
    QHeaderView {{ background: {c['well']}; }}
    QHeaderView::section {{ background: {c['panel']}; color: {c['text_dim']}; border: none;
        border-bottom: 1px solid {c['border']}; padding: 6px 8px; font-family: {d}; font-size: 13px; }}
    QTableCornerButton::section {{ background: {c['panel']}; border: none; }}

    /* ---------- scrollbars ---------- */
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle {{ background: {c['raised_hi']}; border-radius: 3px; min-height: 28px; min-width: 28px; }}
    QScrollBar::handle:hover {{ background: {c['text_faint']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

    /* ---------- status strip: dark cockpit annunciators ---------- */
    QFrame#StatusStrip {{ background: {c['panel']}; border: none; border-bottom: 1px solid {c['border']}; }}
    QFrame#Pill {{ background: transparent; border: none; border-left: 3px solid {c['text_faint']};
                   border-radius: 0; }}
    QFrame#Pill[level="ok"]   {{ border-left-color: {c['ok']}; }}
    QFrame#Pill[level="warn"] {{ border-left-color: {c['warn']}; background: {c['warn_tint']}; }}
    QFrame#Pill[level="bad"]  {{ border-left-color: {c['bad']}; background: {c['bad_tint']}; }}
    QLabel#PillLabel {{ color: {c['text_dim']}; font-size: {s['small_px']}px; }}
    QLabel#PillValue {{ color: {c['text']}; font-family: {dt}; font-size: {s['value_px']}px; }}
    QFrame#Pill[level="warn"] QLabel#PillValue {{ color: {c['warn']}; }}
    QFrame#Pill[level="bad"]  QLabel#PillValue {{ color: {c['bad']}; font-weight: 600; }}

    /* ---------- hold bar ---------- */
    QFrame#HoldBar {{ background: {c['panel']}; border: none; border-top: 1px solid {c['border']}; }}
    QPushButton#HoldButton {{ background: {c['hold']}; border: 1px solid {c['hold_hi']}; color: #FFFFFF;
        border-radius: {rs}px; font-family: {d}; font-size: 24px; font-weight: 700; letter-spacing: 1px;
        min-height: {s['hold_min_h'] - 14}px; min-width: {s['hold_min_w']}px; padding: 6px 18px; }}
    QPushButton#HoldButton:hover {{ background: {c['hold_hi']}; }}
    QPushButton#HoldButton:pressed {{ background: #A8231F; }}
    QPushButton#HoldButton:focus {{ border: 2px solid #FFFFFF; }}
    QLabel#KeyHint {{ color: {c['text_faint']}; font-family: {d}; font-size: {s['small_px']}px; }}
    QLabel#Message {{ font-size: 15px; }}
    QLabel#SessionId {{ color: {c['text_faint']}; font-size: {s['small_px']}px; }}

    /* ---------- tab content ---------- */
    QLabel#Help {{ color: {c['text_dim']}; }}
    QLabel#Caption {{ color: {c['text_dim']}; font-size: {s['small_px']}px; }}
    QLabel#Path {{ color: {c['text_dim']}; font-size: {s['small_px']}px; }}
    QLabel#Big {{ font-family: {d}; font-size: 20px; }}
    QLabel#Readout {{ font-family: {d}; font-size: 15px; color: {c['text']}; }}
    QLabel#Banner {{ background: {c['warn_tint']}; color: {c['warn']}; border-left: 3px solid {c['warn']};
                     padding: 8px 10px; border-radius: 0; font-weight: 600; }}
    QLabel#Banner[level="bad"] {{ background: {c['bad_tint']}; color: {c['bad']}; border-left-color: {c['bad']}; }}
    QLabel#PulseCard {{ background: transparent; padding: 0; }}
    QFrame#Readout {{ background: {c['panel']}; border-radius: {rs}px; }}

    QLabel#PlaceholderTitle {{ font-family: {d}; font-size: 26px; }}
    QLabel#PlaceholderBadge {{ color: {c['warn']}; font-weight: 600; }}
    QLabel#PlaceholderBody {{ color: {c['text_dim']}; }}
    """


def palette() -> QPalette:
    """Native widgets (dialogs, menus) take their colours from the palette, not the stylesheet."""
    c = COLORS
    p = QPalette()
    for role, col in ((QPalette.ColorRole.Window, c["bg"]), (QPalette.ColorRole.WindowText, c["text"]),
                      (QPalette.ColorRole.Base, c["well"]), (QPalette.ColorRole.AlternateBase, c["panel"]),
                      (QPalette.ColorRole.Text, c["text"]), (QPalette.ColorRole.Button, c["raised"]),
                      (QPalette.ColorRole.ButtonText, c["text"]), (QPalette.ColorRole.Highlight, c["optic"]),
                      (QPalette.ColorRole.HighlightedText, "#FFFFFF"), (QPalette.ColorRole.ToolTipBase, c["raised"]),
                      (QPalette.ColorRole.ToolTipText, c["text"]), (QPalette.ColorRole.PlaceholderText, c["text_faint"]),
                      (QPalette.ColorRole.Link, c["optic_ink"])):
        p.setColor(role, QColor(col))
    return p


def apply(app) -> None:
    """Style the whole application: palette, default font, stylesheet."""
    app.setStyle("Fusion")  # predictable rendering of the stylesheet on every Windows version
    app.setPalette(palette())
    app.setFont(font("text"))
    app.setStyleSheet(stylesheet())
