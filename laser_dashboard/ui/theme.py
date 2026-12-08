"""The single stylesheet. All colours and sizes live here so they can be tuned for the lab display.

Colour is reserved for status (green, amber, red) and the Hold button.
"""

from __future__ import annotations

COLORS = {
    "bg": "#16181c",
    "panel": "#1e2127",
    "panel_alt": "#252a31",
    "border": "#343a43",
    "text": "#e6e8eb",
    "text_dim": "#9aa3ad",
    "ok": "#3fb950",
    "warn": "#d9a000",
    "bad": "#f0524f",
    "hold": "#c62828",
    "hold_hover": "#e53935",
    "accent_btn": "#2f3640",
}

SIZES = {
    "font_px": 15,
    "button_min_h": 44,
    "hold_min_h": 64,
    "hold_min_w": 180,
    "tab_min_h": 44,
}


def stylesheet() -> str:
    c, s = COLORS, SIZES
    return f"""
    QWidget {{ background: {c['bg']}; color: {c['text']}; font-size: {s['font_px']}px; }}
    QMainWindow, QTabWidget::pane {{ background: {c['bg']}; border: none; }}

    QTabBar::tab {{ background: {c['panel']}; color: {c['text_dim']}; padding: 10px 22px;
                    min-height: {s['tab_min_h'] - 20}px; border: 1px solid {c['border']}; border-bottom: none; }}
    QTabBar::tab:selected {{ background: {c['panel_alt']}; color: {c['text']}; }}
    QTabBar::tab:hover {{ color: {c['text']}; }}

    QPushButton {{ background: {c['accent_btn']}; border: 1px solid {c['border']}; border-radius: 6px;
                   padding: 8px 18px; min-height: {s['button_min_h'] - 16}px; }}
    QPushButton:hover {{ border-color: {c['text_dim']}; }}
    QPushButton:pressed {{ background: {c['panel']}; }}

    QFrame#StatusStrip, QFrame#HoldBar {{ background: {c['panel']}; border: 1px solid {c['border']}; }}

    QFrame#Pill {{ background: {c['panel_alt']}; border: 1px solid {c['border']}; border-left: 5px solid {c['text_dim']}; border-radius: 4px; }}
    QFrame#Pill[level="ok"]   {{ border-left-color: {c['ok']}; }}
    QFrame#Pill[level="warn"] {{ border-left-color: {c['warn']}; }}
    QFrame#Pill[level="bad"]  {{ border-left-color: {c['bad']}; }}
    QLabel#PillLabel {{ background: transparent; color: {c['text_dim']}; font-size: {s['font_px'] - 3}px; }}
    QLabel#PillValue {{ background: transparent; font-weight: 600; }}
    QFrame#Pill[level="ok"]   QLabel#PillValue {{ color: {c['ok']}; }}
    QFrame#Pill[level="warn"] QLabel#PillValue {{ color: {c['warn']}; }}
    QFrame#Pill[level="bad"]  QLabel#PillValue {{ color: {c['bad']}; }}

    QPushButton#HoldButton {{ background: {c['hold']}; border: 2px solid {c['hold_hover']}; color: white;
                              font-size: {s['font_px'] + 7}px; font-weight: 800; letter-spacing: 3px;
                              min-height: {s['hold_min_h']}px; min-width: {s['hold_min_w']}px; }}
    QPushButton#HoldButton:hover {{ background: {c['hold_hover']}; }}
    QLabel#Message {{ background: transparent; }}
    QLabel#SessionId {{ background: transparent; color: {c['text_dim']}; }}

    QLabel#PlaceholderTitle {{ font-size: {s['font_px'] + 9}px; font-weight: 700; background: transparent; }}
    QLabel#PlaceholderBadge {{ color: {c['warn']}; background: transparent; font-weight: 600; }}
    QLabel#PlaceholderBody {{ color: {c['text_dim']}; background: transparent; }}
    QToolTip {{ background: {c['panel_alt']}; color: {c['text']}; border: 1px solid {c['border']}; }}

    QGroupBox {{ border: 1px solid {c['border']}; border-radius: 4px; margin-top: 14px; padding: 8px 6px 6px 6px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; color: {c['text_dim']}; }}
    QPushButton#Primary {{ background: #1f6feb; border-color: #388bfd; font-weight: 700; }}
    QPushButton:disabled {{ color: {c['text_dim']}; background: {c['panel']}; }}
    QLabel#PulseCard {{ background: {c['panel_alt']}; padding: 10px; border-radius: 4px; }}
    QLabel#Banner {{ color: {c['warn']}; font-weight: 700; background: transparent; }}
    QLabel#Big {{ font-size: {s['font_px'] + 5}px; font-weight: 600; background: transparent; }}
    QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QTableWidget {{
        background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 3px; padding: 3px; }}
    QHeaderView::section {{ background: {c['panel_alt']}; color: {c['text_dim']}; border: none; padding: 4px; }}
    """
