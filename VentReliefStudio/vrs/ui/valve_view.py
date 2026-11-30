"""Animated functional section of the valve.

The drawing is a functional schematic, not the real geometry. Volumes are coloured
by pressure, the poppets follow the computed lifts, and dashes move along the paths
that carry flow.
"""

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QSizePolicy, QWidget

from . import theme

W, H = 490, 512
CX = 330  # main valve axis
SEAT_Y = 272
TANK_Y = 350
STROKE_PX = 24
PILOT_PX = 7
METAL = "#cfd6dd"
PART = "#aeb8c2"
WALL = "#3a4856"

REGIONS = {
    "Tank": QRectF(40, TANK_Y, 410, 140),
    "Besleme": QRectF(2, 404, 38, 52),
    "Pilot": QRectF(64, 96, 92, 130),
    "Hat ve hazne": QRectF(158, 24, 100, 180),
    "Ana popet": QRectF(CX - 74, 20, 222, 330),
}
IDLE = {
    "pt": 1.0, "pl": 1.0, "pc": 1.0, "x": 0.0, "z": 0.0, "qin": 0.0, "qp": 0.0,
    "qb": 0.0, "qm": 0.0, "ch_p": 0.0, "ch_b": 0.0, "ch_m": 0.0,
}  # fmt: skip


class ValveView(QWidget):
    selected = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.frame = dict(IDLE)
        self.active = "Tank"
        self.hover = None
        self.separate = False
        self.pipe = False
        self.stroke = 1.0
        self.p_low, self.p_high = 1.0, 3.0
        self.q_scale = {"qin": 1.0, "qp": 1.0, "qb": 1.0, "qm": 1.0}
        self.offsets = {"qin": 0.0, "qp": 0.0, "qb": 0.0, "qm": 0.0}
        self.setMinimumSize(280, 365)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._tick)

    # ---- data ---------------------------------------------------------------------

    def configure(self, settings, result=None):
        self.separate = settings["layout"] != "common"
        self.pipe = settings["layout"] == "pipe"
        self.stroke = settings["stroke"]
        self.p_low = settings["ambient"]
        self.p_high = max(settings["set_p"], settings["initial"])
        if result is not None:
            c = result.curves
            self.p_high = max(self.p_high, float(c["pt"].max()))
            for k in self.q_scale:
                self.q_scale[k] = max(float(abs(c[k]).max()), 1e-9)
        else:
            rest = dict(IDLE)
            rest.update(pt=settings["initial"], pl=settings["ambient"], pc=settings["ambient"])
            self.set_frame(rest)
        self.update()

    def set_frame(self, frame):
        self.frame = frame
        flowing = any(abs(frame[k]) > 1e-6 for k in self.offsets)
        if flowing and not self.timer.isActive():
            self.timer.start()
        elif not flowing and self.timer.isActive():
            self.timer.stop()
        self.update()

    def _tick(self):
        if not self.isVisible():
            return
        for k in self.offsets:
            q = self.frame[k]
            if abs(q) > 1e-6:
                speed = 0.25 + 0.75 * min(1.0, abs(q) / self.q_scale[k]) ** 0.5
                self.offsets[k] += (1 if q > 0 else -1) * speed * 1.1
        self.update()

    # ---- interaction ----------------------------------------------------------------

    def _map(self):
        scale = min(self.width() / W, self.height() / H)
        return scale, (self.width() - W * scale) / 2, (self.height() - H * scale) / 2

    def _hit(self, pos):
        scale, dx, dy = self._map()
        p = QPointF((pos.x() - dx) / scale, (pos.y() - dy) / scale)
        return next(
            (k for k, r in REGIONS.items() if k != "Ana popet" and r.contains(p)), None
        ) or ("Ana popet" if REGIONS["Ana popet"].contains(p) else None)

    def mousePressEvent(self, ev):
        key = self._hit(ev.position())
        if key and ev.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(key)

    def mouseMoveEvent(self, ev):
        key = self._hit(ev.position())
        if key != self.hover:
            self.hover = key
            self.setCursor(Qt.CursorShape.PointingHandCursor if key else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, ev):
        self.hover = None
        self.update()

    # ---- painting -------------------------------------------------------------------

    def _fluid(self, pressure):
        span = max(self.p_high - self.p_low, 1e-6)
        return theme.ramp(theme.PRESSURE_RAMP, (pressure - self.p_low) / span)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale, dx, dy = self._map()
        p.translate(dx, dy)
        p.scale(scale, scale)
        f = self.frame
        tank, line, chamber = self._fluid(f["pt"]), self._fluid(f["pl"]), self._fluid(f["pc"])
        atm = self._fluid(self.p_low)
        lift = STROKE_PX * min(1.0, max(0.0, f["x"] / self.stroke))
        plift = PILOT_PX * min(1.0, max(0.0, f["z"] / 100))
        wall = QPen(QColor(WALL), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)

        def rect(x, y, w, h, fill, pen=Qt.PenStyle.NoPen, radius=0):
            p.setPen(pen)
            p.setBrush(fill)
            if radius:
                p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)
            else:
                p.drawRect(QRectF(x, y, w, h))

        def lines(points, pen):
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            path = QPainterPath(QPointF(*points[0]))
            for xy in points[1:]:
                path.lineTo(*xy)
            p.drawPath(path)

        def pipe(points, fill, flow=None, width=6):
            lines(
                points,
                QPen(QColor(WALL), width + 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap,
                     Qt.PenJoinStyle.MiterJoin),
            )  # fmt: skip
            lines(
                points,
                QPen(fill, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap,
                     Qt.PenJoinStyle.MiterJoin),
            )  # fmt: skip
            if flow and abs(f[flow]) > 1e-6:
                dash(points, flow)

        def dash(points, flow, width=2.0, color="#ffffff"):
            pen = QPen(QColor(color), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setDashPattern([2.2, 4.0])
            pen.setDashOffset(-self.offsets[flow])
            lines(points, pen)

        def head(x, y, direction, color):
            ax, ay = direction
            nx, ny = -ay, ax
            pts = [
                (x + ax * 9, y + ay * 9),
                (x + nx * 6, y + ny * 6),
                (x - nx * 6, y - ny * 6),
            ]
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(*xy) for xy in pts]))

        def spring(x, top, bottom, half, coils):
            n = coils * 2
            pts = [(x, top)]
            for i in range(n):
                y = top + (bottom - top) * (i + 0.5) / n
                pts.append((x + (half if i % 2 == 0 else -half), y))
            pts.append((x, bottom))
            lines(pts, QPen(QColor("#6d7b88"), 2.2, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))  # fmt: skip

        def text(x, y, w, h, s, size=10, color=theme.MUTED, bold=False, align=None):
            p.setFont(theme.font(size, bold))
            p.setPen(QColor(color))
            p.drawText(QRectF(x, y, w, h), align or Qt.AlignmentFlag.AlignCenter, s)

        def tag(x, y, title, value, w=86):
            rect(x, y, w, 30, QColor(255, 255, 255, 235), QPen(QColor(theme.BORDER), 1), 5)
            left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            text(x + 7, y + 2, w - 10, 12, title, 9, theme.MUTED, align=left)
            text(x + 7, y + 13, w - 10, 15, value, 12, theme.TEXT, True, left)

        def title(key, x, y, w, s, align=None):
            color = theme.ACCENT if key in (self.active, self.hover) else theme.FAINT
            text(x, y, w, 14, s, 10, color, True, align)

        def badge(x, y):
            """Marks a restriction that is passing sonic flow."""
            rect(x, y, 30, 13, QColor(theme.WARN), radius=6)
            text(x, y, 30, 13, "M = 1", 8, "#ffffff", True)

        # Tank and feed
        rect(40, TANK_Y, 410, 140, tank, QPen(QColor(WALL), 3), 30)
        text(330, 466, 110, 14, "TANK", 10, "#ffffff", True)
        pipe([(4, 440), (41, 440)], tank, "qin")
        if f["qin"] > 1e-6:
            head(30, 440, (1, 0), WALL)

        # Sense line and pilot
        pipe([(110, TANK_Y + 1), (110, 220)], tank, "qp")
        rect(70, 116, 80, 104, QColor(METAL), QPen(QColor(WALL), 3), 6)
        rect(78, 124, 64, 62, line)
        rect(98, 190, 24, 30, tank)
        lines([(78, 188), (101, 188)], wall)
        lines([(119, 188), (142, 188)], wall)
        py = 184 - plift
        spring(110, 127, py - 9, 9, 4)
        p.setPen(QPen(QColor(WALL), 1.2))
        p.setBrush(QColor("#f4f6f8"))
        p.drawPolygon(
            QPolygonF(
                [QPointF(*xy) for xy in ((100, py - 9), (120, py - 9), (120, py - 3),
                                         (110, py + 8), (100, py - 3))]
            )
        )  # fmt: skip
        title("Pilot", 64, 98, 92, "PİLOT")
        if f["ch_p"]:
            badge(124, 196)

        # Pilot exhaust line, fixed orifice and piston chamber feed
        pipe([(190, 158), (190, 58)], line, "qb")
        pipe([(149, 158), (CX - 55, 158)], line, "qp")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(WALL))
        for s in (-1, 1):
            p.drawPolygon(
                QPolygonF(
                    [QPointF(190 + s * 5.5, 86), QPointF(190 + s * 1.1, 94),
                     QPointF(190 + s * 5.5, 102)]
                )
            )  # fmt: skip
        if f["qb"] > 1e-6:
            head(190, 56, (0, -1), WALL)
        text(150, 28, 80, 12, "Atmosfer", 9)
        title("Hat ve hazne", 100, 82, 80, "SABİT", Qt.AlignmentFlag.AlignRight)
        title("Hat ve hazne", 100, 94, 80, "ORİFİS", Qt.AlignmentFlag.AlignRight)
        if f["ch_b"]:
            badge(199, 100)
        if self.separate:
            # Restriction between the line and the chamber
            if self.pipe:
                lines(
                    [(226 + i * 5, 158 + (4.5 if i % 2 else -4.5)) for i in range(8)],
                    QPen(QColor(WALL), 1.6),
                )
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(WALL))
                for s in (-1, 1):
                    p.drawPolygon(
                        QPolygonF(
                            [QPointF(236, 158 + s * 5.5), QPointF(244, 158 + s * 1.1),
                             QPointF(252, 158 + s * 5.5)]
                        )
                    )  # fmt: skip

        # Main valve: fluid volumes
        piston_y = 132 - lift
        rect(CX - 26, SEAT_Y, 52, TANK_Y - SEAT_Y + 2, tank)
        rect(CX - 70, 182, 140, 90, atm)
        rect(CX + 70, 210, 72, 40, atm)
        rect(CX - 56, 40, 112, 128, atm)
        rect(CX - 56, piston_y + 14, 112, 168 - piston_y - 14, chamber)
        # Main flow around the lifted poppet, drawn behind the moving parts
        if f["qm"] > 1e-6:
            width = 2.0 + 2.0 * min(1.0, f["qm"] / self.q_scale["qm"])
            under = SEAT_Y - lift / 2
            for side in (1, -1):
                dash([(CX + side * 9, TANK_Y - 6), (CX + side * 9, SEAT_Y + 8)], "qm", width)
            dash(
                [(CX + 9, SEAT_Y + 8), (CX + 46, under), (CX + 58, 240), (CX + 138, 240)],
                "qm", width, theme.STEEL,
            )  # fmt: skip
            dash(
                [(CX - 9, SEAT_Y + 8), (CX - 46, under), (CX - 58, 224), (CX - 34, 198),
                 (CX + 46, 198), (CX + 66, 220), (CX + 138, 220)],
                "qm", width, theme.STEEL,
            )  # fmt: skip
            head(CX + 141, 230, (1, 0), theme.STEEL)
        # Solid parts
        rect(CX - 70, 168, 140, 14, QColor(METAL))
        spring(CX, 44, piston_y, 22, 5)
        rect(CX - 56, piston_y, 112, 14, QColor(PART), QPen(QColor(WALL), 1.5))
        top = SEAT_Y - 14 - lift
        rect(CX - 5, piston_y + 14, 10, top - piston_y - 14, QColor(PART), QPen(QColor(WALL), 1.2))
        p.setPen(QPen(QColor(WALL), 1.5))
        p.setBrush(QColor(PART))
        p.drawPolygon(
            QPolygonF(
                [QPointF(*xy) for xy in ((CX - 38, top), (CX + 38, top), (CX + 38, top + 6),
                                         (CX + 30, top + 14), (CX - 30, top + 14),
                                         (CX - 38, top + 6))]
            )
        )  # fmt: skip
        # Walls
        for pts in (
            [(CX - 26, TANK_Y + 1), (CX - 26, SEAT_Y), (CX - 70, SEAT_Y), (CX - 70, 168)],
            [(CX + 26, TANK_Y + 1), (CX + 26, SEAT_Y), (CX + 70, SEAT_Y), (CX + 70, 250),
             (CX + 142, 250)],
            [(CX + 142, 210), (CX + 70, 210), (CX + 70, 168)],
            [(CX - 56, 168), (CX - 56, 40), (CX + 28, 40)],
            [(CX + 40, 40), (CX + 56, 40), (CX + 56, 168)],
            [(CX - 70, 168), (CX - 7, 168)],
            [(CX + 7, 168), (CX + 70, 168)],
            [(CX - 70, 182), (CX - 7, 182)],
            [(CX + 7, 182), (CX + 70, 182)],
        ):  # fmt: skip
            lines(pts, QPen(QColor(WALL), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap,
                            Qt.PenJoinStyle.MiterJoin))  # fmt: skip
        if f["ch_m"]:
            badge(CX + 34, SEAT_Y + 8)
        text(CX + 76, 190, 70, 12, "Atmosfer", 9)
        title("Ana popet", CX - 56, 22, 112, "ANA POPET")

        # Readouts
        tag(190, 398, "Tank basıncı", f"{f['pt']:.3f} bar", 92)
        if abs(f["qin"]) > 1e-6:
            tag(56, 398, "Besleme", f"{f['qin']:.2f} g/s", 84)
        name = "Hat basıncı" if self.separate else "Hat / hazne basıncı"
        tag(160, 172, name, f"{f['pl']:.3f} bar", 92)
        if self.separate:
            tag(CX + 62, 134, "Hazne basıncı", f"{f['pc']:.3f} bar", 88)
        tag(CX + 62, 62, "Ana strok", f"{f['x']:.2f} mm", 88)
        tag(14, 236, "Pilot açıklığı", f"%{f['z']:.0f}", 80)
        if abs(f["qb"]) > 1e-6:
            tag(198, 46, "Orifis", f"{f['qb']:.3f} g/s", 70)
        if abs(f["qm"]) > 1e-6:
            tag(CX + 62, 256, "Ana tahliye", f"{f['qm']:.2f} g/s", 88)

        # Pressure scale
        grad = QLinearGradient(14, 0, 104, 0)
        for stop, color in theme.PRESSURE_RAMP:
            grad.setColorAt(stop, QColor(color))
        rect(14, 22, 90, 7, grad, QPen(QColor(theme.BORDER), 1), 3)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        text(14, 6, 90, 12, "Basınç [bar(a)]", 9, align=left)
        text(14, 31, 45, 12, f"{self.p_low:.2f}", 9, align=left)
        text(59, 31, 45, 12, f"{self.p_high:.2f}", 9, align=right)

        if self.hover:
            p.setPen(QPen(QColor(theme.ACCENT), 1, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(REGIONS[self.hover].adjusted(-3, -3, 3, 3), 8, 8)
        p.end()
