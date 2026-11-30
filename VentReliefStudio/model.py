"""Lumped-parameter gas circuit with a pressure-loaded opening piston."""

from dataclasses import dataclass
from math import expm1, log, pi, sqrt
from time import monotonic

import numpy as np
from scipy.integrate import solve_ivp

from parameters import GASES, validate


@dataclass
class Event:
    key: str
    time: float
    pt: float
    pl: float
    pc: float
    lift: float


@dataclass
class Result:
    settings: dict
    t: np.ndarray
    curves: dict
    events: list
    mass_error: float


class Circuit:
    def __init__(self, settings):
        validate(settings)
        self.s = dict(settings)
        s = self.s
        self.R, self.gamma = GASES[s["gas"]]
        self.cv = self.R / (self.gamma - 1)
        self.cp = self.gamma * self.cv
        self.temp = s["temp"] + 273.15
        self.pb = s["ambient"] * 1e5
        self.separate = s["layout"].startswith("Kısıtlı")
        self.isothermal = s["thermal"] == "İzotermal"
        self.n = 3 if self.separate else 2
        self.tail = 2 * self.n
        self.Vt = s["volume"] * 1e-3
        self.Vl = s["line_vol"] * 1e-6
        self.Vc = s["chamber_vol"] * 1e-6
        self.Ap = s["area"] * 1e-6
        self.At = s["imbalance"] * 1e-6
        self.stroke = s["stroke"] * 1e-3
        if min(self.Vt, self.Vt + self.At * self.stroke) <= 0:
            raise ValueError("Tank etkin alanı ve strok, pozitif gaz hacmi bırakmalı.")
        self.mass = s["mass"] * 1e-3
        self.k = s["spring"] * 1000
        self.port = pi / 4 * (s["pilot_d"] * 1e-3) ** 2 * s["pilot_cd"]
        self.bleed = pi / 4 * (s["bleed_d"] * 1e-3) ** 2 * s["bleed_cd"]
        self.link = s["link_area"] * 1e-6
        self.seat = s["seat_d"] * 1e-3
        self.rcrit = (2 / (self.gamma + 1)) ** (self.gamma / (self.gamma - 1))
        self.choke = sqrt(self.gamma / self.R) * (2 / (self.gamma + 1)) ** (
            (self.gamma + 1) / (2 * (self.gamma - 1))
        )
        self.subfactor = 2 * self.gamma / (self.R * (self.gamma - 1))

    def volumes(self, x):
        vt = self.Vt + self.At * x
        vc = self.Vc + self.Ap * x
        return [vt, self.Vl, vc] if self.separate else [vt, self.Vl + vc]

    def initial(self):
        pressures = [self.s["initial"] * 1e5] + [self.pb] * (self.n - 1)
        m = np.asarray(pressures) * self.volumes(0.0) / (self.R * self.temp)
        # Tail states: lift, velocity, pilot fractional area, net mass to atmosphere.
        return np.r_[m, m * self.cv * self.temp, 0.0, 0.0, 0.0, 0.0]

    def gas_state(self, y):
        n = self.n
        x = min(max(y[self.tail], 0.0), self.stroke)
        vols = self.volumes(x)
        m = y[:n]
        temps = (
            [self.temp] * n
            if self.isothermal
            else [max(1.0, y[n + i] / (self.cv * max(1e-15, m[i]))) for i in range(n)]
        )
        ps = [max(1.0, m[i] * self.R * temps[i] / vols[i]) for i in range(n)]
        return ps, temps, x, vols

    def flow(self, cda, p1, t1, p2, t2):
        """Signed kg/s. Smooth the square-root law below a 1 Pa pressure difference."""
        if cda <= 0 or p1 == p2:
            return 0.0
        if p1 < p2:
            return -self.flow(cda, p2, t2, p1, t1)
        dp = p1 - p2
        if p2 / p1 <= self.rcrit:
            return cda * p1 * self.choke / sqrt(t1)
        d = max(1.0, dp)
        ratio = max(1e-12, 1 - d / p1)
        z = log(ratio)
        # expm1 retains precision near pressure equality.
        flux = ratio ** (1 / self.gamma) * sqrt(
            self.subfactor * -expm1((self.gamma - 1) / self.gamma * z)
        )
        return cda * p1 / sqrt(t1) * flux * dp / d

    def paths(self, ps, ts, x, pilot):
        pt, pl, pc = ps[0], ps[1], ps[-1]
        tt, tl, tc = ts[0], ts[1], ts[-1]
        ap = min(1.0, max(0.0, pilot)) * self.port
        curtain = min(pi * self.seat * x, pi * self.seat**2 / 4)
        return (
            self.flow(ap, pt, tt, pl, tl),
            self.flow(self.bleed, pl, tl, self.pb, self.temp),
            self.flow(self.link, pl, tl, pc, tc) if self.separate else 0.0,
            self.flow(self.s["main_cd"] * curtain, pt, tt, self.pb, self.temp),
        )

    def force(self, ps, x, v):
        return (
            (ps[-1] - self.pb) * self.Ap
            + (ps[0] - self.pb) * self.At
            - self.s["preload"]
            - self.k * x
            - self.s["damping"] * v
        )

    def rhs(self, y, pilot_on, contact, source):
        j = self.tail
        ps, ts, x, _ = self.gas_state(y)
        qpilot, qb, qlink, qm = self.paths(ps, ts, x, y[j + 2])
        v = y[j + 1] if contact == "free" else 0.0
        dm = [source - qpilot - qm, qpilot - qb]
        if self.separate:
            dm[1] -= qlink
            dm.append(qlink)
        if self.isothermal:
            du = [self.cv * self.temp * q for q in dm]
        else:

            def enthalpy(q, left, right):
                return self.cp * q * (left if q >= 0 else right)

            hp = enthalpy(qpilot, ts[0], ts[1])
            hb = enthalpy(qb, ts[1], self.temp)
            hm = enthalpy(qm, ts[0], self.temp)
            du = [self.cp * source * self.temp - hp - hm - ps[0] * self.At * v, hp - hb]
            if self.separate:
                hlink = enthalpy(qlink, ts[1], ts[-1])
                du[1] -= hlink
                du.append(hlink)
            du[-1] -= ps[-1] * self.Ap * v
        dv = self.force(ps, x, v) / self.mass if contact == "free" else 0.0
        tau = self.s["tau_on" if pilot_on else "tau_off"] * 1e-3
        dpilot = (float(pilot_on) - y[j + 2]) / tau
        return dm + du + [v, dv, dpilot, qm + qb]

    def record(self, key, t, y):
        ps, _, x, _ = self.gas_state(y)
        return Event(key, float(t), ps[0] / 1e5, ps[1] / 1e5, ps[-1] / 1e5, x * 1000)


def event_fn(fn, direction, terminal=True):
    fn.direction = direction
    fn.terminal = terminal
    return fn


def solve(settings, cancelled=lambda: False, rtol=3e-7):
    c = Circuit(settings)
    s, j = c.s, c.tail
    end = s["duration"]
    off = s["feed_time"]
    flow_in = s["supply"] * 1e-3
    y = c.initial()
    m_initial = sum(y[: c.n])
    t = 0.0
    pilot = s["initial"] >= s["set_p"]
    contact = "seat"
    events, parts, times = [], [], []
    if pilot:
        events.append(c.record("pilot_on", t, y))
    if c.force(c.gas_state(y)[0], 0, 0) > 0:
        contact = "free"
        events.append(c.record("lift", t, y))
    steps = 0
    start_clock = monotonic()
    while t < end - 1e-13:
        steps += 1
        if steps > 8000:
            raise ValueError(
                "Çok fazla temas veya pilot geçişi oluştu. Daha kısa bir süre seçin."
            )
        stop = min(end, off) if t < off else end
        source = flow_in if t < off else 0.0

        def rhs(ti, yi, pilot=pilot, contact=contact, source=source):
            if cancelled():
                raise InterruptedError("Çözüm durduruldu.")
            if monotonic() - start_clock > 120:
                raise ValueError(
                    "Çözüm süre sınırına ulaştı. Simülasyon süresini veya adım ayarlarını değiştirin."
                )
            return c.rhs(yi, pilot, contact, source)

        lim = s["reseat_p" if pilot else "set_p"] * 1e5
        specs = [
            (
                "pilot_off" if pilot else "pilot_on",
                event_fn(
                    lambda ti, yi, lim=lim: c.gas_state(yi)[0][0] - lim,
                    -1 if pilot else 1,
                ),
            )
        ]
        if contact != "free":
            at_seat = contact == "seat"
            sign = 1 if at_seat else -1
            specs.append(
                (
                    "lift" if at_seat else "leave_top",
                    event_fn(
                        lambda ti, yi, sign=sign: (
                            c.force(c.gas_state(yi)[0], yi[j], 0.0) - sign * 1e-8
                        ),
                        sign,
                    ),
                )
            )
        else:
            specs.extend(
                [
                    (
                        "seat",
                        event_fn(
                            lambda ti, yi, start=t: (
                                max(yi[j], 1e-16) if ti == start else yi[j]
                            ),
                            -1,
                        ),
                    ),
                    (
                        "top",
                        event_fn(
                            lambda ti, yi, start=t: (
                                min(yi[j] - c.stroke, -1e-16)
                                if ti == start
                                else yi[j] - c.stroke
                            ),
                            1,
                        ),
                    ),
                ]
            )
            for frac in (0.1, 0.9):
                for direction in (1, -1):
                    key = f"x{round(frac * 100)}_{'up' if direction == 1 else 'down'}"
                    specs.append(
                        (
                            key,
                            event_fn(
                                lambda ti, yi, f=frac: yi[j] - c.stroke * f,
                                direction,
                                False,
                            ),
                        )
                    )
        result = solve_ivp(
            rhs,
            (t, stop),
            y,
            method="LSODA",
            events=[f for _, f in specs],
            rtol=rtol,
            atol=[1e-13] * c.n + [1e-8] * c.n + [1e-11, 1e-8, 1e-8, 1e-12],
            max_step=s["max_step"] * 1e-3,
            dense_output=True,
        )
        if not result.success:
            raise ValueError(
                "Sayısal çözüm tamamlanamadı. Adım, hacim ve akış değerlerini kontrol edin."
            )
        terminal = None
        for (key, f), ets, eys in zip(specs, result.t_events, result.y_events):
            for et, ey in zip(ets, eys):
                events.append(c.record(key, et, ey))
                if f.terminal:
                    terminal = key
        tn = float(result.t[-1])
        if tn <= t:
            raise ValueError(
                "Aynı anda tekrarlanan temas algılandı. Başlangıç ve mekanik parametreleri kontrol edin."
            )
        parts.append((t, tn, result.sol))
        times.extend(result.t)
        t, y = tn, result.y[:, -1].copy()
        if terminal in ("pilot_on", "pilot_off"):
            pilot = terminal == "pilot_on"
        elif terminal in ("lift", "leave_top"):
            contact = "free"
        elif terminal in ("seat", "top"):
            contact = terminal
            y[j], y[j + 1] = (0.0 if contact == "seat" else c.stroke), 0.0
            # If net force already points inward at impact, release immediately.
            f = c.force(c.gas_state(y)[0], y[j], 0.0)
            if (contact == "seat" and f > 1e-8) or (contact == "top" and f < -1e-8):
                events.append(
                    c.record("lift" if contact == "seat" else "leave_top", t, y)
                )
                contact = "free"
        if t == off and source > 0:
            events.append(c.record("feed_off", t, y))
    # Preserve solver nodes and exact events, even when the selected output interval is coarse.
    count = int(np.ceil(end / (s["sample"] * 1e-3))) + 1
    ts = np.unique(np.r_[np.linspace(0.0, end, count), times, [e.time for e in events]])
    curves = {
        k: np.empty(len(ts))
        for k in (
            "pt",
            "pl",
            "pc",
            "x",
            "z",
            "qin",
            "qp",
            "qb",
            "qm",
            "ql",
            "velocity",
            "tt",
            "tc",
            "force",
            "dmass",
            "dpt",
        )
    }
    for i, (a, b, dense) in enumerate(parts):
        l = np.searchsorted(ts, a)
        h = np.searchsorted(ts, b, side="right" if i == len(parts) - 1 else "left")
        if h <= l:
            continue
        block = dense(ts[l:h])
        if cancelled():
            raise InterruptedError("Çözüm durduruldu.")
        if np.any(block[: 2 * c.n] <= 0) or not np.isfinite(block).all():
            raise ValueError(
                "Fiziksel olmayan gaz durumu oluştu. Girdileri ve çözücü adımını kontrol edin."
            )
        for ix, yi in enumerate(block.T, l):
            ps, temps, x, vols = c.gas_state(yi)
            qp, qb, ql, qm = c.paths(ps, temps, x, yi[j + 2])
            net_mass = (
                sum(yi[: c.n]) - m_initial - flow_in * min(ts[ix], off) + yi[j + 3]
            )
            incoming = flow_in if ts[ix] < off else 0.0
            wall_rate = c.At * yi[j + 1]
            if c.isothermal:
                dpdt = (c.R * c.temp * (incoming - qp - qm) - ps[0] * wall_rate) / vols[
                    0
                ]
            else:
                heat = c.cp * (
                    incoming * c.temp
                    - qp * (temps[0] if qp >= 0 else temps[1])
                    - qm * (temps[0] if qm >= 0 else c.temp)
                )
                dpdt = ((c.gamma - 1) * heat - c.gamma * ps[0] * wall_rate) / vols[0]
            for k, val in zip(
                curves,
                (
                    ps[0] / 1e5,
                    ps[1] / 1e5,
                    ps[-1] / 1e5,
                    x * 1000,
                    np.clip(yi[j + 2], 0, 1) * 100,
                    flow_in * 1000 if ts[ix] < off else 0.0,
                    qp * 1000,
                    qb * 1000,
                    qm * 1000,
                    ql * 1000,
                    yi[j + 1],
                    temps[0],
                    temps[-1],
                    c.force(ps, x, yi[j + 1]),
                    net_mass,
                    dpdt / 1e5,
                ),
            ):
                curves[k][ix] = val
    events.sort(key=lambda e: e.time)
    return Result(dict(s), ts, curves, events, float(np.max(np.abs(curves["dmass"]))))
