"""Probabilistic and deflated Sharpe ratios for the walk-forward rules.

The question: after trying several rules and keeping the best one, how
confident can we be that its true Sharpe ratio is above zero?

* Probabilistic Sharpe ratio (PSR): the probability that the true Sharpe ratio
  exceeds a benchmark, allowing for track-record length, skewness and fat
  tails. Bailey and López de Prado (2012), "The Sharpe Ratio Efficient
  Frontier", Journal of Risk (2012), Eq. (11):

      PSR(SR*) = Z[ (SR - SR*) sqrt(n - 1) / sqrt(1 - g3 SR + (g4 - 1)/4 SR^2) ]

  SR is per period (daily here, not annualised), g3 is skewness and g4 is
  kurtosis (3 for a Normal distribution, not excess kurtosis).

* Deflated Sharpe ratio (DSR): the PSR of the selected rule against SR0, the
  Sharpe ratio the best of N independent skill-less trials would show by luck.
  Bailey and López de Prado (2014), "The Deflated Sharpe Ratio", Journal of
  Portfolio Management (2014), Eq. (1)-(2):

      SR0 = sqrt(V[SR_n]) ((1 - gamma) Z^-1[1 - 1/N] + gamma Z^-1[1 - 1/(N e)])

  V[SR_n] is the variance of the trials' per-period Sharpe ratios and gamma is
  the Euler-Mascheroni constant. When trials are correlated, the paper's
  Appendix 3 interpolates an implied number of independent trials from the
  average correlation rho: N = rho + (1 - rho) M.

Limits stated in the study output: only the rules in this study are counted
as trials, so earlier versions and parameter choices are left out and N is a
lower bound; seven trials give a rough estimate of V[SR_n]; and the formulas
assume the returns are independent over time.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, norm, skew

from analytics import TRADING_DAYS

EULER_GAMMA = 0.5772156649015329
CONFIDENCE = 0.95


def sharpe_moments(returns: pd.Series, risk_free_rate: float = 0.02) -> dict[str, float]:
    """Per-period Sharpe ratio of excess returns, with skewness, kurtosis and length."""
    values = np.asarray(returns, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < 3:
        raise ValueError("Need at least three returns.")
    excess = values - ((1 + risk_free_rate) ** (1 / TRADING_DAYS) - 1)
    sd = excess.std(ddof=1)
    if sd <= 1e-12:
        raise ValueError("Returns have no variation, so the Sharpe ratio is undefined.")
    return {"sharpe": float(excess.mean() / sd), "skewness": float(skew(excess)),
            "kurtosis": float(kurtosis(excess, fisher=False)), "observations": int(len(excess))}


def probabilistic_sharpe(sharpe: float, observations: int, skewness: float = 0.0,
                         kurt: float = 3.0, benchmark: float = 0.0) -> float:
    """Probability that the true per-period Sharpe ratio exceeds the benchmark (Eq. 11)."""
    if observations < 2:
        raise ValueError("Need at least two observations.")
    variance = 1 - skewness * sharpe + (kurt - 1) / 4 * sharpe ** 2
    if variance <= 0:
        raise ValueError("Skewness and kurtosis give a non-positive variance for the Sharpe ratio.")
    return float(norm.cdf((sharpe - benchmark) * np.sqrt(observations - 1) / np.sqrt(variance)))


def expected_max_sharpe(variance: float, trials: float) -> float:
    """Expected best per-period Sharpe ratio among skill-less trials (DSR paper, Eq. 1 with E[SR] = 0)."""
    if trials < 1 or variance < 0:
        raise ValueError("Need at least one trial and a non-negative variance.")
    if trials == 1:
        return 0.0
    # The approximation is for many trials; for fewer than about two it turns
    # negative, but the best of skill-less trials is never expected below zero.
    return max(0.0, float(np.sqrt(variance) * ((1 - EULER_GAMMA) * norm.ppf(1 - 1 / trials)
                                               + EULER_GAMMA * norm.ppf(1 - 1 / (trials * np.e)))))


def average_correlation(returns: pd.DataFrame) -> float:
    """Equal-weighted average of the off-diagonal correlations (DSR paper, Eq. 8)."""
    corr = returns.corr().to_numpy()
    m = len(corr)
    if m < 2:
        return 1.0
    return float((corr.sum() - m) / (m * (m - 1)))


def implied_trials(trials: int, rho: float) -> float:
    """Implied number of independent trials from the average correlation (DSR paper, Eq. 9)."""
    rho = float(np.clip(rho, 0.0, 1.0))
    return rho + (1 - rho) * trials


MAX_TRIALS = 1_000_000


def _sharpe_rows(returns: pd.DataFrame, risk_free_rate: float) -> pd.DataFrame:
    rows = []
    for name in returns.columns:
        m = sharpe_moments(returns[name], risk_free_rate)
        rows.append({"strategy": name, **m, "annual_sharpe": m["sharpe"] * np.sqrt(TRADING_DAYS),
                     "psr": probabilistic_sharpe(m["sharpe"], m["observations"], m["skewness"], m["kurtosis"])})
    return pd.DataFrame(rows).set_index("strategy")


def _selection(table: pd.DataFrame, returns: pd.DataFrame) -> dict:
    """Deflate the best Sharpe ratio in the table for the number of trials in it."""
    best = table["sharpe"].idxmax()
    chosen = table.loc[best]
    variance = float(table["sharpe"].var(ddof=1))
    rho = average_correlation(returns)
    trials = len(table)

    def deflate(n: float) -> dict[str, float]:
        threshold = expected_max_sharpe(variance, n)
        return {"trials": float(n), "threshold": threshold, "annual_threshold": threshold * np.sqrt(TRADING_DAYS),
                "dsr": probabilistic_sharpe(chosen["sharpe"], int(chosen["observations"]), chosen["skewness"],
                                            chosen["kurtosis"], threshold)}

    counted = deflate(trials)
    # The largest number of independent trials after which the best result still clears 95%.
    survives, beyond = None, False
    if counted["dsr"] >= CONFIDENCE:
        if deflate(MAX_TRIALS)["dsr"] >= CONFIDENCE:
            survives, beyond = MAX_TRIALS, True
        else:
            low, high = trials, MAX_TRIALS
            while high - low > 1:
                mid = (low + high) // 2
                low, high = (mid, high) if deflate(mid)["dsr"] >= CONFIDENCE else (low, mid)
            survives = low
    return {"best": best, "best_annual_sharpe": float(chosen["annual_sharpe"]), "best_psr": float(chosen["psr"]),
            "sharpe_variance": variance, "annual_sharpe_sd": float(np.sqrt(variance * TRADING_DAYS)),
            "average_correlation": rho, "counted": counted, "effective": deflate(implied_trials(trials, rho)),
            "max_trials_at_95": survives, "beyond_max": beyond}


def deflated_sharpe_study(net_returns: pd.DataFrame, risk_free_rate: float = 0.02) -> dict:
    """PSR for every rule, and the DSR of the rule with the highest Sharpe ratio.

    The question is whether the selected rule earns more than cash once the
    selection among all the rules tried is allowed for.
    """
    returns = net_returns.dropna(how="any")
    if returns.shape[1] < 2:
        raise ValueError("Need at least two rules to correct for selection.")
    table = _sharpe_rows(returns, risk_free_rate)
    return {"table": table, **_selection(table, returns), "confidence": CONFIDENCE, "max_trials": MAX_TRIALS,
            "limits": [
                "Only the rules in this study count as trials. Earlier versions, parameters and data choices are not counted, so the true number of trials is higher and the deflated Sharpe ratio is an upper bound.",
                "The spread of Sharpe ratios across trials is estimated from a handful of rules, so the threshold is itself uncertain.",
                "The formulas assume returns are independent from day to day. Volatility clustering makes the real uncertainty somewhat larger.",
                "This tests whether the selected rule beats cash, not whether it beats equal weight. The paired bootstrap interval against equal weight covers that comparison.",
            ]}
