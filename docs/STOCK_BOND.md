# When do bonds hedge stocks?

**Question.** A 60/40 portfolio relies on bonds rising when stocks fall. How often has that held since 1962, what does it depend on, and how did 60/40 and risk parity fare in 2022, when it failed?

## Method

- **Stocks:** the US stock market's monthly total return, from the Kenneth R. French Data Library (daily returns compounded into months).
- **Bonds:** a constant-maturity 10-year US Treasury, built from yields.
  - Each month-end, a new 10-year par bond is bought at that day's yield (FRED DGS10).
  - It is repriced one month later at the new yield, with semiannual coupons.
  - The monthly return is the full price change: coupon accrual plus the effect of the yield change.
- **Inflation:** year-on-year change in CPI-U (FRED CPIAUCSL), averaged over the same trailing window as the correlation.
- **Correlation:** Pearson correlation of the last 36 monthly stock and bond returns.
- **60/40:** 60% stocks and 40% bonds, rebalanced monthly.
- **Risk parity:** each asset weighted by the inverse of its trailing 36-month volatility, then levered so the portfolio's trailing volatility matches 60/40's.
  - Borrowing is at the Treasury-bill rate, and leverage is capped at 3×.
  - Weights and leverage use only data available before each month starts. A test changes a future return and checks that past leverage stays the same.

## Checking the bond series

Damodaran's annual "US T. Bond (10-year)" returns ([Historical Returns on Stocks, Bonds and Bills](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histretSP.html), updated January 2026) are an independent series. I compared 14 years against them:
- **Agreement:** correlation 0.996, average absolute gap 0.8 percentage points.
- **2022:** −16.4% here against −17.8%.
- **2008:** 20.4% here against 20.1%.

The largest gaps are about 2 points, in 1966, 1974 and 1987. Damodaran's page does not describe his method. My series reprices monthly, so it reinvests coupons at the new yields each month, which may explain the gaps.

## Results (US data, February 1962 – December 2025)

**The correlation has two long regimes.**
- **Same direction:** the rolling correlation was positive in nearly every month from the late 1960s to October 2000, averaging 0.25 to 0.37 over those stretches.
- **Opposite directions:** it was negative from November 2000 to July 2022, averaging −0.35. This is when bonds hedged stocks.
- **Since August 2022:** positive again, averaging 0.51.

| Decade | Stock–bond correlation | Average inflation |
|---|---:|---:|
| 1960s (95 months) | 0.17 | 2.6% |
| 1970s | 0.33 | 7.1% |
| 1980s | 0.26 | 5.6% |
| 1990s | 0.30 | 3.0% |
| 2000s | −0.25 | 2.6% |
| 2010s | −0.49 | 1.8% |
| 2020s (72 months) | 0.29 | 4.0% |

**The regimes line up with inflation.**
- The rolling correlation and trailing inflation have a correlation of 0.51.
- When trailing inflation was above 3%, the stock–bond correlation averaged 0.28. Below 3%, it averaged −0.15.
- The 1990s are the exception: inflation was low but the correlation was positive. Inflation is not the whole story.

**Bonds diversify more when they hedge.**
- When the correlation was negative, the 60/40 mix had 28% less volatility than the weighted average of its parts.
- When it was positive, the saving was 14%.

**2022.** Stocks fell 20.0% and the 10-year Treasury 16.4%. Both fell in 7 of 12 months, and their correlation that year was 0.59.

| Portfolio | 2022 return | 2022 worst fall | Yearly growth, Feb 1968 – Dec 2025 | Worst fall, full period |
|---|---:|---:|---:|---:|
| Stocks | −20.0% | −24.9% | 10.7% | −50.2% |
| 10-year Treasury | −16.4% | −18.4% | 6.1% | −26.1% |
| 60/40 | −18.2% | −21.6% | 9.3% | −30.2% |
| Risk parity | −28.6% | −30.7% | 9.0% | −31.0% |

**Why risk parity did worst in 2022.**
- Risk parity sizes positions by past volatility. After two decades of calm bonds, it held 72% bonds before leverage and ran 1.65× leverage on average in 2022.
- The calm asset was the one that fell, and leverage magnified the loss.
- Over the full period, risk parity and 60/40 grew at similar rates: 9.0% and 9.3% a year.

## Limits

- **The bond is a model.** It is a constant-maturity 10-year Treasury built from yields, not a traded fund.
- **Leverage is cheaper here than in reality.** Risk parity borrows at the Treasury-bill rate with no other financing or trading costs.
- **The estimates are rough.** Correlations from 36 monthly returns are noisy, and month-end data misses moves within a month.
- **Regimes are described, not predicted.** The regime split uses the trailing correlation including the current month.
- **Correlation is not causation.** Inflation and the stock–bond correlation moving together does not show that one causes the other.

## Data and rights

- **10-year yield:** Board of Governors of the Federal Reserve System (US), Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity, Quoted on an Investment Basis [DGS10], retrieved from [FRED](https://fred.stlouisfed.org/series/DGS10), Federal Reserve Bank of St. Louis.
- **CPI:** U.S. Bureau of Labor Statistics, Consumer Price Index for All Urban Consumers: All Items in U.S. City Average [CPIAUCSL], retrieved from [FRED](https://fred.stlouisfed.org/series/CPIAUCSL).
- **Rights:** FRED tags both series "Public Domain: Citation Requested", but the series pages also show a banner calling the graph data copyrighted. Because of that conflict, the files are downloaded on demand into the git-ignored `data/cache/` folder and not committed.
- **Market and Treasury-bill rate:** [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html), cached the same way.

Code: `src/stock_bond.py`; endpoint `/api/stock-bond`; React card on the Diversification page; Streamlit section in the Diversification tab.
