"""Model-implied hedge pricing: Black–Scholes, cost of carry, parity, strike ladder and basis risk."""
import sys
import unittest
from math import exp
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from hedge_pricing import (basis_risk, black_scholes, futures_fair_value, model_implied_hedge,  # noqa: E402
                           parity_gap, strike_ladder)


class PricingTests(unittest.TestCase):
    def test_black_scholes_matches_textbook_values(self):
        # Hull: S = K = 100, T = 1, r = 5%, sigma = 20%, no dividends.
        prices = black_scholes(100, 100, 1, 0.05, 0.0, 0.20)
        self.assertAlmostEqual(prices["call"], 10.4506, places=4)
        self.assertAlmostEqual(prices["put"], 5.5735, places=4)
        self.assertTrue(-1 < prices["put_delta"] < 0 < prices["call_delta"] < 1)

    def test_put_call_parity_holds_for_model_prices(self):
        rng = np.random.default_rng(11)
        for _ in range(50):
            spot, strike = rng.uniform(20, 200), rng.uniform(20, 200)
            years, rate, dividend, vol = rng.uniform(0.05, 3), rng.uniform(0, 0.08), rng.uniform(0, 0.05), rng.uniform(0.05, 0.8)
            prices = black_scholes(spot, strike, years, rate, dividend, vol)
            self.assertAlmostEqual(parity_gap(prices["call"], prices["put"], spot, strike, years, rate, dividend), 0, places=9)

    def test_futures_fair_value_uses_cost_of_carry(self):
        self.assertAlmostEqual(futures_fair_value(100, 0.5, 0.05, 0.02), 100 * exp(0.015), places=12)
        self.assertLess(futures_fair_value(100, 1, 0.01, 0.03), 100)  # yield above rate: backwardation

    def test_ladder_trades_premium_for_protection(self):
        ladder = strike_ladder(100, 0.25, 0.03, 0.015, 0.2)
        premiums = [row["premium"] for row in ladder]
        losses = [row["worst_loss"] for row in ladder]
        self.assertEqual(premiums, sorted(premiums))
        self.assertEqual(losses, sorted(losses))  # higher strike: smaller worst loss
        for row in ladder:
            self.assertAlmostEqual(row["worst_loss"], row["strike"] - 100 - row["premium"])

    def test_quotes_are_compared_not_replaced(self):
        result = model_implied_hedge(spot_price=100, put_strike=95, put_premium=2.0, futures_entry=100,
                                     years=0.25, rate=0.03, dividend_yield=0.015, volatility=0.18)
        self.assertEqual(result["quotes"]["put"], 2.0)
        self.assertAlmostEqual(result["quotes"]["put_vs_model"], 2.0 - result["model"]["put"])
        self.assertAlmostEqual(result["quotes"]["futures_vs_fair"], 100 - result["model"]["futures"])
        parity_call = result["quotes"]["parity_call"]
        self.assertAlmostEqual(parity_gap(parity_call, 2.0, 100, 95, 0.25, 0.03, 0.015), 0, places=12)

    def test_invalid_inputs_are_rejected(self):
        for kwargs in ({"years": 0}, {"volatility": 0}, {"rate": 0.9}):
            arguments = {"spot": 100, "strike": 95, "years": 0.25, "rate": 0.03, "dividend_yield": 0.0, "volatility": 0.2, **kwargs}
            with self.assertRaises(ValueError):
                black_scholes(**arguments)


class BasisRiskTests(unittest.TestCase):
    def test_perfect_tracking_has_no_residual_risk(self):
        index = pd.Series(np.random.default_rng(1).normal(0, 0.01, 500))
        result = basis_risk(index * 1.0, index)
        self.assertAlmostEqual(result["beta"], 1.0)
        self.assertAlmostEqual(result["hedge_effectiveness"], 1.0)
        self.assertAlmostEqual(result["residual_volatility"], 0.0)

    def test_different_portfolio_leaves_unhedged_risk(self):
        rng = np.random.default_rng(2)
        index = pd.Series(rng.normal(0, 0.01, 5_000))
        portfolio = 0.6 * index + pd.Series(rng.normal(0, 0.008, 5_000))
        result = basis_risk(portfolio, index)
        self.assertAlmostEqual(result["beta"], 0.6, delta=0.03)
        expected_r2 = 0.36 * 1e-4 / (0.36 * 1e-4 + 0.64e-4)
        self.assertAlmostEqual(result["hedge_effectiveness"], expected_r2, delta=0.03)
        self.assertAlmostEqual(result["residual_volatility"], 0.008 * np.sqrt(252), delta=0.005)
        self.assertIn("not on your portfolio", result["note"])

    def test_needs_enough_overlapping_history(self):
        with self.assertRaises(ValueError):
            basis_risk(pd.Series(np.ones(10)), pd.Series(np.ones(10)))


if __name__ == "__main__":
    unittest.main()
