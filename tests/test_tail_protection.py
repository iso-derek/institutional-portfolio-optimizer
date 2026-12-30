"""Rolling monthly protective puts priced with VIX: pricing, payoffs and the study summary (no network)."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from hedge_pricing import black_scholes
from tail_protection import load_vix, month_ends, protective_puts, tail_protection_study


def synthetic(start="1990-01-01", end="2025-12-31", vol=0.15, vix=0.20, seed=7):
    dates = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    market = pd.Series(rng.normal(0.08 / 252, vol / np.sqrt(252), len(dates)), index=dates)
    rf = pd.Series(0.02 / 252, index=dates)
    return market, rf, pd.Series(vix, index=dates)


class LoadingTests(unittest.TestCase):
    def test_reads_fred_csv_skips_missing_and_converts_to_decimals(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "VIXCLS.csv"
            path.write_text("observation_date,VIXCLS\n1990-01-02,17.24\n1990-01-03,.\n1990-01-04,\n1990-01-05,18.5\n")
            vix = load_vix(path=path)
        self.assertEqual(len(vix), 2)
        self.assertAlmostEqual(vix.iloc[0], 0.1724)

    def test_month_ends_are_last_trading_days(self):
        ends = month_ends(pd.bdate_range("2024-01-01", "2024-03-31"))
        self.assertEqual([d.strftime("%Y-%m-%d") for d in ends], ["2024-01-31", "2024-02-29", "2024-03-29"])


class PutTests(unittest.TestCase):
    def setUp(self):
        self.market, self.rf, self.vix = synthetic("2015-01-01", "2016-12-31")

    def test_premium_is_black_scholes_with_vix(self):
        record = protective_puts(self.market, self.rf, self.vix, 0.95)
        first = record.iloc[0]
        years = (record.index[0] - first["start"]).days / 365
        expected = black_scholes(1.0, 0.95, years, np.log((1 + 0.02 / 252) ** 252), 0.0, 0.20)["put"]
        self.assertAlmostEqual(first["premium"], expected, places=10)

    def test_at_the_money_premium_matches_the_rule_of_thumb(self):
        record = protective_puts(self.market, self.rf, self.vix, 1.0)
        rough = 0.4 * 0.20 * np.sqrt(1 / 12)
        self.assertAlmostEqual(record["premium"].mean(), rough, delta=0.003)

    def test_payoff_and_hedged_return_follow_the_definitions(self):
        record = protective_puts(self.market, self.rf, self.vix, 0.95)
        expected_payoff = np.maximum(0.95 - (1 + record["unhedged"]), 0)
        np.testing.assert_allclose(record["payoff"], expected_payoff, atol=1e-12)
        np.testing.assert_allclose(record["hedged"], (1 + record["unhedged"] + record["payoff"]) / (1 + record["premium"]) - 1, atol=1e-12)

    def test_the_put_puts_a_floor_under_each_month(self):
        record = protective_puts(self.market, self.rf, self.vix, 0.90)
        floor = 0.90 / (1 + record["premium"]) - 1
        self.assertTrue((record["hedged"] >= floor - 1e-12).all())

    def test_rejects_silly_strikes(self):
        with self.assertRaises(ValueError):
            protective_puts(self.market, self.rf, self.vix, 2.0)


class StudyTests(unittest.TestCase):
    def test_overpriced_volatility_makes_protection_lose_money(self):
        market, rf, vix = synthetic(vol=0.12, vix=0.25)
        result = tail_protection_study(market, rf, vix)
        for row in result["strikes"]:
            self.assertLess(row["payoff_ratio"], 1)
            self.assertLess(row["hedged_cagr"], result["unhedged"]["cagr"])
        self.assertGreater(result["implied_vs_realised"]["share_vix_above"], 0.9)

    def test_summary_shape(self):
        market, rf, vix = synthetic()
        result = tail_protection_study(market, rf, vix)
        self.assertEqual([row["strike"] for row in result["strikes"]], [1.0, 0.95, 0.9])
        self.assertEqual(list(result["wealth"].columns), ["Market only", "Puts at 100%", "Puts at 95%", "Puts at 90%"])
        self.assertEqual(len(result["episodes"]), 4)
        # Higher strikes cost more.
        premiums = [row["annual_premium"] for row in result["strikes"]]
        self.assertEqual(premiums, sorted(premiums, reverse=True))


if __name__ == "__main__":
    unittest.main()
