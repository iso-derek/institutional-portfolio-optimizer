import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { query, useApi } from "../api";
import { useSettings } from "../context";
import { percent, ratio } from "../format";
import { ErrorState, Skeleton, Slider, Stat } from "./ui";

interface LadderRow { strike: number; moneyness: number; premium: number; premium_pct: number; worst_loss: number; worst_loss_pct: number }
interface PricingResult {
  inputs: { spot_price: number; put_strike: number; years: number; rate: number; dividend_yield: number; volatility: number };
  model: { put: number; call: number; put_delta: number; futures: number; parity_gap: number };
  quotes: { put: number; futures: number; put_vs_model: number; futures_vs_fair: number; parity_call: number };
  ladder: LadderRow[];
  assumptions: string;
  hedge_index: string;
  volatility_source: string;
  basis: {
    observations: number; beta: number; correlation: number; hedge_effectiveness: number;
    portfolio_volatility: number; index_volatility: number; residual_volatility: number; note: string;
  };
}

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const signedUsd = (value: number) => (value > 0 ? "+" : value < 0 ? "−" : "") + usd.format(Math.abs(value));

export default function HedgePricing({ hedge }: { hedge: Record<string, string> }) {
  const { settings } = useSettings();
  const [months, setMonths] = useState(3);
  const [dividendYield, setDividendYield] = useState(0.015);
  const extra = { spot_price: hedge.spot_price, put_strike: hedge.put_strike, put_premium: hedge.put_premium,
    futures_entry: hedge.futures_entry, months, dividend_yield: dividendYield };
  const { data, error, loading } = useApi<PricingResult>(`/api/hedge/model?${query(settings, extra)}`);

  return (
    <div className="stack" aria-busy={loading}>
      <h3>Model-implied prices</h3>
      <p className="small muted">
        Priced on the hedge index (your benchmark) with the starting price, strike and quotes entered above.
        Model prices sit next to your quotes; the expiry chart above uses your quotes.
      </p>
      <div className="grid cols-2">
        <Slider label="Time to expiry" value={months} min={1} max={24} step={1} display={`${months} months`} onChange={setMonths} />
        <Slider label="Index dividend yield" value={dividendYield} min={0} max={0.06} step={0.0025}
          display={percent(dividendYield, 2)} onChange={setDividendYield} help="Continuous annual yield used for both the option and the futures price." />
      </div>
      {error ? <ErrorState message={error} /> : !data ? <Skeleton height={300} /> : (
        <>
          <p className="small muted">
            Hedge index <strong>{data.hedge_index}</strong> · volatility {percent(data.inputs.volatility)} ({data.volatility_source}) ·
            rate {percent(data.inputs.rate, 2)} continuous, from the settings' risk-free rate.
          </p>
          <div className="scroll-x" tabIndex={0}>
            <table className="table" aria-label="Model-implied prices compared with your quotes">
              <thead>
                <tr><th scope="col">Instrument</th><th scope="col" className="right">Model-implied</th>
                  <th scope="col" className="right">Your quote</th><th scope="col" className="right">Quote − model</th></tr>
              </thead>
              <tbody>
                <tr><th scope="row">Put, strike {usd.format(data.inputs.put_strike)}</th>
                  <td className="right">{usd.format(data.model.put)}</td><td className="right">{usd.format(data.quotes.put)}</td>
                  <td className="right">{signedUsd(data.quotes.put_vs_model)}</td></tr>
                <tr><th scope="row">Futures</th>
                  <td className="right">{usd.format(data.model.futures)}</td><td className="right">{usd.format(data.quotes.futures)}</td>
                  <td className="right">{signedUsd(data.quotes.futures_vs_fair)}</td></tr>
                <tr><th scope="row">Call, same strike</th>
                  <td className="right">{usd.format(data.model.call)}</td>
                  <td className="right">{usd.format(data.quotes.parity_call)} <span className="muted small">(parity-implied)</span></td>
                  <td className="right">{signedUsd(data.quotes.parity_call - data.model.call)}</td></tr>
              </tbody>
            </table>
          </div>
          <p className="small muted">
            Put–call parity: C − P = S·e^(−qT) − K·e^(−rT). The model's call and put satisfy it (gap {usd.format(Math.abs(data.model.parity_gap))}).
            The parity-implied call is the call price that would be consistent with your put quote at the same rate and dividend yield.
          </p>

          <h3>Cost of protection across strikes</h3>
          <div style={{ height: 260 }}>
            <ResponsiveContainer>
              <LineChart data={data.ladder} margin={{ top: 8, right: 16, bottom: 24, left: 8 }}
                aria-label="Put premium against the worst loss at expiry for each strike">
                <CartesianGrid />
                <XAxis dataKey="premium_pct" type="number" tickFormatter={(value) => percent(value, 1)} domain={[0, "dataMax"]}
                  label={{ value: "Model put premium (% of index level)", position: "insideBottom", offset: -12 }} />
                <YAxis dataKey="worst_loss_pct" type="number" tickFormatter={(value) => percent(value, 0)} width={56}
                  label={{ value: "Worst loss at expiry", angle: -90, position: "insideLeft" }} />
                <Tooltip formatter={(value, name) => [percent(Number(value), 1), name === "worst_loss_pct" ? "Worst loss" : "Premium"]}
                  labelFormatter={() => ""} />
                <Line dataKey="worst_loss_pct" stroke="var(--brand)" strokeWidth={2.5} dot={{ r: 4 }} isAnimationActive={false} />
                {data.ladder.map(row => (
                  <ReferenceDot key={row.strike} x={row.premium_pct} y={row.worst_loss_pct} r={0}
                    label={{ value: `${Math.round(row.moneyness * 100)}%`, position: "top", fontSize: 11 }} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="scroll-x" tabIndex={0}>
            <table className="table" aria-label="Protective put cost and worst loss by strike">
              <thead>
                <tr><th scope="col">Strike</th><th scope="col" className="right">Model premium</th><th scope="col" className="right">Premium (% of index)</th>
                  <th scope="col" className="right">Worst loss at expiry</th></tr>
              </thead>
              <tbody>
                {data.ladder.map(row => (
                  <tr key={row.strike}>
                    <th scope="row">{usd.format(row.strike)} ({Math.round(row.moneyness * 100)}%)</th>
                    <td className="right">{usd.format(row.premium)}</td><td className="right">{percent(row.premium_pct, 2)}</td>
                    <td className="right">{percent(row.worst_loss_pct, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">Worst loss = strike − starting price − premium, per unit of the index. Lower strikes cost less but leave more downside.</p>

          <h3>Basis risk: your portfolio vs. {data.hedge_index}</h3>
          <div className="grid cols-3">
            <Stat label="Hedge ratio (beta)" value={ratio(data.basis.beta)} note={`Dollars of index exposure per dollar of portfolio, from ${data.basis.observations.toLocaleString()} days`} />
            <Stat label="Hedge effectiveness (ρ²)" value={percent(data.basis.hedge_effectiveness)} note={`Correlation ${ratio(data.basis.correlation)}`} />
            <Stat label="Unhedged volatility left" value={percent(data.basis.residual_volatility)}
              note={`From ${percent(data.basis.portfolio_volatility)} before hedging`} />
          </div>
          <p className="small muted">{data.basis.note}</p>
          <p className="small muted">{data.assumptions}</p>
        </>
      )}
    </div>
  );
}
