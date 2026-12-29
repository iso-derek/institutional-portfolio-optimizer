"""Probabilistic and deflated Sharpe ratios, checked against Bailey and López de Prado."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sharpe_inference import (MAX_TRIALS, average_correlation, deflated_sharpe_study, expected_max_sharpe,
                              implied_trials, probabilistic_sharpe, sharpe_moments)


class PaperExampleTests(unittest.TestCase):
    """The DSR paper's numerical example: annual SR 2.5 over 5 daily years (250 days a year),
    V[SR] = 1/2 annualised, skewness -3, kurtosis 10."""

    SR = 2.5 / np.sqrt(250)
    VARIANCE = 0.5 / 250

    def test_threshold_after_100_trials(self):
        self.assertAlmostEqual(expected_max_sharpe(self.VARIANCE, 100), 0.1132, places=4)

    def test_deflated_sharpe_after_100_trials_is_about_90_percent(self):
        dsr = probabilistic_sharpe(self.SR, 1250, -3, 10, expected_max_sharpe(self.VARIANCE, 100))
        self.assertAlmostEqual(dsr, 0.90, places=2)

    def test_after_46_trials_it_clears_95_percent(self):
        dsr = probabilistic_sharpe(self.SR, 1250, -3, 10, expected_max_sharpe(self.VARIANCE, 46))
        self.assertAlmostEqual(dsr, 0.9505, places=4)

    def test_normal_returns_survive_88_trials(self):
        dsr = probabilistic_sharpe(self.SR, 1250, 0, 3, expected_max_sharpe(self.VARIANCE, 88))
        self.assertAlmostEqual(dsr, 0.9505, places=4)


class FormulaTests(unittest.TestCase):
    def test_psr_is_one_half_at_the_benchmark(self):
        self.assertAlmostEqual(probabilistic_sharpe(0.05, 1000, -1, 8, benchmark=0.05), 0.5)

    def test_longer_records_and_thinner_tails_raise_psr(self):
        self.assertGreater(probabilistic_sharpe(0.05, 2000), probabilistic_sharpe(0.05, 500))
        self.assertGreater(probabilistic_sharpe(0.05, 1000, 0, 3), probabilistic_sharpe(0.05, 1000, -1, 12))

    def test_one_trial_needs_no_deflation_and_more_trials_raise_the_bar(self):
        self.assertEqual(expected_max_sharpe(0.001, 1), 0.0)
        bars = [expected_max_sharpe(0.001, n) for n in (2, 10, 100, 1000)]
        self.assertEqual(bars, sorted(bars))

    def test_the_bar_is_never_below_zero(self):
        self.assertEqual(expected_max_sharpe(0.001, 1.2), 0.0)

    def test_implied_trials_run_from_all_to_one(self):
        self.assertEqual(implied_trials(7, 0.0), 7)
        self.assertEqual(implied_trials(7, 1.0), 1)
        self.assertAlmostEqual(implied_trials(7, 0.5), 4.0)

    def test_average_correlation_of_identical_rules_is_one(self):
        x = np.random.default_rng(1).normal(size=500)
        self.assertAlmostEqual(average_correlation(pd.DataFrame({"a": x, "b": x, "c": x})), 1.0)

    def test_moments_of_a_normal_sample(self):
        x = pd.Series(np.random.default_rng(2).normal(0.001, 0.01, 200_000))
        m = sharpe_moments(x, risk_free_rate=0.0)
        self.assertAlmostEqual(m["sharpe"], 0.1, delta=0.01)
        self.assertAlmostEqual(m["skewness"], 0.0, delta=0.03)
        self.assertAlmostEqual(m["kurtosis"], 3.0, delta=0.05)

    def test_rejects_bad_inputs(self):
        with self.assertRaises(ValueError):
            sharpe_moments(pd.Series([0.01, 0.01, 0.01]))
        with self.assertRaises(ValueError):
            probabilistic_sharpe(0.1, 1)


class StudyTests(unittest.TestCase):
    def rules(self, means, n=1500, seed=3):
        rng = np.random.default_rng(seed)
        common = rng.normal(0, 0.008, n)
        return pd.DataFrame({f"rule {i}": mean + common + rng.normal(0, 0.004, n) for i, mean in enumerate(means)})

    def test_picks_the_best_rule_and_deflation_only_lowers_confidence(self):
        result = deflated_sharpe_study(self.rules([0.0003, 0.0004, 0.0008]), risk_free_rate=0.0)
        self.assertEqual(result["best"], "rule 2")
        self.assertLessEqual(result["counted"]["dsr"], result["best_psr"])
        self.assertLessEqual(result["counted"]["dsr"], result["effective"]["dsr"])
        self.assertLessEqual(result["effective"]["dsr"], result["best_psr"])
        self.assertLess(result["effective"]["trials"], 3)

    def test_survival_count_is_the_last_number_of_trials_that_clears_95_percent(self):
        result = deflated_sharpe_study(self.rules([0.0002, 0.0004, 0.0009, 0.0003, 0.0001]), risk_free_rate=0.0)
        n = result["max_trials_at_95"]
        self.assertIsNotNone(n)
        best = result["table"].loc[result["best"]]
        dsr = lambda trials: probabilistic_sharpe(best["sharpe"], int(best["observations"]), best["skewness"], best["kurtosis"],
                                                  expected_max_sharpe(result["sharpe_variance"], trials))
        if result["beyond_max"]:
            self.assertEqual(n, MAX_TRIALS)
        else:
            self.assertGreaterEqual(dsr(n), 0.95)
            self.assertLess(dsr(n + 1), 0.95)

    def test_skill_less_rules_do_not_pass(self):
        result = deflated_sharpe_study(self.rules([0.0, 0.0, 0.0, 0.0], seed=4), risk_free_rate=0.0)
        self.assertLess(result["counted"]["dsr"], 0.95)
        self.assertIsNone(result["max_trials_at_95"])

    def test_needs_two_rules(self):
        with self.assertRaises(ValueError):
            deflated_sharpe_study(self.rules([0.001])[["rule 0"]])


if __name__ == "__main__":
    unittest.main()
