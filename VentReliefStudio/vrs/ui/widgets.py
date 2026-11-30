"""Small shared widgets."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


def label(text="", name=None):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    return w


def panel():
    f = QFrame()
    f.setObjectName("panel")
    return f


class Number(QDoubleSpinBox):
    """Spin box that ignores the wheel unless it has focus, so scrolling a form
    cannot change a value."""

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setKeyboardTracking(False)
        self.setAlignment(Qt.AlignmentFlag.AlignRight)

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class Card(QFrame):
    """Result tile. A click asks the window to show where the value comes from."""

    clicked = pyqtSignal()

    def __init__(self, title, unit, hint=""):
        super().__init__()
        self.setObjectName("card")
        self.setToolTip(hint)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(13, 8, 12, 9)
        v.setSpacing(1)
        v.addWidget(label(title, "muted"))
        row = QHBoxLayout()
        row.setSpacing(5)
        self.value = label("—", "value")
        row.addWidget(self.value)
        row.addWidget(label(unit, "muted"), 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch()
        self.delta = label("", "delta")
        row.addWidget(self.delta, 0, Qt.AlignmentFlag.AlignBottom)
        v.addLayout(row)

    def show_value(self, text, delta=""):
        self.value.setText(text)
        self.delta.setText(delta)

    def set_active(self, on):
        self.setProperty("active", on)
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            ev.position().toPoint()
        ):
            self.clicked.emit()


class Segmented(QWidget):
    """Row of mutually exclusive buttons."""

    changed = pyqtSignal(int)

    def __init__(self, names):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.group = QButtonGroup(self)
        for i, name in enumerate(names):
            b = QToolButton()
            b.setObjectName("seg")
            b.setText(name)
            b.setCheckable(True)
            b.setProperty("first", i == 0)
            b.setProperty("last", i == len(names) - 1)
            self.group.addButton(b, i)
            row.addWidget(b)
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self.changed)

    def index(self):
        return self.group.checkedId()

    def set_index(self, i):
        self.group.button(i).setChecked(True)


def num(value, digits, signed=False):
    """Fixed-point text that never shows a negative zero."""
    value = round(value, digits) + 0.0
    return f"{value:+.{digits}f}" if signed else f"{value:.{digits}f}"


def make_table(headings, stretch=0):
    t = QTableWidget(0, len(headings))
    t.setHorizontalHeaderLabels(headings)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(26)
    h = t.horizontalHeader()
    h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    h.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    h.setHighlightSections(False)
    return t


def fill_table(t, rows, bold_rows=(), left=(0,)):
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            item = QTableWidgetItem(str(cell))
            if len(str(cell)) > 20:
                item.setToolTip(str(cell))
            if j not in left:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if i in bold_rows:
                f = item.font()
                f.setBold(True)
                item.setFont(f)
            t.setItem(i, j, item)
