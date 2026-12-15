"""Model-implied prices for the Hedge Comparison Lab.

Three kinds of number are kept apart:

* **Model-implied prices** use Black–Scholes for European options and cost of carry
  for futures, with one volatility, interest rate and dividend yield.
* **Your quotes** are the manual put premium and futures entry price. They are
  compared with the model, never replaced by it.
* **Expiry payoffs** come from ``hedging.compare_hedges`` and do not depend on
  any pricing model.

Volatility comes from the hedge instrument (the benchmark index). The portfolio
being protected can differ from that index, so the basis-risk section measures
how closely the two moved together historically.
"""
from math import exp, log, sqrt

import numpy as np
import pandas as pd
from scipy.stats import norm

TRADING_DAYS = 252
LADDER_MONEYNESS = (0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00, 1.05)
MAX_YEARS = 5.0

PRICING_ASSUMPTIONS = (
    "Model-implied prices are illustrations, not quotes. Options are European and priced with Black–Scholes, "
    "using the hedge index's historical volatility as if it were constant. Rates and dividend yields are continuous "
    "and constant. The futures fair value uses cost of carry, F = S·e^((r − q)T), with no storage costs, margin or "
    "financing frictions. Market quotes usually differ: implied volatility often exceeds historical volatility, "
    "especially for low strikes."
)
BASIS_NOTE = (
    "The options and futures are written on the hedge index, not on your portfolio. The hedge ratio below is the "
    "historical beta of daily portfolio returns on index returns. Even at that ratio, the part of the portfolio's "
    "movement the index does not explain stays unhedged. Past co-movement can change, especially in a crisis."
)


def _check(spot: float, years: float, rate: float, dividend_yield: float, volatility: float) -> None:
    if not (np.isfinite([spot, years, rate, dividend_yield, volatility]).all() and spot > 0):
        raise ValueError("Spot price must be positive and every input finite.")
    if not 0 < years <= MAX_YEARS:
        raise ValueError(f"Time to expiry must be between 0 and {MAX_YEARS:g} years.")
    if not 0 < volatility <= 3:
        raise ValueError("Volatility must be between 0% and 300% a year.")
    if not (-0.05 <= rate <= 0.5 and -0.05 <= dividend_yield <= 0.5):
        raise ValueError("Interest rate and dividend yield must be between −5% and 50%.")


def black_scholes(spot: float, strike: float, years: float, rate: float, dividend_yield: float, volatility: float) -> dict:
    """European call and put prices and deltas under Black–Scholes with a continuous dividend yield."""
    _check(spot, years, rate, dividend_yield, volatility)
    if not (np.isfinite(strike) and strike > 0):
        raise ValueError("Strike must be positive.")
    root = volatility * sqrt(years)
    d1 = (log(spot / strike) + (rate - dividend_yield + volatility ** 2 / 2) * years) / root
    d2 = d1 - root
    carry, discount = exp(-dividend_yield * years), exp(-rate * years)
    call = spot * carry * norm.cdf(d1) - strike * discount * norm.cdf(d2)
    put = strike * discount * norm.cdf(-d2) - spot * carry * norm.cdf(-d1)
    return {"call": float(call), "put": float(put), "d1": float(d1), "d2": float(d2),
            "call_delta": float(carry * norm.cdf(d1)), "put_delta": float(-carry * norm.cdf(-d1))}


def futures_fair_value(spot: float, years: float, rate: float, dividend_yield: float) -> float:
    """Cost-of-carry fair value of a futures contract on a dividend-paying index."""
    return float(spot * exp((rate - dividend_yield) * years))


def parity_gap(call: float, put: float, spot: float, strike: float, years: float, rate: float, dividend_yield: float) -> float:
    """C − P − (S·e^(−qT) − K·e^(−rT)); zero when the two prices are consistent."""
    return float(call - put - (spot * exp(-dividend_yield * years) - strike * exp(-rate * years)))


def strike_ladder(spot: float, years: float, rate: float, dividend_yield: float, volatility: float,
                  moneyness=LADDER_MONEYNESS) -> list[dict]:
    """Protective-put cost against the worst outcome at expiry, per unit of the index."""
    rows = []
    for level in moneyness:
        strike = spot * level
        premium = black_scholes(spot, strike, years, rate, dividend_yield, volatility)["put"]
        rows.append({
            "strike": strike, "moneyness": level, "premium": premium, "premium_pct": premium / spot,
            # Below the strike the put pays K − S_T, so the hedged loss stops growing.
            "worst_loss": strike - spot - premium, "worst_loss_pct": (strike - spot - premium) / spot,
        })
    return rows


def basis_risk(portfolio: pd.Series, index: pd.Series) -> dict:
    """How well the hedge index tracked the portfolio: beta, correlation and unhedged volatility."""
    paired = pd.concat({"portfolio": portfolio, "index": index}, axis=1, join="inner").dropna()
    if len(paired) < 60:
        raise ValueError("Basis risk needs at least 60 overlapping daily returns for the portfolio and hedge index.")
    covariance = paired.cov()
    index_variance = covariance.loc["index", "index"]
    if index_variance <= 0:
        raise ValueError("The hedge index has no variation over this period.")
    beta = covariance.loc["portfolio", "index"] / index_variance
    correlation = paired.corr().loc["portfolio", "index"]
    residual = paired["portfolio"] - beta * paired["index"]
    annual = sqrt(TRADING_DAYS)
    return {
        "observations": int(len(paired)),
        "beta": float(beta),
        "correlation": float(correlation),
        "hedge_effectiveness": float(correlation ** 2),
        "portfolio_volatility": float(paired["portfolio"].std(ddof=1) * annual),
        "index_volatility": float(paired["index"].std(ddof=1) * annual),
        "residual_volatility": float(residual.std(ddof=1) * annual),
        "note": BASIS_NOTE,
    }


def model_implied_hedge(*, spot_price: float, put_strike: float, put_premium: float, futures_entry: float,
                        years: float, rate: float, dividend_yield: float, volatility: float) -> dict:
    """Model prices next to the manual quotes, plus a parity check and a strike ladder."""
    model = black_scholes(spot_price, put_strike, years, rate, dividend_yield, volatility)
    fair_futures = futures_fair_value(spot_price, years, rate, dividend_yield)
    # The call that would make the manual put consistent with parity at the same rate and yield.
    parity_call = put_premium + spot_price * exp(-dividend_yield * years) - put_strike * exp(-rate * years)
    return {
        "inputs": {"spot_price": spot_price, "put_strike": put_strike, "years": years, "rate": rate,
                   "dividend_yield": dividend_yield, "volatility": volatility},
        "model": {"put": model["put"], "call": model["call"], "put_delta": model["put_delta"],
                  "futures": fair_futures,
                  "parity_gap": parity_gap(model["call"], model["put"], spot_price, put_strike, years, rate, dividend_yield)},
        "quotes": {"put": put_premium, "futures": futures_entry,
                   "put_vs_model": put_premium - model["put"], "futures_vs_fair": futures_entry - fair_futures,
                   "parity_call": parity_call},
        "ladder": strike_ladder(spot_price, years, rate, dividend_yield, volatility),
        "assumptions": PRICING_ASSUMPTIONS,
    }
