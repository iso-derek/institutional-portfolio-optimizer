"""Stock-bond correlation study: bond pricing from yields, portfolios and the summary (no network)."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from stock_bond import load_fred, monthly_bond_returns, monthly_from_daily, par_bond_return, portfolios, stock_bond_study


def synthetic(seed=3, months=780):
    """Monthly stocks, bonds, bills and CPI where stocks and bonds share a factor whose sign flips halfway."""
    rng = np.random.default_rng(seed)
    index = pd.period_range("1962-01", periods=months, freq="M")
    common = rng.normal(0, 0.02, months)
    sign = np.where(np.arange(months) < months // 2, 1.0, -1.0)
    stocks = pd.Series(0.007 + common + rng.normal(0, 0.035, months), index=index)
    bonds = pd.Series(0.004 + sign * 0.6 * common + rng.normal(0, 0.015, months), index=index)
    bills = pd.Series(0.003, index=index)
    inflation = np.where(np.arange(months) < months // 2, 0.05, 0.02) / 12
    cpi = pd.Series(100 * np.cumprod(1 + inflation), index=index.to_timestamp())
    return stocks, bonds, bills, cpi


class BondTests(unittest.TestCase):
    def test_unchanged_yield_earns_the_yield(self):
        self.assertAlmostEqual(par_bond_return(0.05, 0.05), 1.025 ** (1 / 6) - 1, places=12)

    def test_rising_yield_loses_about_duration_times_the_change(self):
        loss = par_bond_return(0.04, 0.05)
        self.assertLess(loss, -0.07)
        self.assertGreater(loss, -0.085)  # modified duration of a 10-year 4% par bond is about 8.2

    def test_monthly_returns_use_month_end_yields(self):
        days = pd.bdate_range("2024-01-01", "2024-03-31")
        yields = pd.Series(4.0, index=days)
        yields[days >= "2024-02-01"] = 5.0
        returns = monthly_bond_returns(yields)
        self.assertEqual([str(p) for p in returns.index], ["2024-02", "2024-03"])
        self.assertAlmostEqual(returns.iloc[0], par_bond_return(0.04, 0.05))

    def test_compounds_daily_into_months(self):
        days = pd.bdate_range("2024-01-01", "2024-01-31")
        self.assertAlmostEqual(monthly_from_daily(pd.Series(0.01, index=days)).iloc[0], 1.01 ** len(days) - 1)

    def test_reads_fred_csv_and_skips_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "DGS10.csv").write_text("observation_date,DGS10\n2024-01-02,3.95\n2024-01-03,.\n2024-01-04,4.0\n")
            series = load_fred("DGS10", cache=Path(folder))
        self.assertEqual(list(series), [3.95, 4.0])


class PortfolioTests(unittest.TestCase):
    def test_risk_parity_uses_only_past_data_and_matches_sixty_forty_risk(self):
        stocks, bonds, bills, _ = synthetic()
        book = portfolios(stocks, bonds, bills)
        self.assertGreaterEqual(book.index[0], stocks.index[0] + 72 - 1)  # 36 months for weights, 36 more for leverage
        np.testing.assert_allclose(book["60/40"], 0.6 * book["Stocks"] + 0.4 * book["Bonds"])
        self.assertTrue(((book.bond_weight > 0.5) & (book.bond_weight < 1)).all())  # bonds are the calmer asset
        self.assertLessEqual(book.leverage.max(), 3.0)
        ratio = book["Risk parity"].std() / book["60/40"].std()
        self.assertGreater(ratio, 0.8)
        self.assertLess(ratio, 1.25)

    def test_changing_a_future_return_does_not_change_past_weights(self):
        stocks, bonds, bills, _ = synthetic()
        before = portfolios(stocks, bonds, bills)
        shocked = stocks.copy()
        shocked.iloc[-1] = -0.5
        after = portfolios(shocked, bonds, bills)
        pd.testing.assert_series_equal(before.leverage, after.leverage)


class StudyTests(unittest.TestCase):
    def test_detects_the_sign_flip_and_its_link_to_inflation(self):
        result = stock_bond_study(*synthetic(), start="1962-01-01", end="2026-12-31")
        signs = [period["sign"] for period in result["periods"]]
        self.assertEqual(signs[0], "positive")
        self.assertEqual(signs[-1], "negative")
        self.assertGreater(result["inflation_link"]["mean_corr_high"], 0)
        self.assertLess(result["inflation_link"]["mean_corr_low"], 0)
        regimes = result["regimes"]
        self.assertGreater(regimes["Negative correlation"]["volatility_saved"], regimes["Positive correlation"]["volatility_saved"])

    def test_summary_shape(self):
        result = stock_bond_study(*synthetic(), start="1962-01-01", end="2026-12-31")
        self.assertEqual(set(result["full"]), {"Stocks", "Bonds", "60/40", "Risk parity"})
        self.assertEqual(result["y2022"]["months"], 12)
        self.assertTrue(all(row["months"] >= 24 for row in result["decades"]))


if __name__ == "__main__":
    unittest.main()
