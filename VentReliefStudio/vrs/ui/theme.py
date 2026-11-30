"""Colours, fonts and the application style sheet."""

from PyQt6.QtGui import QColor, QFont, QFontDatabase

BG = "#f2f4f6"
SURFACE = "#ffffff"
BORDER = "#dce2e7"
GRID = "#e6ebef"
TEXT = "#1d2b38"
MUTED = "#687785"
FAINT = "#9aa6b1"
HEADER = "#15273a"
ACCENT = "#0b7f79"
ACCENT_SOFT = "#e3f2f0"
WARN = "#b4541c"
STEEL = "#274766"

# One colour per signal, shared by the plots, the valve view and the timeline.
SIGNAL = {
    "pt": "#274766",
    "pl": "#0b8f86",
    "pc": "#c8642a",
    "x": "#0b8f86",
    "v": "#5a78ad",
    "z": "#8a5fa8",
    "xp": "#8a5fa8",
    "qin": "#8492a3",
    "qp": "#0b8f86",
    "qb": "#c8642a",
    "ql": "#5a78ad",
    "qm": "#274766",
    "tt": "#274766",
    "tl": "#0b8f86",
    "tc": "#c8642a",
    "f_chamber": "#0b8f86",
    "f_tank": "#274766",
    "f_spring": "#c8642a",
    "f_flow": "#8a5fa8",
    "f_fric": "#8492a3",
    "f_damp": "#b9a44c",
    "f_net": "#1d2b38",
    "dpt": "#274766",
    "m_in": "#8492a3",
    "m_main": "#274766",
    "m_bleed": "#c8642a",
    "am": "#274766",
}

# Pressure ramp of the valve view, ambient to the highest pressure of the run.
PRESSURE_RAMP = [(0.0, "#eef1f4"), (0.35, "#bfe0dc"), (0.7, "#4fa9a6"), (1.0, "#1f5f7d")]


def ramp(stops, f):
    f = min(1.0, max(0.0, f))
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if f <= b:
            u = (f - a) / (b - a)
            p, q = QColor(ca), QColor(cb)
            return QColor(
                round(p.red() + (q.red() - p.red()) * u),
                round(p.green() + (q.green() - p.green()) * u),
                round(p.blue() + (q.blue() - p.blue()) * u),
            )
    return QColor(stops[-1][1])


def family():
    have = set(QFontDatabase.families())
    return next(
        (f for f in ("Inter", "Segoe UI", "Helvetica Neue", "DejaVu Sans") if f in have), ""
    )


def font(size=10, bold=False, mono=False):
    f = QFont(family())
    if mono:
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setFamily("DejaVu Sans Mono" if "DejaVu Sans Mono" in QFontDatabase.families() else "")
    f.setPixelSize(size)
    f.setBold(bold)
    return f


def stylesheet():
    return f"""
QWidget {{font-family:"{family()}";font-size:12px;color:{TEXT}}}
QMainWindow, QWidget#base {{background:{BG}}}
QFrame#header {{background:{HEADER}}}
QLabel#brand {{font-size:16px;font-weight:600;color:white}}
QLabel#project {{font-size:12px;color:#b9c8d6}}
QLabel#muted {{color:{MUTED};font-size:11px}}
QLabel#section {{font-size:11px;font-weight:600;color:{MUTED};letter-spacing:0.6px}}
QLabel#title {{font-size:13px;font-weight:600;color:{TEXT}}}
QLabel#value {{font-size:21px;font-weight:600;color:{TEXT}}}
QLabel#delta {{font-size:11px;color:{MUTED}}}
QLabel#badge {{background:{ACCENT_SOFT};color:{ACCENT};border-radius:9px;padding:2px 10px;
  font-weight:600;font-size:11px}}
QLabel#badge[warn="true"] {{background:#fbeee4;color:{WARN}}}
QFrame#card, QFrame#panel {{background:{SURFACE};border:1px solid {BORDER};border-radius:8px}}
QFrame#card:hover {{border-color:#9ccbc5}}
QFrame#card[active="true"] {{border-color:{ACCENT};background:#f3faf9}}
QPushButton, QToolButton, QComboBox {{background:{SURFACE};border:1px solid {BORDER};
  border-radius:5px;padding:4px 10px;min-height:20px}}
QPushButton:hover, QToolButton:hover, QComboBox:hover {{border-color:{ACCENT}}}
QPushButton:disabled, QToolButton:disabled, QComboBox:disabled {{color:{FAINT};background:{BG}}}
QPushButton:checked, QToolButton:checked {{background:{ACCENT_SOFT};border-color:#9ccbc5;
  color:{ACCENT};font-weight:600}}
QPushButton#primary {{background:{ACCENT};border:1px solid {ACCENT};color:white;font-weight:600;
  padding:5px 18px}}
QPushButton#primary:hover {{background:#0a6f6a}}
QPushButton#primary:disabled {{background:#8fbfbb;border-color:#8fbfbb;color:white}}
QFrame#header QToolButton {{background:transparent;border:1px solid #37506a;color:#e4ebf2}}
QFrame#header QToolButton:hover {{border-color:#8fb3c9}}
QFrame#header QToolButton:checked {{background:#20405c;border-color:#5f87a8;color:white}}
QFrame#header QToolButton::menu-indicator {{image:none}}
QToolButton#seg {{border-radius:0;border-left-width:0;padding:4px 11px}}
QToolButton#seg[first="true"] {{border-left-width:1px;border-top-left-radius:5px;
  border-bottom-left-radius:5px}}
QToolButton#seg[last="true"] {{border-top-right-radius:5px;border-bottom-right-radius:5px}}
QToolButton#group {{border:0;border-radius:0;border-top:1px solid {BORDER};background:{SURFACE};
  text-align:left;padding:8px 12px;font-weight:600}}
QToolButton#group:hover {{background:#f6f8f9}}
QToolButton#group:checked {{background:{SURFACE};color:{ACCENT}}}
QToolButton#flat {{border:0;background:transparent;padding:3px 6px}}
QToolButton#flat:hover {{background:{BG}}}
QDoubleSpinBox, QSpinBox, QLineEdit {{background:#f8fafb;border:1px solid {BORDER};
  border-radius:4px;padding:3px 6px;min-height:20px;selection-background-color:{ACCENT}}}
QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus, QLineEdit:focus {{border-color:{ACCENT};
  background:white}}
QDoubleSpinBox:disabled {{color:{FAINT}}}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button, QSpinBox::up-button,
  QSpinBox::down-button {{width:0;border:0}}
QComboBox::drop-down {{border:0;width:18px}}
QComboBox QAbstractItemView {{background:white;border:1px solid {BORDER};
  selection-background-color:{ACCENT_SOFT};selection-color:{TEXT};outline:0}}
QMenu {{background:white;border:1px solid {BORDER};padding:4px}}
QMenu::item {{padding:5px 22px 5px 14px;border-radius:4px}}
QMenu::item:selected {{background:{ACCENT_SOFT};color:{TEXT}}}
QMenu::item:disabled {{color:{FAINT}}}
QMenu::separator {{height:1px;background:{BORDER};margin:4px 8px}}
QTabWidget::pane {{border:0;border-top:1px solid {BORDER};background:{SURFACE}}}
QTabBar::tab {{background:transparent;color:{MUTED};padding:7px 14px;border:0;
  border-bottom:2px solid transparent}}
QTabBar::tab:selected {{color:{ACCENT};border-bottom:2px solid {ACCENT};font-weight:600}}
QTabBar::tab:hover {{color:{TEXT}}}
QTabBar#pages::tab {{padding:9px 16px;font-size:13px}}
QTableWidget {{border:0;background:white;alternate-background-color:#f8fafb;
  selection-background-color:{ACCENT_SOFT};selection-color:{TEXT};gridline-color:{GRID}}}
QHeaderView::section {{border:0;border-bottom:1px solid {BORDER};padding:6px 6px;
  background:#f6f8f9;color:{MUTED};font-weight:600}}
QScrollArea {{border:0;background:transparent}}
QScrollBar:vertical {{width:9px;background:transparent;margin:2px}}
QScrollBar::handle:vertical {{background:#c4ced6;border-radius:3px;min-height:24px}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height:0}}
QScrollBar:horizontal {{height:9px;background:transparent;margin:2px}}
QScrollBar::handle:horizontal {{background:#c4ced6;border-radius:3px;min-width:24px}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{width:0}}
QSplitter::handle {{background:transparent}}
QProgressBar {{border:0;background:#31475c;height:3px;border-radius:1px}}
QProgressBar::chunk {{background:#4fd0c4;border-radius:1px}}
QToolTip {{background:{HEADER};color:white;border:0;padding:5px 7px}}
QTextBrowser {{border:0;background:white}}
QCheckBox {{spacing:6px}}
"""
