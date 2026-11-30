"""Regression checks for the permanent bleed path, timing events and pressure balance."""

import unittest

import numpy as np

from analysis import evaluate
from model import Circuit, solve
from parameters import DEFAULTS


class ValveChecks(unittest.TestCase):
    def test_force_threshold_and_timing(self):
        r = solve(DEFAULTS)
        m = evaluate(r)[0].metrics
        p_lift = DEFAULTS["ambient"] + 10 * DEFAULTS["preload"] / DEFAULTS["area"]
        self.assertAlmostEqual(m["crack_pc"], p_lift, places=6)
        self.assertGreater(m["fill"], 0)
        self.assertGreater(m["open"], m["fill"])
        self.assertGreater(m["actual_open"], m["open"])
        self.assertGreater(m["close"], m["motion_close"])
        self.assertGreater(m["at_seat"], m["min_p"])
        self.assertLess(r.mass_error, 1e-9)
        np.testing.assert_array_equal(r.curves["pl"], r.curves["pc"])

    def test_two_vent_regimes(self):
        r = solve(DEFAULTS | {"bleed_d": 4})
        c = evaluate(r)[0]
        self.assertTrue(any(e.key == "pilot_on" for e in r.events))
        self.assertEqual(np.max(r.curves["x"]), 0)
        self.assertGreater(np.max(r.curves["qb"]), 0)
        self.assertIsNone(c.metrics["open"])
        self.assertIsNone(c.metrics["close"])
        self.assertAlmostEqual(c.metrics["drop_t"], DEFAULTS["feed_time"])

    def test_isothermal_fill_before_switch(self):
        s = DEFAULTS | {"thermal": "İzotermal", "duration": 0.15}
        r = solve(s)
        c = Circuit(s)
        expected = s["initial"] + r.t * c.R * c.temp * s["supply"] * 1e-3 / (c.Vt * 1e5)
        np.testing.assert_allclose(r.curves["pt"], expected, atol=1e-8)
        self.assertEqual(r.events, [])

    def test_initial_equilibrium(self):
        r = solve(DEFAULTS | {"supply": 0})
        np.testing.assert_allclose(
            r.curves["pt"], DEFAULTS["initial"], rtol=0, atol=1e-10
        )
        self.assertIsNone(evaluate(r)[0].metrics["drop_t"])

    def test_separate_chamber_and_partial_cycle(self):
        r = solve(
            DEFAULTS
            | {
                "layout": "Kısıtlı geçişle ayrı hazne",
                "link_area": 0.6,
                "duration": 0.48,
            }
        )
        self.assertGreater(np.max(r.curves["pl"] - r.curves["pc"]), 0.01)
        self.assertLess(r.mass_error, 1e-9)
        self.assertIsNone(evaluate(r)[0].metrics["close"])

    def test_origin_choking_and_reversal(self):
        c = Circuit(DEFAULTS)
        q = lambda p1, p2: c.flow(1e-6, p1, 293.0, p2, 293.0)
        self.assertEqual(q(2e5, 2e5), 0.0)
        self.assertAlmostEqual(q(4e5, 1e5), q(4e5, 1.5e5), places=15)
        self.assertAlmostEqual(q(2e5, 1.6e5), -q(1.6e5, 2e5), places=15)

    def test_multiple_cycles_and_step_refinement(self):
        cycles = evaluate(solve(DEFAULTS | {"duration": 4, "feed_time": 4}))
        self.assertGreaterEqual(len(cycles), 2)
        for cycle in cycles[:-1]:
            self.assertGreater(cycle.metrics["close"], 0)
        m = evaluate(solve(DEFAULTS | {"max_step": 0.75}))[0].metrics
        for key in ("fill", "open", "close"):
            self.assertAlmostEqual(m[key], cycles[0].metrics[key], delta=0.005)


if __name__ == "__main__":
    unittest.main()
