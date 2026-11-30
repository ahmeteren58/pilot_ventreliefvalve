"""Offscreen checks of the window: it must build, solve, redraw and round-trip files."""

import json
import time

import numpy as np
import pytest

pytest.importorskip("pyqtgraph")
from PyQt6.QtWidgets import QApplication  # noqa: E402

from vrs.params import DEFAULTS, PRESETS  # noqa: E402
from vrs.ui import report, theme  # noqa: E402
from vrs.ui.main_window import MainWindow  # noqa: E402
from vrs.ui.plots import VIEWS  # noqa: E402
from vrs.ui.timeline import nice_step, runs  # noqa: E402


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(theme.stylesheet())
    return app


def wait(app, done, limit=60.0):
    start = time.time()
    while not done():
        assert time.time() - start < limit, "zaman aşımı"
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()


@pytest.fixture
def window(app):
    w = MainWindow()
    w.auto.setChecked(False)
    w.show()
    wait(app, lambda: w.result is not None and w.runner is None)
    yield w
    w.dirty = False
    w.close()
    # Destroy the Qt objects now, in Qt's own order, not whenever Python collects them.
    w.deleteLater()
    app.processEvents()


def solved(app, w, change):
    before = w.result
    change()
    wait(app, lambda: w.result is not before and w.runner is None)


def test_first_run_fills_the_views(app, window):
    w = window
    assert w.cards["fill"].value.text() == f"{w.cycles[0].metrics['fill']:.2f}"
    assert w.status.text() == "Ana popet açtı ve kapadı"
    assert w.events.rowCount() == len(w.cycles[0].events)
    assert w.metrics.isColumnHidden(3)
    top = next(e for e in w.cycles[0].events if e.key == "top")
    assert w.time == pytest.approx(top.time)
    assert w.valve.frame["x"] == pytest.approx(DEFAULTS["stroke"], rel=1e-6)


def test_every_plot_view_builds_and_follows_the_cursor(app, window):
    w = window
    for i in range(len(VIEWS)):
        w.plots.views.set_index(i)
        w.plots.rebuild()
        w.seek(0.46)
        app.processEvents()
    w.plots.views.set_index(0)
    w.plots.rebuild()
    lo, hi = w.plots.view_range()
    assert lo < w.cycles[0].start < hi < w.result.t[-1]
    w.plots.focus.setChecked(False)
    assert w.plots.view_range() == pytest.approx((0.0, w.result.t[-1]))


def test_seek_feeds_valve_and_clock(app, window):
    w = window
    w.seek(0.2)
    assert w.valve.frame["x"] == 0 and w.valve.frame["qm"] == 0
    assert w.clock_label.text() == "t = 0.2000 s"
    w.seek(99)
    assert w.time == pytest.approx(w.result.t[-1])
    w._event_clicked(0, 0)
    assert w.time == pytest.approx(w.cycles[0].events[0].time)


def test_playback_advances_and_stops_at_the_window_end(app, window):
    w = window
    w.speed.setCurrentIndex(0)
    w.toggle_play()
    assert w.player.isActive()
    wait(app, lambda: not w.player.isActive(), 20)
    assert w.time == pytest.approx(w.plots.view_range()[1])


def test_cycles_and_reference(app, window):
    w = window
    solved(app, w, lambda: w.load_preset("Sürekli besleme"))
    assert len(w.cycles) > 2 and not w.cycle_box.isHidden()
    assert w.cards["fill"].delta.text() == ""
    w.pin_reference()
    old = w.cycles

    def edit():
        w.params.set_settings(w.params.settings() | {"bleed_d": 0.7})
        w.run()

    solved(app, w, edit)
    assert w.cards["close"].delta.text().startswith("Δ -")
    assert not w.metrics.isColumnHidden(3)
    w.cycle_box.setCurrentIndex(2)
    assert w.timeline.cycle is w.cycles[2]
    assert w.cards["fill"].value.text() == f"{w.cycles[2].metrics['fill']:.2f}"
    # The reference is drawn with its own third cycle starting where this one starts.
    assert w.plots.shift == pytest.approx(w.cycles[2].start - old[2].start)
    assert w.plots.shift != 0
    w.clear_reference()
    assert w.cards["fill"].delta.text() == "" and w.metrics.isColumnHidden(3)
    w.pin_reference()
    solved(app, w, lambda: w.load_preset("Tam çevrim"))
    assert w.reference is None and w.cards["fill"].delta.text() == ""


def test_card_click_marks_its_interval(app, window):
    w = window
    cycle = w.cycles[0]
    fill = next(e for e in cycle.events if e.key == "lift").time - cycle.start
    assert cycle.spans["fill"] == pytest.approx((cycle.start, cycle.start + fill))
    assert fill * 1000 == pytest.approx(cycle.metrics["fill"])
    w.cards["fill"].clicked.emit()
    assert w.plots.span == cycle.spans["fill"] and "Piston dolum süresi" in w.plots.span_text
    assert w.cards["fill"].property("active") is True
    assert w.time == pytest.approx(cycle.spans["fill"][1])
    w.cards["drop_p"].clicked.emit()
    assert w.plots.span is None and w.cards["fill"].property("active") is False
    assert w.time == pytest.approx(cycle.metrics["drop_t"])
    w.cards["close"].clicked.emit()
    solved(app, w, lambda: w.load_preset("Yalnız pilot tahliyesi"))
    assert w.plots.span is None and w.cards["close"].property("active") is False
    w.cards["close"].clicked.emit()
    w.cards["close"].clicked.emit()
    assert w.shown_metric == "close" and w.plots.span is None


def test_timeline_pick_pans_the_plots(app, window):
    w = window
    lo, hi = w.plots.view_range()
    w._timeline_picked(1.5)
    new_lo, new_hi = w.plots.view_range()
    assert new_lo < 1.5 < new_hi
    assert new_hi - new_lo == pytest.approx(hi - lo)
    w.plots.focus.setChecked(False)
    app.processEvents()
    shown = [text.isVisible() for _, text in w.plots.labels]
    assert len(shown) == 5 and not all(shown), "sıkışan olay adları gizlenmeli"
    w.plots.focus.setChecked(True)
    app.processEvents()
    assert all(text.isVisible() for _, text in w.plots.labels)


def test_pilot_only_preset_warns(app, window):
    w = window
    solved(app, w, lambda: w.load_preset("Yalnız pilot tahliyesi"))
    assert "Yalnız pilot tahliyesi" in w.status.text()
    assert w.status.property("warn") is True
    assert w.cards["fill"].value.text() == "—"


def test_early_main_lift_warns_and_leaves_fill_time_empty(app, window):
    w = window

    def edit():
        w.params.set_settings(DEFAULTS | {"imbalance": 180.0, "seat_d": 1.0})
        w.run()

    solved(app, w, edit)
    assert "pilottan önce" in w.status.text() and w.status.property("warn") is True
    assert w.cards["fill"].value.text() == "—" and w.cards["open"].value.text() == "—"


def test_invalid_parameters_are_reported_not_run(app, window):
    w = window
    before = w.result
    w.params.set_settings(DEFAULTS | {"reseat_p": 3.2})
    w.run()
    assert w.runner is None and w.result is before
    assert "geri oturma" in w.status.text()


def test_project_round_trip_and_v1_import(app, window, tmp_path):
    w = window
    w.params.set_settings(DEFAULTS | {"bleed_d": 0.7, "thermal": "heat"})
    path = tmp_path / "proje.json"
    assert w._write(path)
    solved(app, w, lambda: w._apply(dict(DEFAULTS)))
    solved(app, w, lambda: w.open(path=str(path)))
    assert w.params.settings() == DEFAULTS | {"bleed_d": 0.7, "thermal": "heat"}
    assert w.project.text() == "proje"

    old = tmp_path / "v1.json"
    v1 = {"gas": "Helyum", "thermal": "İzotermal", "layout": "Ortak basınç hacmi", "bleed_d": 0.6}
    old.write_text(json.dumps({"format": "VentReliefStudio", "version": 1, "parameters": v1}))
    solved(app, w, lambda: w.open(path=str(old)))
    s = w.params.settings()
    assert (s["gas"], s["thermal"], s["bleed_d"]) == ("he", "isothermal", 0.6)


def test_exports(app, window, tmp_path):
    w = window
    for kind in ("curves", "events", "metrics"):
        w.export(kind, str(tmp_path / kind))
        assert (tmp_path / f"{kind}.csv").stat().st_size > 200
    w.export_report(path=str(tmp_path / "rapor"))
    data = (tmp_path / "rapor.pdf").read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 20000


def test_measured_data_overlay(app, window, tmp_path):
    w = window
    w.export("curves", str(tmp_path / "egri.csv"))
    back = report.read_measurements(tmp_path / "egri.csv")
    assert np.allclose(back["pt"][1], w.result.curves["pt"], rtol=1e-9)
    test = tmp_path / "test.csv"
    test.write_text("t;pt;x;yorum\n0,40;2,95;0\n0,46;2,97;2,5\n0,50;;2,5\n", encoding="utf-8")
    w.load_measurements(path=str(test))
    assert set(w.overlay) == {"pt", "x"}
    assert list(w.overlay["pt"][1]) == [2.95, 2.97]
    assert list(w.overlay["x"][0]) == [0.40, 0.46, 0.50]
    w.clear_measurements()
    assert w.overlay == {}
    # Decimal commas outnumber the semicolons here. The header still names the separator.
    for name, sep in (("tr.csv", ";"), ("tab.txt", "\t")):
        short = tmp_path / name
        short.write_text(f"t{sep}pt\n0,010{sep}2,660\n0,020{sep}2,670\n", encoding="utf-8")
        got = report.read_measurements(short)
        assert list(got["pt"][0]) == [0.01, 0.02] and list(got["pt"][1]) == [2.66, 2.67]
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n3,4\n")
    with pytest.raises(ValueError, match="Zaman sütunu"):
        report.read_measurements(bad)


def test_static_and_study_pages_follow_parameters(app, window):
    w = window
    w.pages.setCurrentIndex(1)
    assert w.statics.regime.text() == "Ana popet tam açar"
    assert w.statics.rows["steady"][1].text() == "çevrim yapar"
    w.params.set_settings(DEFAULTS | PRESETS["Yalnız pilot tahliyesi"])
    w._edited()
    w._settled()
    assert w.statics.regime.text() == "Yalnız pilot tahliyesi"
    assert w.statics.rows["capacity_ratio"][1].text() == "14.52"
    assert w.statics.rows["relief_ratio"][1].text() == "0.16"
    assert w.statics.rows["pilot"][1].text() == "100"
    assert w.statics.rows["f_pilot"][1].isHidden()
    w.params.set_settings(DEFAULTS | PRESETS["Mekanik pilot"] | {"pilot_beta": 1.0})
    w._edited()
    w._settled()
    assert w.statics.regime.text() == "Yalnız pilot tahliyesi"
    assert w.statics.rows["pilot"][1].text().endswith("aç–kapa")
    assert w.statics.rows["d_crack"][1].text() == "—"
    w.params.set_settings(DEFAULTS | {"pilot_model": "mechanical"})
    w._edited()
    w._settled()
    assert not w.statics.rows["f_pilot"][1].isHidden()
    w.pages.setCurrentIndex(2)
    assert w.sweep.param.currentData() == "bleed_d"
    assert w.sweep.low.value() == pytest.approx(0.275)
    w.pages.setCurrentIndex(3)
    assert w.sensitivity.settings["pilot_model"] == "mechanical"


def test_sweep_runs_and_draws(app, window):
    w = window
    w.pages.setCurrentIndex(2)
    w.sweep.count.setValue(3)
    w.sweep.toggle()
    wait(app, lambda: w.sweep.worker is None, 120)
    assert len(w.sweep.results) == 3 and all(r["ok"] for r in w.sweep.results)
    assert w.sweep.table.rowCount() == 3
    fills = [r["metrics"]["fill"] for r in w.sweep.results]
    assert fills == sorted(fills)


def test_valve_and_parameter_groups_stay_in_step(app, window):
    w = window
    w.valve.selected.emit("Pilot")
    assert w.params.open == "Pilot" and w.valve.active == "Pilot"


def test_timeline_helpers():
    t = np.linspace(0, 1, 11)
    assert runs(t, t > 2) == []
    assert runs(t, (t > 0.25) & (t < 0.65)) == [(pytest.approx(0.3), pytest.approx(0.7))]
    assert runs(t, t >= 0.8) == [(pytest.approx(0.8), pytest.approx(1.0))]
    assert nice_step(2.0) == 0.5 and nice_step(0.3) == 0.05
