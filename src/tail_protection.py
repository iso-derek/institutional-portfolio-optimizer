"""What has crash protection cost? Monthly protective puts on the US market, 1990 onwards.

Each month-end the portfolio holds the market and buys a one-month European put
on it, priced by Black-Scholes with that day's VIX as the volatility:

* Underlying: the US stock market's total return (Kenneth R. French Data
  Library, value-weighted CRSP stocks). Because it is a total-return index,
  the option has no dividend yield (q = 0).
* Volatility: VIX / 100. Cboe's methodology defines VIX as the market's
  expectation of 30-day S&P 500 volatility from S&P 500 option prices, quoted
  as 100 times an annualised standard deviation.
* Rate: the French library's one-month Treasury-bill rate, as a continuous rate.
* Term: calendar days to the next month-end, over 365.

The premium is paid out of the portfolio: with value V, the portfolio holds n
units of the market and n puts, where n (S + P) = V. At month-end the puts
expire and the position is rebuilt, so the hedged return is
(S_T + max(K - S_T, 0)) / (S + P) - 1.

Limits, stated wherever results are shown: VIX is an at-the-money-style
measure, and out-of-the-money puts trade at higher implied volatility (the
skew), so these premiums understate what the puts would have cost. There are
no bid-ask spreads or commissions. The market here is all US stocks, not the
S&P 500 that VIX is measured on. Drawdowns are measured on month-end values,
so they miss moves within a month.
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from hedge_pricing import black_scholes

VIX_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS"
VIX_SOURCE_PAGE = "https://fred.stlouisfed.org/series/VIXCLS"
VIX_CITATION = ("Chicago Board Options Exchange, CBOE Volatility Index: VIX [VIXCLS], "
                "retrieved from FRED, Federal Reserve Bank of St. Louis.")
VIX_RIGHTS = ("VIX is copyrighted by Cboe. It is downloaded on demand into the git-ignored data/cache/ "
              "folder and never redistributed.")
CACHE = Path(__file__).resolve().parents[1] / "data" / "cache" / "vix" / "VIXCLS.csv"
STRIKES = (1.00, 0.95, 0.90)
START, END = "1990-01-01", "2025-12-31"
EPISODES = (("Dot-com bust", "2000-03-31", "2002-10-31"), ("Global financial crisis", "2007-10-31", "2009-03-31"),
            ("Covid crash", "2020-01-31", "2020-03-31"), ("2022 rate shock", "2021-12-31", "2022-09-30"))


def load_vix(refresh: bool = False, path: Path = CACHE) -> pd.Series:
    """Daily VIX closes as decimals (0.15 = 15%), from FRED, cached locally."""
    if refresh or not path.exists():
        response = requests.get(VIX_URL, timeout=90)
        response.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    frame = pd.read_csv(io.BytesIO(path.read_bytes()), na_values=[".", ""])
    frame.columns = ["date", "vix"]
    series = frame.dropna().set_index(pd.to_datetime(frame.dropna()["date"]))["vix"] / 100
    if series.empty or (series <= 0).any():
        raise ValueError("The VIX file has no usable values.")
    return series.rename("vix")


def month_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The last trading day of each month in the index."""
    dates = pd.Series(index, index=index)
    return pd.DatetimeIndex(dates.groupby(index.to_period("M")).max().to_numpy())


def protective_puts(market: pd.Series, risk_free: pd.Series, vix: pd.Series, moneyness: float) -> pd.DataFrame:
    """Month-by-month record of rolling one-month puts struck at `moneyness` × spot.

    `market` and `risk_free` are daily simple returns on the same dates; `vix`
    is daily VIX as a decimal.
    """
    if not 0.5 <= moneyness <= 1.2:
        raise ValueError("Strike must be between 50% and 120% of the index level.")
    level = (1 + market).cumprod()
    ends = month_ends(level.index)
    vix_on = vix.reindex(level.index).ffill(limit=3)
    rows = []
    for start, end in zip(ends[:-1], ends[1:]):
        sigma = vix_on.get(start)
        if sigma is None or not np.isfinite(sigma):
            continue
        spot, settle = float(level[start]), float(level[end])
        years = (end - start).days / 365
        daily_rf = float(risk_free.loc[:start].iloc[-1])
        rate = np.log((1 + daily_rf) ** 252)
        strike = moneyness * spot
        premium = black_scholes(spot, strike, years, rate, 0.0, float(sigma))["put"]
        payoff = max(strike - settle, 0.0)
        rows.append({"start": start, "end": end, "vix": float(sigma), "rate": float(rate),
                     "premium": premium / spot, "payoff": payoff / spot,
                     "unhedged": settle / spot - 1, "hedged": (settle + payoff) / (spot + premium) - 1,
                     "realised_vol": float(market.loc[start:end].iloc[1:].std(ddof=1) * np.sqrt(252))})
    if not rows:
        raise ValueError("No month-ends with both market returns and VIX.")
    return pd.DataFrame(rows).set_index("end")


def _summary(monthly: pd.Series) -> dict[str, float]:
    wealth = (1 + monthly).cumprod()
    years = len(monthly) / 12
    drawdown = wealth / np.maximum(wealth.cummax(), 1.0) - 1
    return {"cagr": float(wealth.iloc[-1] ** (1 / years) - 1), "volatility": float(monthly.std(ddof=1) * np.sqrt(12)),
            "max_drawdown": float(drawdown.min()), "worst_month": float(monthly.min()), "final_wealth": float(wealth.iloc[-1])}


def _episode(monthly: pd.Series, start: str, end: str) -> float:
    window = monthly.loc[pd.Timestamp(start) + pd.offsets.Day(1):pd.Timestamp(end)]
    return float((1 + window).prod() - 1) if len(window) else np.nan


def tail_protection_study(market: pd.Series, risk_free: pd.Series, vix: pd.Series,
                          strikes: tuple[float, ...] = STRIKES, start: str = START, end: str = END) -> dict:
    """Cost and benefit of rolling monthly puts at several strikes, against holding the market alone."""
    market, risk_free = market.loc[start:end], risk_free.loc[start:end]
    records = {k: protective_puts(market, risk_free, vix, k) for k in strikes}
    first = records[strikes[0]]
    plain = _summary(first["unhedged"])
    rows = []
    for k, rec in records.items():
        hedged = _summary(rec["hedged"])
        rows.append({"strike": k, "annual_premium": float(rec["premium"].mean() * 12),
                     "annual_payoff": float(rec["payoff"].mean() * 12),
                     "payoff_ratio": float(rec["payoff"].sum() / rec["premium"].sum()),
                     "months_paid_out": float((rec["payoff"] > 0).mean()),
                     **{f"hedged_{key}": value for key, value in hedged.items()},
                     "return_cost": plain["cagr"] - hedged["cagr"],
                     "drawdown_avoided": hedged["max_drawdown"] - plain["max_drawdown"]})
    episodes = [{"name": name, "start": s, "end": e, "unhedged": _episode(first["unhedged"], s, e),
                 **{f"hedged_{k:.2f}": _episode(rec["hedged"], s, e) for k, rec in records.items()}}
                for name, s, e in EPISODES if pd.Timestamp(s) >= first.index[0] and pd.Timestamp(e) <= first.index[-1]]
    gap = first["vix"] - first["realised_vol"]
    wealth = pd.DataFrame({"Market only": (1 + first["unhedged"]).cumprod(),
                           **{f"Puts at {k:.0%}": (1 + rec["hedged"]).cumprod() for k, rec in records.items()}})
    return {"start": str(first["start"].iloc[0].date()), "end": str(first.index[-1].date()), "months": int(len(first)),
            "unhedged": plain, "strikes": rows, "episodes": episodes, "wealth": wealth,
            "implied_vs_realised": {"mean_vix": float(first["vix"].mean()), "mean_realised": float(first["realised_vol"].mean()),
                                    "mean_gap": float(gap.mean()), "share_vix_above": float((gap > 0).mean())},
            "records": records,
            "limits": [
                "VIX describes near-the-money options. Out-of-the-money puts trade at higher implied volatility (the skew), so these premiums understate the real cost, most of all for the 90% strike.",
                "No bid-ask spreads, commissions or margin. Real costs would be higher.",
                "The market is all US stocks (French library), while VIX is measured on S&P 500 options. The two move closely but not identically.",
                "Drawdowns use month-end values, so falls and recoveries within a month are missed.",
            ]}
