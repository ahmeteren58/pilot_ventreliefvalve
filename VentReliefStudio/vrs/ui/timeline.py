"""Sequence strip: when the feed, the pilot and the main poppet are active."""

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QSizePolicy, QWidget

from . import theme

ROWS = ("Besleme", "Pilot", "Ana popet")
LEFT, RIGHT, TOP, ROW_H, GAP = 70, 12, 6, 11, 4


def runs(t, mask):
    """Start and end times of the True stretches of a mask."""
    if not len(t):
        return []
    edges = np.flatnonzero(np.diff(mask.astype(np.int8)))
    bounds = np.r_[0, edges + 1, len(t)]
    return [
        (float(t[a]), float(t[min(b, len(t) - 1)]))
        for a, b in zip(bounds[:-1], bounds[1:])
        if mask[a]
    ]


def nice_step(span, target=8):
    raw = span / target
    mag = 10 ** np.floor(np.log10(raw))
    return float(next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw))


class Timeline(QWidget):
    time_picked = pyqtSignal(float)

    def __init__(self):
        super().__init__()
        self.duration = 1.0
        self.time = 0.0
        self.bars = [[], [], [], []]
        self.cycle = None
        self.window = None
        self.setFixedHeight(TOP + 3 * (ROW_H + GAP) + 20)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_result(self, result):
        t, c = result.t, result.curves
        self.duration = float(t[-1])
        stroke = result.settings["stroke"]
        self.bars = [
            runs(t, c["qin"] > 1e-9),
            runs(t, c["z"] > 0.5),
            runs(t, c["x"] > 1e-6),
            runs(t, c["x"] >= stroke * 0.999),
        ]
        self.update()

    def set_cycle(self, cycle):
        self.cycle = cycle
        self.update()

    def set_window(self, lo, hi):
        self.window = (lo, hi)
        self.update()

    def set_time(self, t):
        self.time = t
        self.update()

    def _x(self, t):
        return LEFT + (self.width() - LEFT - RIGHT) * t / self.duration

    def _pick(self, ev):
        span = self.width() - LEFT - RIGHT
        t = (ev.position().x() - LEFT) / span * self.duration
        self.time_picked.emit(float(min(max(t, 0.0), self.duration)))

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self._pick(ev)

    def mouseMoveEvent(self, ev):
        if ev.buttons() & Qt.MouseButton.LeftButton:
            self._pick(ev)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width() - LEFT - RIGHT
        bottom = TOP + 3 * (ROW_H + GAP)
        if self.cycle is not None:
            a, b = self._x(self.cycle.start), self._x(self.cycle.end)
            p.fillRect(QRectF(a, TOP - 3, max(b - a, 1), bottom - TOP + 2), QColor("#eef6f5"))
        colors = (theme.SIGNAL["qin"], theme.SIGNAL["z"], "#8fcfc8", theme.ACCENT)
        p.setFont(theme.font(10))
        for row, name in enumerate(ROWS):
            y = TOP + row * (ROW_H + GAP)
            p.setPen(QColor(theme.MUTED))
            p.drawText(
                QRectF(0, y - 2, LEFT - 10, ROW_H + 4),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                name,
            )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#eef1f4"))
            p.drawRoundedRect(QRectF(LEFT, y, width, ROW_H), 3, 3)
            for index in ((0,), (1,), (2, 3))[row]:
                p.setBrush(QColor(colors[index]))
                for a, b in self.bars[index]:
                    xa, xb = self._x(a), self._x(b)
                    p.drawRoundedRect(QRectF(xa, y, max(xb - xa, 1.5), ROW_H), 2, 2)
        # Time axis
        step = nice_step(self.duration)
        p.setFont(theme.font(9))
        decimals = max(0, int(np.ceil(-np.log10(step))))
        tick = 0.0
        while tick <= self.duration * (1 + 1e-9):
            x = self._x(tick)
            p.setPen(QPen(QColor(theme.BORDER), 1))
            p.drawLine(QPointF(x, TOP - 2), QPointF(x, bottom))
            p.setPen(QColor(theme.FAINT))
            p.drawText(
                QRectF(x - 30, bottom + 1, 60, 14),
                Qt.AlignmentFlag.AlignCenter,
                f"{tick:.{decimals}f} s",
            )
            tick += step
        if self.window is not None:
            a, b = (self._x(min(max(v, 0.0), self.duration)) for v in self.window)
            p.setPen(QPen(QColor(theme.STEEL), 1))
            p.setBrush(QColor(39, 71, 102, 22))
            p.drawRoundedRect(QRectF(a, TOP - 3, max(b - a, 2), bottom - TOP + 3), 2, 2)
        x = self._x(self.time)
        p.setPen(QPen(QColor(theme.TEXT), 1.4))
        p.drawLine(QPointF(x, TOP - 4), QPointF(x, bottom + 1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.TEXT))
        p.drawPolygon(
            QPolygonF([QPointF(x - 5, TOP - 6), QPointF(x + 5, TOP - 6), QPointF(x, TOP + 1)])
        )
        p.end()
