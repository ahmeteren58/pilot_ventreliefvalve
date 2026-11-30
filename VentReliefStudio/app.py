"""Vent Relief Studio • PyQt6 desktop application."""

import json
import sys
from pathlib import Path

from PyQt6.QtCore import QIODevice, QLocale, QSaveFile, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from analysis import LABELS, METRICS, evaluate, write_curves, write_events
from model import solve
from parameters import DEFAULTS, GROUPS, OPTIONS, validate
from plotting import Traces
from schematic import CircuitView

STYLE = """
QMainWindow, QWidget#base {background:#eff3f5;color:#233c50}
QWidget {font-family:Inter,"Segoe UI","DejaVu Sans",sans-serif;font-size:12px;color:#253d51}
QFrame#top {background:#192f43;border:0}
QLabel#brand {font-size:22px;font-weight:650;color:white}
QLabel#subtitle {font-size:12px;color:#c7d7df}
QPushButton,QComboBox,QToolButton {background:white;border:1px solid #cad5db;border-radius:5px;padding:5px 9px;min-height:19px}
QPushButton:hover,QToolButton:hover {border-color:#388e87}
QPushButton:disabled,QToolButton:disabled {color:#94a1a9;background:#eef2f4}
QPushButton:checked {background:#e5f3ef;border-color:#92c2b9;color:#006b61}
QPushButton#run {background:#14796f;border:1px solid #319086;color:white;font-weight:bold;padding:6px 18px}
QDoubleSpinBox {background:#f9fbfc;border:1px solid #c6d3d9;border-radius:4px;padding:5px 6px;min-height:20px}
QDoubleSpinBox:disabled {background:#eff2f3;color:#95a2aa;border-color:#d9dfe2}
QDoubleSpinBox:focus,QComboBox:focus {border-color:#078777}
QWidget#formPage {background:white}
QFrame#card,QFrame#panel {background:white;border:1px solid #d6dfe3;border-radius:8px}
QLabel#value {font-size:22px;font-weight:650;color:#173c47}
QLabel#small {color:#5b707d;font-size:11px}
QLabel#section {font-size:14px;font-weight:bold;color:#203e50}
QTabWidget::pane {border:0;background:white}
QTabBar::tab {background:white;color:#657684;padding:8px 14px;border-bottom:2px solid #e2e8ec}
QTabBar::tab:selected {color:#006b62;border-bottom:2px solid #007c72;font-weight:bold}
QTableWidget {border:0;gridline-color:#e6ecef;selection-background-color:#d8eeea;selection-color:#163a37;background:white;alternate-background-color:#f7f9fa}
QHeaderView::section {border:0;border-bottom:1px solid #d2dfe2;padding:7px 5px;background:#f0f5f5;color:#3c5362}
QScrollArea,QStackedWidget {border:0;background:white}
QToolBar {background:white;border:0;spacing:1px}
QToolBar QToolButton {border:0;padding:1px;min-height:18px}
QScrollBar:vertical {width:10px;background:#f3f6f7}
QScrollBar::handle:vertical {background:#bdcbd1;border-radius:4px;min-height:20px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QSplitter::handle {background:transparent}
"""


def text_label(value="", name=None):
    x = QLabel(value)
    if name:
        x.setObjectName(name)
    return x


def panel():
    f = QFrame()
    f.setObjectName("panel")
    return f


class Number(QDoubleSpinBox):
    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class Runner(QThread):
    ready = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings

    def run(self):
        try:
            result = solve(self.settings, self.isInterruptionRequested)
            self.ready.emit(result, evaluate(result))
        except Exception as e:  # noqa: BLE001 — Exceptions must not escape a Qt worker thread.
            self.failed.emit(str(e))


def make_table(headings):
    t = QTableWidget(0, len(headings))
    t.setHorizontalHeaderLabels(headings)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.verticalHeader().hide()
    h = t.horizontalHeader()
    h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().setDefaultSectionSize(27)
    return t


def table_rows(t, rows):
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            item = QTableWidgetItem(str(cell))
            if j:
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
            t.setItem(i, j, item)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Vent Relief Studio")
        self.resize(1270, 860)
        self.setMinimumSize(920, 640)
        self.worker = None
        self.result = None
        self.cycles = []
        self.inputs = {}
        self.cards = {}
        self.loading = True
        self.closing = False
        self.file_name = None
        base = QWidget()
        base.setObjectName("base")
        self.setCentralWidget(base)
        body = QVBoxLayout(base)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        top = QFrame()
        top.setObjectName("top")
        bar = QHBoxLayout(top)
        bar.setContentsMargins(20, 10, 20, 10)
        bar.setSpacing(12)
        bar.addWidget(text_label("Vent Relief Studio", "brand"))
        self.title = text_label("Örnek senaryo", "subtitle")
        self.title.setMinimumWidth(80)
        bar.addWidget(self.title)
        bar.addStretch()
        self.tools = QToolButton()
        self.tools.setText("Proje")
        self.tools.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self)

        def action(name, slot, short=None):
            a = QAction(name, self)
            a.triggered.connect(slot)
            if short:
                a.setShortcut(QKeySequence(short))
                self.addAction(a)
            menu.addAction(a)
            return a

        self.open_action = action("Proje aç…", self.load_file, "Ctrl+O")
        self.save_action = action("Projeyi kaydet…", self.save_file, "Ctrl+Shift+S")
        self.demo_open = action("Örnek · tam çevrim", lambda: self.new_demo(False))
        self.demo_bleed = action("Örnek · yalnız pilot", lambda: self.new_demo(True))
        menu.addSeparator()
        self.export_curves = action(
            "Eğrileri CSV olarak kaydet…", lambda: self.export(False)
        )
        self.export_events = action(
            "Olayları CSV olarak kaydet…", lambda: self.export(True)
        )
        menu.addSeparator()
        action("Model ve kaynaklar", self.help)
        self.tools.setMenu(menu)
        bar.addWidget(self.tools)
        self.run_button = QPushButton("Çözümü çalıştır")
        self.run_button.setObjectName("run")
        self.run_button.setMinimumWidth(146)
        self.run_button.setShortcut("Ctrl+R")
        self.run_button.clicked.connect(self.run_clicked)
        bar.addWidget(self.run_button)
        body.addWidget(top)
        inner = QVBoxLayout()
        inner.setContentsMargins(14, 12, 14, 8)
        inner.setSpacing(9)
        body.addLayout(inner, 1)
        kpis = QHBoxLayout()
        kpis.setSpacing(8)
        for key in ("fill", "open", "close", "min_p"):
            title, unit, hint = METRICS[key]
            f = QFrame()
            f.setObjectName("card")
            v = QVBoxLayout(f)
            v.setContentsMargins(13, 7, 10, 8)
            v.setSpacing(2)
            v.addWidget(text_label(title, "small"))
            line = QHBoxLayout()
            value = text_label("—", "value")
            value.setMinimumWidth(65)
            line.addWidget(value)
            line.addWidget(text_label(unit, "small"), 0, Qt.AlignmentFlag.AlignBottom)
            line.addStretch()
            v.addLayout(line)
            f.setToolTip(hint)
            self.cards[key] = value
            kpis.addWidget(f, 1)
        inner.addLayout(kpis)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(9)
        inner.addWidget(split, 1)
        left = panel()
        self.left = left
        vl = QVBoxLayout(left)
        vl.setContentsMargins(12, 10, 12, 8)
        vl.setSpacing(6)
        vl.addWidget(text_label("Parametreler", "section"))
        self.groups = QComboBox()
        self.groups.addItems(GROUPS)
        vl.addWidget(self.groups)
        self.stack = QStackedWidget()
        vl.addWidget(self.stack, 1)
        for group, fs in GROUPS.items():
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            page = QWidget()
            page.setObjectName("formPage")
            form = QVBoxLayout(page)
            form.setContentsMargins(0, 4, 4, 6)
            form.setSpacing(9)
            options = {
                "Tank": [("gas", "Akışkan"), ("thermal", "Isıl model")],
                "Hat ve hazne": [("layout", "Hazne bağlantısı")],
            }.get(group, [])
            for k, label in options:
                w = QComboBox()
                w.addItems(OPTIONS[k])
                self.inputs[k] = w
                row = QVBoxLayout()
                row.setSpacing(2)
                row.addWidget(text_label(label, "small"))
                row.addWidget(w)
                form.addLayout(row)
                w.currentTextChanged.connect(self.changed)
            for f in fs:
                row = QVBoxLayout()
                row.setSpacing(2)
                label = text_label(f.label, "small")
                row.addWidget(label)
                w = Number()
                w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                w.setDecimals(f.decimals)
                w.setRange(f.low, f.high)
                w.setKeyboardTracking(False)
                w.setSingleStep(10 ** (-min(f.decimals, 1)))
                w.setSuffix("  " + f.unit)
                w.setValue(f.default)
                w.setToolTip(f.help)
                label.setToolTip(f.help)
                row.addWidget(w)
                form.addLayout(row)
                self.inputs[f.key] = w
                w.valueChanged.connect(self.changed)
            form.addStretch()
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
        left.setMinimumWidth(214)
        left.setMaximumWidth(400)
        split.addWidget(left)
        right = panel()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(10, 9, 10, 7)
        rv.setSpacing(3)
        diagram_title = QHBoxLayout()
        diagram_title.setContentsMargins(6, 0, 6, 0)
        diagram_title.addWidget(text_label("Pnömatik devre", "section"))
        diagram_title.addStretch()
        self.cycle_box = QComboBox()
        self.cycle_box.currentIndexChanged.connect(self.show_cycle)
        diagram_title.addWidget(self.cycle_box)
        rv.addLayout(diagram_title)
        self.diagram = CircuitView()
        rv.addWidget(self.diagram)
        self.diagram.selected.connect(self.groups.setCurrentText)
        self.groups.currentIndexChanged.connect(self.select_group)
        self.tabs = QTabWidget()
        self.traces = Traces()
        self.tabs.addTab(self.traces, "Grafikler")
        self.event_table = make_table(
            [
                "Olay",
                "t [s]",
                "Tank [bar(a)]",
                "Hat [bar(a)]",
                "Hazne [bar(a)]",
                "Strok [mm]",
            ]
        )
        self.tabs.addTab(self.event_table, "Olaylar")
        self.summary = make_table(["Ölçüt", "Değer", "Birim"])
        self.tabs.addTab(self.summary, "Ölçümler")
        rv.addWidget(self.tabs, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([252, 950])
        foot = QHBoxLayout()
        self.status = text_label("Örnek senaryo hazırlanıyor", "small")
        self.detail = text_label("", "small")
        foot.addWidget(self.status)
        foot.addStretch()
        foot.addWidget(self.detail)
        inner.addLayout(foot)
        self.loading = False
        self.changed()
        QTimer.singleShot(0, self.run_clicked)

    def select_group(self, idx):
        self.stack.setCurrentIndex(idx)
        self.diagram.active = self.groups.currentText()
        self.diagram.update()

    def settings(self):
        return {
            k: (w.currentText() if k in OPTIONS else w.value())
            for k, w in self.inputs.items()
        }

    def changed(self, *_):
        if self.loading:
            return
        self.inputs["link_area"].setEnabled(self.inputs["layout"].currentIndex() == 1)
        self.dirty = not self.result or self.settings() != self.result.settings
        self.export_curves.setEnabled(not self.dirty)
        self.export_events.setEnabled(not self.dirty)
        if self.result and self.dirty:
            self.status.setText("Girdiler değişti · ekran son çözümü gösteriyor")
        elif self.result:
            self.show_cycle()
        else:
            self.status.setText("Çözüm bekleniyor")

    def put_settings(self, data):
        validate(data)
        self.loading = True
        try:
            for k, v in data.items():
                w = self.inputs[k]
                if k in OPTIONS:
                    w.setCurrentText(v)
                else:
                    w.setValue(v)
        finally:
            self.loading = False
        self.changed()

    def new_demo(self, only_pilot):
        self.file_name = None
        self.title.setText(
            "Örnek · yalnız pilot" if only_pilot else "Örnek · tam çevrim"
        )
        self.put_settings(DEFAULTS | ({"bleed_d": 4} if only_pilot else {}))
        self.run_clicked()

    def run_clicked(self):
        if self.worker is not None:
            self.worker.requestInterruption()
            self.run_button.setEnabled(False)
            return
        data = self.settings()
        try:
            validate(data)
        except ValueError as exc:
            QMessageBox.warning(self, "Parametreleri kontrol edin", str(exc))
            return
        self.status.setText("Hesaplanıyor…")
        self.run_button.setText("Durdur")
        self.left.setEnabled(False)
        self.tools.setEnabled(False)
        for a in (self.open_action, self.save_action):
            a.setEnabled(False)
        worker = Runner(data)
        self.worker = worker
        worker.ready.connect(self.accept_result)
        worker.failed.connect(self.fail)
        worker.finished.connect(self.worker_done)
        worker.start()

    def accept_result(self, r, cycles):
        self.result = r
        self.cycles = cycles
        self.dirty = False
        self.cycle_box.blockSignals(True)
        self.cycle_box.clear()
        self.cycle_box.addItems(
            [f"Çevrim {i + 1}" for i in range(len(cycles))]
            if any(e.key == "pilot_on" for e in r.events)
            else ["Simülasyon"]
        )
        self.cycle_box.blockSignals(False)
        self.export_curves.setEnabled(True)
        self.export_events.setEnabled(True)
        self.show_cycle()

    def show_cycle(self, *_):
        if not self.cycles:
            return
        cy = self.cycles[max(0, self.cycle_box.currentIndex())]

        def fmt(key, val):
            if val is None:
                return "—"
            return f"{val:.{4 if METRICS[key][1] == 's' else 3 if METRICS[key][1].startswith('bar') else 2}f}"

        for k, label in self.cards.items():
            label.setText(fmt(k, cy.metrics[k]))
        self.traces.set_result(self.result, cy)
        context = (
            [e for e in self.result.events if e.time < cy.start]
            if cy is self.cycles[0]
            else []
        )
        table_rows(
            self.event_table,
            [
                (
                    LABELS[e.key],
                    f"{e.time:.6f}",
                    f"{e.pt:.4f}",
                    f"{e.pl:.4f}",
                    f"{e.pc:.4f}",
                    f"{e.lift:.4f}",
                )
                for e in context + cy.events
            ],
        )
        table_rows(
            self.summary,
            [(n, fmt(k, cy.metrics[k]), u) for k, (n, u, h) in METRICS.items()],
        )
        for i, (_, (_, _, hint)) in enumerate(METRICS.items()):
            self.summary.item(i, 0).setToolTip(hint)
        self.status.setText(
            "Girdiler değişti · ekran son çözümü gösteriyor"
            if self.dirty
            else cy.status
        )
        self.detail.setText(f"Kütle bakiyesi  {self.result.mass_error:.1e} kg")

    def fail(self, msg):
        self.status.setText(
            msg + (" · önceki çözüm gösteriliyor" if self.result else "")
        )
        if not self.closing and "durduruldu" not in msg:
            QMessageBox.warning(self, "Çözüm tamamlanamadı", msg)

    def worker_done(self):
        self.worker.deleteLater()
        self.worker = None
        self.run_button.setText("Çözümü çalıştır")
        self.run_button.setEnabled(True)
        self.tools.setEnabled(True)
        self.left.setEnabled(True)
        self.open_action.setEnabled(True)
        self.save_action.setEnabled(True)
        if self.closing:
            self.close()

    def save_file(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Projeyi kaydet",
            self.file_name or "VentRelief_senaryo.json",
            "Proje (*.json)",
        )
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            data = self.settings()
            validate(data)
            buf = json.dumps(
                {"format": "VentReliefStudio", "version": 1, "parameters": data},
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8")
            out = QSaveFile(path)
            if (
                not out.open(QIODevice.OpenModeFlag.WriteOnly)
                or out.write(buf) != len(buf)
                or not out.commit()
            ):
                raise OSError(out.errorString())
            self.file_name = path
            self.title.setText(Path(path).stem)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Kayıt", str(exc))

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Projeyi aç", "", "Proje (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if (
                not isinstance(data, dict)
                or data.get("format") != "VentReliefStudio"
                or data.get("version") != 1
            ):
                raise ValueError("Vent Relief Studio v1 proje dosyası seçin.")
            self.put_settings(data.get("parameters"))
            self.file_name = path
            self.title.setText(Path(path).stem)
            self.run_clicked()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Proje açılamadı", str(exc))

    def export(self, events):
        if self.result is None or self.dirty:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "CSV kaydet",
            "olaylar.csv" if events else "zaman_serisi.csv",
            "CSV (*.csv)",
        )
        if path:
            if not path.lower().endswith(".csv"):
                path += ".csv"
            try:
                if events:
                    write_events(path, self.result, self.cycles)
                else:
                    write_curves(path, self.result)
            except OSError as exc:
                QMessageBox.warning(self, "CSV kaydı", str(exc))

    def help(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Model ve kaynaklar")
        dlg.resize(790, 640)
        v = QVBoxLayout(dlg)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        view.setMarkdown(
            Path(__file__).with_name("MODEL.md").read_text(encoding="utf-8")
        )
        v.addWidget(view)
        dlg.exec()

    def closeEvent(self, event):
        if self.worker is not None:
            self.closing = True
            self.worker.requestInterruption()
            event.ignore()
        else:
            super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setOrganizationName("Vent Relief Studio")
    app.setApplicationName("Vent Relief Studio")
    QLocale.setDefault(QLocale(QLocale.Language.Turkish, QLocale.Country.Turkey))
    app.setStyleSheet(STYLE)
    win = Window()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
