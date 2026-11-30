"""Batch study pages: one-parameter sweep and sensitivity ranking."""

import csv

import pyqtgraph as pg
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .. import studies
from ..analysis import METRICS, fmt
from ..params import FIELDS, GROUP_OF, GROUPS, Field, validate, visible
from . import theme
from .plots import style_axes
from .widgets import Number, fill_table, label, make_table, num, panel

SWEEP_METRICS = (
    "fill", "pc_rise", "open", "close", "vent_delay", "drop_p", "peak_p", "min_p", "blowdown",
    "x_max", "v_seat", "qm_max", "m_main",
)  # fmt: skip
TABLE_METRICS = ("fill", "open", "close", "drop_p", "min_p", "x_max")
TRACE_NAMES = {
    "pt": ("Tank basıncı", "bar(a)"),
    "pc": ("Piston haznesi basıncı", "bar(a)"),
    "x": ("Ana strok", "mm"),
    "qm": ("Ana tahliye", "g/s"),
}
SWEEP_RAMP = [(0.0, "#9fd6cf"), (0.5, "#2f8f98"), (1.0, "#1d3557")]


class StudyWorker(QThread):
    progress = pyqtSignal(int, int)
    ready = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, cases):
        super().__init__()
        self.cases = cases

    def run(self):
        try:
            out = studies.run_many(self.cases, self.isInterruptionRequested, self.progress.emit)
            self.ready.emit(out)
        except InterruptedError:
            self.failed.emit("")
        except Exception as exc:  # noqa: BLE001  a worker thread must not raise into Qt
            self.failed.emit(str(exc))


class StudyPage(QWidget):
    """Shared run/stop handling. Subclasses provide cases() and show_results()."""

    def __init__(self, action):
        super().__init__()
        self.settings = None
        self.worker = None
        self.action = action
        self.run_button = QPushButton(action)
        self.run_button.setObjectName("primary")
        self.run_button.clicked.connect(self.toggle)
        self.note = label("", "muted")

    def set_settings(self, settings):
        self.settings = settings

    def toggle(self):
        if self.worker is not None:
            self.worker.requestInterruption()
            self.run_button.setEnabled(False)
            return
        try:
            validate(self.settings)
            cases = self.cases()
        except ValueError as exc:
            QMessageBox.warning(self, "Parametreleri kontrol edin", str(exc))
            return
        self.worker = StudyWorker(cases)
        self.worker.progress.connect(lambda done, total: self.note.setText(f"{done} / {total}"))
        self.worker.ready.connect(self.show_results)
        self.worker.failed.connect(lambda msg: self.note.setText(msg or "Durduruldu"))
        self.worker.finished.connect(self._done)
        self.run_button.setText("Durdur")
        self.note.setText(f"0 / {len(cases)}")
        self.worker.start()

    def _done(self):
        self.worker.wait()
        self.worker = None
        self.run_button.setText(self.action)
        self.run_button.setEnabled(True)

    def stop(self):
        if self.worker is not None:
            self.worker.requestInterruption()
            self.worker.wait()


def _chart(left=58):
    host = pg.GraphicsLayoutWidget()
    host.ci.layout.setContentsMargins(4, 4, 8, 4)
    head = pg.LabelItem(justify="left")
    head.setText(f'<span style="color:{theme.FAINT}">Henüz çalıştırılmadı</span>', size="9pt")
    host.addItem(head, row=0, col=0)
    plot = host.addPlot(row=1, col=0)
    style_axes(plot, "", True)
    plot.getAxis("bottom").setHeight(38)
    plot.getAxis("left").setWidth(left)
    return host, head, plot


def _labels(head, plot, title, xlabel, ylabel, legend=()):
    parts = [f'<span style="color:{theme.TEXT};font-weight:600">{title}</span>']
    for color, text in legend:
        parts.append(
            f'<span style="color:{color}">■</span> <span style="color:{theme.MUTED}">{text}</span>'
        )
    head.setText("&nbsp;&nbsp;&nbsp;".join(parts), size="9pt")
    opts = {"color": theme.MUTED, "font-size": "10px"}
    plot.getAxis("left").setLabel(ylabel, **opts)
    plot.getAxis("bottom").setLabel(xlabel, **opts)


class SweepView(StudyPage):
    def __init__(self):
        super().__init__("Taramayı çalıştır")
        self.results = None
        self.values = []
        self.key = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        bar = panel()
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(8)
        self.param = QComboBox()
        self.param.setMinimumWidth(250)
        self.low, self.high = Number(), Number()
        for w in (self.low, self.high):
            w.setFixedWidth(120)
        self.count = QSpinBox()
        self.count.setRange(3, 41)
        self.count.setValue(9)
        self.count.setFixedWidth(60)
        self.count.setAlignment(Qt.AlignmentFlag.AlignRight)
        for text, w in (
            ("Parametre", self.param),
            ("Başlangıç", self.low),
            ("Bitiş", self.high),
            ("Nokta", self.count),
        ):
            row.addWidget(label(text, "muted"))
            row.addWidget(w)
            row.addSpacing(8)
        row.addStretch()
        row.addWidget(self.note)
        self.save = QPushButton("CSV")
        self.save.setEnabled(False)
        self.save.clicked.connect(self.export)
        row.addWidget(self.save)
        row.addWidget(self.run_button)
        v.addWidget(bar)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        charts = QWidget()
        ch = QHBoxLayout(charts)
        ch.setContentsMargins(0, 0, 0, 0)
        ch.setSpacing(10)
        left, right = panel(), panel()
        for host, title in ((left, "Ölçüt"), (right, "Eğri")):
            box = QVBoxLayout(host)
            box.setContentsMargins(10, 8, 10, 6)
            pick = QComboBox()
            top = QHBoxLayout()
            top.addWidget(label(title, "muted"))
            top.addWidget(pick)
            top.addStretch()
            box.addLayout(top)
            ch.addWidget(host, 1)
            if host is left:
                self.metric = pick
                self.metric_host, self.metric_head, self.metric_plot = _chart()
                box.addWidget(self.metric_host, 1)
            else:
                self.trace = pick
                self.range_note = label("", "muted")
                top.addWidget(self.range_note)
                self.trace_host, self.trace_head, self.trace_plot = _chart()
                self.trace_plot.getViewBox().setMouseEnabled(x=True, y=False)
                self.trace_plot.getViewBox().setAutoVisible(y=True)
                box.addWidget(self.trace_host, 1)
        for key in SWEEP_METRICS:
            self.metric.addItem(METRICS[key][0], key)
        for key, (name, _) in TRACE_NAMES.items():
            self.trace.addItem(name, key)
        self.metric.currentIndexChanged.connect(self.draw)
        self.trace.currentIndexChanged.connect(self.draw)
        split.addWidget(charts)
        table_panel = panel()
        tb = QVBoxLayout(table_panel)
        tb.setContentsMargins(4, 4, 4, 4)
        self.table = make_table(
            ["Değer"] + [f"{METRICS[k][0]} [{METRICS[k][1]}]" for k in TABLE_METRICS] + ["Sonuç"],
            stretch=len(TABLE_METRICS) + 1,
        )
        tb.addWidget(self.table)
        split.addWidget(table_panel)
        split.setSizes([460, 220])
        v.addWidget(split, 1)
        self.param.currentIndexChanged.connect(self._param_changed)

    def set_settings(self, settings):
        super().set_settings(settings)
        current = self.param.currentData()
        self.param.blockSignals(True)
        self.param.clear()
        for group, items in GROUPS.items():
            for item in items:
                if isinstance(item, Field) and visible(item.key, settings):
                    self.param.addItem(f"{group} · {item.label}", item.key)
        index = self.param.findData(current if current else "bleed_d")
        self.param.setCurrentIndex(max(index, 0))
        self.param.blockSignals(False)
        if current is None or index < 0:
            self._param_changed()

    def _param_changed(self):
        key = self.param.currentData()
        if key is None or self.settings is None:
            return
        f = FIELDS[key]
        value = self.settings[key]
        for w, factor in ((self.low, 0.5), (self.high, 1.5)):
            w.setDecimals(f.decimals)
            w.setRange(f.low, f.high)
            w.setSuffix(" " + f.unit)
            w.setValue(value * factor if value else (f.high - f.low) * 0.01 * (factor - 0.5))

    def cases(self):
        self.key = self.param.currentData()
        self.values = studies.sweep_values(
            self.key, self.low.value(), self.high.value(), self.count.value()
        )
        return studies.sweep_cases(self.settings, self.key, self.values)

    def show_results(self, results):
        self.results = results
        self.save.setEnabled(True)
        self.note.setText("")
        f = FIELDS[self.key]
        rows = []
        for value, r in zip(self.values, results):
            if r["ok"]:
                cells = [fmt(k, r["metrics"][k]) for k in TABLE_METRICS] + [r["status"]]
            else:
                cells = ["—"] * len(TABLE_METRICS) + [r["error"]]
            rows.append([f"{value:.{f.decimals}f} {f.unit}", *cells])
        fill_table(self.table, rows, left=(0, len(TABLE_METRICS) + 1))
        self.draw()

    def draw(self):
        if not self.results:
            return
        f = FIELDS[self.key]
        axis = f"{GROUP_OF[self.key]} · {f.label} [{f.unit}]"
        metric = self.metric.currentData()
        name, unit, _, _ = METRICS[metric]
        plot = self.metric_plot
        plot.clear()
        _labels(self.metric_head, plot, name, axis, f"{name} [{unit}]" if unit else name)
        pts = [
            (v, r["metrics"][metric])
            for v, r in zip(self.values, self.results)
            if r["ok"] and r["metrics"][metric] is not None
        ]
        if pts:
            xs, ys = zip(*pts)
            plot.plot(
                xs, ys, pen=pg.mkPen(theme.ACCENT, width=2), symbol="o", symbolSize=7,
                symbolBrush="w", symbolPen=pg.mkPen(theme.ACCENT, width=2),
            )  # fmt: skip
        base = self.settings[self.key]
        if self.values[0] <= base <= self.values[-1]:
            line = pg.InfiniteLine(
                pos=base, angle=90, movable=False,
                pen=pg.mkPen(theme.FAINT, width=1, style=Qt.PenStyle.DotLine), label="Mevcut",
                labelOpts={"position": 0.94, "color": theme.MUTED, "anchors": [(0, 0.5), (0, 0.5)]},
            )  # fmt: skip
            line.label.setFont(theme.font(9))
            plot.addItem(line, ignoreBounds=True)
        plot.enableAutoRange()

        trace = self.trace.currentData()
        tname, tunit = TRACE_NAMES[trace]
        plot = self.trace_plot
        plot.clear()
        _labels(self.trace_head, plot, tname, "Zaman [s]", f"{tname} [{tunit}]")
        good = [(v, r) for v, r in zip(self.values, self.results) if r["ok"]]
        lo = hi = None
        for i, (_, r) in enumerate(good):
            color = theme.ramp(SWEEP_RAMP, i / max(1, len(good) - 1))
            plot.plot(r["t"], r["curves"][trace], pen=pg.mkPen(color, width=1.5))
            a, b = r["span"]
            lo, hi = (a, b) if lo is None else (min(lo, a), max(hi, b))
        if lo is not None:
            pad = max(hi - lo, 0.02) * 0.2
            plot.setXRange(max(0.0, lo - pad), hi + pad, padding=0)
        first, last = SWEEP_RAMP[0][1], SWEEP_RAMP[-1][1]
        self.range_note.setText(
            f'<span style="color:{first}">▬</span> {self.values[0]:.{f.decimals}f} &nbsp;→&nbsp; '
            f'<span style="color:{last}">▬</span> {self.values[-1]:.{f.decimals}f} {f.unit}'
        )

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "CSV kaydet", "tarama.csv", "CSV (*.csv)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        f = FIELDS[self.key]
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as out:
                w = csv.writer(out)
                w.writerow(
                    [f"{f.label} [{f.unit}]"]
                    + [f"{METRICS[k][0]} [{METRICS[k][1]}]" for k in METRICS]
                    + ["Sonuç"]
                )
                for value, r in zip(self.values, self.results):
                    if r["ok"]:
                        cells = [
                            "" if r["metrics"][k] is None else format(r["metrics"][k], ".8g")
                            for k in METRICS
                        ]
                        w.writerow([value, *cells, r["status"]])
                    else:
                        w.writerow([value] + [""] * len(METRICS) + [r["error"]])
        except OSError as exc:
            QMessageBox.warning(self, "CSV kaydı", str(exc))


class SensitivityView(StudyPage):
    def __init__(self):
        super().__init__("Duyarlılığı çalıştır")
        self.results = None
        self.keys = []
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        bar = panel()
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(8)
        self.metric = QComboBox()
        self.metric.setMinimumWidth(230)
        for key in SWEEP_METRICS:
            self.metric.addItem(METRICS[key][0], key)
        self.metric.currentIndexChanged.connect(self.draw)
        self.delta = QComboBox()
        for pct in (5, 10, 20):
            self.delta.addItem(f"± %{pct}", pct / 100)
        self.delta.setCurrentIndex(1)
        for text, w in (("Ölçüt", self.metric), ("Parametre değişimi", self.delta)):
            row.addWidget(label(text, "muted"))
            row.addWidget(w)
            row.addSpacing(8)
        row.addStretch()
        row.addWidget(self.note)
        row.addWidget(self.run_button)
        v.addWidget(bar)

        body = QHBoxLayout()
        body.setSpacing(10)
        chart = panel()
        box = QVBoxLayout(chart)
        box.setContentsMargins(10, 8, 10, 6)
        self.host, self.head, self.plot = _chart(left=230)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.showGrid(x=False, y=False)
        box.addWidget(self.host)
        body.addWidget(chart, 3)
        side = panel()
        sb = QVBoxLayout(side)
        sb.setContentsMargins(4, 4, 4, 4)
        self.table = make_table(["Parametre", "−", "+"])
        sb.addWidget(self.table)
        body.addWidget(side, 2)
        v.addLayout(body, 1)

    def cases(self):
        self.shift = self.delta.currentData()
        self.keys, cases = studies.sensitivity_cases(self.settings, self.shift)
        return [dict(self.settings), *cases]

    def show_results(self, results):
        self.note.setText("")
        self.base, self.results = results[0], results[1:]
        if not self.base["ok"]:
            self.results = None
            QMessageBox.warning(self, "Duyarlılık", self.base["error"])
            return
        self.draw()

    def draw(self):
        if not self.results:
            return
        metric = self.metric.currentData()
        name, unit, _, _ = METRICS[metric]
        rows = studies.sensitivity_table(self.keys, self.results, self.base["metrics"], metric)
        pct = round(self.shift * 100)
        cell = lambda c: "tanımsız" if c is None else f"{num(c, 1, signed=True)} %"
        names = [f"{GROUP_OF[k]} · {FIELDS[k].label}" for k, _, _ in rows]
        self.table.setHorizontalHeaderLabels(["Parametre", f"−%{pct}", f"+%{pct}"])
        fill_table(self.table, [(n, cell(a), cell(b)) for n, (_, a, b) in zip(names, rows)])

        plot = self.plot
        plot.clear()
        ref = self.base["metrics"][metric]
        ref_text = "tanımsız" if ref is None else f"{fmt(metric, ref)} {unit}"
        _labels(
            self.head, plot, f"{name} · referans {ref_text}", f"{name} değişimi [%]", "",
            [(theme.SIGNAL["pc"], f"parametre −%{pct}"), (theme.ACCENT, f"parametre +%{pct}")],
        )  # fmt: skip
        top = [r for r in rows if any(c is not None and abs(c) >= 0.05 for c in r[1:])][:14]
        n = len(top)
        for column, color in ((1, theme.SIGNAL["pc"]), (2, theme.ACCENT)):
            ys = [n - 1 - i + (0.19 if column == 1 else -0.19) for i in range(n)]
            widths = [r[column] or 0.0 for r in top]
            plot.addItem(
                pg.BarGraphItem(x0=0, y=ys, height=0.34, width=widths, brush=color, pen=None)
            )
        axis = plot.getAxis("left")
        axis.setTicks([[(n - 1 - i, names[rows.index(r)]) for i, r in enumerate(top)]])
        zero = pg.InfiniteLine(pos=0, angle=90, movable=False, pen=pg.mkPen(theme.MUTED, width=1))
        plot.addItem(zero, ignoreBounds=True)
        plot.setYRange(-0.6, max(n, 1) - 0.4, padding=0)
        plot.enableAutoRange(axis="x")
