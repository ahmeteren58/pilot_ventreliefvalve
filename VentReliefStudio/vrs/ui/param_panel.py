"""Parameter editor: one collapsible form per component."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QLabel,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..params import GROUPS, Choice, visible
from .widgets import Number


class ParamPanel(QWidget):
    changed = pyqtSignal()
    group_shown = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.editors, self.labels, self.heads, self.bodies = {}, {}, {}, {}
        self.loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        host = QWidget()
        host.setObjectName("forms")
        host.setStyleSheet("QWidget#forms {background:white}")
        scroll.setWidget(host)
        col = QVBoxLayout(host)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        for name, items in GROUPS.items():
            head = QToolButton()
            head.setObjectName("group")
            head.setCheckable(True)
            head.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            head.setArrowType(Qt.ArrowType.RightArrow)
            head.setText(name)
            head.setSizePolicy(head.sizePolicy().Policy.Expanding, head.sizePolicy().Policy.Fixed)
            head.clicked.connect(lambda _, n=name: self.show_group(n if self.open != n else None))
            col.addWidget(head)
            body = QWidget()
            grid = QGridLayout(body)
            grid.setContentsMargins(14, 4, 12, 12)
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(5)
            grid.setColumnStretch(0, 1)
            for row, item in enumerate(items):
                text = QLabel(item.label)
                text.setObjectName("muted")
                text.setToolTip(item.help)
                if isinstance(item, Choice):
                    w = QComboBox()
                    for key, shown in item.options.items():
                        w.addItem(shown, key)
                    w.currentIndexChanged.connect(self._edited)
                else:
                    w = Number()
                    w.setDecimals(item.decimals)
                    w.setRange(item.low, item.high)
                    w.setSingleStep(10 ** -min(item.decimals, 1))
                    w.setSuffix(" " + item.unit)
                    w.setValue(item.default)
                    w.valueChanged.connect(self._edited)
                w.setToolTip(item.help)
                w.setFixedWidth(128)
                grid.addWidget(text, row, 0)
                grid.addWidget(w, row, 1)
                self.editors[item.key], self.labels[item.key] = w, text
            body.hide()
            col.addWidget(body)
            self.heads[name], self.bodies[name] = head, body
        col.addStretch()
        self.open = None
        self.show_group("Tank")
        self._refresh()

    def show_group(self, name):
        self.open = name
        for n, head in self.heads.items():
            on = n == name
            head.setChecked(on)
            head.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
            self.bodies[n].setVisible(on)
        if name:
            self.group_shown.emit(name)

    def settings(self):
        return {
            k: w.currentData() if isinstance(w, QComboBox) else w.value()
            for k, w in self.editors.items()
        }

    def set_settings(self, data):
        self.loading = True
        try:
            for k, v in data.items():
                w = self.editors[k]
                if isinstance(w, QComboBox):
                    w.setCurrentIndex(w.findData(v))
                else:
                    w.setValue(v)
        finally:
            self.loading = False
        self._refresh()

    def _refresh(self):
        s = self.settings()
        for k, w in self.editors.items():
            show = visible(k, s)
            w.setVisible(show)
            self.labels[k].setVisible(show)

    def _edited(self, *_):
        if not self.loading:
            self._refresh()
            self.changed.emit()
