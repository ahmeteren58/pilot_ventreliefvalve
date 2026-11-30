"""Cycle detection and timing, pressure, motion and mass metrics."""

import csv
from dataclasses import dataclass, field

import numpy as np

from .model import Event

LABELS = {
    "pilot_on": "Pilot açtı",
    "pilot_top": "Pilot tam açık",
    "pilot_off": "Pilot kapadı",
    "lift": "Ana popet yuvadan ayrıldı",
    "x10_up": "Strok %10 ↑",
    "x90_up": "Strok %90 ↑",
    "top": "Ana popet tam açık",
    "leave_top": "Ana popet kapanmaya başladı",
    "x90_down": "Strok %90 ↓",
    "x10_down": "Strok %10 ↓",
    "seat": "Ana popet oturdu",
    "stick": "Ana popet durdu (sürtünme)",
    "slip": "Ana popet yeniden hareket etti",
    "feed_off": "Besleme kesildi",
    "drop": "Tank basıncı düşmeye başladı",
}

# key: (label, unit, definition, group)
METRICS = {
    "fill": (
        "Piston dolum süresi",
        "ms",
        "Pilotun açmasından ana popetin yuvadan ayrılmasına kadar. Ana popet pilottan "
        "önce hareket ettiyse tanımsızdır.",
        "Zamanlama",
    ),
    "pc_rise": (
        "Hazne basıncı %10 → %90",
        "ms",
        "Pilot açıkken hazne basıncının ilk değerinden tepe değerine yükselişinin "
        "%10’undan %90’ına geçen süre. Basınç sensörü kaydıyla doğrudan karşılaştırılır.",
        "Zamanlama",
    ),
    "open": (
        "Açılma süresi",
        "ms",
        "Pilotun açmasından azami strokun %90’ına kadar.",
        "Zamanlama",
    ),
    "actual_open": (
        "Pilot → tam strok",
        "ms",
        "Pilotun açmasından üst dayanağa ilk temasa kadar.",
        "Zamanlama",
    ),
    "motion_open": (
        "Strok %10 → %90",
        "ms",
        "Açılma hareketinin kendisi.",
        "Zamanlama",
    ),
    "pilot_dur": (
        "Pilot açık kalma süresi",
        "ms",
        "Pilotun açması ile kapaması arası.",
        "Zamanlama",
    ),
    "vent_delay": (
        "Kapanma gecikmesi",
        "ms",
        "Pilotun kapamasından ana popetin üst dayanaktan ayrılmasına kadar. "
        "Haznenin sabit orifisten boşalma süresi.",
        "Zamanlama",
    ),
    "close": (
        "Kapanma süresi",
        "ms",
        "Pilotun kapamasından ana popetin yuvaya oturmasına kadar.",
        "Zamanlama",
    ),
    "motion_close": (
        "Strok %90 → %10",
        "ms",
        "Kapanma hareketinin kendisi.",
        "Zamanlama",
    ),
    "main_dur": (
        "Ana popet açık kalma süresi",
        "ms",
        "Yuvadan ayrılma ile oturma arası.",
        "Zamanlama",
    ),
    "period": (
        "Çevrim periyodu",
        "s",
        "Ardışık iki çevrim başlangıcı arası.",
        "Zamanlama",
    ),
    "drop_p": (
        "Tank düşüş noktası",
        "bar(a)",
        "Tank basıncının düşmeye başladığı andaki değer.",
        "Basınç",
    ),
    "drop_t": (
        "Tank düşüş zamanı",
        "s",
        "dP/dt’nin çevrimde ilk kez negatife geçtiği an.",
        "Basınç",
    ),
    "peak_p": (
        "Tepe tank basıncı",
        "bar(a)",
        "Çevrimdeki en yüksek tank basıncı.",
        "Basınç",
    ),
    "overshoot": (
        "Açma basıncı aşımı",
        "%",
        "Tepe basıncın açma basıncını aşan kısmı, gösterge açma basıncına oranla.",
        "Basınç",
    ),
    "min_p": (
        "En düşük tank basıncı",
        "bar(a)",
        "Çevrimdeki en düşük tank basıncı.",
        "Basınç",
    ),
    "min_t": ("En düşük basınç zamanı", "s", "", "Basınç"),
    "p_lift": (
        "Ana popet açarken tank",
        "bar(a)",
        "Ana popetin yuvadan ayrıldığı andaki tank basıncı.",
        "Basınç",
    ),
    "crack_pc": (
        "Ana popet açarken hazne",
        "bar(a)",
        "Ana popetin yuvadan ayrıldığı andaki piston haznesi basıncı.",
        "Basınç",
    ),
    "pc_max": ("Tepe hazne basıncı", "bar(a)", "", "Basınç"),
    "at_seat": (
        "Ana popet otururken tank",
        "bar(a)",
        "Ana popetin yuvaya oturduğu andaki tank basıncı.",
        "Basınç",
    ),
    "blowdown": (
        "Blowdown",
        "%",
        "Açma basıncı ile oturma anındaki tank basıncının farkı, gösterge açma basıncına oranla.",
        "Basınç",
    ),
    "x_max": ("En büyük strok", "mm", "", "Hareket"),
    "v_open": ("En yüksek açılma hızı", "m/s", "", "Hareket"),
    "v_top": (
        "Üst dayanağa çarpma hızı",
        "m/s",
        "",
        "Hareket",
    ),
    "v_seat": (
        "Yuvaya oturma hızı",
        "m/s",
        "Yuva yüzeyi aşınması ve tekrarlanabilirlik için izlenir.",
        "Hareket",
    ),
    "seats": (
        "Oturma sayısı",
        "",
        "Birden büyükse ana popet çevrim içinde çatırdıyor.",
        "Hareket",
    ),
    "qm_max": ("Tepe ana tahliye debisi", "g/s", "", "Debi ve kütle"),
    "qp_max": ("Tepe pilot debisi", "g/s", "", "Debi ve kütle"),
    "m_main": (
        "Ana yoldan tahliye",
        "g",
        "Çevrimde ana popetten atmosfere çıkan gaz.",
        "Debi ve kütle",
    ),
    "m_bleed": (
        "Orifisten tahliye",
        "g",
        "Çevrimde sabit orifisten atmosfere çıkan gaz.",
        "Debi ve kütle",
    ),
}
CARDS = ("fill", "open", "close", "drop_p", "min_p", "m_main")


def fmt(key, value):
    if value is None:
        return "—"
    unit = METRICS[key][1]
    if unit == "":
        return f"{value:.0f}"
    digits = {"s": 4, "bar(a)": 3, "m/s": 3, "mm": 3, "%": 1, "g": 3}.get(unit, 2)
    return f"{value:.{digits}f}"


@dataclass
class Cycle:
    start: float
    end: float
    metrics: dict
    events: list
    status: str
    # Where a metric lives on the time axis: (start, end) for durations, a single
    # time for pressures. Lets the interface point at what a number measures.
    spans: dict = field(default_factory=dict)
    points: dict = field(default_factory=dict)
    warn: bool = False


def at(result, key, time):
    v = lambda k: float(np.interp(time, result.t, result.curves[k]))
    return Event(key, time, v("pt"), v("pl"), v("pc"), v("x"), v("v"))


def rise_span(t, y, lo, hi):
    """Times at which y first passes 10 % and 90 % of its rise from y[lo] to its
    peak in [lo, hi). None without a rise."""
    seg = y[lo:hi]
    if len(seg) < 2:
        return None
    delta = float(seg.max() - seg[0])
    if delta <= 1e-6:
        return None
    out = []
    for frac in (0.1, 0.9):
        level = seg[0] + frac * delta
        i = lo + int(np.argmax(seg >= level))
        u = (level - y[i - 1]) / (y[i] - y[i - 1])
        out.append(float(t[i - 1] + u * (t[i] - t[i - 1])))
    return tuple(out)


def cycle_starts(events):
    """A cycle starts when the pilot opens while the main poppet rests on its seat
    after a completed pilot closure."""
    starts, closed, seated = [], True, True
    for e in events:
        if e.key == "lift":
            seated = False
        elif e.key == "seat":
            seated = True
        elif e.key == "pilot_off":
            closed = True
        elif e.key == "pilot_on":
            if closed and seated:
                starts.append(e.time)
            closed = False
    return starts


def evaluate(result):
    t, d, s = result.t, result.curves, result.settings
    starts = cycle_starts(result.events) or [0.0]
    span = s["set_p"] - s["ambient"]
    cycles = []
    for i, start in enumerate(starts):
        last = i + 1 == len(starts)
        end = t[-1] if last else starts[i + 1]
        events = [
            e
            for e in result.events
            if start <= e.time and (e.time <= end if last else e.time < end)
        ]

        def first(key, after=start, data=events):
            return next((e for e in data if e.key == key and e.time >= after), None)

        def final(key, before=end, data=events):
            return next((e for e in reversed(data) if e.key == key and e.time <= before), None)

        def ms(a, b):
            return (b.time - a.time) * 1000 if a and b and b.time >= a.time else None

        p, lift = first("pilot_on"), first("lift")
        # Tank pressure on the unbalanced area can lift the main poppet with the pilot
        # still shut. Times counted from the pilot opening then have no meaning.
        early = bool(lift and (not p or lift.time < p.time))
        pilot = None if early else p
        seat = final("seat") if lift else None
        if seat and any(e.key == "lift" and e.time > seat.time for e in events):
            seat = None
        if seat:
            off = final("pilot_off", seat.time)
        else:
            off = first("pilot_off", p.time) if p else None
        top = first("top", lift.time) if lift else None
        u90 = first("x90_up", lift.time) if lift else None
        u10 = final("x10_up", u90.time) if u90 else None
        leave = d90 = d10 = None
        if seat:
            leave = final("leave_top", seat.time)
            d10 = final("x10_down", seat.time)
            d90 = final("x90_down", d10.time) if d10 else None
            if d90 and any(
                e.key in ("x10_up", "x90_up") and d90.time < e.time < seat.time for e in events
            ):
                d90 = d10 = None

        lo = np.searchsorted(t, start)
        hi = np.searchsorted(t, end, side="right" if last else "left")
        hi = max(hi, lo + 1)
        sl = slice(lo, hi)
        imin = lo + int(np.argmin(d["pt"][sl]))
        imax = lo + int(np.argmax(d["pt"][sl]))
        falling = np.flatnonzero(d["dpt"][sl] < -1e-6)
        drop = None
        if len(falling):
            ix = lo + int(falling[0])
            td = t[ix]
            if ix > lo and d["dpt"][ix - 1] >= 0 and td != s["feed_time"]:
                a, b = d["dpt"][ix - 1 : ix + 1]
                td = t[ix - 1] + (td - t[ix - 1]) * a / (a - b)
            drop = at(result, "drop", float(td))
            events.append(drop)
        rise = None
        if p:
            shut = first("pilot_off", p.time)
            rise = rise_span(
                t,
                d["pc"],
                int(np.searchsorted(t, p.time)),
                int(np.searchsorted(t, shut.time, side="right")) if shut else hi,
            )
        seats = [e for e in events if e.key == "seat"]
        tops = [e for e in events if e.key == "top"]
        moved = bool(lift) or d["x"][lo] > 1e-9
        metrics = {
            "fill": ms(pilot, lift),
            "pc_rise": (rise[1] - rise[0]) * 1000 if rise else None,
            "open": ms(pilot, u90),
            "actual_open": ms(pilot, top),
            "motion_open": ms(u10, u90),
            "pilot_dur": ms(p, off),
            "vent_delay": ms(off, leave),
            "close": ms(off, seat),
            "motion_close": ms(d90, d10),
            "main_dur": ms(lift, seat),
            "period": None if last else end - start,
            "drop_p": drop.pt if drop else None,
            "drop_t": drop.time if drop else None,
            "peak_p": float(d["pt"][imax]),
            "overshoot": max(0.0, (float(d["pt"][imax]) - s["set_p"]) / span * 100) if p else None,
            "min_p": float(d["pt"][imin]),
            "min_t": float(t[imin]),
            "p_lift": lift.pt if lift else None,
            "crack_pc": lift.pc if lift else None,
            "pc_max": float(np.max(d["pc"][sl])),
            "at_seat": seat.pt if seat else None,
            "blowdown": (s["set_p"] - seat.pt) / span * 100 if seat else None,
            "x_max": float(np.max(d["x"][sl])),
            "v_open": float(np.max(d["v"][sl])) if moved else None,
            "v_top": max(e.speed for e in tops) if tops else None,
            "v_seat": max(-e.speed for e in seats) if seats else None,
            "seats": len(seats) if moved else None,
            "qm_max": float(np.max(d["qm"][sl])),
            "qp_max": float(np.max(d["qp"][sl])),
            "m_main": float(d["m_main"][hi - 1] - d["m_main"][lo]),
            "m_bleed": float(d["m_bleed"][hi - 1] - d["m_bleed"][lo]),
        }
        if early:
            status = "Ana popet pilottan önce açtı · tank basıncı etkin alanı"
        elif not p:
            status = "Pilot açma basıncına ulaşılmadı"
        elif not lift:
            status = (
                "Ana popet çevrim başında açıktı"
                if d["x"][lo] > 1e-6
                else "Yalnız pilot tahliyesi · ana popet kapalı kaldı"
            )
        elif seat:
            status = "Ana popet açtı ve kapadı"
            if len(seats) > 1:
                status += f" · {len(seats)} oturma (çatırtı)"
        elif not u90:
            status = "Ana popet kısmen açtı · strokun %90’ına ulaşmadı"
        else:
            status = "Ana popet açtı · oturma gözlenmedi"
        pairs = {
            "fill": (pilot, lift),
            "open": (pilot, u90),
            "actual_open": (pilot, top),
            "motion_open": (u10, u90),
            "pilot_dur": (p, off),
            "vent_delay": (off, leave),
            "close": (off, seat),
            "motion_close": (d90, d10),
            "main_dur": (lift, seat),
            "m_main": (lift, seat),
        }
        spans = {
            k: (a.time, b.time)
            for k, (a, b) in pairs.items()
            if a and b and metrics[k] is not None and b.time > a.time
        }
        if rise:
            spans["pc_rise"] = rise
        points = {"peak_p": float(t[imax]), "min_p": float(t[imin])}
        if drop:
            points["drop_p"] = drop.time
        if lift:
            points["p_lift"] = points["crack_pc"] = lift.time
        if seat:
            points["at_seat"] = points["blowdown"] = seat.time
        cycles.append(
            Cycle(
                start,
                end,
                metrics,
                sorted(events, key=lambda e: e.time),
                status,
                spans,
                points,
                early or not lift,
            )
        )
    return cycles


def overview(result, cycles):
    """Run-level facts for the status bar and the report."""
    has_pilot = any(e.key == "pilot_on" for e in result.events)
    periods = [c.metrics["period"] for c in cycles if c.metrics["period"]]
    pilot_events = sum(e.key == "pilot_on" for e in result.events)
    duration = result.t[-1]
    return {
        "cycles": len(cycles) if has_pilot else 0,
        "frequency": 1 / float(np.mean(periods)) if periods else None,
        "pilot_rate": pilot_events / duration if duration > 0 else 0.0,
        "main_opened": any(e.key == "lift" for e in result.events),
        "mass_error": result.mass_error,
    }


COLUMNS = {
    "pt": "tank_bar_a",
    "pl": "pilot_hatti_bar_a",
    "pc": "piston_haznesi_bar_a",
    "x": "ana_strok_mm",
    "v": "ana_hiz_m_s",
    "z": "pilot_acikligi_yuzde",
    "xp": "pilot_kalkis_mm",
    "qin": "tank_giris_g_s",
    "qp": "pilot_g_s",
    "qb": "sabit_orifis_g_s",
    "ql": "hat_hazne_g_s",
    "qm": "ana_tahliye_g_s",
    "tt": "tank_C",
    "tl": "hat_C",
    "tc": "hazne_C",
    "f_chamber": "hazne_kuvveti_N",
    "f_tank": "tank_kuvveti_N",
    "f_spring": "yay_kuvveti_N",
    "f_flow": "akis_kuvveti_N",
    "f_damp": "sonum_kuvveti_N",
    "f_fric": "surtunme_kuvveti_N",
    "f_net": "net_kuvvet_N",
    "am": "ana_etkin_alan_mm2",
    "dpt": "tank_dPdt_bar_s",
    "m_in": "giren_kutle_g",
    "m_pilot": "pilottan_gecen_kutle_g",
    "m_bleed": "orifisten_cikan_kutle_g",
    "m_main": "ana_yoldan_cikan_kutle_g",
    "dmass": "kutle_bakiyesi_kg",
}


def write_curves(path, result):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["zaman_s", *COLUMNS.values()])
        for row in zip(result.t, *(result.curves[k] for k in COLUMNS)):
            w.writerow([format(v, ".10g") for v in row])


def write_events(path, result, cycles):
    head = [
        "cevrim",
        "olay",
        "zaman_s",
        "tank_bar_a",
        "hat_bar_a",
        "hazne_bar_a",
        "strok_mm",
        "hiz_m_s",
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        row = lambda i, e: [i, LABELS[e.key], e.time, e.pt, e.pl, e.pc, e.lift, e.speed]
        # Motion or a feed cut-off before the first pilot opening belongs to no cycle.
        for e in result.events:
            if e.time < cycles[0].start:
                w.writerow(row(0, e))
        for i, cycle in enumerate(cycles, 1):
            for e in cycle.events:
                w.writerow(row(i, e))


def write_metrics(path, cycles):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["olcut", "birim", *(f"cevrim_{i + 1}" for i in range(len(cycles)))])
        for key, (label, unit, _, _) in METRICS.items():
            w.writerow(
                [label, unit]
                + ["" if c.metrics[key] is None else format(c.metrics[key], ".8g") for c in cycles]
            )
