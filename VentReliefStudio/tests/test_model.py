"""Verification of the solver against closed-form results and conservation laws."""

import math

import numpy as np
import pytest

from vrs import statics
from vrs.analysis import METRICS, evaluate
from vrs.model import PIPE_K, Valve, solve
from vrs.params import DEFAULTS, GASES, PRESETS, migrate_v1, validate

# A main poppet that cannot move and a pilot that never opens isolate single effects.
LOCKED = {"preload": 5000.0}
NO_PILOT = {"set_p": 399.0, "reseat_p": 398.0}


def first(result, key):
    return next(e for e in result.events if e.key == key)


def test_choked_flow_matches_textbook_constant():
    v = Valve(DEFAULTS | {"gas": "air"})
    q = v.flow(1e-6, 5e5, 293.0, 1e5, 293.0)
    assert q == pytest.approx(0.6847 * 5e5 * 1e-6 / math.sqrt(287.05 * 293.0), rel=2e-4)
    assert v.flow(1e-6, 5e5, 293.0, 2.0e5, 293.0) == q


def test_flow_is_continuous_at_choking_and_antisymmetric():
    v = Valve(DEFAULTS)
    p1 = 4e5
    edge = v.rcrit * p1
    assert v.flow(1e-6, p1, 293.0, edge * (1 + 1e-9), 293.0) == pytest.approx(
        v.flow(1e-6, p1, 293.0, edge, 293.0), rel=1e-7
    )
    assert v.flow(1e-6, 2e5, 300.0, 1.6e5, 280.0) == -v.flow(1e-6, 1.6e5, 280.0, 2e5, 300.0)
    assert v.flow(1e-6, 2e5, 293.0, 2e5, 293.0) == 0.0
    # The linear band below 1 Pa joins the square-root law without a jump.
    assert v.flow(1e-6, 2e5, 293.0, 2e5 - 0.5, 293.0) == pytest.approx(
        0.5 * v.flow(1e-6, 2e5, 293.0, 2e5 - 1.0, 293.0), rel=1e-12
    )


def test_pipe_flow_formula_and_sonic_cap():
    s = DEFAULTS | {"layout": "pipe", "line_len": 8.0, "line_d": 4.0, "line_f": 0.03}
    v = Valve(s)
    p1, p2, T = 3e5, 2e5, 293.15
    area = math.pi / 4 * 0.004**2
    expected = area * math.sqrt(
        (p1**2 - p2**2) / (v.R * T * (0.03 * 8 / 0.004 + PIPE_K + 2 * math.log(p1 / p2)))
    )
    assert v.pipe_flow(p1, T, p2, T) == pytest.approx(expected, rel=1e-12)
    assert v.pipe_flow(p2, T, p1, T) == -v.pipe_flow(p1, T, p2, T)
    # Below the critical ratio the flow no longer depends on the back pressure.
    r = v.pipe_rcrit
    assert 1 / r**2 + 2 * math.log(r) == pytest.approx(v.pipe_res + 1, rel=1e-9)
    choked = v.pipe_flow(p1, T, r * p1, T)
    assert v.pipe_flow(p1, T, 0.2 * r * p1, T) == choked
    assert v.pipe_flow(p1, T, 1.01 * r * p1, T) < choked
    assert choked < area * p1 * v.choke / math.sqrt(T)


@pytest.mark.parametrize("layout", ["common", "orifice", "pipe"])
@pytest.mark.parametrize("thermal", ["adiabatic", "isothermal", "heat"])
def test_sampled_signals_mirror_the_integrated_equations(layout, thermal):
    s = DEFAULTS | {
        "layout": layout,
        "thermal": thermal,
        "pilot_model": "mechanical",
        "source": "pressure",
        "flow_k": 0.4,
        "imbalance": 20.0,
    }
    v = Valve(s)
    r = solve(s)
    assert r.mass_error < 1e-9
    # Time derivative of the integrated flows must equal the sampled flows.
    for q, m in (("qm", "m_main"), ("qb", "m_bleed"), ("qp", "m_pilot"), ("qin", "m_in")):
        integral = np.concatenate(
            [[0.0], np.cumsum((r.curves[q][1:] + r.curves[q][:-1]) / 2 * np.diff(r.t))]
        )
        assert np.max(np.abs(integral - r.curves[m])) < 2e-3 * max(1.0, r.curves[m].max())
    assert v.n == (2 if layout == "common" else 3)


def test_isothermal_fill_is_linear():
    s = DEFAULTS | NO_PILOT | {"thermal": "isothermal", "duration": 0.5}
    r = solve(s)
    v = Valve(s)
    expected = s["initial"] + np.minimum(r.t, s["feed_time"]) * v.R * v.T0 * 4e-3 / (v.Vt * 1e5)
    np.testing.assert_allclose(r.curves["pt"], expected, atol=1e-8)
    assert r.events == [] or all(e.key == "feed_off" for e in r.events)


def test_adiabatic_fill_rises_gamma_times_faster():
    s = DEFAULTS | NO_PILOT | {"duration": 0.5, "feed_time": 9.0}
    r = solve(s)
    v = Valve(s)
    expected = s["initial"] + r.t * v.gamma * v.R * v.T0 * 4e-3 / (v.Vt * 1e5)
    np.testing.assert_allclose(r.curves["pt"], expected, atol=1e-8)


@pytest.mark.parametrize("gas", ["n2", "he", "ch4"])
def test_adiabatic_choked_blowdown_matches_closed_form(gas):
    s = (
        DEFAULTS
        | LOCKED
        | {
            "gas": gas,
            "supply": 0.0,
            "initial": 20.0,
            "set_p": 19.0,
            "reseat_p": 1.5,
            "tau_on": 0.05,
            "pilot_d": 2.0,
            "pilot_lift": 1.0,
            "bleed_d": 30.0,
            "bleed_cd": 1.0,
            "line_vol": 0.5,
            "chamber_vol": 0.5,
            "volume": 1.0,
            "duration": 0.6,
            "max_step": 1.0,
        }
    )
    r = solve(s)
    v = Valve(s)
    _, R, g = GASES[gas]
    c0 = math.sqrt(g * R * v.T0)
    gam = (2 / (g + 1)) ** ((g + 1) / (2 * (g - 1)))
    rate = (g - 1) / 2 * v.p_cda_max * c0 * gam / v.Vt
    expected = 20.0 * (1 + rate * r.t) ** (-2 * g / (g - 1))
    # The comparison holds while the pilot is choked against the line pressure.
    ok = (r.curves["ch_p"] > 0) & (r.t > 0.002)
    assert ok.sum() > 100
    np.testing.assert_allclose(r.curves["pt"][ok], expected[ok], rtol=2e-3)
    np.testing.assert_allclose(
        r.curves["tt"][ok] + 273.15,
        v.T0 * (r.curves["pt"][ok] / 20.0) ** ((g - 1) / g),
        rtol=1e-3,
    )


@pytest.mark.parametrize("name", list(PRESETS))
def test_presets_conserve_mass(name):
    r = solve(DEFAULTS | PRESETS[name])
    assert r.mass_error < 1e-9
    assert np.all(np.diff(r.t) > 0)


def test_main_poppet_lifts_at_static_threshold():
    s = DEFAULTS | {"friction": 6.0, "imbalance": -15.0}
    r = solve(s)
    lift = first(r, "lift")
    v = Valve(s)
    assert lift.pc == pytest.approx(statics.crack_pressure(v, lift.pt * 1e5) / 1e5, abs=1e-7)
    assert lift.pc > s["ambient"] + 10 * s["preload"] / s["area"]


def test_dynamic_line_pressure_settles_on_static_equilibrium():
    s = (
        DEFAULTS
        | LOCKED
        | {
            "volume": 5000.0,
            "initial": 3.2,
            "supply": 0.0,
            "thermal": "isothermal",
            "duration": 0.6,
        }
    )
    r = solve(s)
    v = Valve(s)
    expected = statics.line_pressure(v, r.curves["pt"][-1] * 1e5, v.p_cda_max) / 1e5
    assert r.curves["pl"][-1] == pytest.approx(expected, abs=2e-5)
    assert r.curves["qp"][-1] == pytest.approx(r.curves["qb"][-1], rel=1e-5)


def test_critical_bleed_separates_the_two_regimes():
    d = statics.summary(DEFAULTS)["d_crack"]
    quiet = {"supply": 0.0, "initial": 3.05, "volume": 2000.0, "duration": 0.4}
    opens = solve(DEFAULTS | quiet | {"bleed_d": d * 0.97})
    stays = solve(DEFAULTS | quiet | {"bleed_d": d * 1.03})
    assert any(e.key == "lift" for e in opens.events)
    assert not any(e.key == "lift" for e in stays.events)
    assert np.max(stays.curves["qb"]) > 0


def test_mechanical_pilot_reproduces_set_and_reseat_pressures():
    # A slow ramp and a wide bleed keep the pilot quasi-static and the line at ambient.
    s = (
        DEFAULTS
        | LOCKED
        | {
            "pilot_model": "mechanical",
            "volume": 10.0,
            "initial": 2.98,
            "supply": 0.3,
            "feed_time": 2.0,
            "bleed_d": 12.0,
            "duration": 30.0,
            "max_step": 10.0,
            "sample": 10.0,
        }
    )
    r = solve(s)
    assert first(r, "pilot_on").pt == pytest.approx(s["set_p"], abs=1e-6)
    assert first(r, "pilot_off").pt == pytest.approx(s["reseat_p"], abs=4e-3)


def test_back_pressure_raises_the_tank_pressure_needed_to_hold_the_pilot_open():
    base = DEFAULTS | PRESETS["Mekanik pilot"] | {"bleed_d": 0.3}
    balanced = solve(base)
    loaded = solve(base | {"pilot_beta": 1.0})
    assert first(loaded, "pilot_off").pt > first(balanced, "pilot_off").pt + 0.02


def test_dry_friction_holds_the_poppet_inside_the_stroke():
    s = DEFAULTS | {
        "friction": 5.0,
        "spring": 12.0,
        "bleed_d": 1.25,
        "feed_time": 3.0,
        "supply": 1.5,
        "duration": 3.0,
    }
    r = solve(s)
    v = Valve(s)
    sticks = [e for e in r.events if e.key == "stick"]
    assert sticks
    for e in sticks:
        assert 0 < e.lift < s["stroke"]
        assert abs(v.drive(e.pt * 1e5, e.pc * 1e5, e.lift * 1e-3)) <= v.Fc + 1e-6
    still = (r.curves["v"] == 0) & (r.curves["x"] > 0) & (r.curves["x"] < s["stroke"])
    assert still.sum() > 10
    assert r.mass_error < 1e-9


def test_wall_heat_transfer_spans_adiabatic_to_isothermal():
    start = DEFAULTS | {"initial": 2.9}
    base = start | {"thermal": "heat"}
    fill = lambda s: evaluate(solve(s))[0].metrics["fill"]
    adiabatic, isothermal = fill(start), fill(start | {"thermal": "isothermal"})
    assert fill(base | {"h_tank": 0.0, "h_line": 0.0}) == pytest.approx(adiabatic, rel=1e-6)
    assert adiabatic < fill(base) < isothermal
    assert fill(base | {"h_tank": 5000.0, "h_line": 20000.0}) == pytest.approx(isothermal, rel=0.03)


def test_analytic_fill_bounds_bracket_the_simulation():
    # An almost instant pilot removes its own lag from the comparison, and a start
    # just below the set pressure keeps the tank gas at the reference temperature.
    s = DEFAULTS | {"tau_on": 0.05, "initial": 2.999}
    info = statics.summary(s)
    fill = evaluate(solve(s))[0].metrics["fill"]
    assert info["fill_adi"] < fill < info["fill_iso"]


def test_timing_order_and_step_refinement():
    m = evaluate(solve(DEFAULTS))[0].metrics
    assert 0 < m["fill"] < m["open"] < m["actual_open"]
    assert m["close"] > m["vent_delay"] > 0
    assert m["close"] > m["motion_close"] > 0
    assert m["peak_p"] >= m["drop_p"] > m["at_seat"] >= m["min_p"]
    fine = evaluate(solve(DEFAULTS | {"max_step": 0.5}))[0].metrics
    for key in ("fill", "open", "close"):
        assert fine[key] == pytest.approx(m[key], abs=5e-3)
    for key in ("drop_p", "min_p", "m_main"):
        assert fine[key] == pytest.approx(m[key], rel=1e-5)


def test_chamber_pressure_rise_time():
    r = solve(DEFAULTS)
    cycle = evaluate(r)[0]
    a, b = cycle.spans["pc_rise"]
    on, off = (first(r, k).time for k in ("pilot_on", "pilot_off"))
    assert on < a < b < off
    assert cycle.metrics["pc_rise"] == pytest.approx((b - a) * 1000)
    pc = lambda t: float(np.interp(t, r.t, r.curves["pc"]))
    base, peak = pc(on), r.curves["pc"][(r.t >= on) & (r.t <= off)].max()
    assert pc(a) == pytest.approx(base + 0.1 * (peak - base), abs=1e-9)
    assert pc(b) == pytest.approx(base + 0.9 * (peak - base), abs=1e-9)


def test_main_poppet_lifted_by_tank_pressure_before_the_pilot():
    s = DEFAULTS | {"imbalance": 180.0, "seat_d": 1.0}
    r = solve(s)
    assert first(r, "lift").time < first(r, "pilot_on").time
    cycle = evaluate(r)[0]
    m = cycle.metrics
    assert m["fill"] is None and m["open"] is None and m["actual_open"] is None
    assert "fill" not in cycle.spans
    assert m["motion_open"] > 0 and m["pc_rise"] > 0
    assert "pilottan önce" in cycle.status and cycle.warn
    info = statics.summary(s)
    assert info["regime"] == "Ana popet pilottan önce açar" and info["warn"]
    assert info["open_pt"] < s["set_p"]
    assert first(r, "lift").pt == pytest.approx(info["open_pt"], abs=1e-6)


@pytest.mark.parametrize("name", list(PRESETS))
def test_durations_are_never_negative(name):
    for cycle in evaluate(solve(DEFAULTS | PRESETS[name])):
        for key, value in cycle.metrics.items():
            if METRICS[key][1] == "ms" and value is not None:
                assert value >= 0, key


def test_continuous_feed_cycles():
    r = solve(DEFAULTS | PRESETS["Sürekli besleme"])
    cycles = evaluate(r)
    assert len(cycles) >= 3
    periods = [c.metrics["period"] for c in cycles[1:-1]]
    assert max(periods) - min(periods) < 0.02 * np.mean(periods)
    for c in cycles[:-1]:
        assert c.metrics["close"] > 0 and c.metrics["seats"] == 1


def test_pressure_source_flow_falls_as_the_tank_fills():
    s = (
        DEFAULTS
        | NO_PILOT
        | {
            "source": "pressure",
            "supply_p": 4.0,
            "supply_d": 4.0,
            "feed_time": 9.0,
        }
    )
    r = solve(s | {"duration": 6.0, "max_step": 10.0, "sample": 5.0})
    assert np.all(np.diff(r.curves["qin"]) <= 1e-12)
    assert r.curves["pt"][-1] == pytest.approx(4.0, abs=0.05)
    assert r.curves["pt"].max() <= 4.0 + 1e-6


def test_initial_equilibrium_without_feed():
    r = solve(DEFAULTS | {"supply": 0.0})
    np.testing.assert_allclose(r.curves["pt"], DEFAULTS["initial"], rtol=0, atol=1e-10)
    cycle = evaluate(r)[0]
    assert cycle.metrics["drop_t"] is None and cycle.metrics["fill"] is None


def test_v1_project_migration_keeps_the_v1_response():
    old = {
        "volume": 6, "initial": 2.65, "ambient": 1.0, "temp": 20, "supply": 4,
        "feed_time": 0.6, "set_p": 3, "reseat_p": 2.8, "pilot_d": 1.25, "pilot_cd": 0.76,
        "tau_on": 3, "tau_off": 4, "line_vol": 5, "chamber_vol": 5, "link_area": 3,
        "bleed_d": 0.55, "bleed_cd": 0.72, "area": 350, "imbalance": 0, "preload": 32,
        "spring": 4, "mass": 75, "damping": 9, "stroke": 2.5, "seat_d": 14, "main_cd": 0.75,
        "duration": 2, "max_step": 3, "sample": 0.5, "gas": "Azot",
        "thermal": "Adyabatik", "layout": "Ortak basınç hacmi",
    }  # fmt: skip
    new = migrate_v1(old)
    validate(new)
    m = evaluate(solve(new))[0].metrics
    # Values recorded from Vent Relief Studio 1.0.0 for its default scenario.
    assert m["fill"] == pytest.approx(15.48745, abs=2e-4)
    assert m["open"] == pytest.approx(25.17311, abs=2e-4)
    assert m["close"] == pytest.approx(104.91845, abs=2e-4)
    assert m["min_p"] == pytest.approx(2.1447667, abs=1e-6)


def test_validation_messages():
    with pytest.raises(ValueError, match="küçük olmalı"):
        validate(DEFAULTS | {"reseat_p": 3.2})
    with pytest.raises(ValueError, match="aralığında"):
        validate(DEFAULTS | {"volume": -1})
    with pytest.raises(ValueError, match="eksik"):
        validate({"volume": 1})
