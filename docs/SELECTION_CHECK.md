# Selection check: probabilistic and deflated Sharpe ratios

**Question.** The walk-forward study tries seven allocation rules and highlights the best. The best of several rules looks good partly by luck. After allowing for that, how confident can we be that the winner's true Sharpe ratio beats cash?

## Method

**Probabilistic Sharpe ratio (PSR).** From Bailey and López de Prado (2012), *The Sharpe Ratio Efficient Frontier*, Journal of Risk (2012), Eq. (11):

```latex
\widehat{PSR}(SR^*) = Z\left[\frac{(\widehat{SR} - SR^*)\sqrt{n-1}}{\sqrt{1 - \hat\gamma_3 \widehat{SR} + \frac{\hat\gamma_4 - 1}{4}\widehat{SR}^2}}\right]
```

- SR is the per-period (daily) Sharpe ratio of returns above the cash rate, not annualised.
- n is the number of daily returns.
- γ₃ is skewness and γ₄ is kurtosis (3 for a Normal distribution, not excess kurtosis).
- Z is the standard Normal distribution function.

Negative skewness and fat tails widen the uncertainty, so they lower the PSR.

**Deflated Sharpe ratio (DSR).** From Bailey and López de Prado (2014), *The Deflated Sharpe Ratio*, Journal of Portfolio Management (2014), Eq. (1)–(2). The DSR is the PSR of the selected rule against SR₀, the Sharpe ratio the best of N skill-less trials would be expected to show by luck:

```latex
\widehat{SR}_0 = \sqrt{V[\{\widehat{SR}_n\}]}\left((1-\gamma)Z^{-1}\left[1-\frac{1}{N}\right] + \gamma Z^{-1}\left[1-\frac{1}{N}e^{-1}\right]\right)
```

- V is the variance of the trials' daily Sharpe ratios.
- γ ≈ 0.5772 is the Euler–Mascheroni constant.

**Correlated trials.** The rules overlap heavily. The paper's Appendix 3 interpolates an implied number of independent trials from the average off-diagonal correlation ρ: N̂ = ρ + (1 − ρ)M. The app shows both the counted and the implied figure. The approximation is meant for many trials; below about two it turns negative, so the bar is floored at zero (the best of skill-less trials is never expected to score below zero).

**Check.** The code reproduces the paper's worked example: annual SR 2.5 over five daily years, V = 1/2, skewness −3, kurtosis 10. It gives SR₀ = 0.1132 and a DSR of 0.90 after 100 trials, 0.9505 after 46 trials, and 0.9505 after 88 trials with Normal returns (`tests/test_sharpe_inference.py`).

## Results

The study uses the defaults: 126-day training window, monthly rebalancing, 10 bps costs, seven rules.

| Data | Best rule | Annual Sharpe | PSR | DSR, 7 rules | Average correlation | DSR, implied independent rules | Rules it survives at 95% |
|---|---|---:|---:|---:|---:|---:|---:|
| SPY, IEF, GLD, 2018–2025 (1,884 days) | Equal weight | 1.03 | 99.7% | 96.9% | 0.92 | 99.6% (1.5 rules) | 13 |
| 12 US industry portfolios, 2000–2025 (6,413 days) | Minimum volatility | 0.49 | 99.3% | 99.1% | 0.95 | 99.3% (1.3 rules) | More than 1,000,000 |

**What this shows**

- **The deflation bites when rules disagree.** On the three funds, the rules' annual Sharpe ratios spread by 0.25. The bar the best rule must clear rises to an annual Sharpe of 0.35 after seven tries. Equal weight still clears it, but with 14 or more independent rules of this spread it would not.
- **When rules agree, choosing costs nothing, but the choice barely matters either.** On the industry portfolios, all seven Sharpe ratios lie between 0.46 and 0.49. The winner survives any realistic number of trials. That says the equity premium is real, not that minimum volatility is better.
- **Counting trials honestly matters more than the formula.** The seven rules here are only those in the final study. Earlier versions and parameter choices are not counted, so these DSRs are upper bounds.

The SPY/IEF/GLD prices come from Yahoo Finance through `yfinance` and are not committed, because redistribution rights are not established. The French industry returns come from the [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html), and the cash rate is its average one-month Treasury-bill rate over the period (1.89% a year).

## Limits

- The test is whether the winner beats cash, not whether it beats equal weight. The scorecard's paired bootstrap interval covers that comparison.
- V is estimated from seven Sharpe ratios, so the threshold is itself uncertain.
- The formulas treat daily returns as independent. Volatility clustering makes the true uncertainty somewhat larger.
- The implied number of independent trials is a simple interpolation, as the paper itself notes.

## Sources

- Bailey, D. H. and López de Prado, M. (2012). The Sharpe Ratio Efficient Frontier. *Journal of Risk*. [Author copy](https://www.davidhbailey.com/dhbpapers/sharpe-frontier.pdf)
- Bailey, D. H. and López de Prado, M. (2014). The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and Non-Normality. *Journal of Portfolio Management*. [Author copy](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf)
