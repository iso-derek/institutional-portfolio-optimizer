# Hedge Comparison Lab: model-implied pricing

The Stress lab's hedge comparison shows three kinds of number and keeps them apart.

| Kind | Where it comes from | Used for |
|---|---|---|
| **Expiry payoffs** | `hedging.compare_hedges`, from your manual quotes | The payoff chart. No pricing model involved. |
| **Your quotes** | The put premium and futures entry price you type | Compared with the model, never overwritten |
| **Model-implied prices** | `hedge_pricing.py` | A reference point for judging the quotes |

## Model-implied prices

- **European options:** Black–Scholes with a continuous dividend yield `q`.
  - Volatility is the annualised standard deviation of the hedge index's daily returns over the selected period. The hedge index is the benchmark.
  - The rate is `ln(1 + risk-free)`, using the risk-free rate from the settings.
- **Futures fair value:** cost of carry, `F = S·e^((r − q)T)`. There are no storage costs, margin or financing frictions.
- **Put–call parity:** `C − P = S·e^(−qT) − K·e^(−rT)` under the same `r`, `q` and `T`.
  - The model's prices satisfy it exactly; a test checks this.
  - The page also shows the *parity-implied call*: the call price that would be consistent with your put quote. A quote far from the model can then be judged against an internally consistent alternative.
- **Strike ladder:** model put premiums from 70% to 105% of the index level, against the worst loss at expiry, `K − S − premium`. Lower strikes cost less but protect less.

Historical volatility is not implied volatility. Market put quotes, especially at low strikes, usually price in more volatility than history shows.

## Basis risk

The options and futures are written on the hedge index, not on your portfolio. The page reports:
- the hedge ratio, as the beta of daily portfolio returns on index returns;
- hedge effectiveness, ρ²;
- the annualised volatility left unhedged at that ratio.

A portfolio that tracks the index loosely keeps much of its risk even with a "full" hedge. Past co-movement can break down in a crisis.

Both apps use the same code:
- React: `/api/hedge/model` and `web/src/components/HedgePricing.tsx`.
- Streamlit: the Stress lab tab in `app.py`.
