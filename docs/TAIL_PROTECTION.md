# What has crash protection cost?

**Question.** Suppose that from 1990 to 2025 you had bought a one-month put on the US stock market every month, to protect against crashes. What would that protection have cost, and how much of the falls would it have avoided?

## Method

At each month-end the portfolio holds the market and buys a one-month European put on it. The put expires at the next month-end and a new one is bought.

- **Underlying:** the US stock market's total return, from the Kenneth R. French Data Library (value-weighted CRSP stocks, market excess return plus the Treasury-bill rate). Because it is a total-return index, the option has no dividend yield.
- **Price:** Black–Scholes (`hedge_pricing.black_scholes`), with:
  - volatility = that day's VIX / 100;
  - rate = the French library's one-month Treasury-bill rate, as a continuous rate;
  - term = calendar days to the next month-end, divided by 365.
- **What VIX is:** Cboe's methodology defines VIX as the market's expectation of 30-day S&P 500 volatility, from S&P 500 option prices, quoted as 100 × an annualised standard deviation.
- **Funding:** the premium comes out of the portfolio. With value V, the portfolio holds n units of the market and n puts, where n(S + P) = V. The month's hedged return is (S_T + max(K − S_T, 0)) / (S + P) − 1.
- **Strikes:** 100%, 95% and 90% of the market level.
- **Implied vs realised:** each month's VIX is compared with the annualised standard deviation of the market's daily returns over the following month.

## Results (February 1990 – December 2025, 431 months)

| Strategy | Premium per year | Paid back per $1 of premium | Months it paid out | Yearly growth | Worst fall | Worst month |
|---|---:|---:|---:|---:|---:|---:|
| Market only | — | — | — | 11.2% | −50.2% | −17.2% |
| Puts at 100% | 25.6% | $0.60 | 34% | 1.2% | −51.6% | −6.2% |
| Puts at 95% | 6.9% | $0.49 | 9% | 7.7% | −45.2% | −8.9% |
| Puts at 90% | 1.6% | $0.28 | 1% | 9.9% | −50.9% | −11.2% |

| Episode | Market only | Puts at 100% | Puts at 95% | Puts at 90% |
|---|---:|---:|---:|---:|
| Dot-com bust (Mar 2000 – Oct 2002) | −40.2% | −26.5% | −39.1% | −44.1% |
| Global financial crisis (Oct 2007 – Mar 2009) | −45.7% | −33.0% | −41.4% | −47.3% |
| Covid crash (Jan – Mar 2020) | −20.1% | −6.3% | −12.3% | −18.1% |
| 2022 rate shock (Dec 2021 – Sep 2022) | −24.9% | −12.7% | −21.2% | −26.7% |

VIX was above the following month's realised volatility in 84% of months. It averaged 19.5 against 15.5 realised, a gap of 4.0 points.

**What this shows**

- **Protection paid back well under its cost.** At every strike the puts returned less than they cost, from 60 cents per dollar at the money down to 28 cents at 90%. The reason is the gap between implied and realised volatility: VIX usually prices in more volatility than follows.
- **Monthly puts protect against sharp months, not slow bear markets.** The worst month falls from −17.2% to −8.9% with 95% puts, but the worst overall fall improves only from −50.2% to −45.2%. Each month the strike resets below the new, lower level, so a decline spread over many months is never covered. In the dot-com bust, 95% puts saved about one percentage point.
- **Constant protection can make the worst fall deeper.** At the money, the steady premium bleed compounds: the worst fall is −51.6%, deeper than holding the market alone, and growth drops to 1.2% a year.
- **The costs here are a lower bound.** See the limits below.

## Limits

- **Skew.** VIX describes options near the money. Out-of-the-money puts trade at higher implied volatility, so these premiums understate the real cost, most of all for the 90% strike.
- **Trading costs.** No bid-ask spreads, commissions or margin are included.
- **Index mismatch.** The market here is all US stocks, while VIX is measured on S&P 500 options. The two move closely but not identically.
- **Month-end drawdowns.** Drawdowns use month-end values, so falls and recoveries within a month are missed.
- **One design.** This tests one simple, always-on design. Longer-dated puts, put spreads or protection bought only at times are different strategies.

## Data and rights

- **VIX:** Chicago Board Options Exchange, CBOE Volatility Index: VIX [VIXCLS], retrieved from [FRED](https://fred.stlouisfed.org/series/VIXCLS), Federal Reserve Bank of St. Louis. FRED marks the series as copyrighted, citation required. It is downloaded on demand into the git-ignored `data/cache/` folder and never committed.
- **Market and Treasury-bill rate:** [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html), Tuck School of Business at Dartmouth. Cached the same way and never redistributed.
- **VIX definition:** [Cboe VIX methodology](https://cdn.cboe.com/api/global/us_indices/governance/VIX_Methodology.pdf).

Code: `src/tail_protection.py`; endpoint `/api/tail-protection`; React card on the Stress test page; Streamlit section in the Stress lab tab.
