# Portfolio Lab

**Does a portfolio rule still look good once you measure it honestly: out of sample, after costs, against a fair benchmark, and with the cost of protecting it priced in?**

Portfolio Lab builds and analyses multi-asset portfolios. It also tests allocation rules walk-forward and prices hedges, keeping three kinds of number apart: model-implied prices, your own quotes, and payoffs at expiry. It is built to show where an attractive in-sample result stops holding up.

> Educational and research project. It does not provide investment advice.

## What it does today

| Area | What is implemented | Where |
|---|---|---|
| Performance | CAGR, volatility, Sharpe and Sortino ratios, maximum drawdown, and returns by asset that reconcile to the portfolio return. Benchmark comparison: beta, Jensen's alpha, tracking error and information ratio over aligned dates. | `src/analytics.py`, Performance page |
| Risk | Historical and parametric VaR, CVaR at 95/97.5/99%, rolling volatility, beta, tracking error and drawdown | `src/analytics.py`, Risk page |
| Diversification | Capital weight vs. risk contribution, effective number of holdings, covariance-based diversification ratio | Diversification page |
| Optimisation | Solved long-only efficient frontier with numerical constraint checks; minimum-volatility and maximum-Sharpe portfolios. Random portfolios are shown for context only. | `src/modelling.py`, Optimise page |
| Walk-forward research | Seven rules: equal weight, minimum volatility (plain, capped and shrunk), shrinkage risk parity, static and volatility-adaptive defensive risk parity. Each is fitted only on earlier data, with drifting weights, trading costs and paired block-bootstrap intervals. Solver failures are recorded, not hidden. | `src/research.py`, `src/robust_allocations.py`, [protocol](docs/RESEARCH_PROTOCOL.md) |
| Selection check | Probabilistic Sharpe ratio for every walk-forward rule, and the deflated Sharpe ratio of the best one: the chance its true Sharpe ratio beats cash once the number of rules tried is allowed for. Also shows the implied number of independent rules from their average correlation, and how many rules the winner could survive at 95%. Checked against the worked example in the original paper. | `src/sharpe_inference.py`, Backtest page, [selection check](docs/SELECTION_CHECK.md) |
| Stock–bond regimes | Rolling 36-month correlation between US stocks and a 10-year Treasury (built from FRED yields) since 1962, its link to inflation, and 60/40 against volatility-matched risk parity, including 2022. | `src/stock_bond.py`, Diversification page, [stock–bond regimes](docs/STOCK_BOND.md) |
| Cost of protection | Rolling one-month puts on the US market since 1990, priced by Black–Scholes with that day's VIX, at three strikes. Shows the premium paid, what the puts paid back, growth and drawdowns with and without them, four crisis episodes, and how often VIX exceeded the volatility that followed. | `src/tail_protection.py`, Stress test page, [cost of protection](docs/TAIL_PROTECTION.md) |
| Stress testing | First-order shocks: equities, a parallel yield shift through modified duration, FX, and inflation's effect on purchasing power | `src/stress.py`, Stress test page |
| Hedging | Protective put vs. short futures at expiry, using your quotes. Model-implied European options (Black–Scholes with dividend yield), futures fair value by cost of carry, a put–call parity check, a strike ladder of premium against worst loss, and basis risk between your portfolio and the hedge index. | `src/hedging.py`, `src/hedge_pricing.py`, [hedge pricing](docs/HEDGE_PRICING.md) |

## Data

| Source | What it is | Use |
|---|---|---|
| **Kenneth R. French Data Library** | Real daily returns for 12 US industry portfolios from July 1926, built from CRSP data, with the US market as benchmark | Downloaded on demand into git-ignored `data/cache/`; never redistributed. Cite: Kenneth R. French, Data Library, Tuck School of Business at Dartmouth. |
| **Yahoo Finance** (via `yfinance`) | Adjusted ETF and stock prices | Personal use only. Not committed, because redistribution rights are not established. |
| **10-year Treasury yield and CPI** (Federal Reserve and BLS, via FRED) | Daily DGS10 from 1962; monthly CPI-U | Downloaded on demand into git-ignored `data/cache/`; cite each series as FRED suggests. |
| **VIX** (Cboe, via FRED) | Daily 30-day implied volatility of the S&P 500 from 1990 | Downloaded on demand into git-ignored `data/cache/`; copyrighted by Cboe, so never committed. Cite: Chicago Board Options Exchange, CBOE Volatility Index: VIX [VIXCLS], retrieved from FRED. |
| **Deterministic demo** | Fictional correlated prices | Opens by default so the app works offline; labelled as synthetic everywhere |

## Results so far

From a real-data walk-forward run on SPY, IEF and GLD, 2018–2025, 10 bps trading costs, recorded in [research results](docs/RESEARCH_RESULTS.md):

| Rule | Net CAGR | Volatility | Max drawdown |
|---|---:|---:|---:|
| Equal weight | 11.67% | 9.18% | −17.02% |
| Minimum volatility | 4.01% | 6.51% | −19.86% |
| Static defensive risk parity | 5.52% | 3.89% | −8.37% |

- Equal weight had the best return and Sharpe ratio. The more sophisticated rules did not beat it over this period.
- Minimum volatility cut volatility but not drawdown. Its worst loss was deeper than equal weight's.
- **Allowing for the seven rules tried** (deflated Sharpe ratio): equal weight's Sharpe ratio of 1.03 has a 96.9% chance of genuinely beating cash, above the 95% bar. It would no longer clear the bar after 14 independent rules with the same spread of results. On 12 US industry portfolios from 2000 to 2025, the seven rules' Sharpe ratios lie within 0.46 to 0.49, so picking the best costs almost nothing, but the choice also barely matters. See [selection check](docs/SELECTION_CHECK.md).
- **Bonds hedged stocks only from 2000 to 2022.** The 36-month stock–bond correlation was negative from November 2000 to July 2022 and positive in most other months since the late 1960s. It averaged 0.28 when trailing inflation was above 3% and −0.15 below. In 2022 stocks and 10-year Treasuries both fell in 7 of 12 months; 60/40 lost 18.2% and volatility-matched risk parity, holding mostly bonds at 1.65× leverage, lost 28.6%. See [stock–bond regimes](docs/STOCK_BOND.md).
- **Crash protection did not pay for itself.** From 1990 to 2025, buying a one-month put 5% below the US market every month cost 6.9% of the portfolio a year and paid back 49 cents per dollar. Yearly growth fell from 11.2% to 7.7%, while the worst fall improved only from −50.2% to −45.2%: monthly puts cushion sharp months, not slow bear markets. VIX exceeded the next month's realised volatility in 84% of months. These costs are a lower bound, because Black–Scholes with VIX ignores the skew. See [cost of protection](docs/TAIL_PROTECTION.md).
- The test covers one period and three funds that exist today (so it has survivorship bias), and the deflated Sharpe ratio counts only the seven rules in the final study, not earlier versions. Treat the results as exploratory.

## Run it

Requires Python 3.12+ (and Node.js 20+ for the web app).

**Web app (main interface):** React and TypeScript on a FastAPI backend.

```bash
pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
python -m uvicorn api.main:app --port 8000
```

Then open http://localhost:8000. Edit holdings, strategy, dates, amount and benchmark from the **Edit portfolio** drawer. For live reloading, run `python -m uvicorn api.main:app --reload --port 8000` and `cd web && npm run dev`, then open http://localhost:5173.

**Streamlit research view:** on Windows, double-click `Start.cmd` or run `py -3.13 launch.py`. Elsewhere, run `streamlit run app.py`. See the [quick start](docs/QUICKSTART.md) and [clean install notes](docs/CLEAN_INSTALL.md).

**Tests and reproducible research runs:**

```bash
python -m unittest discover -s tests -v
python scripts/run_research.py                 # synthetic demonstration
python launch.py research --live               # fresh real-data acquisition
```

## Architecture

```text
src/      shared, tested finance code (metrics, optimisation, walk-forward research, stress, hedge pricing)
api/      FastAPI endpoints that call src/ and serve the built React app
web/      React + TypeScript front end (the product interface)
app.py    Streamlit research view on the same src/ code
tests/    numerical, API and Streamlit tests (run in CI on Linux and Windows, Python 3.12 and 3.13)
docs/     methods, conventions, assumptions and recorded results
```

**Interface policy:** React is the product interface and gets every feature in full. Streamlit is a lean research view: it keeps its existing pages and shows new results as simple tables and charts.

**Conventions:**
- CAGR is geometric.
- Sharpe uses arithmetic daily excess returns.
- VaR and CVaR are one-day figures, with losses shown as positive numbers.
- The descriptive pages assume fixed weights rebalanced daily, with no costs. Only the walk-forward research models drifting weights and costs.
- Everything is in USD with no FX conversion.

[Course applications](docs/COURSE_APPLICATIONS.md) has the full formulas and worked examples.

## Methods and limits

- [Research protocol](docs/RESEARCH_PROTOCOL.md), [recorded results](docs/RESEARCH_RESULTS.md) and [confirmatory study design](docs/CONFIRMATORY_STUDY.md). The holdout is designed but not yet run, because a licensed point-in-time universe is needed first.
- [Selection check](docs/SELECTION_CHECK.md): probabilistic and deflated Sharpe ratios, with the formulas and their limits.
- [Stock–bond regimes](docs/STOCK_BOND.md): when bonds hedged stocks since 1962, the inflation link and 2022, with the bond series checked against Damodaran.
- [Cost of protection](docs/TAIL_PROTECTION.md): monthly puts priced with VIX since 1990, with the method and its limits.
- [Hedge pricing](docs/HEDGE_PRICING.md): Black–Scholes uses historical, constant volatility, so the model prices are illustrations, not quotes.
- [Course applications](docs/COURSE_APPLICATIONS.md) and [development status](docs/DEVELOPMENT_STATUS.md)

## Roadmap

The Phase 3 studies are done. The cross-project roadmap and the record of which concepts have been learned and applied live in the [Fintech Research Lab hub](https://github.com/iso-derek/fintech-research-lab).

## Author

Derek Ohimai Isokpehi · [GitHub](https://github.com/iso-derek)
