"""Hybrid lumped-parameter model: gas volumes, restrictions, pilot and main poppet.

Continuous states are integrated between discrete transitions (seat and stop
contacts, stick–slip, pilot switching, feed cut-off). Each transition is located
by the integrator's root finder, the state is reset, and integration restarts.
"""

from dataclasses import dataclass
from math import expm1, log, pi, radians, sin, sqrt
from time import monotonic

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from .params import GASES, validate

# Forces must exceed the static threshold by this margin before a contact opens.
# It keeps a root located to machine precision on the released side.
EPS_F = 1e-8
# Entrance and exit losses of the connecting pipe.
PIPE_K = 1.5


@dataclass
class Event:
    key: str
    time: float
    pt: float
    pl: float
    pc: float
    lift: float
    speed: float = 0.0


@dataclass
class Result:
    settings: dict
    t: np.ndarray
    curves: dict
    events: list
    mass_error: float
    stats: dict


class Mode:
    """Discrete state. main: seat | move | stuck | top. pilot: off | on (threshold),
    seat | free | top (mechanical). dir is the sign of the Coulomb force while moving."""

    __slots__ = ("main", "dir", "pilot", "feed")

    def __init__(self, main, direction, pilot, feed):
        self.main, self.dir, self.pilot, self.feed = main, direction, pilot, feed


class Valve:
    def __init__(self, settings):
        validate(settings)
        s = self.s = dict(settings)
        _, self.R, self.gamma = GASES[s["gas"]]
        g = self.gamma
        self.cv = self.R / (g - 1)
        self.cp = g * self.cv
        self.T0 = s["temp"] + 273.15
        self.pb = s["ambient"] * 1e5
        self.separate = s["layout"] != "common"
        self.pipe = s["layout"] == "pipe"
        self.isothermal = s["thermal"] == "isothermal"
        self.heat = s["thermal"] == "heat"
        n = self.n = 3 if self.separate else 2
        self.X, self.V, self.PX, self.PV = 2 * n, 2 * n + 1, 2 * n + 2, 2 * n + 3
        self.QP, self.QB, self.QM, self.QI = range(2 * n + 4, 2 * n + 8)
        self.size = 2 * n + 8

        self.Vt = s["volume"] * 1e-3
        self.Vl = s["line_vol"] * 1e-6
        self.Vc = s["chamber_vol"] * 1e-6

        self.Ap = s["area"] * 1e-6
        self.At = s["imbalance"] * 1e-6
        self.F0 = s["preload"]
        self.k = s["spring"] * 1e3
        self.mass = s["mass"] * 1e-3
        self.c = s["damping"]
        self.Fc = s["friction"]
        self.stroke = s["stroke"] * 1e-3
        seat = s["seat_d"] * 1e-3
        self.perim = pi * seat * sin(radians(s["seat_angle"]))
        self.bore = pi / 4 * seat**2
        self.main_cd = s["main_cd"]
        self.Kf = s["flow_k"]
        if self.Vt + min(0.0, self.At * self.stroke) <= 0:
            raise ValueError("Tank etkin alanı ve strok, pozitif gaz hacmi bırakmalı.")

        self.mech = s["pilot_model"] == "mechanical"
        pd = s["pilot_d"] * 1e-3
        self.p_perim = pi * pd
        self.p_bore = pi / 4 * pd**2
        self.p_cd = s["pilot_cd"]
        self.xp_max = s["pilot_lift"] * 1e-3
        self.p_cda_max = self.p_cd * min(self.p_perim * self.xp_max, self.p_bore)
        self.p_set = s["set_p"] * 1e5
        self.p_reseat = s["reseat_p"] * 1e5
        if self.mech:
            self.As = s["pilot_area"] * 1e-6
            self.kp = s["pilot_k"] * 1e3
            self.mp = s["pilot_mass"] * 1e-3
            self.cpd = 2 * s["pilot_zeta"] * sqrt(self.kp * self.mp)
            self.xh = s["pilot_huddle"] / 100 * self.xp_max
            self.F0p = (self.p_set - self.pb) * self.As
            # Effective-area gain of the open pilot. It places the fold of the open
            # equilibrium branch, where the poppet snaps shut, at the reseat pressure.
            self.eps = (self.F0p + self.kp * self.xh) / (self.As * (self.p_reseat - self.pb)) - 1
            self.beta = s["pilot_beta"]
        else:
            self.tau_on = s["tau_on"] * 1e-3
            self.tau_off = s["tau_off"] * 1e-3

        self.bleed = pi / 4 * (s["bleed_d"] * 1e-3) ** 2 * s["bleed_cd"]
        self.link_cda = s["link_area"] * 1e-6
        ld = s["line_d"] * 1e-3
        self.pipe_area = pi / 4 * ld**2
        self.pipe_res = s["line_f"] * s["line_len"] / ld + PIPE_K
        # Isothermal pipe flow peaks at the outlet-to-inlet pressure ratio r where
        # 1/r² + 2·ln r = resistance + 1. Lower back pressures leave it unchanged.
        self.pipe_rcrit = brentq(lambda r: 1 / (r * r) + 2 * log(r) - self.pipe_res - 1, 1e-9, 1.0)

        self.const_feed = s["source"] == "flow"
        self.feed_flow = s["supply"] * 1e-3
        self.feed_p = s["supply_p"] * 1e5
        self.feed_cda = pi / 4 * (s["supply_d"] * 1e-3) ** 2
        self.feed_time = s["feed_time"]

        self.hA_tank = self.hA_line = self.h_line = 0.0
        if self.heat:
            self.hA_tank = s["h_tank"] * pi ** (1 / 3) * (6 * self.Vt) ** (2 / 3)
            self.h_line = s["h_line"]
            self.hA_line = self.h_line * 4 * self.Vl / ld
        self.cham_rim = sqrt(4 * pi * self.Ap) / self.Ap

        self.rcrit = (2 / (g + 1)) ** (g / (g - 1))
        self.choke = sqrt(g / self.R) * (2 / (g + 1)) ** ((g + 1) / (2 * (g - 1)))
        self.subfactor = 2 * g / (self.R * (g - 1))
        self.e1 = 1 / g
        self.e2 = (g - 1) / g

    # ---- algebra shared by the integrator and the static analysis ----------------

    def flow(self, cda, p1, t1, p2, t2):
        """Signed kg/s through an isentropic restriction, positive from 1 to 2.
        Below a 1 Pa difference the square-root law is replaced by a linear one."""
        if cda <= 0.0 or p1 == p2:
            return 0.0
        if p1 < p2:
            p1, p2, t1, sign = p2, p1, t2, -1.0
        else:
            sign = 1.0
        if p2 <= self.rcrit * p1:
            return sign * cda * p1 * self.choke / sqrt(t1)
        dp = p1 - p2
        d = dp if dp > 1.0 else 1.0
        ratio = 1.0 - d / p1
        if ratio < 1e-12:
            ratio = 1e-12
        # expm1 retains precision near pressure equality.
        flux = ratio**self.e1 * sqrt(self.subfactor * -expm1(self.e2 * log(ratio)))
        return sign * cda * p1 / sqrt(t1) * flux * dp / d

    def pipe_flow(self, p1, t1, p2, t2):
        """Isothermal pipe with wall friction and end losses, limited by its own
        choking and by sonic flow through the bore."""
        if p1 == p2:
            return 0.0
        if p1 < p2:
            p1, p2, t1, sign = p2, p1, t2, -1.0
        else:
            sign = 1.0
        dp = p1 - p2
        d = dp if dp > 1.0 else 1.0
        low = p1 - d
        if low < self.pipe_rcrit * p1:
            low = self.pipe_rcrit * p1
        q = self.pipe_area * sqrt(
            (p1 * p1 - low * low) / (self.R * t1 * (self.pipe_res + 2.0 * log(p1 / low)))
        )
        cap = self.pipe_area * p1 * self.choke / sqrt(t1)
        return sign * (q if q < cap else cap) * dp / d

    def link(self, p1, t1, p2, t2):
        if self.pipe:
            return self.pipe_flow(p1, t1, p2, t2)
        return self.flow(self.link_cda, p1, t1, p2, t2)

    def pilot_cda(self, px):
        if self.mech:
            a = self.p_perim * px
            return self.p_cd * (a if a < self.p_bore else self.p_bore) if px > 0 else 0.0
        return self.p_cda_max * min(1.0, max(0.0, px))

    def main_cda(self, x):
        a = self.perim * x
        return self.main_cd * (a if a < self.bore else self.bore) if x > 0 else 0.0

    def drive(self, pt, pc, x):
        """Net force on the main poppet without damping and dry friction."""
        f = (pc - self.pb) * self.Ap + (pt - self.pb) * self.At - self.F0 - self.k * x
        if self.Kf:
            f -= self.Kf * self.main_cda(x) * (pt - self.pb)
        return f

    def pilot_force(self, pt, pl, xp):
        ref = self.pb + self.beta * (pl - self.pb)
        gain = 1.0 + self.eps * min(max(xp, 0.0) / self.xh, 1.0)
        return (pt - ref) * self.As * gain - self.F0p - self.kp * xp

    def inflow(self, pt, feed):
        if not feed:
            return 0.0
        if self.const_feed:
            return self.feed_flow
        # A check valve in the feed line keeps tank gas from flowing back.
        return max(0.0, self.flow(self.feed_cda, self.feed_p, self.T0, pt, self.T0))

    # ---- state ----------------------------------------------------------------------

    def volumes(self, x):
        vt = self.Vt + self.At * x
        vc = self.Vc + self.Ap * x
        return (vt, self.Vl, vc) if self.separate else (vt, self.Vl + vc)

    def initial(self):
        ps = [self.s["initial"] * 1e5] + [self.pb] * (self.n - 1)
        m = np.asarray(ps) * self.volumes(0.0) / (self.R * self.T0)
        y = np.zeros(self.size)
        y[: self.n] = m
        y[self.n : 2 * self.n] = m * self.cv * self.T0
        return y

    def gas(self, y):
        n = self.n
        x = y[self.X]
        x = 0.0 if x < 0.0 else self.stroke if x > self.stroke else x
        vols = self.volumes(x)
        if self.isothermal:
            ts = (self.T0,) * n
            ps = [max(1.0, y[i] * self.R * self.T0 / vols[i]) for i in range(n)]
        else:
            ts = [max(1.0, y[n + i] / (self.cv * max(1e-15, y[i]))) for i in range(n)]
            ps = [max(1.0, (self.gamma - 1) * y[n + i] / vols[i]) for i in range(n)]
        return ps, ts, x

    def rhs(self, y, mode):
        n = self.n
        ps, ts, x = self.gas(y)
        pt, pl, pc = ps[0], ps[1], ps[-1]
        tt, tl, tc = ts[0], ts[1], ts[-1]
        T0, cp = self.T0, self.cp
        px = y[self.PX]
        qp = self.flow(self.pilot_cda(px), pt, tt, pl, tl)
        qb = self.flow(self.bleed, pl, tl, self.pb, T0)
        qm = self.flow(self.main_cda(x), pt, tt, self.pb, T0)
        qi = self.inflow(pt, mode.feed)
        moving = mode.main == "move"
        v = y[self.V] if moving else 0.0

        dy = [0.0] * self.size
        dy[0] = qi - qp - qm
        dy[1] = qp - qb
        if self.separate:
            ql = self.link(pl, tl, pc, tc)
            dy[1] -= ql
            dy[2] = ql
        if self.isothermal:
            for i in range(n):
                dy[n + i] = self.cv * T0 * dy[i]
        else:
            hp = cp * qp * (tt if qp >= 0 else tl)
            hb = cp * qb * (tl if qb >= 0 else T0)
            hm = cp * qm * (tt if qm >= 0 else T0)
            dy[n] = cp * qi * T0 - hp - hm - pt * self.At * v
            dy[n + 1] = hp - hb
            if self.separate:
                hl = cp * ql * (tl if ql >= 0 else tc)
                dy[n + 1] -= hl
                dy[n + 2] = hl
            dy[2 * n - 1] -= pc * self.Ap * v
            if self.heat:
                dy[n] += self.hA_tank * (T0 - tt)
                dy[n + 1] += self.hA_line * (T0 - tl)
                wall = self.h_line * (2 * self.Ap + self.cham_rim * (self.Vc + self.Ap * x))
                dy[2 * n - 1] += wall * (T0 - tc)

        if moving:
            dy[self.X] = v
            dy[self.V] = (self.drive(pt, pc, x) - self.c * v - mode.dir * self.Fc) / self.mass
        if self.mech:
            if mode.pilot == "free":
                vp = y[self.PV]
                dy[self.PX] = vp
                dy[self.PV] = (self.pilot_force(pt, pl, px) - self.cpd * vp) / self.mp
        elif mode.pilot == "on":
            dy[self.PX] = (1.0 - px) / self.tau_on
        else:
            dy[self.PX] = -px / self.tau_off
        dy[self.QP], dy[self.QB], dy[self.QM], dy[self.QI] = qp, qb, qm, qi
        return dy

    def record(self, key, t, y):
        ps, _, x = self.gas(y)
        return Event(
            key,
            float(t),
            float(ps[0]) / 1e5,
            float(ps[1]) / 1e5,
            float(ps[-1]) / 1e5,
            float(x) * 1e3,
            float(y[self.V]),
        )

    # ---- discrete transitions -------------------------------------------------------

    def settle(self, mode, y, t, events, reversal=False):
        """Release any contact whose holding condition no longer applies. A reversal
        is a zero-velocity crossing that continues without sticking."""
        ps, _, x = self.gas(y)
        pt, pl, pc = ps[0], ps[1], ps[-1]
        sliding = 1 if self.Fc > 0 else 0
        if mode.main in ("seat", "top", "stuck"):
            f = self.drive(pt, pc, x)
            if mode.main != "top" and f > self.Fc + EPS_F:
                if mode.main == "seat":
                    events.append(self.record("lift", t, y))
                elif not reversal:
                    events.append(self.record("slip", t, y))
                mode.main, mode.dir = "move", sliding
            elif mode.main != "seat" and f < -self.Fc - EPS_F:
                if mode.main == "top":
                    events.append(self.record("leave_top", t, y))
                elif not reversal:
                    events.append(self.record("slip", t, y))
                mode.main, mode.dir = "move", -sliding
        if self.mech:
            if mode.pilot == "seat" and self.pilot_force(pt, pl, 0.0) > EPS_F:
                mode.pilot = "free"
                events.append(self.record("pilot_on", t, y))
            elif mode.pilot == "top" and self.pilot_force(pt, pl, self.xp_max) < -EPS_F:
                mode.pilot = "free"

    def guards(self, mode, start):
        """(key, function, direction, terminal) for the transitions the mode can take."""
        X, V, PX = self.X, self.V, self.PX
        gas, drive, stroke, Fc = self.gas, self.drive, self.stroke, self.Fc
        out = []

        def held(x_at, offset):
            def fn(t, y):
                ps, _, _ = gas(y)
                return drive(ps[0], ps[-1], x_at) - offset

            return fn

        if mode.main == "seat":
            out.append(("lift", held(0.0, Fc + EPS_F), 1, True))
        elif mode.main == "top":
            out.append(("leave_top", held(stroke, -Fc - EPS_F), -1, True))
        elif mode.main == "stuck":

            def slip(sign):
                def fn(t, y):
                    ps, _, x = gas(y)
                    return drive(ps[0], ps[-1], x) - sign * (Fc + EPS_F)

                return fn

            out.append(("slip_up", slip(1), 1, True))
            out.append(("slip_down", slip(-1), -1, True))
        else:
            # At the start of a segment the lift is exactly on a stop. The guard is
            # held on the free side so that round-off cannot trigger it.
            out.append(("seat", lambda t, y: max(y[X], 1e-16) if t == start else y[X], -1, True))
            out.append(
                (
                    "top",
                    lambda t, y: min(y[X] - stroke, -1e-16) if t == start else y[X] - stroke,
                    1,
                    True,
                )
            )
            if mode.dir:
                d = mode.dir
                out.append(
                    (
                        "rest",
                        lambda t, y: d * 1e-16 if t == start else y[V],
                        -d,
                        True,
                    )
                )
            for frac in (0.1, 0.9):
                level = stroke * frac
                for direction, tag in ((1, "up"), (-1, "down")):
                    out.append(
                        (
                            f"x{round(frac * 100)}_{tag}",
                            lambda t, y, level=level: y[X] - level,
                            direction,
                            False,
                        )
                    )

        if self.mech:
            force, top = self.pilot_force, self.xp_max

            def pilot_held(x_at, offset):
                def fn(t, y):
                    ps, _, _ = gas(y)
                    return force(ps[0], ps[1], x_at) - offset

                return fn

            if mode.pilot == "seat":
                out.append(("pilot_on", pilot_held(0.0, EPS_F), 1, True))
            elif mode.pilot == "top":
                out.append(("pilot_leave_top", pilot_held(top, -EPS_F), -1, True))
            else:
                out.append(
                    (
                        "pilot_off",
                        lambda t, y: max(y[PX], 1e-16) if t == start else y[PX],
                        -1,
                        True,
                    )
                )
                out.append(
                    (
                        "pilot_top",
                        lambda t, y: min(y[PX] - top, -1e-16) if t == start else y[PX] - top,
                        1,
                        True,
                    )
                )
        elif mode.pilot == "on":
            out.append(("pilot_off", lambda t, y: gas(y)[0][0] - self.p_reseat, -1, True))
        else:
            out.append(("pilot_on", lambda t, y: gas(y)[0][0] - self.p_set, 1, True))
        return out

    def apply(self, key, mode, y):
        """Reset the state for a terminal transition. Returns False for internal ones
        that the event table does not list."""
        if key == "lift":
            mode.main, mode.dir = "move", 1 if self.Fc > 0 else 0
        elif key == "leave_top":
            mode.main, mode.dir = "move", -1 if self.Fc > 0 else 0
        elif key in ("slip_up", "slip_down"):
            mode.main, mode.dir = "move", 1 if key == "slip_up" else -1
        elif key in ("seat", "top"):
            mode.main, mode.dir = key, 0
            y[self.X], y[self.V] = (0.0 if key == "seat" else self.stroke), 0.0
        elif key == "rest":
            mode.main, mode.dir = "stuck", 0
            y[self.V] = 0.0
        elif key == "pilot_on":
            mode.pilot = "free" if self.mech else "on"
        elif key == "pilot_off":
            mode.pilot = "seat" if self.mech else "off"
            if self.mech:
                y[self.PX] = y[self.PV] = 0.0
        elif key == "pilot_top":
            mode.pilot = "top"
            y[self.PX], y[self.PV] = self.xp_max, 0.0
        elif key == "pilot_leave_top":
            mode.pilot = "free"

    # ---- sampled outputs ------------------------------------------------------------

    def _flow_vec(self, cda, p1, t1, p2, t2):
        up = p1 >= p2
        pu, pd, tu = np.where(up, p1, p2), np.where(up, p2, p1), np.where(up, t1, t2)
        dp = pu - pd
        d = np.maximum(dp, 1.0)
        ratio = np.maximum(1e-12, 1 - d / pu)
        sub = ratio**self.e1 * np.sqrt(self.subfactor * -np.expm1(self.e2 * np.log(ratio))) * dp / d
        choked = pd <= self.rcrit * pu
        q = cda * pu / np.sqrt(tu) * np.where(choked, self.choke, sub)
        return np.where(up, q, -q), choked & (cda > 0)

    def _pipe_vec(self, p1, t1, p2, t2):
        up = p1 >= p2
        pu, pd, tu = np.where(up, p1, p2), np.where(up, p2, p1), np.where(up, t1, t2)
        dp = pu - pd
        d = np.maximum(dp, 1.0)
        low = np.maximum(pu - d, self.pipe_rcrit * pu)
        q = self.pipe_area * np.sqrt(
            (pu * pu - low * low) / (self.R * tu * (self.pipe_res + 2 * np.log(pu / low)))
        )
        q = np.minimum(q, self.pipe_area * pu * self.choke / np.sqrt(tu)) * dp / d
        return np.where(up, q, -q)

    def signals(self, t, Y, m_initial):
        """Engineering-unit curves on the output grid. Mirrors rhs() with arrays."""
        n = self.n
        x = np.clip(Y[self.X], 0.0, self.stroke)
        v = Y[self.V]
        vols = self.volumes(x)
        m = Y[:n]
        if self.isothermal:
            T = [np.full_like(t, self.T0)] * n
            p = [np.maximum(1.0, m[i] * self.R * self.T0 / vols[i]) for i in range(n)]
        else:
            T = [np.maximum(1.0, Y[n + i] / (self.cv * np.maximum(1e-15, m[i]))) for i in range(n)]
            p = [np.maximum(1.0, (self.gamma - 1) * Y[n + i] / vols[i]) for i in range(n)]
        pt, pl, pc = p[0], p[1], p[-1]
        tt, tl, tc = T[0], T[1], T[-1]
        T0, pb = self.T0, self.pb
        px = Y[self.PX]
        if self.mech:
            cda_p = self.p_cd * np.minimum(self.p_perim * np.maximum(px, 0), self.p_bore)
            xp = px
        else:
            cda_p = self.p_cda_max * np.clip(px, 0, 1)
            xp = np.clip(px, 0, 1) * self.xp_max
        cda_m = self.main_cd * np.minimum(self.perim * x, self.bore)
        qp, ch_p = self._flow_vec(cda_p, pt, tt, pl, tl)
        qb, ch_b = self._flow_vec(self.bleed, pl, tl, pb, T0)
        qm, ch_m = self._flow_vec(cda_m, pt, tt, pb, T0)
        if self.pipe:
            ql = self._pipe_vec(pl, tl, pc, tc)
        elif self.separate:
            ql, _ = self._flow_vec(self.link_cda, pl, tl, pc, tc)
        else:
            ql = np.zeros_like(t)
        feed = t < self.feed_time
        if self.const_feed:
            qi = np.where(feed, self.feed_flow, 0.0)
        else:
            qs, _ = self._flow_vec(self.feed_cda, self.feed_p, T0, pt, T0)
            qi = np.where(feed, np.maximum(0.0, qs), 0.0)

        wall = self.At * v
        if self.isothermal:
            dpt = (self.R * T0 * (qi - qp - qm) - pt * wall) / vols[0]
        else:
            heat = self.cp * (
                qi * T0 - qp * np.where(qp >= 0, tt, tl) - qm * np.where(qm >= 0, tt, T0)
            ) + self.hA_tank * (T0 - tt)
            dpt = ((self.gamma - 1) * heat - self.gamma * pt * wall) / vols[0]

        f_chamber = (pc - pb) * self.Ap
        f_tank = (pt - pb) * self.At
        f_spring = self.F0 + self.k * x
        f_flow = self.Kf * cda_m * (pt - pb)
        f_damp = self.c * v
        f_fric = self.Fc * np.sign(v)
        return {
            "pt": pt / 1e5,
            "pl": pl / 1e5,
            "pc": pc / 1e5,
            "x": x * 1e3,
            "v": v,
            "z": cda_p / self.p_cda_max * 100 if self.p_cda_max > 0 else cda_p * 0,
            "xp": xp * 1e3,
            "qin": qi * 1e3,
            "qp": qp * 1e3,
            "qb": qb * 1e3,
            "ql": ql * 1e3,
            "qm": qm * 1e3,
            "tt": tt - 273.15,
            "tl": tl - 273.15,
            "tc": tc - 273.15,
            "f_chamber": f_chamber,
            "f_tank": f_tank,
            "f_spring": f_spring,
            "f_flow": f_flow,
            "f_damp": f_damp,
            "f_fric": f_fric,
            "f_net": f_chamber + f_tank - f_spring - f_flow - f_damp - f_fric,
            "dpt": dpt / 1e5,
            "am": cda_m * 1e6,
            "m_in": Y[self.QI] * 1e3,
            "m_pilot": Y[self.QP] * 1e3,
            "m_bleed": Y[self.QB] * 1e3,
            "m_main": Y[self.QM] * 1e3,
            "dmass": m.sum(axis=0) - m_initial - Y[self.QI] + Y[self.QB] + Y[self.QM],
            "ch_p": ch_p.astype(float),
            "ch_b": ch_b.astype(float),
            "ch_m": ch_m.astype(float),
        }


def solve(settings, cancelled=lambda: False, rtol=1e-7, time_limit=180.0):
    valve = Valve(settings)
    s, n = valve.s, valve.n
    end = s["duration"]
    off = valve.feed_time
    y = valve.initial()
    m_initial = float(y[:n].sum())
    t = 0.0
    events, parts, nodes = [], [], []
    feeding = off > 0 and (not valve.const_feed or valve.feed_flow > 0)
    mode = Mode("seat", 0, "seat" if valve.mech else "off", feeding)
    if not valve.mech and s["initial"] >= s["set_p"]:
        mode.pilot = "on"
        events.append(valve.record("pilot_on", t, y))
    valve.settle(mode, y, t, events)

    atol = np.full(valve.size, 1e-12)
    atol[:n] = 1e-13
    atol[n : 2 * n] = 1e-8
    atol[valve.X] = 1e-11
    atol[valve.V] = 1e-8
    atol[valve.PX] = 1e-11 if valve.mech else 1e-8
    atol[valve.PV] = 1e-8
    started = monotonic()
    calls = [0]
    segments = stalls = 0

    def rhs(ti, yi):
        calls[0] += 1
        if not calls[0] & 255:
            if cancelled():
                raise InterruptedError("Çözüm durduruldu.")
            if monotonic() - started > time_limit:
                raise ValueError(
                    "Çözüm süre sınırına ulaştı. Simülasyon süresini kısaltın "
                    "veya parametreleri kontrol edin."
                )
        return valve.rhs(yi, mode)

    while t < end - 1e-13:
        segments += 1
        if segments > 40000:
            raise ValueError(
                "Çok fazla temas geçişi oluştu (çatırtı). Sönümü artırın veya "
                "daha kısa bir süre seçin."
            )
        stop = min(end, off) if mode.feed and t < off else end
        guards = valve.guards(mode, t)
        fns = []
        for _, fn, direction, terminal in guards:
            fn.direction, fn.terminal = direction, terminal
            fns.append(fn)
        sol = solve_ivp(
            rhs,
            (t, stop),
            y,
            method="LSODA",
            events=fns,
            rtol=rtol,
            atol=atol,
            max_step=s["max_step"] * 1e-3,
            dense_output=True,
        )
        if not sol.success:
            raise ValueError(
                "Sayısal çözüm tamamlanamadı. Adım, hacim ve akış değerlerini kontrol edin."
            )
        tn = float(sol.t[-1])
        stalls = stalls + 1 if tn <= t else 0
        if stalls > 25:
            raise ValueError(
                "Aynı anda tekrarlanan temas algılandı. Başlangıç ve mekanik "
                "parametreleri kontrol edin."
            )
        if tn > t:
            parts.append((t, tn, sol.sol))
            nodes.append(sol.t)
        t, y = tn, sol.y[:, -1].copy()
        rested = None
        for (key, _, _, terminal), ets, eys in zip(guards, sol.t_events, sol.y_events):
            for et, ey in zip(ets, eys):
                if key in ("slip_up", "slip_down"):
                    events.append(valve.record("slip", et, ey))
                elif key == "rest":
                    rested = valve.record("stick", et, ey)
                elif key != "pilot_leave_top":
                    events.append(valve.record(key, et, ey))
                if terminal:
                    valve.apply(key, mode, y)
        if mode.feed and t >= off:
            mode.feed = False
            events.append(valve.record("feed_off", t, y))
        valve.settle(mode, y, t, events, reversal=rested is not None)
        if rested and mode.main == "stuck":
            events.append(rested)

    # Solver nodes and exact event times are kept so that a coarse output interval
    # cannot hide a fast transient.
    count = int(np.ceil(end / (s["sample"] * 1e-3))) + 1
    nodes = np.concatenate(nodes) if nodes else np.empty(0)
    if len(nodes) > 300000:
        nodes = nodes[:: len(nodes) // 300000 + 1]
    ts = np.unique(np.r_[np.linspace(0.0, end, count), nodes, [e.time for e in events]])
    Y = np.empty((valve.size, len(ts)))
    for i, (a, b, dense) in enumerate(parts):
        lo = np.searchsorted(ts, a)
        hi = np.searchsorted(ts, b, side="right" if i == len(parts) - 1 else "left")
        if hi > lo:
            Y[:, lo:hi] = dense(ts[lo:hi])
    if cancelled():
        raise InterruptedError("Çözüm durduruldu.")
    if np.any(Y[: 2 * n] <= 0) or not np.isfinite(Y).all():
        raise ValueError(
            "Fiziksel olmayan gaz durumu oluştu. Girdileri ve çözücü adımını kontrol edin."
        )
    curves = valve.signals(ts, Y, m_initial)
    events.sort(key=lambda e: e.time)
    stats = {
        "rhs": calls[0],
        "segments": segments,
        "points": len(ts),
        "seconds": monotonic() - started,
    }
    return Result(dict(s), ts, curves, events, float(np.max(np.abs(curves["dmass"]))), stats)
