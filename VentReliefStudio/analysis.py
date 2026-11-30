"""Event pairing is scoped to a pilot cycle. Missing observations stay missing."""

import csv
from dataclasses import dataclass

import numpy as np

from model import Event

LABELS = {
    "pilot_on": "Pilot açma eşiği",
    "pilot_off": "Pilot geri oturma eşiği",
    "lift": "Ana popet hareket başlangıcı",
    "top": "Tam stroğa temas",
    "leave_top": "Üst dayanaktan ayrılma",
    "seat": "Ana popet yuvasına oturdu",
    "x10_up": "Strok %10 ↑",
    "x90_up": "Strok %90 ↑",
    "x90_down": "Strok %90 ↓",
    "x10_down": "Strok %10 ↓",
    "feed_off": "Tank beslemesi kesildi",
    "drop": "Tank basıncı düşmeye başladı",
}
METRICS = {
    "fill": (
        "Harekete kadar dolum",
        "ms",
        "Pilot açma komutundan popetin yuvasından ayrılmasına kadar.",
    ),
    "open": (
        "Genel açılma",
        "ms",
        "Pilot açma komutundan maksimum strokun %90’ına kadar.",
    ),
    "close": (
        "Genel kapanma",
        "ms",
        "Pilot kapama komutundan popetin yuvasına oturmasına kadar.",
    ),
    "min_p": (
        "En düşük tank basıncı",
        "bar(a)",
        "Seçili çevrimde gözlenen minimum tank basıncı.",
    ),
    "pressure_rise": (
        "Hazne basınç yükselişi %10–90",
        "ms",
        "Pilotun açık komut aldığı aralıkta ilk değer ile tepe değer arasındaki artışın %10–90 süresi.",
    ),
    "motion_open": (
        "Strok %10 → %90",
        "ms",
        "Maksimum mekanik stroğun iki artan geçişi arası.",
    ),
    "motion_close": (
        "Strok %90 → %10",
        "ms",
        "Aynı kapanma hareketindeki iki azalan geçiş arası.",
    ),
    "actual_open": (
        "Pilot → tam strok",
        "ms",
        "Açma komutundan üst mekanik dayanağa ilk temasa kadar.",
    ),
    "drop_t": (
        "Tank düşüş başlangıcı",
        "s",
        "Simülasyon başlangıcına göre dP/dt’nin ilk kez negatife geçtiği an.",
    ),
    "drop_p": (
        "Düşüş başlangıcında tank",
        "bar(a)",
        "Düşüşün başladığı andaki tank basıncı.",
    ),
    "crack_pc": (
        "İlk harekette hazne",
        "bar(a)",
        "Ana popetin yuvasından ayrıldığı andaki piston haznesi basıncı.",
    ),
    "at_seat": (
        "Ana popet oturduğunda tank",
        "bar(a)",
        "Pilot kapanış komutunu izleyen mekanik oturma anındaki tank basıncı.",
    ),
    "blowdown": (
        "Açma eşiği − oturma basıncı",
        "bar",
        "Pilot açma ayarı eksi mekanik oturma anındaki tank basıncı.",
    ),
    "min_t": (
        "Minimum basınç zamanı",
        "s",
        "Çevrimdeki en küçük tank basıncının ilk gözlendiği an.",
    ),
}


@dataclass
class Cycle:
    start: float
    end: float
    metrics: dict
    events: list
    status: str


def at(result, key, time):
    v = lambda k: float(np.interp(time, result.t, result.curves[k]))
    return Event(key, time, v("pt"), v("pl"), v("pc"), v("x"))


def pressure_rise_time(t, pressure):
    delta = float(np.max(pressure) - pressure[0])
    if delta <= 1e-6:
        return None
    crossings = []
    for frac in (0.1, 0.9):
        target = pressure[0] + frac * delta
        i = int(np.flatnonzero(pressure >= target)[0])
        crossings.append(np.interp(target, pressure[i - 1 : i + 1], t[i - 1 : i + 1]))
    return 1000 * (crossings[1] - crossings[0])


def evaluate(result):
    t, d = result.t, result.curves
    ons = [e.time for e in result.events if e.key == "pilot_on"]
    starts = ons or [0.0]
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
            return next(
                (e for e in data if e.key == key and e.time >= after),
                None,
            )

        def elapsed(a, b):
            return (b.time - a.time) * 1000 if a and b else None

        p, off = first("pilot_on"), first("pilot_off")
        lift, peak = first("lift"), first("top")
        seat = first("seat", off.time) if off else None
        # Only pair stroke crossings from one uninterrupted excursion.
        u90 = first("x90_up", lift.time) if lift else None
        u10 = None
        if u90:
            for e in reversed(events):
                if e.time > u90.time:
                    continue
                if e.key == "x10_up":
                    u10 = e
                    break
                if e.key in ("x10_down", "seat", "lift"):
                    break
        down = []
        if seat:
            for e in reversed(events):
                if e.time > seat.time:
                    continue
                if e.key in ("x10_up", "x90_up", "lift"):
                    break
                down.insert(0, e)
        d90, d10 = first("x90_down", data=down), first("x10_down", data=down)
        l = np.searchsorted(t, start)
        h = np.searchsorted(t, end, side="right" if last else "left")
        imin = l + int(np.argmin(d["pt"][l:h]))
        falling = np.flatnonzero(d["dpt"][l:h] < -1e-6)
        drop = None
        if len(falling):
            ix = l + int(falling[0])
            td = t[ix]
            if ix > l and d["dpt"][ix - 1] >= 0 and td != result.settings["feed_time"]:
                a, b = d["dpt"][ix - 1 : ix + 1]
                td = t[ix - 1] + (td - t[ix - 1]) * a / (a - b)
            drop = at(result, "drop", td)
            events.append(drop)
        rise_time = None
        if p:
            hh = np.searchsorted(t, off.time, side="right") if off else h
            rise_time = pressure_rise_time(t[l:hh], d["pc"][l:hh])
        metrics = {
            "fill": elapsed(p, lift),
            "open": elapsed(p, u90),
            "close": elapsed(off, seat),
            "min_p": d["pt"][imin],
            "pressure_rise": rise_time,
            "motion_open": elapsed(u10, u90),
            "motion_close": elapsed(d90, d10),
            "actual_open": elapsed(p, peak),
            "drop_t": drop.time if drop else None,
            "drop_p": drop.pt if drop else None,
            "crack_pc": lift.pc if lift else None,
            "at_seat": seat.pt if seat else None,
            "blowdown": result.settings["set_p"] - seat.pt if seat else None,
            "min_t": t[imin],
        }
        if not p:
            status = "Pilot açma eşiğine ulaşılmadı"
        elif not lift:
            status = (
                "Ana popet çevrim başında açıktı"
                if d["x"][l] > 1e-6
                else "Pilot açıldı · ana popet kapalı kaldı"
            )
        elif seat:
            status = "Ana popet açıldı ve kapandı"
        elif not u90:
            status = "Ana popet hareket etti · %90 stroğa ulaşılmadı"
        else:
            status = "Ana popet açıldı · oturma gözlenmedi"
        cycles.append(
            Cycle(start, end, metrics, sorted(events, key=lambda e: e.time), status)
        )
    return cycles


COLUMNS = {
    "pt": "tank_bar_a",
    "pl": "pilot_hatti_bar_a",
    "pc": "piston_haznesi_bar_a",
    "x": "ana_strok_mm",
    "z": "pilot_alan_yuzde",
    "qin": "tank_giris_g_s",
    "qp": "pilot_g_s",
    "qb": "surekli_orifis_g_s",
    "qm": "ana_tahliye_g_s",
    "velocity": "piston_m_s",
    "tt": "tank_K",
    "tc": "hazne_K",
    "force": "net_kuvvet_N",
    "dpt": "tank_dPdt_bar_s",
    "dmass": "kutle_bakiye_kg",
}


def write_curves(path, result):
    cols = dict(COLUMNS)
    if result.settings["layout"].startswith("Kısıtlı"):
        cols["ql"] = "hat_hazne_g_s"
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["zaman_s", *cols.values()])
        for row in zip(result.t, *(result.curves[k] for k in cols)):
            w.writerow([format(v, ".12g") for v in row])


def write_events(path, result, cycles):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "cevrim",
                "olay",
                "zaman_s",
                "tank_bar_a",
                "hat_bar_a",
                "hazne_bar_a",
                "strok_mm",
            ]
        )
        # Include pre-cycle initial motion or the end of an early feed pulse.
        for e in result.events:
            if e.time < cycles[0].start:
                w.writerow([0, LABELS[e.key], e.time, e.pt, e.pl, e.pc, e.lift])
        for i, cycle in enumerate(cycles, 1):
            for e in cycle.events:
                w.writerow([i, LABELS[e.key], e.time, e.pt, e.pl, e.pc, e.lift])
