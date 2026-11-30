"""Steady-state relations of the pilot, bleed orifice and main poppet.

They answer, without time integration, whether the pilot exhaust line can reach the
pressure that lifts the main poppet, and how much flow the valve passes at a given
tank pressure.
"""

from math import pi, sqrt

import numpy as np
from scipy.optimize import brentq

from .model import Valve


def line_pressure(valve, pt, cda_pilot, cda_bleed=None):
    """Line pressure at which pilot inflow equals bleed outflow."""
    bleed = valve.bleed if cda_bleed is None else cda_bleed
    if cda_pilot <= 0 or pt <= valve.pb:
        return valve.pb
    if bleed <= 0:
        return pt
    T = valve.T0
    balance = lambda pl: valve.flow(cda_pilot, pt, T, pl, T) - valve.flow(bleed, pl, T, valve.pb, T)
    return brentq(balance, valve.pb, pt, xtol=1e-3)


def crack_pressure(valve, pt):
    """Chamber pressure that starts the main poppet moving."""
    return valve.pb + (valve.F0 + valve.Fc - valve.At * (pt - valve.pb)) / valve.Ap


def full_pressure(valve, pt):
    """Chamber pressure that holds the main poppet at full stroke while opening."""
    flow_force = valve.Kf * valve.main_cda(valve.stroke) * (pt - valve.pb)
    return (
        valve.pb
        + (valve.F0 + valve.Fc + valve.k * valve.stroke + flow_force - valve.At * (pt - valve.pb))
        / valve.Ap
    )


def static_lift(valve, pt, pc):
    """Opening-branch equilibrium lift of the main poppet."""
    g = lambda x: valve.drive(pt, pc, x) - valve.Fc
    if g(0.0) <= 0:
        return 0.0
    if g(valve.stroke) >= 0:
        return valve.stroke
    return brentq(g, 0.0, valve.stroke, xtol=1e-9)


def pilot_lift(valve, pt, pl):
    """Open-branch equilibrium lift of the mechanical pilot, 0 past the fold where it
    snaps shut. Accepts arrays of line pressure."""
    head = pt - valve.pb - valve.beta * (pl - valve.pb)
    lift = (head * valve.As * (1 + valve.eps) - valve.F0p) / valve.kp
    # The fold sits at the reseat pressure, where the lift equals the pop region.
    shut = head < (valve.p_reseat - valve.pb) * (1 - 1e-9)
    return np.where(shut, 0.0, np.clip(lift, valve.xh, valve.xp_max))


def pilot_area(valve, pt, pl):
    """Steady effective pilot area on the open branch at a given line pressure."""
    if not valve.mech:
        return valve.p_cda_max if pt >= valve.p_reseat else 0.0
    return valve.pilot_cda(float(pilot_lift(valve, pt, pl)))


def pilot_balance(valve, pt, cda_bleed=None):
    """Line pressure and pilot area that satisfy the pilot force balance and the
    line flow balance together. Returns (line pressure, pilot area, cycling).

    Line pressure behind the pilot (β > 0) closes it as the line fills. If the bleed
    passes less than the pilot does at its smallest stable lift, no steady opening
    exists: the pilot opens and shuts repeatedly and the line peaks at the pressure
    that shuts it. That pressure is returned with the time-averaged pilot area."""
    bleed = valve.bleed if cda_bleed is None else cda_bleed
    pb = valve.pb
    first = pilot_area(valve, pt, pb)
    if not valve.mech or valve.beta <= 0 or first <= 0:
        return line_pressure(valve, pt, first, bleed), first, False
    top = min(pt, pb + (pt - valve.p_reseat) / valve.beta)
    gap = lambda pl: line_pressure(valve, pt, pilot_area(valve, pt, pl), bleed) - pl
    if gap(top) > 0:
        # A pilot that shuts below the set pressure does not open again.
        if pt < valve.p_set * (1 - 1e-12):
            return pb, 0.0, False
        T = valve.T0
        mean = valve.flow(bleed, top, T, pb, T) / valve.flow(1.0, pt, T, top, T)
        return top, mean, True
    pl = brentq(gap, pb, top, xtol=1e-2)
    return pl, pilot_area(valve, pt, pl), False


def operating_point(valve, pt):
    """Steady line pressure, main lift, bleed flow, main flow and whether the pilot
    cycles, with the pilot on its open branch."""
    pl, _, cycling = pilot_balance(valve, pt)
    x = static_lift(valve, pt, pl)
    T = valve.T0
    qb = valve.flow(valve.bleed, pl, T, valve.pb, T)
    qm = valve.flow(valve.main_cda(x), pt, T, valve.pb, T)
    return pl, x, qb, qm, cycling


def main_opening_pressure(valve):
    """Lowest tank pressure [Pa] at which the main poppet leaves its seat in steady
    state. Below the set pressure if tank pressure on the unbalanced area lifts it
    with the pilot shut. None if it stays seated up to three times the set gauge."""
    pb = valve.pb
    if valve.At > 0:
        alone = pb + (valve.F0 + valve.Fc) / valve.At
        if alone < valve.p_set:
            return alone
    margin = lambda pt: pilot_balance(valve, pt)[0] - crack_pressure(valve, pt)
    lo, hi = valve.p_set, valve.p_set + 2 * (valve.p_set - pb)
    if margin(lo) >= 0:
        return lo
    if margin(hi) < 0:
        return None
    return brentq(margin, lo, hi, xtol=1.0)


def critical_bleed(valve, pt, target):
    """Largest bleed diameter [m] that still lets the line reach the target pressure.
    None if no diameter does, inf if every diameter does."""
    if target <= valve.pb:
        return float("inf")
    cd = valve.s["bleed_cd"]
    gap = lambda d: pilot_balance(valve, pt, cd * pi / 4 * d * d)[0] - target
    # A blocked bleed gives the highest line pressure the pilot allows.
    if target >= pt or gap(0.0) < 0:
        return None
    hi = 1e-4
    while gap(hi) > 0:
        hi *= 2
        if hi > 1.0:
            return float("inf")
    return brentq(gap, 0.0, hi, xtol=1e-8)


def boundary_ratio(valve, pt, target):
    """Pilot-to-bleed area ratio at which the line settles on the target pressure.
    None if the target lies outside what any ratio can reach."""
    if not valve.pb < target < pt:
        return None
    gap = lambda u: line_pressure(valve, pt, 10.0**u, 1.0) - target
    if gap(-4) > 0 or gap(4) < 0:
        return None
    return 10.0 ** brentq(gap, -4, 4, xtol=1e-9)


def fill_time(valve, pt, target, kappa):
    """Time for the closed-poppet line and chamber volume to rise from ambient to the
    target pressure with the pilot at its steady lift. kappa = 1 isothermal, γ
    adiabatic. None if the line cannot get there."""
    if target <= valve.pb:
        return 0.0
    T = valve.T0
    vol = valve.Vl + valve.Vc
    ps = np.linspace(valve.pb, target, 400)
    net = np.array(
        [
            valve.flow(pilot_area(valve, pt, p), pt, T, p, T)
            - valve.flow(valve.bleed, p, T, valve.pb, T)
            for p in ps
        ]
    )
    if np.any(net <= 0):
        return None
    y = vol / (kappa * valve.R * T * net)
    return float(np.sum((y[1:] + y[:-1]) * np.diff(ps)) / 2)


def summary(settings):
    """Scalar design indicators at the pilot set pressure."""
    v = Valve(settings)
    pt = v.p_set
    T = v.T0
    crack, full = crack_pressure(v, pt), full_pressure(v, pt)
    line, cda, cycling = pilot_balance(v, pt)
    d_crack = critical_bleed(v, pt, crack)
    d_full = critical_bleed(v, pt, full)
    x = static_lift(v, pt, line)
    opens = main_opening_pressure(v)
    q_full = v.flow(v.main_cda(v.stroke), pt, T, v.pb, T)
    q_main = v.flow(v.main_cda(x), pt, T, v.pb, T)
    q_pilot = v.flow(v.bleed, line, T, v.pb, T)
    if v.const_feed:
        feed = v.feed_flow
    else:
        feed = max(0.0, v.flow(v.feed_cda, v.feed_p, T, pt, T))
    gas_k = v.gamma * crack * v.Ap**2 / (v.Vc + (0 if v.separate else v.Vl))
    stiffness = v.k + gas_k
    if opens is not None and opens < pt:
        regime = "Ana popet pilottan önce açar"
    elif line < crack:
        regime = "Yalnız pilot tahliyesi"
    elif line < full:
        regime = "Ana popet kısmen açar"
    else:
        regime = "Ana popet tam açar"
    out = {
        "regime": regime,
        "warn": regime in ("Ana popet pilottan önce açar", "Yalnız pilot tahliyesi"),
        "line": line / 1e5,
        "crack": crack / 1e5,
        "full": full / 1e5,
        "lift": x * 1e3,
        "lift_pct": x / v.stroke * 100,
        "open_pt": None if opens is None else opens / 1e5,
        "pilot_pct": cda / v.p_cda_max * 100 if v.p_cda_max > 0 else 0.0,
        "pilot_cycles": cycling,
        "d_crack": None if d_crack is None else d_crack * 1e3,
        "d_full": None if d_full is None else d_full * 1e3,
        "q_main": q_full * 1e3,
        "q_pilot": q_pilot * 1e3,
        "feed": feed * 1e3,
        # Capacity with the main poppet on its stop, and what the valve passes at the
        # lift it actually reaches at the set pressure.
        "capacity_ratio": (q_full + q_pilot) / feed if feed > 0 else None,
        "relief_ratio": (q_main + q_pilot) / feed if feed > 0 else None,
        "fill_iso": _ms(fill_time(v, pt, crack, 1.0)),
        "fill_adi": _ms(fill_time(v, pt, crack, v.gamma)),
        "f_main": sqrt(stiffness / v.mass) / (2 * pi),
        "zeta_main": v.c / (2 * sqrt(stiffness * v.mass)),
        "choked_bleed": v.pb <= v.rcrit * line,
        "choked_pilot": line <= v.rcrit * pt,
    }
    if v.mech:
        out["f_pilot"] = sqrt(v.kp / v.mp) / (2 * pi)
        out["pilot_preload"] = v.F0p
        out["pilot_gain"] = v.eps
    return out


def _ms(seconds):
    return None if seconds is None else seconds * 1e3


def bleed_curve(settings, count=120):
    """Equilibrium line pressure against bleed diameter at the set pressure."""
    v = Valve(settings)
    cd = v.s["bleed_cd"]
    pd = v.s["pilot_d"]
    top = max(3 * v.s["bleed_d"], 2.5 * pd, 0.5)
    ds = np.linspace(0.0, top, count)
    pl = np.array([pilot_balance(v, v.p_set, cd * pi / 4 * (d * 1e-3) ** 2)[0] for d in ds])
    return ds, pl / 1e5


def design_map(settings, count=70):
    """Static main lift fraction over pilot seat diameter and bleed diameter.

    Two restrictions in series fix the line pressure through their area ratio alone,
    so the ratio is tabulated once and interpolated over the grid."""
    v = Valve(settings)
    s = v.s
    pt, pb = v.p_set, v.pb
    crack, full = crack_pressure(v, pt), full_pressure(v, pt)
    ratios = np.logspace(-3, 3, 240)
    table = np.array([line_pressure(v, pt, r, 1.0) for r in ratios])
    pilots = np.linspace(0.0, max(2.5 * s["pilot_d"], 0.5), count)
    bleeds = np.linspace(0.0, max(3 * s["bleed_d"], 2.5 * s["pilot_d"], 0.5), count)
    cda_b = s["bleed_cd"] * pi / 4 * bleeds**2

    def lift(pl):
        """Pilot lift [mm] at a line pressure."""
        return pilot_lift(v, pt, pl) * 1e3 if v.mech else s["pilot_lift"]

    def area(pl):
        """Pilot area [mm²] of every pilot diameter, along the first axis of pl."""
        d = pilots.reshape((-1,) + (1,) * (np.ndim(pl) - 1))
        return s["pilot_cd"] * np.minimum(pi * d * lift(pl), pi / 4 * d**2)

    def settle(cda_p):
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = cda_p / cda_b
        out = np.interp(np.log(np.clip(ratio, 1e-3, 1e3)), np.log(ratios), table)
        out = np.where(ratio >= 1e3, pt, np.where(ratio <= 1e-3, pb, out))
        return np.where(np.isnan(ratio), pb, out)

    shape = (count, count)
    if v.mech and v.beta > 0:
        # The pilot lift depends on the line pressure it produces. Bisect the grid.
        top = min(pt, pb + (pt - v.p_reseat) / v.beta)
        lo, hi = np.full(shape, pb), np.full(shape, top)
        capped = settle(area(hi)) > hi
        for _ in range(40):
            mid = (lo + hi) / 2
            above = settle(area(mid)) > mid
            lo, hi = np.where(above, mid, lo), np.where(above, hi, mid)
        pl = np.where(capped, top, (lo + hi) / 2)
    else:
        pl = settle(area(np.full(shape, pb)))
    span = max(full - crack, 1.0)
    level = np.clip((pl - crack) / span, 0.0, 1.0)
    # Bleed diameter on each regime boundary, as a function of pilot diameter.
    edges = []
    for target in (crack, full):
        r = boundary_ratio(v, pt, target)
        cda_p = area(np.full(count, target))
        reachable = r is not None and cda_p.max() > 0
        edges.append(np.sqrt(4 * cda_p / (pi * s["bleed_cd"] * r)) if reachable else None)
    return bleeds, pilots, level, edges


def characteristic(settings, count=90):
    """Steady flow against tank pressure with the pilot on its open branch."""
    v = Valve(settings)
    s = v.s
    lo = min(s["reseat_p"], s["initial"])
    hi = s["set_p"] + 0.6 * (s["set_p"] - s["ambient"])
    pts = np.linspace(lo, hi, count)
    rows = np.array([operating_point(v, p * 1e5) for p in pts])
    T = v.T0
    if v.const_feed:
        feed = np.full(count, v.feed_flow)
    else:
        feed = np.array([max(0.0, v.flow(v.feed_cda, v.feed_p, T, p * 1e5, T)) for p in pts])
    return {
        "pt": pts,
        "pl": rows[:, 0] / 1e5,
        "x": rows[:, 1] * 1e3,
        "qb": rows[:, 2] * 1e3,
        "qm": rows[:, 3] * 1e3,
        "open": rows[:, 0] > v.pb,
        "cycling": rows[:, 4] > 0,
        "feed": feed * 1e3,
    }
