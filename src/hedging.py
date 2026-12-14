"""Compare three expiration P&L profiles for one long underlying unit."""
from math import isfinite


MIN_HEDGE_PRICE = 0.01
MAX_HEDGE_PRICE = 1_000_000.0
HEDGE_DEFAULTS = {
    "spot_price": 100.0,
    "put_strike": 95.0,
    "put_premium": 2.0,
    "futures_entry": 100.0,
    "expiry_price": 80.0,
    "hedge_percent": 100.0,
}
HEDGE_LABELS = {
    "unhedged": "Unhedged",
    "protective_put": "Protective put",
    "short_futures": "Short futures",
}
HEDGE_ASSUMPTIONS = (
    "One long underlying unit in USD. The put and futures reference the same underlying "
    "and settle at the same expiry price. P&L includes the put premium and excludes "
    "dividends, fees, financing, interim margin requirements, and contract rounding."
)


def compare_hedges(
    *, spot_price: float, put_strike: float, put_premium: float,
    futures_entry: float, expiry_price: float, hedge_percent: float,
) -> dict:
    """Return net P&L per underlying unit at a selected price and along the curve."""
    positive_prices = (spot_price, put_strike, futures_entry)
    nonnegative_prices = (put_premium, expiry_price)
    if not all(isfinite(price) and MIN_HEDGE_PRICE <= price <= MAX_HEDGE_PRICE for price in positive_prices):
        raise ValueError("Starting price, strike, and futures entry price must be between $0.01 and $1,000,000.")
    if not all(isfinite(price) and 0 <= price <= MAX_HEDGE_PRICE for price in nonnegative_prices):
        raise ValueError("Premium and expiry price must be between $0 and $1,000,000.")
    if not isfinite(hedge_percent) or not 0 <= hedge_percent <= 100:
        raise ValueError("Hedge coverage must be between 0% and 100%.")
    coverage = hedge_percent / 100

    def payoff(price: float) -> dict[str, float]:
        underlying_pnl = price - spot_price
        return {
            "expiry_price": price,
            "unhedged": underlying_pnl,
            "protective_put": underlying_pnl + coverage * (max(put_strike - price, 0) - put_premium),
            "short_futures": (1 - coverage) * underlying_pnl + coverage * (futures_entry - spot_price),
        }

    # Every payoff is piecewise linear. Include the strike exactly to preserve the kink.
    upper = max(1.5 * spot_price, 1.15 * max(put_strike, futures_entry, expiry_price))
    curve_prices = sorted({0.0, spot_price, put_strike, futures_entry, expiry_price, upper})
    return {
        "scenario": payoff(expiry_price),
        "curve": [payoff(price) for price in curve_prices],
        "assumptions": HEDGE_ASSUMPTIONS,
    }
