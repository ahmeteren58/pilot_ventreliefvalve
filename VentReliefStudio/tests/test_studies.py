"""Static relations and batch studies."""

import numpy as np
import pytest

from vrs import statics, studies
from vrs.analysis import evaluate
from vrs.model import Valve, solve
from vrs.params import DEFAULTS, PRESETS


def test_line_pressure_limits():
    v = Valve(DEFAULTS)
    assert statics.line_pressure(v, 3e5, 0.0) == v.pb
    assert statics.line_pressure(v, 3e5, 1e-6, 0.0) == 3e5
    mid = statics.line_pressure(v, 3e5, 1e-6, 1e-6)
    assert v.pb < mid < 3e5
    T = v.T0
    assert v.flow(1e-6, 3e5, T, mid, T) == pytest.approx(v.flow(1e-6, mid, T, v.pb, T), rel=1e-6)


def test_summary_regimes_follow_the_bleed_diameter():
    info = statics.summary(DEFAULTS)
    assert info["regime"] == "Ana popet tam açar"
    assert info["d_full"] < info["d_crack"]
    between = (info["d_full"] + info["d_crack"]) / 2
    assert statics.summary(DEFAULTS | {"bleed_d": between})["regime"] == "Ana popet kısmen açar"
    assert (
        statics.summary(DEFAULTS | {"bleed_d": info["d_crack"] * 1.1})["regime"]
        == "Yalnız pilot tahliyesi"
    )
    # A preload beyond what the tank pressure can supply has no critical diameter.
    assert statics.summary(DEFAULTS | {"preload": 500.0})["d_crack"] is None


def test_design_map_agrees_with_direct_solution():
    bleeds, pilots, level, edges = statics.design_map(DEFAULTS, count=25)
    i = int(np.argmin(abs(pilots - DEFAULTS["pilot_d"])))
    info = statics.summary(DEFAULTS | {"pilot_d": float(pilots[i])})
    assert edges[0][i] == pytest.approx(info["d_crack"], rel=1e-4)
    assert edges[1][i] == pytest.approx(info["d_full"], rel=1e-4)
    v = Valve(DEFAULTS)
    crack = statics.crack_pressure(v, v.p_set)
    full = statics.full_pressure(v, v.p_set)
    s = DEFAULTS
    for i in (5, 12, 24):
        for j in (3, 11, 20):
            cda_p = s["pilot_cd"] * min(
                np.pi * pilots[i] * s["pilot_lift"], np.pi / 4 * pilots[i] ** 2
            )
            cda_b = s["bleed_cd"] * np.pi / 4 * bleeds[j] ** 2
            pl = statics.line_pressure(v, v.p_set, cda_p, cda_b)
            expected = min(1.0, max(0.0, (pl - crack) / (full - crack)))
            assert level[i, j] == pytest.approx(expected, abs=0.02)


def test_characteristic_meets_dynamic_modulating_point():
    # A stiff spring and a small feed let the poppet hover at partial lift.
    s = DEFAULTS | {
        "spring": 60.0,
        "supply": 6.0,
        "feed_time": 9.0,
        "duration": 4.0,
        "damping": 60.0,
        "reseat_p": 2.0,
        "thermal": "isothermal",
        "max_step": 5.0,
    }
    r = solve(s)
    v = Valve(s)
    pl, x, qb, qm = statics.operating_point(v, r.curves["pt"][-1] * 1e5)
    assert 0 < x < v.stroke
    assert r.curves["x"][-1] == pytest.approx(x * 1e3, rel=0.01)
    assert (qb + qm) * 1e3 == pytest.approx(6.0, rel=0.01)


def test_sweep_and_sensitivity_run_serially(monkeypatch):
    monkeypatch.setattr(studies.os, "cpu_count", lambda: 1)
    values = studies.sweep_values("bleed_d", 0.3, 2.4, 4)
    seen = []
    results = studies.run_many(
        studies.sweep_cases(DEFAULTS, "bleed_d", values),
        progress=lambda done, total: seen.append((done, total)),
    )
    assert seen[-1] == (4, 4)
    fills = [r["metrics"]["fill"] for r in results]
    assert fills[0] < fills[1] and fills[-1] is None

    base = evaluate(solve(DEFAULTS))[0].metrics
    keys, cases = studies.sensitivity_cases(DEFAULTS, 0.1)
    assert "bleed_d" in keys and "duration" not in keys and "pilot_k" not in keys
    subset = [keys.index(k) for k in ("line_vol", "damping")]
    picked = [cases[2 * i + j] for i in subset for j in (0, 1)]
    table = studies.sensitivity_table(
        ["line_vol", "damping"], studies.run_many(picked), base, "fill"
    )
    assert table[0][0] == "line_vol"
    assert table[0][1] < 0 < table[0][2]
    assert abs(table[1][2]) < 1e-3


def test_parallel_runs_match_serial():
    cases = [DEFAULTS | over for over in list(PRESETS.values())[:3]]
    parallel = studies.run_many(cases)
    for case, got in zip(cases, parallel):
        want = studies.run_case(case)
        assert got["metrics"] == want["metrics"]


def test_run_many_stops_when_cancelled():
    with pytest.raises(InterruptedError):
        studies.run_many([DEFAULTS] * 3, cancelled=lambda: True)
