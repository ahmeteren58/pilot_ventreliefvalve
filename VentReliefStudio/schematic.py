"""Clickable circuit canvas. All labels and symbols are drawn as vectors."""

from typing import ClassVar

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QSizePolicy, QWidget


class CircuitView(QWidget):
    selected = pyqtSignal(str)
    boxes: ClassVar[dict] = {
        "Tank": (19, 55, 95, 57),
        "Pilot": (193, 9, 104, 48),
        "Hat ve hazne": (356, 9, 130, 48),
        "Ana popet": (356, 99, 130, 48),
    }

    def __init__(self):
        super().__init__()
        self.active = "Tank"
        self.setMinimumHeight(151)
        self.setMaximumHeight(182)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setAccessibleName("Devre şeması ve bileşen seçimi")

    def geometry_map(self):
        scale = min((self.width() - 12) / 650, (self.height() - 8) / 155)
        return (
            scale,
            (self.width() - 650 * scale) / 2,
            (self.height() - 155 * scale) / 2,
        )

    def hit(self, point):
        scale, dx, dy = self.geometry_map()
        p = QPointF((point.x() - dx) / scale, (point.y() - dy) / scale)
        return next((k for k, v in self.boxes.items() if QRectF(*v).contains(p)), None)

    def mousePressEvent(self, ev):
        key = self.hit(ev.position())
        if key and ev.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(key)

    def mouseMoveEvent(self, ev):
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if self.hit(ev.position())
            else Qt.CursorShape.ArrowCursor
        )

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        sc, dx, dy = self.geometry_map()
        p.translate(dx, dy)
        p.scale(sc, sc)
        navy, teal, amber = "#35495d", "#007c77", "#ad6228"

        def pen(c, w=1.6, dashed=False):
            q = QPen(QColor(c), w)
            if dashed:
                q.setStyle(Qt.PenStyle.DashLine)
            p.setPen(q)

        def line(x1, y1, x2, y2, c=navy, w=1.6, dashed=False):
            pen(c, w, dashed)
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        def path(coords, c):
            pp = QPainterPath(QPointF(*coords[0]))
            for xy in coords[1:]:
                pp.lineTo(*xy)
            pen(c, 1.9)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(pp)

        def arrow(x, y, c, down=False):
            tri = (
                [(x, y), (x - 4, y - 7), (x + 4, y - 7)]
                if down
                else [(x, y), (x - 6, y - 3), (x - 6, y + 3)]
            )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c))
            p.drawPolygon(QPolygonF([QPointF(*xy) for xy in tri]))

        def label(rect, text, size=10, color=navy, bold=False):
            font = QFont("Inter")
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            pen(color, 1)
            p.drawText(QRectF(*rect), Qt.AlignmentFlag.AlignCenter, text)

        path([(114, 83), (153, 83), (153, 33), (193, 33)], teal)
        path([(153, 83), (153, 123), (356, 123)], navy)
        line(297, 33, 356, 33, teal)
        path([(486, 33), (574, 33)], teal)
        path([(486, 123), (574, 123)], navy)
        line(421, 57, 421, 99, amber, 1.6, True)
        arrow(421, 98, amber, True)
        label((425, 60, 80, 28), "Piston basıncı", 10, amber)
        for x, y, c in [
            (190, 33, teal),
            (353, 33, teal),
            (353, 123, navy),
            (574, 33, teal),
            (574, 123, navy),
        ]:
            arrow(x, y, c)
        p.setBrush(QColor(teal))
        pen(teal)
        p.drawEllipse(QPointF(153, 83), 2.7, 2.7)
        # Fixed restriction in the pilot exhaust branch.
        for x, direction in ((526, 1), (540, -1)):
            line(x, 25, x + direction * 4, 30, teal)
            line(x + direction * 4, 36, x, 41, teal)
        label((492, 2, 80, 20), "Sabit orifis", 11, teal, True)
        label((576, 18, 72, 30), "Atmosfer", 12)
        label((576, 108, 72, 30), "Atmosfer", 12)
        label((487, 94, 85, 21), "Ana tahliye", 11)
        for key, (x, y, w, h) in self.boxes.items():
            active = key == self.active
            color = teal if active else navy
            pen(teal if active else "#b8c9d2", 2 if active else 1.1)
            p.setBrush(QColor("#e7f5f1" if active else "#f8fafb"))
            p.drawRoundedRect(QRectF(x, y, w, h), 6, 6)
            cx = x + w / 2
            yy = y + 8
            p.setBrush(Qt.BrushStyle.NoBrush)
            pen(color, 1.5)
            if key == "Tank":
                p.drawRoundedRect(QRectF(cx - 10, yy + 1, 20, 19), 6, 6)
                line(cx - 9, yy + 6, cx + 9, yy + 6, color, 1)
            elif key == "Pilot":
                path(
                    [
                        (cx - 12, yy + 1),
                        (cx + 12, yy + 15),
                        (cx + 12, yy + 1),
                        (cx - 12, yy + 15),
                        (cx - 12, yy + 1),
                    ],
                    color,
                )
            elif key == "Ana popet":
                line(cx - 11, yy + 13, cx - 5, yy + 13, color)
                line(cx + 5, yy + 13, cx + 11, yy + 13, color)
                path([(cx - 7, yy + 4), (cx, yy + 11), (cx + 7, yy + 4)], color)
                line(cx, yy, cx, yy + 9, color)
            else:
                path(
                    [
                        (cx - 12, yy),
                        (cx - 12, yy + 13),
                        (cx + 12, yy + 13),
                        (cx + 12, yy),
                    ],
                    color,
                )
                line(cx - 11, yy + 6, cx + 11, yy + 6, color, 2)
                line(cx, yy + 1, cx, yy + 6, color)
            label((x, y + h - 23, w, 20), key, 13, color, True)
        p.end()
