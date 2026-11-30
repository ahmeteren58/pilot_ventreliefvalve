"""Linked time plots with a shared cursor, live legends and event markers."""

from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import statics
from ..model import Valve
from . import theme
from .widgets import Segmented, num

pg.setConfigOptions(antialias=True, background="w", foreground=theme.MUTED)

NAMES = {
    "pt": "Tank",
    "pl": "Pilot hattı",
    "pc": "Piston haznesi",
    "x": "Ana strok",
    "v": "Ana popet hızı",
    "z": "Pilot açıklığı",
    "qin": "Besleme",
    "qp": "Pilot",
    "qb": "Sabit orifis",
    "ql": "Hat → hazne",
    "qm": "Ana tahliye",
    "tt": "Tank",
    "tl": "Pilot hattı",
    "tc": "Piston haznesi",
    "f_chamber": "Hazne basınç kuvveti",
    "f_tank": "Tank basınç kuvveti",
    "f_spring": "Yay + ön yük",
    "f_flow": "Akış kuvveti",
    "f_fric": "Kuru sürtünme",
    "f_damp": "Viskoz sönüm",
    "f_net": "Net kuvvet",
    "dpt": "Tank dP/dt",
    "m_in": "Giren",
    "m_main": "Ana yoldan çıkan",
    "m_bleed": "Orifisten çıkan",
}
MARKED = {
    "pilot_on": "Pilot açtı",
    "lift": "Kalkış",
    "top": "Tam açık",
    "pilot_off": "Pilot kapadı",
    "seat": "Oturdu",
}


@dataclass(frozen=True)
class Panel:
    title: str
    unit: str
    keys: tuple
    stretch: int = 2
    digits: int = 3


VIEWS = {
    "Genel": (
        Panel("Basınç", "bar(a)", ("pt", "pl", "pc"), 3),
        Panel("Ana strok", "mm", ("x",), 2),
        Panel("Pilot açıklığı", "%", ("z",), 1, 0),
        Panel("Debi", "g/s", ("qin", "qp", "qb", "qm"), 2, 2),
    ),
    "Basınç": (
        Panel("Basınç", "bar(a)", ("pt", "pl", "pc"), 3),
        Panel("Tank basınç değişim hızı", "bar/s", ("dpt",), 1, 2),
    ),
    "Hareket": (
        Panel("Ana strok", "mm", ("x",), 2),
        Panel("Ana popet hızı", "m/s", ("v",), 2),
        Panel("Pilot açıklığı", "%", ("z",), 1, 0),
    ),
    "Debi": (
        Panel("Besleme ve ana tahliye", "g/s", ("qin", "qm"), 2, 2),
        Panel("Pilot ve sabit orifis", "g/s", ("qp", "qb", "ql"), 2),
        Panel("Toplam kütle", "g", ("m_in", "m_main", "m_bleed"), 2),
    ),
    "Kuvvet": (
        Panel(
            "Ana popete etkiyen kuvvetler",
            "N",
            ("f_chamber", "f_tank", "f_spring", "f_flow", "f_fric", "f_damp"),
            3,
            2,
        ),
        Panel("Net kuvvet", "N", ("f_net",), 2, 2),
    ),
    "Isıl": (Panel("Gaz sıcaklığı", "°C", ("tt", "tl", "tc"), 2, 1),),
    "Faz": (),
}


def shown(key, settings):
    """Curves that carry no information for the current configuration are left out."""
    if key in ("pc", "ql", "tc"):
        return settings["layout"] != "common"
    if key == "f_tank":
        return settings["imbalance"] != 0
    if key == "f_flow":
        return settings["flow_k"] != 0
    if key == "f_fric":
        return settings["friction"] != 0
    return True


def name_of(key, settings):
    if key in ("pl", "tl") and settings["layout"] == "common":
        return "Hat / hazne"
    return NAMES[key]


def style_axes(plot, unit, bottom):
    for side in ("left", "bottom"):
        axis = plot.getAxis(side)
        axis.setPen(pg.mkPen(theme.BORDER))
        axis.setTextPen(pg.mkPen(theme.MUTED))
        axis.setTickFont(theme.font(10))
        axis.setStyle(tickLength=-4, tickTextOffset=6)
        axis.enableAutoSIPrefix(False)
    left = plot.getAxis("left")
    left.setWidth(50)
    left.setLabel(unit, **{"color": theme.MUTED, "font-size": "10px"})
    plot.getAxis("bottom").setStyle(showValues=bottom)
    plot.getAxis("bottom").setHeight(22 if bottom else 6)
    plot.showGrid(x=True, y=True, alpha=0.14)
    plot.hideButtons()
    plot.setMenuEnabled(False)


class PlotBoard(QWidget):
    time_picked = pyqtSignal(float)
    range_changed = pyqtSignal(float, float)

    def __init__(self):
        super().__init__()
        self.result = self.cycle = self.reference = None
        self.overlay = {}
        self.shift = 0.0
        self.labels = []
        self.span, self.span_text = None, ""
        self.time = 0.0
        self.panels = []  # (panel, plot, legend, cursor, keys)
        self.phase = []
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 6)
        v.setSpacing(6)
        bar = QHBoxLayout()
        self.views = Segmented(list(VIEWS))
        self.views.changed.connect(lambda _: self.rebuild())
        bar.addWidget(self.views)
        bar.addStretch()
        self.focus = self._toggle("Çevrime odaklan", True)
        self.marks = self._toggle("Olay çizgileri", True)
        bar.addWidget(self.focus)
        bar.addWidget(self.marks)
        save = QToolButton()
        save.setText("PNG")
        save.setToolTip("Grafikleri görüntü olarak kaydet")
        save.clicked.connect(self.save_image)
        bar.addWidget(save)
        v.addLayout(bar)
        self.stack = QStackedWidget()
        self.time_page = pg.GraphicsLayoutWidget()
        self.phase_page = pg.GraphicsLayoutWidget()
        for page in (self.time_page, self.phase_page):
            page.ci.layout.setContentsMargins(0, 0, 4, 0)
            page.ci.layout.setVerticalSpacing(0)
            self.stack.addWidget(page)
        self.time_page.scene().sigMouseClicked.connect(self._clicked)
        v.addWidget(self.stack, 1)

    def _toggle(self, text, on):
        b = QToolButton()
        b.setText(text)
        b.setCheckable(True)
        b.setChecked(on)
        b.toggled.connect(lambda _: self.rebuild())
        return b

    # ---- data ---------------------------------------------------------------------

    def set_result(self, result, cycle, reference=None, shift=0.0, overlay=None):
        """shift moves the reference in time so that its cycle starts with this one."""
        self.result, self.cycle = result, cycle
        self.reference, self.shift, self.overlay = reference, shift, overlay or {}
        self.rebuild()

    def window(self):
        """Time range shown: the selected cycle with a margin, or the whole run."""
        r, cy = self.result, self.cycle
        if not self.focus.isChecked() or cy is None:
            return 0.0, float(r.t[-1])
        stop = cy.end
        if cy.metrics["close"] is not None:
            stop = max(e.time for e in cy.events if e.key == "seat")
        width = max(stop - cy.start, min(cy.end - cy.start, 0.02))
        lo = max(0.0, cy.start - 0.15 * width)
        hi = min(float(r.t[-1]), stop + 0.25 * width)
        return lo, max(hi, lo + 1e-6)

    def rebuild(self):
        if self.result is None:
            return
        name = list(VIEWS)[self.views.index()]
        timed = name != "Faz"
        self.focus.setEnabled(True)
        self.marks.setEnabled(timed)
        self.stack.setCurrentWidget(self.time_page if timed else self.phase_page)
        if timed:
            self._build_time(VIEWS[name])
        else:
            self._build_phase()
        self._draw_span()
        self.set_time(self.time)
        self.range_changed.emit(*self.view_range())

    def _build_time(self, panels):
        page = self.time_page
        page.clear()
        for stale in range(page.ci.layout.rowCount()):
            page.ci.layout.setRowStretchFactor(stale, 0)
        self.panels = []
        r, s = self.result, self.result.settings
        lo, hi = self.window()
        first = None
        row = 0
        marked = self.marks.isChecked() and self.cycle is not None
        if marked:
            first = self._strip(page)
            row = 1
        for i, panel in enumerate(panels):
            keys = [k for k in panel.keys if shown(k, s)]
            legend = pg.LabelItem(justify="left")
            page.addItem(legend, row=row, col=0)
            plot = page.addPlot(row=row + 1, col=0)
            page.ci.layout.setRowStretchFactor(row + 1, panel.stretch)
            row += 2
            style_axes(plot, panel.unit, i == len(panels) - 1)
            vb = plot.getViewBox()
            vb.setMouseEnabled(x=True, y=False)
            vb.setAutoVisible(y=True)
            vb.setDefaultPadding(0.06)
            if first is None:
                first = plot
            else:
                plot.setXLink(first)
            for k in keys:
                if self.reference is not None and k in self.reference.curves:
                    pen = pg.mkPen(theme.SIGNAL[k], width=1.4, style=Qt.PenStyle.DashLine)
                    ref = plot.plot(
                        self.reference.t + self.shift, self.reference.curves[k], pen=pen
                    )
                    ref.setOpacity(0.7)
                    self._fast(ref)
                curve = plot.plot(r.t, r.curves[k], pen=pg.mkPen(theme.SIGNAL[k], width=1.9))
                self._fast(curve)
                if k in self.overlay:
                    t, y = self.overlay[k]
                    plot.plot(
                        t, y, pen=None, symbol="o", symbolSize=4, symbolPen=None,
                        symbolBrush=pg.mkBrush(30, 43, 56, 150),
                    )  # fmt: skip
            if "pt" in keys:
                self._thresholds(plot)
            if marked:
                self._markers(plot)
            cursor = pg.InfiniteLine(
                angle=90, movable=True, pen=pg.mkPen(theme.TEXT, width=1),
                hoverPen=pg.mkPen(theme.ACCENT, width=2),
            )  # fmt: skip
            cursor.setZValue(50)
            cursor.sigDragged.connect(lambda line: self.time_picked.emit(float(line.value())))
            plot.addItem(cursor, ignoreBounds=True)
            self.panels.append((panel, plot, legend, cursor, keys))
        if first is not None:
            first.setXRange(lo, hi, padding=0)
            first.getViewBox().setLimits(xMin=0, xMax=float(r.t[-1]))
            first.sigXRangeChanged.connect(
                lambda _, span: self.range_changed.emit(float(span[0]), float(span[1]))
            )

    @staticmethod
    def _fast(curve):
        curve.setClipToView(True)
        curve.setDownsampling(auto=True, method="peak")

    def _thresholds(self, plot):
        s = self.result.settings
        v = Valve(s)
        crack = statics.crack_pressure(v, v.p_set) / 1e5
        lines = [
            (s["set_p"], "Pilot açma", theme.FAINT, 1),
            (s["reseat_p"], "Pilot geri oturma", theme.FAINT, 0),
            (crack, "Ana popet açma eşiği", theme.SIGNAL["pc"], 0),
        ]
        for value, text, color, above in lines:
            line = pg.InfiniteLine(
                pos=value, angle=0, movable=False,
                pen=pg.mkPen(color, width=1, style=Qt.PenStyle.DashLine),
                label=text,
                labelOpts={"position": 0.985, "color": color, "anchors": [(1, above)] * 2},
            )  # fmt: skip
            line.label.setFont(theme.font(9))
            plot.addItem(line, ignoreBounds=True)
        m = self.cycle.metrics if self.cycle else {}
        if m.get("drop_t") is not None:
            plot.plot(
                [m["drop_t"]], [m["drop_p"]], pen=None, symbol="o", symbolSize=9,
                symbolBrush="w", symbolPen=pg.mkPen(theme.WARN, width=2),
            )  # fmt: skip
        if m.get("min_t") is not None and m.get("fill") is not None:
            plot.plot(
                [m["min_t"]], [m["min_p"]], pen=None, symbol="t", symbolSize=9,
                symbolBrush="w", symbolPen=pg.mkPen(theme.STEEL, width=2),
            )  # fmt: skip

    def _marked_events(self):
        seen = set()
        for e in self.cycle.events:
            if e.key in MARKED and e.key not in seen:
                seen.add(e.key)
                yield e

    def _strip(self, page):
        """Ruler above the plots that names the event lines."""
        strip = page.addPlot(row=0, col=0)
        strip.setFixedHeight(40)
        for side in ("left", "bottom"):
            strip.getAxis(side).setStyle(showValues=False, tickLength=0)
            strip.getAxis(side).setPen(pg.mkPen(None))
        strip.getAxis("left").setWidth(50)
        strip.getAxis("bottom").setHeight(0)
        strip.hideButtons()
        strip.setMenuEnabled(False)
        strip.setMouseEnabled(x=True, y=False)
        strip.setYRange(0, 1, padding=0)
        self.labels = []
        for e in self._marked_events():
            text = pg.TextItem(MARKED[e.key], color=theme.MUTED, anchor=(0, 0.5))
            text.setFont(theme.font(10))
            strip.addItem(text, ignoreBounds=True)
            self.labels.append((e.time, text))
        self._markers(strip)
        vb = strip.getViewBox()
        vb.sigXRangeChanged.connect(lambda *_: self._place_labels(vb))
        vb.sigResized.connect(lambda *_: self._place_labels(vb))
        return strip

    def _place_labels(self, vb):
        """Put each event name on the first of three rows where it fits. Names that
        fit nowhere are hidden, so a zoomed-out view stays readable."""
        (lo, hi), width = vb.viewRange()[0], vb.width()
        if width <= 0 or hi <= lo:
            return
        ends = [-1e9, -1e9, -1e9]
        for time, text in self.labels:
            x = (time - lo) / (hi - lo) * width
            row = next((i for i, end in enumerate(ends) if x >= end), None)
            text.setVisible(row is not None and 0 <= x <= width)
            if row is not None:
                ends[row] = x + text.boundingRect().width() + 6
                text.setPos(time, 0.82 - 0.32 * row)

    def _markers(self, plot):
        for e in self._marked_events():
            line = pg.InfiniteLine(
                pos=e.time, angle=90, movable=False,
                pen=pg.mkPen("#b5c0ca", width=1, style=Qt.PenStyle.DotLine),
            )  # fmt: skip
            line.setZValue(-5)
            plot.addItem(line, ignoreBounds=True)

    def _build_phase(self):
        page = self.phase_page
        page.clear()
        self.phase = []
        r, s = self.result, self.result.settings
        lo, hi = self.window()
        a, b = np.searchsorted(r.t, lo), np.searchsorted(r.t, hi, side="right")
        v = Valve(s)
        specs = [
            ("pc", "x", "Piston haznesi basıncı [bar(a)]", "Ana strok [mm]", theme.SIGNAL["x"]),
            ("pt", "qm", "Tank basıncı [bar(a)]", "Ana tahliye [g/s]", theme.SIGNAL["qm"]),
            ("x", "v", "Ana strok [mm]", "Ana popet hızı [m/s]", theme.SIGNAL["v"]),
        ]
        for col, (kx, ky, lx, ly, color) in enumerate(specs):
            plot = page.addPlot(row=0, col=col)
            style_axes(plot, "", True)
            plot.getAxis("left").setLabel(ly, **{"color": theme.MUTED, "font-size": "10px"})
            plot.getAxis("bottom").setLabel(lx, **{"color": theme.MUTED, "font-size": "10px"})
            plot.getAxis("bottom").setHeight(38)
            plot.getAxis("left").setWidth(56)
            if col == 0 and v.k > 0:
                # Static opening line of the spring: the loop around it is the dynamics.
                pt = v.p_set
                plot.plot(
                    [statics.crack_pressure(v, pt) / 1e5, statics.full_pressure(v, pt) / 1e5],
                    [0, s["stroke"]],
                    pen=pg.mkPen(theme.FAINT, width=1, style=Qt.PenStyle.DashLine),
                )
            plot.plot(r.curves[kx][a:b], r.curves[ky][a:b], pen=pg.mkPen(color, width=1.7))
            dot = pg.ScatterPlotItem(
                size=10, brush=pg.mkBrush("w"), pen=pg.mkPen(theme.TEXT, width=2)
            )
            dot.setZValue(20)
            plot.addItem(dot)
            self.phase.append((kx, ky, dot))

    # ---- cursor -------------------------------------------------------------------

    def sample(self, t):
        """Linear interpolation of every curve at time t."""
        r = self.result
        i = int(np.clip(np.searchsorted(r.t, t), 1, len(r.t) - 1))
        t0, t1 = r.t[i - 1], r.t[i]
        u = 0.0 if t1 == t0 else min(1.0, max(0.0, (t - t0) / (t1 - t0)))
        return {k: float(c[i - 1] + (c[i] - c[i - 1]) * u) for k, c in r.curves.items()}

    def set_time(self, t):
        self.time = t
        if self.result is None:
            return
        values = self.sample(t)
        s = self.result.settings
        if self.stack.currentWidget() is self.phase_page:
            for kx, ky, dot in self.phase:
                dot.setData([values[kx]], [values[ky]])
            return
        for panel, _, legend, cursor, keys in self.panels:
            cursor.blockSignals(True)
            cursor.setValue(t)
            cursor.blockSignals(False)
            parts = [f'<span style="color:{theme.TEXT};font-weight:600">{panel.title}</span>']
            for k in keys:
                parts.append(
                    f'<span style="color:{theme.SIGNAL[k]}">▬</span> '
                    f'<span style="color:{theme.MUTED}">{name_of(k, s)}</span> '
                    f'<span style="color:{theme.TEXT}">{num(values[k], panel.digits)}</span>'
                )
            legend.setText("&nbsp;&nbsp;&nbsp;".join(parts), size="8.5pt")

    def _clicked(self, ev):
        if not self.panels or ev.button() != Qt.MouseButton.LeftButton:
            return
        for _, plot, _, _, _ in self.panels:
            vb = plot.getViewBox()
            if vb.sceneBoundingRect().contains(ev.scenePos()):
                t = vb.mapSceneToView(ev.scenePos()).x()
                self.time_picked.emit(float(min(max(t, 0.0), self.result.t[-1])))
                return

    def set_span(self, span, text=""):
        """Shade a time interval in every panel and name it in the first one."""
        self.span, self.span_text = span, text
        if self.result is not None:
            self.rebuild()

    def _draw_span(self):
        if self.span is None or self.stack.currentWidget() is not self.time_page:
            return
        for i, (_, plot, _, _, _) in enumerate(self.panels):
            region = pg.LinearRegionItem(
                self.span, movable=False, brush=pg.mkBrush(11, 127, 121, 26),
                pen=pg.mkPen(theme.ACCENT, width=1),
            )  # fmt: skip
            region.setZValue(-8)
            plot.addItem(region, ignoreBounds=True)
            if i == 0 and self.span_text:
                name = pg.InfLineLabel(
                    region.lines[0], self.span_text, position=0.1, color=theme.ACCENT,
                    fill=pg.mkBrush(255, 255, 255, 225), anchors=[(0, 0.5), (0, 0.5)],
                )  # fmt: skip
                name.setFont(theme.font(11, True))

    def reveal(self, t):
        """Pan the time axis so that t is visible, keeping the zoom."""
        if not self.panels or self.stack.currentWidget() is not self.time_page:
            return
        lo, hi = self.view_range()
        if lo <= t <= hi:
            return
        end, width = float(self.result.t[-1]), hi - lo
        lo = min(max(t - width / 2, 0.0), max(end - width, 0.0))
        self.panels[0][1].setXRange(lo, lo + width, padding=0)

    def view_range(self):
        if self.panels and self.stack.currentWidget() is self.time_page:
            lo, hi = self.panels[0][1].getViewBox().viewRange()[0]
            return float(lo), float(hi)
        return self.window() if self.result is not None else (0.0, 1.0)

    def save_image(self):
        path, _ = QFileDialog.getSaveFileName(self, "Grafiği kaydet", "grafik.png", "PNG (*.png)")
        if path:
            if not path.lower().endswith(".png"):
                path += ".png"
            self.stack.currentWidget().grab().save(path)
