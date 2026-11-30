"""Main window: parameters on the left, simulation, static and study pages on the right."""

import json
from pathlib import Path

from PyQt6.QtCore import QElapsedTimer, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QShortcut, QTextCharFormat, QTextTable
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStyle,
    QTabBar,
    QTabWidget,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..analysis import (
    CARDS,
    LABELS,
    METRICS,
    evaluate,
    fmt,
    overview,
    write_curves,
    write_events,
    write_metrics,
)
from ..model import solve
from ..params import DEFAULTS, PRESETS, migrate_v1, validate
from . import report, theme
from .param_panel import ParamPanel
from .plots import PlotBoard
from .statics_view import StaticsView
from .study_view import SensitivityView, SweepView
from .timeline import Timeline
from .valve_view import ValveView
from .widgets import Card, fill_table, label, make_table, panel

ROOT = Path(__file__).resolve().parent.parent.parent
SPEEDS = (1.0, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01)
FRAME_KEYS = ("pt", "pl", "pc", "x", "z", "qin", "qp", "qb", "qm", "ch_p", "ch_b", "ch_m")


class Runner(QThread):
    done = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings

    def run(self):
        try:
            result = solve(self.settings, self.isInterruptionRequested)
            cycles = evaluate(result)
        except InterruptedError:
            self.failed.emit("")
        except Exception as exc:  # noqa: BLE001  a worker thread must not raise into Qt
            self.failed.emit(str(exc))
        else:
            self.done.emit(result, cycles)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.result = self.cycles = None
        self.reference = None  # (result, cycles)
        self.overlay = {}
        self.runner = None
        self.rerun = False
        self.path = None
        self.dirty = False
        self.time = 0.0
        self.shown_metric = None
        self.static_stale = True
        self.resize(1480, 900)
        self.setMinimumSize(1180, 720)

        base = QWidget()
        base.setObjectName("base")
        self.setCentralWidget(base)
        outer = QVBoxLayout(base)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._header())
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.hide()
        self.progress_gap = QWidget()
        self.progress_gap.setFixedHeight(3)
        outer.addWidget(self.progress)
        outer.addWidget(self.progress_gap)

        body = QHBoxLayout()
        body.setContentsMargins(10, 7, 10, 10)
        body.setSpacing(10)
        outer.addLayout(body, 1)

        left = panel()
        left.setFixedWidth(322)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(1, 10, 1, 1)
        lv.setSpacing(8)
        head = label("PARAMETRELER", "section")
        head.setContentsMargins(13, 0, 0, 0)
        lv.addWidget(head)
        self.params = ParamPanel()
        lv.addWidget(self.params)
        body.addWidget(left)

        right = QVBoxLayout()
        right.setSpacing(8)
        body.addLayout(right, 1)
        tabs_row = QHBoxLayout()
        self.pages = QTabBar()
        self.pages.setObjectName("pages")
        self.pages.setDrawBase(False)
        self.pages.setExpanding(False)
        self.pages.setUsesScrollButtons(False)
        for name in ("Simülasyon", "Statik analiz", "Parametre taraması", "Duyarlılık"):
            self.pages.addTab(name)
        tabs_row.addWidget(self.pages)
        tabs_row.addStretch()
        self.run_note = label("", "muted")
        tabs_row.addWidget(self.run_note)
        right.addLayout(tabs_row)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        self.stack.addWidget(self._simulation_page())
        self.statics = StaticsView()
        self.sweep = SweepView()
        self.sensitivity = SensitivityView()
        for page in (self.statics, self.sweep, self.sensitivity):
            self.stack.addWidget(page)
        self.pages.currentChanged.connect(self._page_changed)

        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(450)
        self.debounce.timeout.connect(self._settled)
        self.player = QTimer(self)
        self.player.setInterval(30)
        self.player.timeout.connect(self._advance)
        self.clock = QElapsedTimer()

        self.params.changed.connect(self._edited)
        self.params.group_shown.connect(self._group_shown)
        self.valve.selected.connect(self.params.show_group)
        self.plots.time_picked.connect(self.seek)
        self.plots.range_changed.connect(self.timeline.set_window)
        self.timeline.time_picked.connect(self._timeline_picked)
        QShortcut(QKeySequence("Ctrl+R"), self, self.run)
        QShortcut(QKeySequence("F5"), self, self.run)
        QShortcut(QKeySequence("Ctrl+S"), self, self.save)
        QShortcut(QKeySequence("Ctrl+O"), self, self.open)
        QShortcut(QKeySequence("Space"), self, self.toggle_play)

        self.valve.configure(self.params.settings())
        self._title()
        QTimer.singleShot(0, self.run)

    # ---- construction ---------------------------------------------------------------

    def _header(self):
        bar = QFrame()
        bar.setObjectName("header")
        bar.setFixedHeight(50)
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 0, 12, 0)
        row.setSpacing(8)
        row.addWidget(label("Vent Relief Studio", "brand"))
        row.addSpacing(10)
        self.project = label("", "project")
        row.addWidget(self.project)
        row.addStretch()

        def menu_button(text, entries):
            b = QToolButton()
            b.setText(text)
            b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            m = QMenu(b)
            actions = {}
            for entry in entries:
                if entry is None:
                    m.addSeparator()
                else:
                    name, slot, *keys = entry
                    act = m.addAction(name, slot)
                    if keys:
                        act.setShortcut(QKeySequence(keys[0]))
                        act.setShortcutVisibleInContextMenu(True)
                        act.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
                    actions[name] = act
            b.setMenu(m)
            row.addWidget(b)
            return actions

        menu_button(
            "Dosya",
            [
                ("Yeni", self.new),
                ("Aç…", self.open, "Ctrl+O"),
                ("Kaydet", self.save, "Ctrl+S"),
                ("Farklı kaydet…", self.save_as),
                None,
                ("Eğrileri dışa aktar (CSV)…", lambda: self.export("curves")),
                ("Olayları dışa aktar (CSV)…", lambda: self.export("events")),
                ("Ölçümleri dışa aktar (CSV)…", lambda: self.export("metrics")),
                ("PDF rapor…", self.export_report),
                None,
                ("Model ve kaynaklar", self.show_model),
            ],
        )
        menu_button(
            "Örnekler",
            [(name, lambda _=False, n=name: self.load_preset(n)) for name in PRESETS],
        )
        self.compare = menu_button(
            "Karşılaştır",
            [
                ("Bu sonucu referans al", self.pin_reference),
                ("Referansı kaldır", self.clear_reference),
                None,
                ("Test verisi yükle (CSV)…", self.load_measurements),
                ("Test verisini kaldır", self.clear_measurements),
            ],
        )
        self.compare["Referansı kaldır"].setEnabled(False)
        self.compare["Test verisini kaldır"].setEnabled(False)
        row.addSpacing(8)
        self.auto = QToolButton()
        self.auto.setText("Otomatik")
        self.auto.setCheckable(True)
        self.auto.setChecked(True)
        self.auto.setToolTip("Parametre değişince yeniden çöz")
        row.addWidget(self.auto)
        self.run_button = QPushButton("Çalıştır")
        self.run_button.setObjectName("primary")
        self.run_button.setToolTip("Ctrl+R")
        self.run_button.setFixedWidth(104)
        self.run_button.clicked.connect(self._run_clicked)
        row.addWidget(self.run_button)
        return bar

    def _simulation_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.cards = {}
        for key in CARDS:
            name, unit, hint, _ = METRICS[key]
            card = Card(name, unit, hint)
            card.clicked.connect(lambda k=key: self._card_clicked(k))
            self.cards[key] = card
            cards.addWidget(card, 1)
        v.addLayout(cards)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(10)
        vpanel = panel()
        vv = QVBoxLayout(vpanel)
        vv.setContentsMargins(8, 10, 8, 10)
        vv.setSpacing(6)
        self.valve = ValveView()
        vv.addWidget(self.valve, 1)
        self.status = label("", "badge")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setWordWrap(True)
        vv.addWidget(self.status)
        split.addWidget(vpanel)

        tpanel = panel()
        tv = QVBoxLayout(tpanel)
        tv.setContentsMargins(1, 2, 1, 1)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.plots = PlotBoard()
        self.events = make_table(
            ["Olay", "t [s]", "Δt [ms]", "Tank [bar(a)]", "Hat [bar(a)]", "Hazne [bar(a)]",
             "Strok [mm]", "Hız [m/s]"]
        )  # fmt: skip
        self.events.cellClicked.connect(self._event_clicked)
        self.metrics = make_table(["Ölçüt", "Değer", "Birim", "Referans"])
        self.tabs.addTab(self.plots, "Grafikler")
        self.tabs.addTab(self.events, "Olaylar")
        self.tabs.addTab(self.metrics, "Ölçümler")
        tv.addWidget(self.tabs)
        split.addWidget(tpanel)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([540, 810])
        v.addWidget(split, 1)

        play = panel()
        row = QHBoxLayout(play)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)
        self.play_button = QToolButton()
        self.play_button.setObjectName("flat")
        self.play_button.setToolTip("Oynat / duraklat (Boşluk)")
        self.play_button.clicked.connect(self.toggle_play)
        self._play_icon(False)
        row.addWidget(self.play_button)
        self.speed = QComboBox()
        for sp in SPEEDS:
            self.speed.addItem(f"{sp:g}×", sp)
        self.speed.setCurrentIndex(SPEEDS.index(0.05))
        self.speed.setToolTip("Oynatma hızı (gerçek zamana göre)")
        row.addWidget(self.speed)
        self.clock_label = label("t = 0.0000 s")
        self.clock_label.setFont(theme.font(12, mono=True))
        self.clock_label.setFixedWidth(108)
        row.addWidget(self.clock_label)
        self.cycle_box = QComboBox()
        self.cycle_box.setToolTip("İncelenen çevrim")
        self.cycle_box.currentIndexChanged.connect(self._cycle_changed)
        self.cycle_box.hide()
        row.addWidget(self.cycle_box)
        self.timeline = Timeline()
        row.addWidget(self.timeline, 1)
        v.addWidget(play)
        return page

    def _play_icon(self, playing):
        kind = (
            QStyle.StandardPixmap.SP_MediaPause if playing else QStyle.StandardPixmap.SP_MediaPlay
        )
        self.play_button.setIcon(self.style().standardIcon(kind))

    # ---- parameters and runs ------------------------------------------------------------

    def _title(self):
        name = self.path.stem if self.path else "Adsız proje"
        mark = " •" if self.dirty else ""
        self.project.setText(name + mark)
        self.setWindowTitle(f"{name}{mark} – Vent Relief Studio {__version__}")

    def _edited(self):
        self.dirty = True
        self._title()
        self.static_stale = True
        self.debounce.start()

    def _settled(self):
        self._refresh_page()
        if self.auto.isChecked():
            self.run()
        else:
            self.run_note.setText("Parametreler değişti · sonuç güncel değil")

    def _group_shown(self, name):
        self.valve.active = name
        self.valve.update()

    def _page_changed(self, index):
        self.stack.setCurrentIndex(index)
        self._refresh_page()

    def _refresh_page(self):
        index = self.stack.currentIndex()
        s = self.params.settings()
        if index == 1 and self.static_stale:
            try:
                validate(s)
            except ValueError:
                return
            self.statics.set_settings(s)
            self.static_stale = False
        elif index == 2:
            self.sweep.set_settings(s)
        elif index == 3:
            self.sensitivity.set_settings(s)

    def _run_clicked(self):
        if self.runner is not None:
            self.rerun = False
            self.runner.requestInterruption()
        else:
            self.run()

    def run(self):
        self.debounce.stop()
        if self.runner is not None:
            self.rerun = True
            self.runner.requestInterruption()
            return
        s = self.params.settings()
        try:
            validate(s)
        except ValueError as exc:
            self._problem(str(exc))
            return
        self.runner = Runner(s)
        self.runner.done.connect(self._solved)
        self.runner.failed.connect(self._problem)
        self.runner.finished.connect(self._finished)
        self.progress_gap.hide()
        self.progress.show()
        self.run_button.setText("Durdur")
        self.runner.start()

    def _finished(self):
        self.runner.wait()
        self.runner = None
        self.progress.hide()
        self.progress_gap.show()
        self.run_button.setText("Çalıştır")
        if self.rerun:
            self.rerun = False
            self.run()

    def _problem(self, message):
        if not message:
            return
        self.status.setText(message)
        self._warn(True)
        self.run_note.setText("Çözüm tamamlanmadı")

    def _warn(self, on):
        self.status.setProperty("warn", on)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _solved(self, result, cycles):
        first = self.result is None
        self.pause()
        self.result, self.cycles = result, cycles
        self.valve.configure(result.settings, result)
        self.timeline.set_result(result)
        info = overview(result, cycles)
        note = f"Kütle bakiyesi {result.mass_error:.0e} · {len(result.t):,} nokta".replace(",", " ")
        note += f" · {result.stats['seconds']:.2f} s"
        if info["frequency"]:
            note = f"{info['cycles']} çevrim · {info['frequency']:.2f} Hz · " + note
        self.run_note.setText(note)
        self.cycle_box.blockSignals(True)
        self.cycle_box.clear()
        for i in range(len(cycles)):
            self.cycle_box.addItem(f"Çevrim {i + 1} / {len(cycles)}")
        self.cycle_box.setVisible(len(cycles) > 1)
        self.cycle_box.blockSignals(False)
        keep = None if first or self.time > result.t[-1] else self.time
        self._show_cycle(0, keep)

    def _cycle_changed(self, index):
        if self.result is not None and index >= 0:
            self._show_cycle(index, None)

    def _show_cycle(self, index, keep_time):
        cycle = self.cycles[index]
        ref_result, ref_cycle, shift = None, None, 0.0
        if self.reference is not None:
            ref_result = self.reference[0]
            ref_cycle = self.reference[1][min(index, len(self.reference[1]) - 1)]
            shift = cycle.start - ref_cycle.start
        self.plots.span, self.plots.span_text, _ = self._metric_mark(cycle)
        self.plots.set_result(self.result, cycle, ref_result, shift, self.overlay)
        self.timeline.set_cycle(cycle if len(self.cycles) > 1 else None)
        self.status.setText(cycle.status)
        self._warn(not any(e.key == "lift" for e in cycle.events))

        for key, card in self.cards.items():
            value = cycle.metrics[key]
            delta = ""
            if ref_cycle is not None:
                old = ref_cycle.metrics[key]
                if value is not None and old is not None:
                    digits = 3 if METRICS[key][1] in ("bar(a)", "g") else 2
                    delta = f"Δ {value - old:+.{digits}f}"
                elif value is not None or old is not None:
                    delta = f"ref. {fmt(key, old)}"
            card.show_value(fmt(key, value), delta)

        rows = [
            (
                LABELS[e.key],
                f"{e.time:.5f}",
                f"{(e.time - cycle.start) * 1000:.2f}",
                f"{e.pt:.4f}",
                f"{e.pl:.4f}",
                f"{e.pc:.4f}",
                f"{e.lift:.3f}",
                f"{e.speed:.3f}",
            )
            for e in cycle.events
        ]
        fill_table(self.events, rows)
        common = self.result.settings["layout"] == "common"
        self.events.setColumnHidden(5, common)
        self.events.horizontalHeaderItem(4).setText(
            "Hat / hazne [bar(a)]" if common else "Hat [bar(a)]"
        )

        rows, bold, group = [], [], None
        self.metric_keys = []
        for key, (name, unit, hint, g) in METRICS.items():
            if g != group:
                group = g
                bold.append(len(rows))
                rows.append((g, "", "", ""))
                self.metric_keys.append(None)
            ref = fmt(key, ref_cycle.metrics[key]) if ref_cycle is not None else ""
            rows.append((name, fmt(key, cycle.metrics[key]), unit, ref))
            self.metric_keys.append(hint)
        fill_table(self.metrics, rows, bold)
        for i, hint in enumerate(self.metric_keys):
            if hint:
                self.metrics.item(i, 0).setToolTip(hint)
        self.metrics.setColumnHidden(3, ref_cycle is None)

        if keep_time is None:
            mark = next((e for e in cycle.events if e.key == "top"), None) or next(
                (e for e in cycle.events if e.key == "pilot_on"), None
            )
            keep_time = mark.time if mark else cycle.start
        self.seek(keep_time)

    def _card_clicked(self, key):
        """Show on the plots what a result card measures."""
        if self.result is None:
            return
        self.shown_metric = None if self.shown_metric == key else key
        cycle = self.cycles[max(self.cycle_box.currentIndex(), 0)]
        span, text, point = self._metric_mark(cycle)
        self.plots.set_span(span, text)
        if span or point is not None:
            self.tabs.setCurrentIndex(0)
            self.seek(span[1] if span else point)
            self.plots.reveal(self.time)

    def _metric_mark(self, cycle):
        """Interval or instant of the selected metric in this cycle."""
        key = self.shown_metric
        span, point = cycle.spans.get(key), cycle.points.get(key)
        for k, card in self.cards.items():
            card.set_active(k == key and (span is not None or point is not None))
        if span is None:
            return None, "", point
        name, unit, _, _ = METRICS[key]
        return span, f"{name}  {fmt(key, cycle.metrics[key])} {unit}", point

    def _event_clicked(self, row, _):
        index = max(self.cycle_box.currentIndex(), 0)
        self.seek(self.cycles[index].events[row].time)

    # ---- playback ---------------------------------------------------------------------

    def seek(self, t):
        if self.result is None:
            return
        self.time = float(min(max(t, 0.0), self.result.t[-1]))
        self.plots.set_time(self.time)
        values = self.plots.sample(self.time)
        self.valve.set_frame({k: values[k] for k in FRAME_KEYS})
        self.timeline.set_time(self.time)
        self.clock_label.setText(f"t = {self.time:.4f} s")

    def _timeline_picked(self, t):
        self.seek(t)
        self.plots.reveal(self.time)

    def toggle_play(self):
        if self.result is None:
            return
        if self.player.isActive():
            self.pause()
            return
        lo, hi = self.plots.view_range()
        if not lo <= self.time < hi - 1e-9:
            self.seek(lo)
        self.clock.start()
        self.player.start()
        self._play_icon(True)

    def pause(self):
        self.player.stop()
        self._play_icon(False)

    def _advance(self):
        dt = self.clock.restart() / 1000 * self.speed.currentData()
        _, hi = self.plots.view_range()
        hi = min(hi, float(self.result.t[-1]))
        t = self.time + dt
        if t >= hi:
            t = hi
            self.pause()
        self.seek(t)

    # ---- comparison ---------------------------------------------------------------------

    def _reshow(self):
        if self.result is not None:
            self._show_cycle(max(self.cycle_box.currentIndex(), 0), self.time)

    def pin_reference(self):
        if self.result is None:
            return
        self.reference = (self.result, self.cycles)
        self.compare["Referansı kaldır"].setEnabled(True)
        self._reshow()

    def clear_reference(self):
        self.reference = None
        self.compare["Referansı kaldır"].setEnabled(False)
        self._reshow()

    def load_measurements(self, _=False, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Test verisi", "", "CSV (*.csv *.txt)")
        if not path:
            return
        try:
            self.overlay = report.read_measurements(path)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            QMessageBox.warning(self, "Test verisi", str(exc))
            return
        self.compare["Test verisini kaldır"].setEnabled(True)
        self._reshow()

    def clear_measurements(self):
        self.overlay = {}
        self.compare["Test verisini kaldır"].setEnabled(False)
        self._reshow()

    # ---- project files ------------------------------------------------------------------

    def _apply(self, settings, path=None):
        # A reference belongs to the project it was taken in.
        self.reference = None
        self.compare["Referansı kaldır"].setEnabled(False)
        self.params.set_settings(settings)
        self.path = path
        self.dirty = False
        self.static_stale = True
        self._title()
        self.valve.configure(settings)
        self._refresh_page()
        self.run()

    def _discard_ok(self):
        if not self.dirty:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Kaydedilmemiş değişiklikler")
        box.setText("Projedeki değişiklikler kaydedilsin mi?")
        save = box.addButton("Kaydet", QMessageBox.ButtonRole.AcceptRole)
        drop = box.addButton("Kaydetme", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Vazgeç", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is save:
            return self.save()
        return box.clickedButton() is drop

    def new(self):
        if self._discard_ok():
            self._apply(dict(DEFAULTS))

    def load_preset(self, name):
        if self._discard_ok():
            self._apply(DEFAULTS | PRESETS[name])

    def open(self, _=False, path=None):
        if not path:
            if not self._discard_ok():
                return
            path, _ = QFileDialog.getOpenFileName(self, "Projeyi aç", "", "Proje (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict) or data.get("format") != "VentReliefStudio":
                raise ValueError("Bu dosya bir Vent Relief Studio projesi değil.")
            if data.get("version") == 1:
                settings = migrate_v1(data.get("parameters"))
            elif data.get("version") == 2:
                # Parameters added after the file was written take their defaults.
                stored = data.get("parameters")
                if not isinstance(stored, dict):
                    raise ValueError("Proje parametreleri okunamadı.")
                settings = DEFAULTS | {k: v for k, v in stored.items() if k in DEFAULTS}
            else:
                raise ValueError("Proje dosyası daha yeni bir sürümle kaydedilmiş.")
            validate(settings)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            QMessageBox.warning(self, "Proje açılamadı", str(exc))
            return
        self._apply(settings, Path(path))

    def save(self):
        return self._write(self.path) if self.path else self.save_as()

    def save_as(self):
        start = str(self.path) if self.path else "VentRelief_proje.json"
        path, _ = QFileDialog.getSaveFileName(self, "Projeyi kaydet", start, "Proje (*.json)")
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        return self._write(Path(path))

    def _write(self, path):
        data = {"format": "VentReliefStudio", "version": 2, "parameters": self.params.settings()}
        try:
            Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Proje kaydedilemedi", str(exc))
            return False
        self.path = Path(path)
        self.dirty = False
        self._title()
        return True

    # ---- export -------------------------------------------------------------------------

    def export(self, kind, path=None):
        if self.result is None:
            return
        names = {"curves": "egriler", "events": "olaylar", "metrics": "olcumler"}
        if not path:
            path, _ = QFileDialog.getSaveFileName(
                self, "CSV kaydet", f"{names[kind]}.csv", "CSV (*.csv)"
            )
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            if kind == "curves":
                write_curves(path, self.result)
            elif kind == "events":
                write_events(path, self.result, self.cycles)
            else:
                write_metrics(path, self.cycles)
        except OSError as exc:
            QMessageBox.warning(self, "CSV kaydı", str(exc))

    def export_report(self, _=False, path=None):
        if self.result is None:
            return
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "PDF rapor", "rapor.pdf", "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        images = {
            "valve": self.valve.grab().toImage(),
            "plots": self.plots.stack.currentWidget().grab().toImage(),
        }
        name = self.path.stem if self.path else "Adsız proje"
        index = max(self.cycle_box.currentIndex(), 0)
        try:
            report.write_pdf(path, name, self.result, self.cycles, index, images)
        except OSError as exc:
            QMessageBox.warning(self, "PDF rapor", str(exc))

    def show_model(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Model ve kaynaklar")
        dialog.resize(820, 760)
        v = QVBoxLayout(dialog)
        v.setContentsMargins(0, 0, 0, 0)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        try:
            view.setMarkdown((ROOT / "MODEL.md").read_text(encoding="utf-8"))
        except OSError:
            view.setPlainText("MODEL.md bulunamadı.")
        view.document().setDocumentMargin(22)
        for frame in view.document().rootFrame().childFrames():
            if isinstance(frame, QTextTable):
                style = frame.format()
                style.setCellPadding(5)
                style.setCellSpacing(0)
                style.setBorderCollapse(True)
                style.setBorderBrush(QColor(theme.BORDER))
                frame.setFormat(style)
                for r in range(frame.rows()):
                    for c in range(frame.columns()):
                        cell = frame.cellAt(r, c)
                        look = cell.format().toTableCellFormat()
                        look.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignMiddle)
                        cell.setFormat(look)
        v.addWidget(view)
        dialog.show()
        self._model_dialog = dialog

    def closeEvent(self, event):
        if not self._discard_ok():
            event.ignore()
            return
        self.pause()
        self.sweep.stop()
        self.sensitivity.stop()
        if self.runner is not None:
            self.rerun = False
            self.runner.requestInterruption()
            self.runner.wait()
        event.accept()
