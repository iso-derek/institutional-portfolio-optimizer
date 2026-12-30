"""Streamlit dashboard for institutional portfolio optimisation."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import sys
import hashlib
import io
import json
import zipfile

import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.append(str(SRC_DIR))

from analytics import portfolio_metrics, portfolio_returns  # noqa: E402
from hedge_pricing import basis_risk, model_implied_hedge  # noqa: E402
from data_generation import DEFAULT_TICKERS, fetch_price_data, generate_synthetic_prices  # noqa: E402
from modelling import (black_litterman_placeholder, efficient_frontier,
                       maximum_sharpe_portfolio, minimum_volatility_portfolio,
                       monte_carlo_simulation)  # noqa: E402
from preprocessing import calculate_returns, clean_prices, normalize_weights  # noqa: E402
from research import walk_forward_study
from sharpe_inference import deflated_sharpe_study
import tail_protection
import stock_bond
from french_data import daily_returns as french_daily_returns
from stress import stress_portfolio  # noqa: E402
from hedging import HEDGE_DEFAULTS, HEDGE_LABELS, MAX_HEDGE_PRICE, MIN_HEDGE_PRICE, compare_hedges  # noqa: E402
from visualisation import allocation_chart, correlation_heatmap, efficient_frontier_chart, line_chart  # noqa: E402
from table_labels import table_config  # noqa: E402

st.set_page_config(page_title="Institutional Portfolio Optimizer", layout="wide")


@st.cache_data(show_spinner=False, ttl=3600, max_entries=20)
def load_data(tickers: tuple[str, ...], start: date, end: date, data_mode: str):
    # Dashboard views must not overwrite the checked-in dataset.
    if data_mode == "Deterministic demonstration":
        prices = generate_synthetic_prices(list(tickers), start=start, end=end)
        prices.attrs.update(
            source="synthetic",
            synthetic=True,
            price_basis="fictional prices",
            fallback_reason="User selected the deterministic demonstration dataset.",
            requested_tickers=list(tickers),
            unavailable_tickers=[],
        )
        return prices
    return fetch_price_data(list(tickers), start=start, end=end, save_path=None)


@st.cache_data(show_spinner=False, max_entries=20)
def compare_allocations(returns: pd.DataFrame, risk_free_rate: float):
    return {"Maximum Sharpe": maximum_sharpe_portfolio(returns, risk_free_rate),
            "Minimum Volatility": minimum_volatility_portfolio(returns, risk_free_rate)}


@st.cache_data(show_spinner=False, max_entries=20)
def simulate_allocations(returns: pd.DataFrame, risk_free_rate: float):
    return monte_carlo_simulation(returns, n_portfolios=2000, risk_free_rate=risk_free_rate)


@st.cache_data(show_spinner=False, max_entries=20)
def solve_frontier(returns: pd.DataFrame, risk_free_rate: float):
    return efficient_frontier(returns, n_points=30, risk_free_rate=risk_free_rate)


@st.cache_data(show_spinner=False, max_entries=10)
def run_research(returns: pd.DataFrame, lookback: int, rebalance_every: int, cap: float, cost: float, risk_free_rate: float, confidence: float, extended: bool = True, trigger: float = 1.25, defensive: float = .5):
    return walk_forward_study(returns, lookback, rebalance_every, cap, cost, risk_free_rate, confidence, extended, trigger, defensive)


def fmt_pct(value: float) -> str:
    return f"{value:.2%}" if np.isfinite(value) else "N/A"


def fmt_num(value: float) -> str:
    return f"{value:.2f}" if np.isfinite(value) else "N/A"


st.title("Institutional Portfolio Optimizer")
st.caption("Portfolio construction, diversification and historical risk. Educational analysis, not investment advice.")

with st.sidebar:
    st.header("Portfolio Inputs")
    data_mode = st.selectbox(
        "Data mode",
        ["Deterministic demonstration", "Yahoo Finance adjusted prices"],
        help="The demonstration is reproducible and fictional. Yahoo Finance requires provider access and may be unavailable or rate-limited.",
    )
    tickers_text = st.text_input("Portfolio tickers", ", ".join(DEFAULT_TICKERS))
    benchmark = st.text_input("Benchmark ticker", "SPY", help="Compared separately. Only invested in if also entered under portfolio tickers. Leave blank for no benchmark.").strip().upper()
    start_date = st.date_input("Start date", date.today() - timedelta(days=365 * 5))
    end_date = st.date_input("End date", date.today())
    initial_value = st.number_input("Portfolio value (USD)", min_value=1.0, max_value=1e12, value=100000.0, step=1000.0)
    risk_free_rate = st.number_input("Assumed annual risk-free rate (%)", min_value=0.0, max_value=20.0, value=2.0, step=0.25) / 100
    confidence = st.selectbox("One-day tail confidence", [0.95, 0.975, 0.99], format_func=lambda x: f"{x:.1%}")
    method = st.selectbox("Allocation method", ["Equal weight", "Maximum Sharpe", "Minimum Volatility", "Historical-return tilt (heuristic)"])
    st.caption("Use USD-quoted assets on a common trading calendar. No currency conversion is applied.")

tickers = tuple(dict.fromkeys(t.strip().upper() for t in tickers_text.replace(",", " ").split() if t.strip()))
if not tickers or len(tickers) > 20:
    st.error("Enter between 1 and 20 portfolio tickers.")
    st.stop()
if any(len(t) > 20 for t in tickers) or len(benchmark) > 20 or len(benchmark.split()) > 1 or "," in benchmark:
    st.error("Use individual ticker symbols and a single benchmark ticker.")
    st.stop()
if start_date >= end_date:
    st.error("Start date must be before end date.")
    st.stop()

requested = tuple(dict.fromkeys(tickers + ((benchmark,) if benchmark else ())))
try:
    raw_prices = load_data(requested, start_date, end_date, data_mode)
    provenance = raw_prices.attrs.copy()
    all_returns = calculate_returns(raw_prices)
    prices = clean_prices(raw_prices)
    available = [ticker for ticker in tickers if ticker in all_returns]
    if not available:
        raise ValueError("None of the portfolio assets have enough aligned observations.")
    returns = all_returns[available]
    benchmark_returns = all_returns[benchmark] if benchmark and benchmark in all_returns else None
except ValueError as exc:
    st.error(str(exc))
    st.stop()

if provenance.get("synthetic") is True:
    selected_demo = data_mode == "Deterministic demonstration"
    reason = ("the user selected reproducible fictional data"
              if selected_demo else "the market-data download failed")
    st.warning(f"SYNTHETIC DEMONSTRATION: {reason}. All prices and results below are simulated, not historical market performance.")
    with st.expander("About the demonstration data" if selected_demo else "Why is synthetic data being used?"):
        st.write(provenance.get("fallback_reason", "The provider did not supply usable adjusted prices."))
else:
    st.info("Source: Yahoo Finance via yfinance · adjusted close prices. Confirm provider data before relying on the analysis.")
missing = sorted(set(tickers) - set(available))
if missing:
    st.warning("Excluded due to missing or insufficient price history: " + ", ".join(missing))
if benchmark and benchmark_returns is None:
    st.warning(f"Benchmark {benchmark} is unavailable for this sample; benchmark metrics are omitted.")
st.caption(f"{len(returns):,} aligned daily returns · {prices.index[0]:%d %b %Y}–{prices.index[-1]:%d %b %Y} · 252 observations/year · fixed weights rebalanced daily · no costs or tax. Missing quotes are forward-filled for at most 3 observations before common-date alignment.")

optimised = compare_allocations(returns, risk_free_rate)
if method in optimised:
    result = optimised[method]
    weights = result["weights"]
    if not result["success"]:
        st.warning("The optimiser did not converge; equal weights are shown. " + result["message"])
elif method == "Historical-return tilt (heuristic)":
    weights = black_litterman_placeholder(returns)
    st.info("This is a historical-return tilt heuristic, not a Black–Litterman model.")
else:
    weights = normalize_weights(None, returns.columns)

metrics = portfolio_metrics(returns, weights, risk_free_rate, benchmark=benchmark, benchmark_returns=benchmark_returns, confidence=confidence)
opportunities = simulate_allocations(returns, risk_free_rate)
frontier = solve_frontier(returns, risk_free_rate)
st.subheader("Executive Summary")
kpis = [
    ("Historical CAGR", fmt_pct(metrics["annualized_return"])),
    ("Annualised volatility", fmt_pct(metrics["annualized_volatility"])),
    ("Sharpe ratio", fmt_num(metrics["sharpe_ratio"])),
    ("Sortino ratio", fmt_num(metrics["sortino_ratio"])),
    ("Beta vs benchmark", fmt_num(metrics["beta"])),
    ("Alpha vs benchmark", fmt_pct(metrics["benchmark_comparison"].get("alpha", np.nan))),
    ("Maximum drawdown", fmt_pct(metrics["max_drawdown"])),
    (f"1-day CVaR ({confidence:.1%})", fmt_pct(metrics["conditional_var"])),
]
with st.container(horizontal=True):
    for label, value in kpis:
        st.metric(label, value, border=True)
st.caption("Higher risk does not guarantee higher realised return. These are sample estimates, not forecasts.")

tab1, tab2, tab3, tab4, research_tab, stress_tab, tab5, tab6 = st.tabs(["Performance", "Risk", "Diversification", "Optimisation", "Research lab", "Stress lab", "Learning guide", "Data"])
with tab1:
    left, right = st.columns(2)
    comparison = metrics["benchmark_comparison"]
    if comparison:
        growth = comparison["growth"].rename(columns={"Benchmark": benchmark})
        frame = growth.rename_axis("Date").reset_index().melt("Date", var_name="Series", value_name="Value")
        growth_chart = px.line(frame, x="Date", y="Value", color="Series", title="Growth of $100 — same dates",
                               labels={"Value": "Value of $100 (USD)", "Series": ""})
        growth_chart.update_layout(legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "xanchor": "left", "x": 0})
        growth_chart.update_yaxes(tickprefix="$")
        left.plotly_chart(
            growth_chart,
            width="stretch",
            alt="Portfolio and benchmark growth from the same starting value",
        )
        with st.container(horizontal=True):
            st.metric("Portfolio total return", fmt_pct(comparison["portfolio_total_return"]), border=True)
            st.metric(f"{benchmark} total return", fmt_pct(comparison["benchmark_total_return"]), border=True)
            st.metric("Annualised tracking error", fmt_pct(comparison["tracking_error"]), border=True)
            st.metric("Information ratio", fmt_num(comparison["information_ratio"]), border=True)
            st.metric("Jensen-style alpha", fmt_pct(comparison["alpha"]), border=True)
        st.caption("Alpha is the annualised arithmetic CAPM residual on aligned daily observations. Tracking error and the information ratio use daily portfolio-minus-benchmark returns. All are in-sample estimates.")

        st.subheader("Rolling 63-observation risk")
        rolling = comparison["rolling"].rename(columns={
            "portfolio_volatility": "Portfolio volatility",
            "benchmark_volatility": f"{benchmark} volatility",
            "tracking_error": "Tracking error",
            "beta": "Beta",
            "maximum_drawdown": "Maximum drawdown",
        })
        roll_left, roll_right = st.columns(2)
        roll_left.line_chart(
            rolling[["Portfolio volatility", f"{benchmark} volatility", "Tracking error"]] * 100,
            y_label="Annualised rate (%)",
            alt="Rolling portfolio volatility, benchmark volatility, and tracking error",
        )
        roll_right.line_chart(
            rolling[["Beta"]],
            y_label="Beta",
            alt="Rolling portfolio beta versus the benchmark",
        )
        st.line_chart(
            rolling[["Maximum drawdown"]] * 100,
            y_label="Maximum drawdown (%)",
            alt="Rolling portfolio maximum drawdown",
        )
        st.caption("Each point uses only the trailing 63 aligned observations. Rolling estimates are descriptive and can change sharply as observations enter or leave the window.")
    else:
        left.plotly_chart(line_chart(metrics["cumulative_returns"], "Portfolio Cumulative Return", "Cumulative Return", percent=True), width="stretch", alt="Portfolio cumulative sample return")
    right.plotly_chart(allocation_chart(weights), width="stretch", alt="Current portfolio capital weights")
    frame = metrics["asset_cumulative_returns"].rename_axis("Date").reset_index().melt("Date", var_name="Asset", value_name="Cumulative Return")
    asset_chart = px.line(frame, x="Date", y="Cumulative Return", color="Asset", title="Asset Cumulative Returns")
    asset_chart.update_yaxes(tickformat=".0%")
    st.plotly_chart(
        asset_chart,
        width="stretch",
        alt="Cumulative sample return for each portfolio asset",
    )

    st.subheader("Reconciled return attribution")
    attribution = metrics["return_attribution"]
    attribution_table = attribution["by_asset"]
    with st.container(horizontal=True):
        st.metric("Compounded portfolio return", fmt_pct(attribution["portfolio_total_return"]), border=True)
        st.metric("Attribution sum", fmt_pct(attribution_table["compounded_return_contribution"].sum()), border=True)
        st.metric("Reconciliation residual", f"{attribution['reconciliation_residual']:.2e}", border=True)
    st.bar_chart(
        attribution_table.assign(contribution_pct=attribution_table["compounded_return_contribution"] * 100),
        x="asset",
        y="contribution_pct",
        x_label="Asset",
        y_label="Contribution to total return (%)",
        alt="Asset contributions that sum to compounded portfolio return",
    )
    st.dataframe(
        attribution_table,
        hide_index=True,
        width="stretch",
        alt="Reconciled return attribution by asset",
        column_config={
            "asset": st.column_config.TextColumn("Asset", pinned=True),
            "weight": st.column_config.NumberColumn("Fixed weight", format="percent"),
            "arithmetic_return_contribution": st.column_config.NumberColumn("Arithmetic contribution", format="percent"),
            "compounded_return_contribution": st.column_config.NumberColumn("Compounded contribution", format="percent"),
        },
    )
    st.caption("Compounded contribution allocates each observation's portfolio wealth change to assets using the fixed weights in force before that return. Contributions reconcile to total return under daily rebalancing, with no costs or tax.")

with tab2:
    loss_rows = pd.DataFrame([{"Measure": label, "Loss fraction": metrics[key], "USD equivalent": metrics[key] * initial_value}
        for label, key in [("Historical VaR", "historical_var"), ("Normal-model VaR", "parametric_var"), ("Historical CVaR / Expected Shortfall", "conditional_var")]])
    st.write(f"**One-day loss estimates at {confidence:.1%} confidence**")
    st.dataframe(loss_rows.style.format({"Loss fraction": "{:.2%}", "USD equivalent": "$"+"{:,.2f}"}), width="stretch", hide_index=True, alt="One-day portfolio loss estimates and dollar equivalents")
    st.caption(f"Positive values represent losses; negative values represent gains. VaR is a threshold, not a maximum loss. CVaR averages the {metrics['tail_observations']} sample returns at or below the historical quantile. Normal-model VaR assumes normally distributed returns.")
    if metrics["tail_observations"] < 20:
        st.warning("Fewer than 20 observations support this tail estimate. Treat it as statistically fragile, especially at high confidence.")
    left, right = st.columns(2)
    left.plotly_chart(line_chart(metrics["drawdown"], "Portfolio Drawdown", "Drawdown", percent=True), width="stretch", alt="Portfolio drawdown through the selected sample")
    right.plotly_chart(correlation_heatmap(metrics["correlation"]), width="stretch", alt="Pairwise correlation heatmap for portfolio assets")
    st.caption("Drawdown includes losses from the initial investment. Historical relationships can change during market stress.")

with tab3:
    st.subheader("Capital allocation is not risk allocation")
    diagnostic = metrics["diversification"]
    div_cols = st.columns(3)
    div_cols[0].metric("Largest holding", fmt_pct(diagnostic["largest_weight"]))
    div_cols[1].metric("Effective holdings", fmt_num(diagnostic["effective_holdings"]))
    div_cols[2].metric("Diversification reduction", fmt_pct(diagnostic["diversification_reduction"]))
    allocation_risk = diagnostic["allocation_vs_risk"]
    bars = allocation_risk[["asset", "weight", "risk_contribution"]].rename(columns={"weight": "Capital share", "risk_contribution": "Risk share"}).melt("asset", var_name="Measure", value_name="Share")
    fig = px.bar(bars, x="asset", y="Share", color="Measure", barmode="group", title="Share of capital versus share of portfolio variance",
                 labels={"asset": "Asset"})
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(fig, width="stretch", alt="Capital weights compared with portfolio variance contributions by asset")
    allocation_styled = allocation_risk.style.format({"weight": "{:.2%}", "risk_contribution": "{:.2%}", "risk_minus_weight": "{:+.2%}"})
    st.dataframe(allocation_styled, width="stretch", hide_index=True, alt="Capital allocation and risk contribution by asset",
                 column_config=table_config(allocation_styled, {"weight": st.column_config.Column("Capital share"),
                                                                "risk_contribution": st.column_config.Column("Risk share"),
                                                                "risk_minus_weight": st.column_config.Column("Risk minus capital share")}))
    finite_risk = allocation_risk.dropna(subset=["risk_contribution"])
    if not finite_risk.empty:
        top = finite_risk.loc[finite_risk["risk_contribution"].idxmax()]
        st.info(f"{top['asset']} holds {top['weight']:.1%} of capital and contributes {top['risk_contribution']:.1%} of sample portfolio variance. The difference reflects volatility and co-movement.")
    st.write(f"Average pairwise correlation among held assets: **{fmt_num(diagnostic['average_pairwise_correlation'])}**.")
    st.caption("Effective holdings = 1 / sum(weight²); this is not a count of independent risks. Diversification reduction compares portfolio volatility with the weighted average of individual volatilities, a hypothetical perfectly correlated reference. Risk contributions may be negative and are N/A at zero portfolio variance.")
    st.warning("More stocks alone do not ensure diversification. Sector, country, currency and shared business drivers can leave a portfolio concentrated. This version does not yet classify those economic exposures.")

    st.divider()
    st.subheader("When do bonds hedge stocks?")
    st.write("Rolling 36-month correlation between US stocks and a 10-year Treasury since 1962, its link to inflation, and how 60/40 and risk parity did in 2022.")
    if st.button("Run the stock–bond study"):
        try:
            with st.spinner("Rebuilding Treasury returns since 1962…"):
                market = french_daily_returns()
                st.session_state["stock_bond"] = stock_bond.stock_bond_study(
                    stock_bond.monthly_from_daily(market["MARKET"]), stock_bond.monthly_bond_returns(stock_bond.load_fred("DGS10")),
                    stock_bond.monthly_from_daily(market["RF"]), stock_bond.load_fred("CPIAUCSL"))
        except (OSError, ValueError) as exc:
            st.error(f"Bond, inflation or market data is unavailable right now: {exc}")
    sb = st.session_state.get("stock_bond")
    if sb:
        series = sb["series"].copy()
        series.index = series.index.to_timestamp()
        st.plotly_chart(px.line(series.rename(columns={"correlation": "Stock–bond correlation", "inflation": "Inflation (trailing average)"}).rename_axis("Month").reset_index()
                                .melt("Month", var_name="Series", value_name="Value"), x="Month", y="Value", color="Series",
                                title="36-month stock–bond correlation and trailing inflation"), width="stretch",
                        alt="Rolling stock-bond correlation and inflation since 1965")
        st.dataframe(pd.DataFrame(sb["decades"]).rename(columns={"decade": "Decade", "months": "Months", "correlation": "Correlation", "inflation": "Inflation"})
                     .style.format({"Correlation": "{:.2f}", "Inflation": "{:.1%}"}), hide_index=True, width="stretch", alt="Correlation and inflation by decade")
        y22 = sb["y2022"]
        st.dataframe(pd.DataFrame([{"Portfolio": name, "2022 return": y22["returns"][name], "Yearly growth since " + sb["full_start"]: sb["full"][name]["cagr"],
                                    "Worst fall": sb["full"][name]["max_drawdown"]} for name in ("Stocks", "Bonds", "60/40", "Risk parity")])
                     .style.format({c: "{:.1%}" for c in ("2022 return", "Yearly growth since " + sb["full_start"], "Worst fall")}),
                     hide_index=True, width="stretch", alt="Portfolio returns in 2022 and over the full period")
        link = sb["inflation_link"]
        st.caption(f"When trailing inflation was above {link['threshold']:.0%} the correlation averaged {link['mean_corr_high']:.2f}; below, {link['mean_corr_low']:.2f}. "
                   f"In 2022 stocks and bonds both fell in {y22['both_fell']} of 12 months; risk parity ran {y22['mean_leverage']:.2f}× leverage. " + " ".join(sb["limits"]))
        st.caption(f"Sources: {stock_bond.CITATIONS['DGS10']} {stock_bond.CITATIONS['CPIAUCSL']} Kenneth R. French Data Library (US market and Treasury-bill rate).")

with tab4:
    st.plotly_chart(
        efficient_frontier_chart(frontier, opportunities),
        width="stretch",
        alt="Solved risk-return frontier with random feasible allocations shown for context",
    )
    st.caption("The line solves minimum variance at each feasible target return under long-only, fully invested constraints. Faint points are random feasible allocations. Every displayed frontier solution passed finite-weight, bound, full-investment and target-return residual checks.")
    rows = []
    candidates = {"Equal weight": normalize_weights(None, returns.columns), **{name: result["weights"] for name, result in optimised.items()}}
    for name, candidate in candidates.items():
        m = portfolio_metrics(returns, candidate, risk_free_rate, confidence=confidence)
        rows.append({"Allocation": name, "Historical CAGR": m["annualized_return"], "Annualised volatility": m["annualized_volatility"], "Sharpe": m["sharpe_ratio"], "Max drawdown": m["max_drawdown"]})
    st.dataframe(pd.DataFrame(rows).style.format({"Historical CAGR": "{:.2%}", "Annualised volatility": "{:.2%}", "Sharpe": "{:.2f}", "Max drawdown": "{:.2%}"}), width="stretch", hide_index=True, alt="Historical risk and return comparison across allocation methods")
    for col, (name, result) in zip(st.columns(2), optimised.items()):
        col.write(f"**{name}**")
        if not result["success"]:
            col.warning("Optimisation failed; equal-weight fallback. " + result["message"])
        col.dataframe(result["weights"].rename("Weight").rename_axis("Asset").reset_index().style.format({"Weight": "{:.2%}"}), width="stretch", hide_index=True, alt=f"{name} portfolio weights")
    st.warning("Optimised weights use the full displayed sample and are evaluated on that same sample. This is in-sample research, not an out-of-sample trading backtest.")

with research_tab:
    st.subheader("Which allocation rules remain useful after trading costs?")
    st.write("Compare concentration constraints, covariance shrinkage, risk parity and a trailing-volatility exposure rule. A static defensive allocation helps distinguish adaptation from simply holding more cash. Every decision uses earlier observations.")
    if provenance.get("synthetic"):
        st.warning("This is a synthetic demonstration of the experiment, not empirical evidence about financial markets.")
    with st.form("research_settings"):
        controls = st.columns(4)
        lookback = controls[0].selectbox("Training observations", [63, 126, 252], index=1)
        rebalance_every = controls[1].selectbox("Rebalance every N observations", [1, 5, 21, 63], index=2)
        minimum_cap = 100.0 / len(returns.columns)
        cap = controls[2].number_input("Maximum target weight (%)", min_value=minimum_cap, max_value=100.0, value=max(35.0, minimum_cap), step=1.0) / 100
        cost = controls[3].number_input("Cost per traded notional (bps)", min_value=0.0, max_value=100.0, value=10.0, step=1.0)
        extended = st.checkbox("Compare shrinkage and adaptive allocations", value=True)
        extra = st.columns(2)
        trigger = extra[0].number_input("Short/long volatility trigger", min_value=.5, max_value=3.0, value=1.25, step=.05)
        defensive = extra[1].number_input("Risky allocation in defensive state (%)", min_value=0.0, max_value=100.0, value=50.0, step=5.0) / 100
        submitted = st.form_submit_button("Run walk-forward study")
    st.caption("Adaptive exposure compares the prior 21-observation equal-weight volatility with the full prior training window. The extra covariance estimator is Ledoit–Wolf shrinkage. Choose the specification before examining test results. Changing parameters after seeing results is exploratory tuning and consumes the holdout. The cap applies at rebalancing, not continuously as prices drift.")
    signature = (hashlib.sha256(returns.to_csv().encode()).hexdigest(), lookback, rebalance_every, cap, cost, risk_free_rate, confidence, provenance.get("source"), extended, trigger, defensive)
    if submitted:
        try:
            with st.spinner("Evaluating chronological holdout periods…"):
                study = run_research(returns, lookback, rebalance_every, cap, cost, risk_free_rate, confidence, extended, trigger, defensive)
            st.session_state["research_run"] = {"signature": signature, "result": study}
        except ValueError as exc:
            st.error(str(exc))
    saved_study = st.session_state.get("research_run")
    if saved_study and saved_study["signature"] == signature:
        study = saved_study["result"]
        summary = study["summary"]
        dates = study["net_returns"].index
        st.caption(f"Out-of-sample period: {dates[0]:%d %b %Y}–{dates[-1]:%d %b %Y} · {len(dates)} observations · {len(study['trades']) // len(summary)} allocation decisions per strategy.")
        if len(dates) < 252:
            st.warning("Less than one trading year of holdout observations. Treat results and uncertainty intervals as exploratory.")
        chart = study["growth"].rename_axis("Date").reset_index().melt("Date", var_name="Strategy", value_name="Value")
        st.plotly_chart(px.line(chart, x="Date", y="Value", color="Strategy", title="Out-of-sample growth of $100 after assumed costs"), width="stretch", alt="Out-of-sample strategy wealth after assumed trading costs")
        display = summary[["gross_cagr", "net_cagr", "net_volatility", "net_sharpe", "max_drawdown", "one_day_cvar", "annual_traded_fraction", "mean_largest_target_weight"]].rename(columns={"gross_cagr": "Gross CAGR", "net_cagr": "Net CAGR", "net_volatility": "Net volatility", "net_sharpe": "Net Sharpe", "max_drawdown": "Max drawdown", "one_day_cvar": "1-day CVaR", "annual_traded_fraction": "Annual traded notional / wealth", "mean_largest_target_weight": "Mean largest target weight"})
        formats = {column: "{:.2%}" for column in display if column != "Net Sharpe"}
        formats["Net Sharpe"] = "{:.2f}"
        st.dataframe(display.style.format(formats, na_rep="N/A"), width="stretch", alt="Walk-forward strategy performance and trading summary")
        st.caption("Research cash earns the assumed risk-free rate and drifts with holdings. Trading volume counts risky-asset buys plus sells, including initial deployment from cash. Cost is a proportional approximation: cost rate × absolute weight changes, applied before the next return. There are no taxes, market impact, borrow costs or execution delays.")
        st.write("**Return trade-off and uncertainty versus equal weight**")
        intervals = summary[["annual_mean_excess_vs_equal", "mean_excess_ci_low", "mean_excess_ci_high"]].rename(columns={"annual_mean_excess_vs_equal": "Annual mean return difference", "mean_excess_ci_low": "Exploratory 95% interval lower", "mean_excess_ci_high": "Exploratory 95% interval upper"})
        st.dataframe(intervals.style.format("{:+.2%}", na_rep="N/A"), width="stretch", alt="Exploratory return differences and bootstrap intervals versus equal weight")
        st.caption(f"Paired circular-block bootstrap: 500 draws, {rebalance_every}-observation blocks, seed 42. N/A when fewer than two blocks are available. Differences are annualised arithmetic mean returns, not CAGR differences. Intervals do not establish causality, account for repeated tuning or quantify uncertainty in CVaR/drawdown.")
        st.caption("The user-chosen universe and full-period data-availability filtering can introduce selection and survivorship bias. Research conclusions require a fixed study universe and verified historical data.")
        try:
            selection = deflated_sharpe_study(study["net_returns"], risk_free_rate)
        except ValueError:
            selection = None
        if selection:
            n = int(selection["counted"]["trials"])
            st.write(f"**Is the winner just the luckiest of {n}?**")
            st.write(f"{selection['best']} had the highest Sharpe ratio ({selection['best_annual_sharpe']:.2f}). "
                     f"Allowing for the {n} rules tried, the deflated Sharpe ratio (the chance its true Sharpe ratio beats cash) is "
                     f"{selection['counted']['dsr']:.1%}; before allowing for selection it is {selection['best_psr']:.1%}.")
            survives = selection["max_trials_at_95"]
            survives_text = f"fewer than {n}" if survives is None else (f"more than {survives:,}" if selection["beyond_max"] else f"{survives:,}")
            st.dataframe(pd.DataFrame({
                "Measure": ["Probabilistic Sharpe ratio (best rule)", f"Deflated Sharpe ratio, {n} rules",
                            f"Deflated Sharpe ratio, {selection['effective']['trials']:.1f} implied independent rules",
                            "Independent rules it could survive at 95%"],
                "Value": [f"{selection['best_psr']:.1%}", f"{selection['counted']['dsr']:.1%}", f"{selection['effective']['dsr']:.1%}", survives_text]}),
                hide_index=True, width="stretch", alt="Probabilistic and deflated Sharpe ratios for the best rule")
            rules = selection["table"][["annual_sharpe", "skewness", "kurtosis", "psr"]].rename(columns={
                "annual_sharpe": "Annual Sharpe", "skewness": "Skewness", "kurtosis": "Kurtosis", "psr": "Probabilistic Sharpe ratio"})
            st.dataframe(rules.style.format({"Annual Sharpe": "{:.2f}", "Skewness": "{:.2f}", "Kurtosis": "{:.1f}", "Probabilistic Sharpe ratio": "{:.1%}"}),
                         width="stretch", alt="Probabilistic Sharpe ratio of every rule")
            st.caption(f"Bailey and López de Prado (2012, 2014). Average correlation between rules: {selection['average_correlation']:.2f}. " + " ".join(selection["limits"]))
        if study["failures"]:
            st.warning(f"{len(study['failures'])} optimisation fits failed and used equal weights. Inspect these before interpreting the experiment.")
            failures = pd.DataFrame(study["failures"])
            st.dataframe(failures, hide_index=True, alt="Optimisation fits that used an equal-weight fallback", column_config=table_config(failures))
        with st.expander("Audit the training dates and target allocations"):
            target_weights = study["target_weights"]
            st.dataframe(target_weights, hide_index=True, width="stretch", alt="Walk-forward training dates and target portfolio weights",
                         column_config=table_config(target_weights, {**{column: st.column_config.NumberColumn(format="percent")
                                                                        for column in target_weights.select_dtypes("number").columns},
                                                                     "__CASH__": st.column_config.NumberColumn("Cash", format="percent")}))
        metadata = {**study["settings"], "source": provenance, "portfolio_assets": list(returns.columns),
                    "dataset_sha256": signature[0], "test_start": str(dates[0]), "test_end": str(dates[-1]),
                    "assumptions": "Daily returns; 252 observations/year; target weights use strictly prior data; costs on buys plus sells incl. initial deployment; weights drift; chosen asset universe may create survivorship/selection bias."}
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for filename, frame in [("summary.csv", summary), ("input_returns.csv", returns), ("net_returns.csv", study["net_returns"]), ("gross_returns.csv", study["gross_returns"]), ("trades.csv", study["trades"]), ("target_weights.csv", study["target_weights"])]:
                bundle.writestr(filename, frame.to_csv())
            bundle.writestr("settings.json", json.dumps(metadata, indent=2, default=str))
            bundle.writestr("optimiser_failures.json", json.dumps(study["failures"], indent=2, default=str))
        st.download_button("Download reproducible research bundle", archive.getvalue(), "portfolio-research-study.zip", "application/zip")
    else:
        st.info("Run the study to see results for the current inputs. Research results are kept separate from the in-sample dashboard.")


with stress_tab:
    st.subheader("Hedge Comparison Lab")
    st.caption("Compare expiration profit or loss per underlying unit. Each hedge covers the same share of the position.")
    hedge_fields = (
        ("spot_price", "Starting underlying price ($)", MIN_HEDGE_PRICE, MAX_HEDGE_PRICE, 1.0),
        ("put_strike", "Put strike ($)", MIN_HEDGE_PRICE, MAX_HEDGE_PRICE, 1.0),
        ("put_premium", "Put premium per unit ($)", 0.0, MAX_HEDGE_PRICE, 0.25),
        ("futures_entry", "Short futures entry price ($)", MIN_HEDGE_PRICE, MAX_HEDGE_PRICE, 1.0),
        ("expiry_price", "Underlying price at expiry ($)", 0.0, MAX_HEDGE_PRICE, 1.0),
        ("hedge_percent", "Hedge coverage (%)", 0.0, 100.0, 5.0),
    )
    hedge_inputs = {}
    for first in (0, 3):
        for column, (field, label, low, high, step) in zip(st.columns(3), hedge_fields[first:first + 3]):
            hedge_inputs[field] = column.number_input(
                label, min_value=low, max_value=high, value=HEDGE_DEFAULTS[field],
                step=step, key=f"hedge_{field}",
            )
    hedge = compare_hedges(**hedge_inputs)
    st.markdown(f"**Profit or loss per unit at ${hedge_inputs['expiry_price']:,.2f} expiry**")
    for column, (strategy, label) in zip(st.columns(3), HEDGE_LABELS.items()):
        column.metric(label, f"${hedge['scenario'][strategy]:,.2f}".replace("$-", "−$"))
    hedge_curve = pd.DataFrame(hedge["curve"]).rename(columns=HEDGE_LABELS)
    st.line_chart(
        hedge_curve, x="expiry_price", y=list(HEDGE_LABELS.values()),
        x_label="Underlying price at expiry (USD)", y_label="Profit or loss per unit (USD)",
        alt="Expiration profit or loss for an unhedged position, protective put, and short futures",
    )
    st.caption(hedge["assumptions"])

    st.markdown("#### Model-implied prices")
    st.caption("Priced on the hedge index (your benchmark) with the starting price, strike and quotes entered above. "
               "Model prices sit next to your quotes; the expiry chart above uses your quotes.")
    if benchmark_returns is None:
        st.info("Enter a benchmark index in the sidebar to price hedges on it; its volatility drives the option prices.")
    else:
        months_col, yield_col = st.columns(2)
        months = months_col.slider("Time to expiry (months)", 1, 24, 3, key="hedge_months")
        dividend_yield = yield_col.slider("Index dividend yield (%)", 0.0, 6.0, 1.5, .25, key="hedge_dividend_yield") / 100
        index_volatility = float(benchmark_returns.std(ddof=1) * np.sqrt(252))
        pricing = model_implied_hedge(
            spot_price=hedge_inputs["spot_price"], put_strike=hedge_inputs["put_strike"],
            put_premium=hedge_inputs["put_premium"], futures_entry=hedge_inputs["futures_entry"],
            years=months / 12, rate=float(np.log1p(risk_free_rate)), dividend_yield=dividend_yield,
            volatility=index_volatility,
        )
        st.caption(
            f"Hedge index **{benchmark}** · volatility {index_volatility:.1%} from {len(benchmark_returns):,} daily returns"
            + (" (synthetic demonstration prices)" if provenance.get("synthetic") else "")
            + f" · rate {np.log1p(risk_free_rate):.2%} continuous, from the sidebar's risk-free rate."
        )
        hedge_model, hedge_quotes = pricing["model"], pricing["quotes"]
        hedge_quote_table = pd.DataFrame([
            {"Instrument": f"Put, strike ${hedge_inputs['put_strike']:,.2f}", "Model-implied": hedge_model["put"],
             "Your quote": hedge_quotes["put"], "Quote − model": hedge_quotes["put_vs_model"]},
            {"Instrument": "Futures", "Model-implied": hedge_model["futures"], "Your quote": hedge_quotes["futures"],
             "Quote − model": hedge_quotes["futures_vs_fair"]},
            {"Instrument": "Call, same strike (quote is parity-implied)", "Model-implied": hedge_model["call"],
             "Your quote": hedge_quotes["parity_call"], "Quote − model": hedge_quotes["parity_call"] - hedge_model["call"]},
        ])
        dollars = st.column_config.NumberColumn(format="dollar")
        st.dataframe(hedge_quote_table, hide_index=True, alt="Model-implied prices compared with your quotes",
                     column_config={"Model-implied": dollars, "Your quote": dollars, "Quote − model": dollars})
        st.caption(
            f"Put–call parity: C − P = S·e^(−qT) − K·e^(−rT). The model's call and put satisfy it "
            f"(gap ${abs(hedge_model['parity_gap']):.2g}). The parity-implied call is the call price consistent with your put "
            "quote at the same rate and dividend yield."
        )
        ladder = pd.DataFrame(pricing["ladder"])
        ladder["Strike"] = ladder.apply(lambda row: f"${row.strike:,.2f} ({row.moneyness:.0%})", axis=1)
        st.markdown("**Cost of protection across strikes**")
        st.dataframe(
            ladder[["Strike", "premium", "premium_pct", "worst_loss_pct"]], hide_index=True,
            alt="Protective put cost and worst loss at expiry by strike",
            column_config={"premium": st.column_config.NumberColumn("Model premium", format="dollar"),
                           "premium_pct": st.column_config.NumberColumn("Premium (% of index)", format="percent"),
                           "worst_loss_pct": st.column_config.NumberColumn("Worst loss at expiry", format="percent")},
        )
        st.caption("Worst loss = strike − starting price − premium, per unit of the index. Lower strikes cost less but leave more downside.")
        basis = basis_risk(portfolio_returns(returns, weights), benchmark_returns)
        st.markdown(f"**Basis risk: your portfolio vs. {benchmark}**")
        beta_col, effectiveness_col, residual_col = st.columns(3)
        beta_col.metric("Hedge ratio (beta)", f"{basis['beta']:.2f}", border=True, help="Dollars of index exposure per dollar of portfolio")
        effectiveness_col.metric("Hedge effectiveness (ρ²)", f"{basis['hedge_effectiveness']:.1%}", border=True,
                                 help=f"Correlation {basis['correlation']:.2f} over {basis['observations']:,} days")
        residual_col.metric("Unhedged volatility left", f"{basis['residual_volatility']:.1%}", border=True,
                            help=f"From {basis['portfolio_volatility']:.1%} before hedging")
        st.caption(basis["note"])
        st.caption(pricing["assumptions"])
    st.divider()

    st.subheader("What has crash protection cost?")
    st.write("Buy a one-month put on the US market every month since 1990, priced by Black–Scholes with that day's VIX, and compare with holding the market alone.")
    if st.button("Run the protection study"):
        try:
            with st.spinner("Pricing monthly puts since 1990…"):
                market = french_daily_returns()
                st.session_state["tail_study"] = tail_protection.tail_protection_study(market["MARKET"], market["RF"], tail_protection.load_vix())
        except (OSError, ValueError) as exc:
            st.error(f"VIX or market data is unavailable right now: {exc}")
    tail = st.session_state.get("tail_study")
    if tail:
        rows = [{"Strategy": "Market only", "Premium per year": None, "Paid back per $1": None,
                 "Yearly growth": tail["unhedged"]["cagr"], "Worst fall": tail["unhedged"]["max_drawdown"]}]
        rows += [{"Strategy": f"Puts at {r['strike']:.0%}", "Premium per year": r["annual_premium"], "Paid back per $1": r["payoff_ratio"],
                  "Yearly growth": r["hedged_cagr"], "Worst fall": r["hedged_max_drawdown"]} for r in tail["strikes"]]
        st.dataframe(pd.DataFrame(rows).style.format({"Premium per year": "{:.1%}", "Paid back per $1": "${:.2f}", "Yearly growth": "{:.1%}", "Worst fall": "{:.1%}"}, na_rep="—"),
                     hide_index=True, width="stretch", alt="Cost and protection of monthly puts at three strikes")
        st.plotly_chart(px.line(tail["wealth"].rename_axis("Date").reset_index().melt("Date", var_name="Strategy", value_name="Growth of $1"),
                                x="Date", y="Growth of $1", color="Strategy", log_y=True, title=f"Growth of $1, {tail['start']} to {tail['end']} (log scale)"),
                        width="stretch", alt="Growth of one dollar with and without monthly puts")
        iv = tail["implied_vs_realised"]
        st.caption(f"VIX was above the next month's realised volatility in {iv['share_vix_above']:.0%} of months, by {iv['mean_gap'] * 100:.1f} points on average. "
                   "Monthly puts protect against a sharp fall within a month, not a slow bear market. " + " ".join(tail["limits"]))
        st.caption(f"Sources: {tail_protection.VIX_CITATION} Kenneth R. French Data Library (US market and Treasury bill rate). {tail_protection.VIX_RIGHTS}")
    st.divider()

    st.subheader("Bond, equity, currency and inflation scenarios")
    st.caption("Classify exposures and supply modified durations. Asset classes and economic currency exposures are user assumptions; they are not inferred from ticker names. The current portfolio weights are retained.")
    exposures = pd.DataFrame({"asset": weights.index, "weight": weights.values,
                              "asset_class": "Other", "currency": "USD", "modified_duration": 0.0})
    exposures = st.data_editor(exposures, hide_index=True, disabled=["asset", "weight"], alt="Editable asset classes currencies and duration assumptions",
        column_config=table_config(exposures, {"asset_class": st.column_config.SelectboxColumn("Asset class", options=["Equity", "Bond", "Cash", "Other"], required=True),
                                               "modified_duration": st.column_config.NumberColumn("Modified duration (years)", min_value=0.0, max_value=50.0)}))
    shock_cols = st.columns(3)
    equity_shock = shock_cols[0].number_input("Equity price shock (%)", -95.0, 100.0, -20.0, 1.0) / 100
    yield_shift = shock_cols[1].number_input("Parallel bond yield shift (bps)", -500.0, 1000.0, 200.0, 25.0)
    fx_shock = shock_cols[2].number_input("Non-USD currency move versus USD (%)", -95.0, 100.0, -10.0, 1.0) / 100
    inflation = st.number_input("One-year inflation assumption (%)", -20.0, 100.0, 3.0, .5) / 100
    other_shock = st.number_input("Other assets: price shock (%)", -95.0, 100.0, -10.0, 1.0) / 100
    try:
        scenario = stress_portfolio(exposures, equity_shock, yield_shift,
            {str(c): (0.0 if c == "USD" else fx_shock) for c in exposures.currency.unique()},
            inflation, initial_value, other_shock)
        columns = st.columns(2)
        columns[0].metric("Scenario nominal return", fmt_pct(scenario["nominal_return"]))
        columns[1].metric("Scenario purchasing-power return", fmt_pct(scenario["real_return"]))
        st.dataframe(scenario["assets"], hide_index=True, alt="Asset-level stress scenario assumptions and results",
                     column_config=table_config(scenario["assets"], {"modified_duration": st.column_config.NumberColumn("Modified duration (years)"),
                                                                     "pnl_usd": st.column_config.NumberColumn("P&L (USD)", format="accounting")}))
        st.caption(scenario["limitations"])
        st.download_button("Download scenario assumptions and results", json.dumps({**scenario, "assets": scenario["assets"].to_dict(orient="records")}, indent=2), "portfolio-stress.json", "application/json")
    except (ValueError, TypeError) as exc:
        st.error(str(exc))

with tab5:
    st.subheader("Apply the finance behind the dashboard")
    st.markdown("""
**Returns and benchmarks — BMC equities**

Equity returns can include capital gains and dividends. Adjusted prices aim to account for corporate actions and distributions. A broad index offers context; it is not a guaranteed return or an automatically suitable benchmark for every portfolio.

**Diversification — Finance Fundamentals**

Weights show where capital sits. Covariance describes how holdings move together. Compare capital share with risk share before treating the number of holdings as diversification.

**Risk versus reward — Finance Fundamentals**

Higher risk offers possible reward, not a promise. Read return, volatility, drawdown and tail losses together. A positive average can coexist with severe losses.

**Evidence quality — Finance Fundamentals**

Check the source, date window, missing assets and assumptions. Synthetic demonstrations and optimiser failures are labelled.

**Try this:** compare equal weight with minimum volatility. Identify which asset loses weight and how its risk share changes. Raise confidence from 95% to 99% and inspect the number of observations supporting CVaR.
""")
    with st.expander("Calculation conventions"):
        st.markdown("""
- **Daily return:** adjusted_price_today / adjusted_price_previous − 1.
- **CAGR:** product(1 + daily_returns) ** (252 / observations) − 1.
- **Volatility:** daily sample standard deviation × sqrt(252).
- **Sharpe:** mean daily excess return / daily sample volatility × sqrt(252). Convert the annual risk-free assumption to a compounded daily rate.
- **Sortino:** mean daily excess return / daily downside deviation × sqrt(252). The daily risk-free rate is the target; squared shortfalls are averaged over ALL observations.
- **VaR:** negative linearly interpolated return quantile at 1 − confidence.
- **CVaR:** negative mean of observed returns at or below that quantile. Ties can change the tail count.
- **Risk share:** weight_i × (covariance × weights)_i / portfolio variance.
- **Alpha:** annualised mean daily CAPM residual using the aligned benchmark and compounded daily risk-free rate.
- **Return attribution:** each asset receives its fixed-weight share of each observation's change in portfolio wealth; contributions sum to compounded total return.
- **Undefined ratios:** N/A. No tax, trading costs, slippage or FX conversion is modelled.
""")

with tab6:
    st.write({"source": provenance.get("source", "unknown"), "price_basis": provenance.get("price_basis", "unverified"), "benchmark": benchmark or None, "portfolio_assets": list(returns.columns)})
    recent_prices = prices.tail(20)
    st.dataframe(recent_prices, width="stretch", alt="Most recent aligned portfolio prices",
                 column_config={**{column: st.column_config.NumberColumn(format="%.2f") for column in recent_prices.columns},
                                "_index": st.column_config.DateColumn("Date", format="YYYY-MM-DD")})
    record = {
        "source": provenance.get("source", "unknown"), "synthetic": provenance.get("synthetic"),
        "price_basis": provenance.get("price_basis", "unverified"),
        "start": str(prices.index[0].date()), "end": str(prices.index[-1].date()),
        "return_observations": len(returns), "allocation": method,
        "benchmark": benchmark if benchmark_returns is not None else "",
        "confidence": confidence, "annual_risk_free_rate": risk_free_rate,
        "portfolio_value_usd": initial_value, "tail_observations": metrics["tail_observations"],
        **{k: metrics[k] for k in ["annualized_return", "annualized_volatility", "sharpe_ratio", "sortino_ratio", "max_drawdown", "historical_var", "conditional_var"]},
        **({f"benchmark_{key}": comparison[key] for key in ["alpha", "beta", "tracking_error", "information_ratio"]}
           if comparison else {}),
        "return_attribution_residual": metrics["return_attribution"]["reconciliation_residual"],
        **{f"weight_{asset}": weight for asset, weight in weights.items()},
    }
    st.download_button("Download analysis summary (CSV)", pd.DataFrame([record]).to_csv(index=False).encode("utf-8"), "portfolio-analysis-summary.csv", "text/csv")
    st.caption("Export includes source, synthetic flag, weights and assumptions. The CLI can save prices with a provenance sidecar; dashboard views do not overwrite files.")
