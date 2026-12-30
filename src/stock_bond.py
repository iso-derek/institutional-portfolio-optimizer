"""When do bonds hedge stocks? Stock-bond correlation regimes since 1962, and 2022.

* Stocks: the US market's monthly total return (Kenneth R. French Data Library).
* Bonds: a constant-maturity 10-year US Treasury. Each month-end a new 10-year
  par bond is bought at that day's yield (FRED DGS10) and repriced a month
  later at the new yield, with semiannual coupons. The monthly return is the
  full (dirty) price change: coupon accrual plus the price effect of the yield
  change. This is a standard way to build long bond return series from yields.
* Inflation: year-on-year change in CPI-U (FRED CPIAUCSL).

Portfolios, rebalanced monthly:
* 60/40: 60% stocks, 40% bonds.
* Risk parity: weights inversely proportional to each asset's trailing
  36-month volatility, then levered so the portfolio's trailing volatility
  matches 60/40's, borrowing at the Treasury-bill rate (leverage capped at 3).

Limits stated with the results: the bond is a model of a 10-year Treasury, not
a traded fund; no trading or borrowing costs beyond the bill rate; month-end
data misses moves within a month; correlations from 36 monthly returns are
noisy.
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pandas as pd
import requests

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
CACHE = Path(__file__).resolve().parents[1] / "data" / "cache" / "fred"
CITATIONS = {
    "DGS10": ("Board of Governors of the Federal Reserve System (US), Market Yield on U.S. Treasury Securities at 10-Year "
              "Constant Maturity, Quoted on an Investment Basis [DGS10], retrieved from FRED, Federal Reserve Bank of St. Louis."),
    "CPIAUCSL": ("U.S. Bureau of Labor Statistics, Consumer Price Index for All Urban Consumers: All Items in U.S. City Average "
                 "[CPIAUCSL], retrieved from FRED, Federal Reserve Bank of St. Louis."),
}
SOURCE_PAGES = {series: f"https://fred.stlouisfed.org/series/{series}" for series in CITATIONS}
WINDOW = 36
MAX_LEVERAGE = 3.0
START, END = "1962-01-01", "2025-12-31"
HIGH_INFLATION = 0.03


def load_fred(series: str, refresh: bool = False, cache: Path = CACHE) -> pd.Series:
    """A FRED series as a float Series indexed by date, cached locally (git-ignored)."""
    path = cache / f"{series}.csv"
    if refresh or not path.exists():
        response = requests.get(FRED_CSV.format(series=series), timeout=90)
        response.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    frame = pd.read_csv(io.BytesIO(path.read_bytes()), na_values=[".", ""]).dropna()
    if frame.empty:
        raise ValueError(f"The {series} file has no usable values.")
    return pd.Series(frame.iloc[:, 1].astype(float).to_numpy(), index=pd.to_datetime(frame.iloc[:, 0]), name=series)


def par_bond_return(old_yield: float, new_yield: float, years: float = 10.0, held: float = 1 / 12) -> float:
    """One-month total return on a par bond bought at `old_yield` and repriced at `new_yield`.

    Semiannual coupons equal to the old yield; cash flows at k/2 years for
    k = 1..2·years, discounted after `held` years at the new yield.
    """
    coupon = old_yield / 2
    times = np.arange(1, int(round(years * 2)) + 1) / 2 - held
    discount = (1 + new_yield / 2) ** (-2 * times)
    return float(coupon * discount.sum() + discount[-1] - 1)


def monthly_bond_returns(daily_yields: pd.Series) -> pd.Series:
    """Monthly 10-year Treasury returns from daily yields in percent."""
    month_end = (daily_yields / 100).groupby(daily_yields.index.to_period("M")).last()
    values = [par_bond_return(a, b) for a, b in zip(month_end.iloc[:-1], month_end.iloc[1:])]
    return pd.Series(values, index=month_end.index[1:], name="bonds")


def monthly_from_daily(daily: pd.Series) -> pd.Series:
    """Compound daily simple returns into calendar-month returns."""
    return (1 + daily).groupby(daily.index.to_period("M")).prod() - 1


def _drawdown(returns: pd.Series) -> float:
    wealth = (1 + returns).cumprod()
    return float((wealth / np.maximum(wealth.cummax(), 1.0) - 1).min())


def _stats(returns: pd.Series) -> dict[str, float]:
    years = len(returns) / 12
    return {"cagr": float((1 + returns).prod() ** (1 / years) - 1), "volatility": float(returns.std(ddof=1) * np.sqrt(12)),
            "max_drawdown": _drawdown(returns)}


def portfolios(stocks: pd.Series, bonds: pd.Series, bills: pd.Series, window: int = WINDOW) -> pd.DataFrame:
    """Monthly returns of 60/40 and volatility-matched risk parity, using only trailing data for weights."""
    frame = pd.DataFrame({"stocks": stocks, "bonds": bonds, "bills": bills}).dropna()
    sixty = 0.6 * frame.stocks + 0.4 * frame.bonds
    vol = frame[["stocks", "bonds"]].rolling(window).std().shift(1)
    inverse = 1 / vol
    weights = inverse.div(inverse.sum(axis=1), axis=0)
    unlevered = (weights * frame[["stocks", "bonds"]]).sum(axis=1, min_count=2)
    # Trailing volatilities of both portfolios, known before the month starts.
    leverage = (sixty.rolling(window).std().shift(1) / unlevered.rolling(window).std().shift(1)).clip(upper=MAX_LEVERAGE)
    levered = leverage * unlevered - (leverage - 1) * frame.bills
    out = pd.DataFrame({"Stocks": frame.stocks, "Bonds": frame.bonds, "60/40": sixty, "Risk parity": levered,
                        "bond_weight": weights.bonds, "leverage": leverage})
    return out.dropna()


def stock_bond_study(stocks: pd.Series, bonds: pd.Series, bills: pd.Series, cpi: pd.Series,
                     start: str = START, end: str = END, window: int = WINDOW) -> dict:
    """Rolling stock-bond correlation, its link to inflation, and how 60/40 and risk parity did, including 2022."""
    period = slice(pd.Period(start, "M"), pd.Period(end, "M"))
    frame = pd.DataFrame({"stocks": stocks, "bonds": bonds, "bills": bills}).dropna().loc[period]
    inflation = (cpi.groupby(cpi.index.to_period("M")).last().pct_change(12)).rename("inflation")
    corr = frame.stocks.rolling(window).corr(frame.bonds).rename("correlation")
    trailing_inflation = inflation.reindex(frame.index).rolling(window).mean()
    joined = pd.DataFrame({"correlation": corr, "inflation": trailing_inflation}).dropna()

    decades = []
    for decade in range(1960, 2030, 10):
        part = frame[(frame.index.year >= decade) & (frame.index.year < decade + 10)]
        if len(part) >= 24:
            decades.append({"decade": f"{decade}s", "months": int(len(part)),
                            "correlation": float(part.stocks.corr(part.bonds)),
                            "inflation": float(inflation.reindex(part.index).mean())})

    high = joined.inflation > HIGH_INFLATION
    book = portfolios(frame.stocks, frame.bonds, frame.bills, window)
    year_2022 = book[book.index.year == 2022]
    stocks_2022, bonds_2022 = year_2022["Stocks"], year_2022["Bonds"]
    names = ["Stocks", "Bonds", "60/40", "Risk parity"]

    def sign_periods(series: pd.Series) -> list[dict]:
        sign = np.sign(series)
        groups = (sign != sign.shift()).cumsum()
        rows = []
        for _, run in series.groupby(groups):
            if len(run) >= 24:
                rows.append({"start": str(run.index[0]), "end": str(run.index[-1]), "months": int(len(run)),
                             "sign": "positive" if run.mean() > 0 else "negative", "mean": float(run.mean())})
        return rows

    regimes = {}
    for label, mask in (("Positive correlation", corr.reindex(book.index) > 0), ("Negative correlation", corr.reindex(book.index) <= 0)):
        part = book[mask.fillna(False)]
        if len(part) >= 24:
            avg_vol = 0.6 * part["Stocks"].std() + 0.4 * part["Bonds"].std()
            regimes[label] = {"months": int(len(part)), **{name: _stats(part[name]) for name in names},
                              "volatility_saved": float(1 - part["60/40"].std() / avg_vol)}
    return {
        "start": str(frame.index[0]), "end": str(frame.index[-1]), "months": int(len(frame)), "window": window,
        "full_correlation": float(frame.stocks.corr(frame.bonds)),
        "series": pd.DataFrame({"correlation": corr, "inflation": trailing_inflation}).dropna(how="all").loc[corr.dropna().index],
        "periods": sign_periods(corr.dropna()),
        "decades": decades,
        "inflation_link": {"correlation": float(joined.correlation.corr(joined.inflation)),
                           "threshold": HIGH_INFLATION,
                           "mean_corr_high": float(joined.correlation[high].mean()), "share_high": float(high.mean()),
                           "mean_corr_low": float(joined.correlation[~high].mean())},
        "full": {name: _stats(book[name]) for name in names}, "full_start": str(book.index[0]),
        "regimes": regimes,
        "y2022": {"returns": {name: float((1 + year_2022[name]).prod() - 1) for name in names},
                  "drawdown": {name: _drawdown(year_2022[name]) for name in names},
                  "both_fell": int(((stocks_2022 < 0) & (bonds_2022 < 0)).sum()), "months": int(len(year_2022)),
                  "correlation": float(stocks_2022.corr(bonds_2022)),
                  "mean_leverage": float(year_2022["leverage"].mean()), "mean_bond_weight": float(year_2022["bond_weight"].mean())},
        "book": book,
        "limits": [
            "The bond is a model of a constant-maturity 10-year Treasury built from yields, not a traded fund.",
            "Risk parity borrows at the Treasury-bill rate with no other financing or trading costs; real leverage costs more.",
            "Correlations from 36 monthly returns are noisy, and month-end data misses moves within a month.",
            "Inflation and correlation moving together does not show that one causes the other.",
        ],
    }
