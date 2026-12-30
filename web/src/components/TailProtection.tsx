import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { colorFor, longDate, money, percent, shortDate } from "../format";
import { Card, ErrorState, Skeleton, Stat, Tip } from "./ui";

interface StrikeRow {
  strike: number; annual_premium: number; annual_payoff: number; payoff_ratio: number; months_paid_out: number;
  hedged_cagr: number; hedged_max_drawdown: number; hedged_worst_month: number; return_cost: number; drawdown_avoided: number;
}
interface Episode { name: string; start: string; end: string; unhedged: number; [key: string]: string | number }
interface Result {
  start: string; end: string; months: number;
  unhedged: { cagr: number; volatility: number; max_drawdown: number; worst_month: number };
  strikes: StrikeRow[]; episodes: Episode[];
  implied_vs_realised: { mean_vix: number; mean_realised: number; mean_gap: number; share_vix_above: number };
  wealth: { date: string; [series: string]: number | string }[];
  limits: string[];
  sources: { market: string; market_url: string; vix: string; vix_url: string; vix_rights: string };
}

const label = (strike: number) => `Puts at ${Math.round(strike * 100)}%`;

export default function TailProtection() {
  const { data, error, loading } = useApi<Result>("/api/tail-protection");
  const title = "What has crash protection cost?";
  if (error) return <Card title={title}><ErrorState message={error} /></Card>;
  if (loading || !data) return <Card title={title}><Skeleton height={360} label="Pricing 36 years of monthly puts" /></Card>;

  const iv = data.implied_vs_realised;
  const mid = data.strikes.find((row) => Math.abs(row.strike - 0.95) < 1e-9) ?? data.strikes[0];
  const series = ["Market only", ...data.strikes.map((row) => label(row.strike))];
  const years = Math.round(data.months / 12);
  return (
    <Card title={title}
      sub={`Buying a one-month put on the US market every month, ${longDate(data.start)} – ${longDate(data.end)}, priced with that day's VIX`}>
      <p>
        Puts struck 5% below the market cost {percent(mid.annual_premium)} of the portfolio a year and paid back ${mid.payoff_ratio.toFixed(2)} for
        every dollar of premium.
        They cut yearly growth from {percent(data.unhedged.cagr)} to {percent(mid.hedged_cagr)}, but the worst fall only from{" "}
        {percent(data.unhedged.max_drawdown)} to {percent(mid.hedged_max_drawdown)}.
      </p>
      <div className="grid cols-4">
        <Stat label="Market only, yearly growth" value={percent(data.unhedged.cagr)} note={`Worst fall ${percent(data.unhedged.max_drawdown)}`} />
        <Stat label="With 95% puts" value={percent(mid.hedged_cagr)} tone="down" note={`Worst fall ${percent(mid.hedged_max_drawdown)}`} />
        <Stat label="VIX above what followed" value={percent(iv.share_vix_above, 0)} note="Share of months implied volatility beat the realised volatility of the next month" />
        <Stat label="Average gap" value={`${(iv.mean_gap * 100).toFixed(1)} pts`}
          note={`VIX averaged ${(iv.mean_vix * 100).toFixed(1)}; realised ${(iv.mean_realised * 100).toFixed(1)}`} />
      </div>
      <div style={{ height: 320 }} className="section">
        <ResponsiveContainer>
          <LineChart data={data.wealth} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={48} tickLine={false} axisLine={false} />
            <YAxis scale="log" domain={["auto", "auto"]} tickFormatter={(value) => `$${Math.round(Number(value))}`} width={56}
              tickLine={false} axisLine={false} allowDataOverflow />
            <Tooltip content={({ active, payload, label: date }) => active && payload?.length ? (
              <Tip title={longDate(String(date))} rows={payload.map((item) => ({ label: String(item.dataKey), value: money(Number(item.value)), color: String(item.color) }))} />
            ) : null} />
            <Legend iconType="circle" />
            {series.map((name, index) => (
              <Line key={name} dataKey={name} stroke={colorFor(index)} strokeWidth={index === 0 ? 2.5 : 1.6} dot={false} isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="small muted">Growth of $1 on a log scale. Each month the put expires and a new one is bought out of the portfolio.</p>
      <div className="scroll-x section">
        <table className="table">
          <thead>
            <tr>
              <th>Strike</th><th className="right">Premium per year</th><th className="right">Paid back per $1</th>
              <th className="right">Months it paid out</th><th className="right">Yearly growth</th><th className="right">Worst fall</th>
              <th className="right">Worst month</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Market only</td><td className="right">—</td><td className="right">—</td><td className="right">—</td>
              <td className="right">{percent(data.unhedged.cagr)}</td><td className="right down">{percent(data.unhedged.max_drawdown)}</td>
              <td className="right down">{percent(data.unhedged.worst_month)}</td>
            </tr>
            {data.strikes.map((row) => (
              <tr key={row.strike}>
                <td>{label(row.strike)} of the market</td>
                <td className="right">{percent(row.annual_premium)}</td>
                <td className="right">${row.payoff_ratio.toFixed(2)}</td>
                <td className="right">{percent(row.months_paid_out, 0)}</td>
                <td className="right">{percent(row.hedged_cagr)}</td>
                <td className="right down">{percent(row.hedged_max_drawdown)}</td>
                <td className="right down">{percent(row.hedged_worst_month)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="scroll-x section">
        <table className="table">
          <thead>
            <tr>
              <th>Episode</th><th className="right">Market only</th>
              {data.strikes.map((row) => <th key={row.strike} className="right">{label(row.strike)}</th>)}
            </tr>
          </thead>
          <tbody>
            {data.episodes.map((episode) => (
              <tr key={episode.name}>
                <td>{episode.name}<div className="small muted">{shortDate(episode.start)} – {shortDate(episode.end)}</div></td>
                <td className="right down">{percent(episode.unhedged)}</td>
                {data.strikes.map((row) => (
                  <td key={row.strike} className="right">{percent(Number(episode[`hedged_${row.strike.toFixed(2)}`]))}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        Monthly puts protect against a sharp fall within a month, not a slow bear market: each month the strike resets below the new, lower
        level. VIX usually sits above the volatility that follows, so the puts are priced for more risk than shows up. Over {years} years,
        that gap is the cost of protection.
      </p>
      <ul className="small muted">
        {data.limits.map((limit) => <li key={limit}>{limit}</li>)}
      </ul>
      <p className="small muted">
        Sources: <a href={data.sources.market_url} target="_blank" rel="noreferrer">{data.sources.market}</a>{" "}
        <a href={data.sources.vix_url} target="_blank" rel="noreferrer">{data.sources.vix}</a> {data.sources.vix_rights}
      </p>
    </Card>
  );
}
