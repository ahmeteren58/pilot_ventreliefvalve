"""Batch runs: one-parameter sweeps and one-at-a-time sensitivity."""

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from .analysis import evaluate
from .model import solve
from .params import FIELDS, GROUPS, Field, validate, visible

TRACES = ("pt", "pc", "x", "qm")
# Solver settings do not belong to the valve and are left out of the sensitivity.
EXCLUDED = {"duration", "max_step", "sample"}


def run_case(settings):
    """Solve one case in a worker process. Returns only what the study views need."""
    try:
        result = solve(settings, time_limit=90.0)
        cycle = evaluate(result)[0]
    except (ValueError, ArithmeticError) as exc:
        return {"ok": False, "error": str(exc)}
    step = max(1, len(result.t) // 1500)
    seats = [e.time for e in cycle.events if e.key == "seat"]
    return {
        "ok": True,
        "metrics": cycle.metrics,
        "status": cycle.status,
        "span": (cycle.start, seats[-1] if seats else cycle.end),
        "t": result.t[::step],
        "curves": {k: result.curves[k][::step] for k in TRACES},
    }


def run_many(cases, cancelled=lambda: False, progress=lambda done, total: None):
    """Run cases in parallel and return results in input order."""
    out = [None] * len(cases)
    workers = max(1, min(len(cases), (os.cpu_count() or 2) - 1))
    try:
        # Spawned workers: forking a process that runs Qt threads can deadlock.
        pool = ProcessPoolExecutor(
            max_workers=workers, mp_context=multiprocessing.get_context("spawn")
        )
    except (OSError, ValueError):
        pool = None
    if pool is None or workers == 1:
        for i, case in enumerate(cases):
            if cancelled():
                raise InterruptedError("Çalışma durduruldu.")
            out[i] = run_case(case)
            progress(i + 1, len(cases))
        return out
    with pool:
        futures = {pool.submit(run_case, case): i for i, case in enumerate(cases)}
        done = 0
        try:
            for future in as_completed(futures):
                if cancelled():
                    raise InterruptedError("Çalışma durduruldu.")
                out[futures[future]] = future.result()
                done += 1
                progress(done, len(cases))
        finally:
            for future in futures:
                future.cancel()
    return out


def sweep_values(key, low, high, count):
    f = FIELDS[key]
    low, high = max(f.low, min(low, high)), min(f.high, max(low, high))
    return [float(v) for v in np.linspace(low, high, count)]


def sweep_cases(settings, key, values):
    cases = []
    for v in values:
        case = dict(settings)
        case[key] = v
        # A swept threshold keeps the other one on its side of the hysteresis band.
        if key == "set_p" and case["reseat_p"] >= v:
            case["reseat_p"] = max(FIELDS["reseat_p"].low, v - 1e-3)
        if key == "reseat_p" and case["set_p"] <= v:
            case["set_p"] = v + 1e-3
        validate(case)
        cases.append(case)
    return cases


def sensitivity_keys(settings):
    return [
        item.key
        for group in GROUPS.values()
        for item in group
        if isinstance(item, Field)
        and item.key not in EXCLUDED
        and visible(item.key, settings)
        and settings[item.key] != 0
    ]


def sensitivity_cases(settings, delta):
    """Two cases per parameter, at −delta and +delta of its value."""
    keys, cases = [], []
    for key in sensitivity_keys(settings):
        f = FIELDS[key]
        pair = []
        for sign in (-1, 1):
            case = dict(settings)
            case[key] = min(f.high, max(f.low, settings[key] * (1 + sign * delta)))
            try:
                validate(case)
            except ValueError:
                break
            pair.append(case)
        if len(pair) == 2:
            keys.append(key)
            cases.extend(pair)
    return keys, cases


def sensitivity_table(keys, results, base, metric):
    """Relative change of a metric for each parameter, largest effect first."""
    ref = base.get(metric)
    rows = []
    for i, key in enumerate(keys):
        low, high = results[2 * i], results[2 * i + 1]
        change = []
        for r in (low, high):
            v = r["metrics"].get(metric) if r and r["ok"] else None
            if v is None or ref is None or ref == 0:
                change.append(None)
            else:
                change.append((v - ref) / abs(ref) * 100)
        rows.append((key, change[0], change[1]))
    size = lambda row: (
        max(abs(c) for c in row[1:] if c is not None)
        if any(c is not None for c in row[1:])
        else -1.0
    )
    return sorted(rows, key=size, reverse=True)
