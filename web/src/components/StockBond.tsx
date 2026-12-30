import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { colorFor, percent } from "../format";
import { Card, ErrorState, Skeleton, Stat, Tip } from "./ui";

interface Stats { cagr: number; volatility: number; max_drawdown: number }
type Book = Record<"Stocks" | "Bonds" | "60/40" | "Risk parity", Stats>;
interface Regime extends Book { months: number; volatility_saved: number }
interface Result {
  start: string; end: string; months: number; window: number; full_correlation: number; full_start: string;
  series: { month: string; correlation: number; inflation: number }[];
  periods: { start: string; end: string; months: number; sign: string; mean: number }[];
  decades: { decade: string; months: number; correlation: number; inflation: number }[];
  inflation_link: { correlation: number; threshold: number; mean_corr_high: number; mean_corr_low: number; share_high: number };
  full: Book; regimes: Record<string, Regime>;
  y2022: { returns: Record<string, number>; drawdown: Record<string, number>; both_fell: number; months: number;
    correlation: number; mean_leverage: number; mean_bond_weight: number };
  path_2022: { month: string; [series: string]: number | string }[];
  limits: string[];
  sources: { market: string; market_url: string; bonds: string; bonds_url: string; cpi: string; cpi_url: string };
}

const PORTFOLIOS = ["Stocks", "Bonds", "60/40", "Risk parity"] as const;
const corr = (value: number) => value.toFixed(2).replace("-", "−");
const monthLabel = (month: string) => new Date(`${month}-15`).toLocaleDateString("en-US", { month: "short", year: "numeric" });

export default function StockBond() {
  const { data, error, loading } = useApi<Result>("/api/stock-bond");
  const title = "When do bonds hedge stocks?";
  if (error) return <Card title={title}><ErrorState message={error} /></Card>;
  if (loading || !data) return <Card title={title}><Skeleton height={360} label="Rebuilding 60 years of Treasury returns" /></Card>;

  const link = data.inflation_link;
  const y = data.y2022;
  const negative = data.regimes["Negative correlation"];
  const positive = data.regimes["Positive correlation"];
  const long = data.periods.find((period) => period.sign === "negative");
  return (
    <Card title={title}
      sub={`US stocks and a 10-year Treasury, ${monthLabel(data.start)} – ${monthLabel(data.end)}, with ${data.window}-month rolling correlation`}>
      <p>
        Bonds and stocks moved in opposite directions {long ? `from ${monthLabel(long.start)} to ${monthLabel(long.end)}` : "for part of the period"},
        and in the same direction for most of the rest. The switch tracks inflation: when it averaged above {percent(link.threshold, 0)}, the
        correlation averaged {corr(link.mean_corr_high)}; below, {corr(link.mean_corr_low)}.
      </p>
      <div className="grid cols-4">
        <Stat label="2022: 60/40" value={percent(y.returns["60/40"])} tone="down" note={`Stocks ${percent(y.returns.Stocks)}, bonds ${percent(y.returns.Bonds)}`} />
        <Stat label="2022: risk parity" value={percent(y.returns["Risk parity"])} tone="down"
          note={`${y.mean_leverage.toFixed(2)}× leverage, ${percent(y.mean_bond_weight, 0)} in bonds before leverage`} />
        <Stat label="Months both fell in 2022" value={`${y.both_fell} of ${y.months}`} note={`Correlation that year ${corr(y.correlation)}`} />
        <Stat label="Correlation vs inflation" value={corr(link.correlation)} note="Rolling correlation against trailing average inflation" />
      </div>
      <div style={{ height: 300 }} className="section">
        <ResponsiveContainer>
          <LineChart data={data.series} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="month" tickFormatter={(m) => String(m).slice(0, 4)} minTickGap={48} tickLine={false} axisLine={false} />
            <YAxis yAxisId="corr" domain={[-1, 1]} tickFormatter={(v) => Number(v).toFixed(1).replace("-", "−")} width={40} tickLine={false} axisLine={false} />
            <YAxis yAxisId="infl" orientation="right" tickFormatter={(v) => percent(Number(v), 0)} width={48} tickLine={false} axisLine={false} />
            <ReferenceLine yAxisId="corr" y={0} stroke="var(--ink)" strokeOpacity={0.5} />
            <Tooltip content={({ active, payload, label }) => active && payload?.length ? (
              <Tip title={monthLabel(String(label))} rows={payload.map((item) => ({
                label: item.dataKey === "correlation" ? "Stock–bond correlation" : "Inflation, trailing average",
                value: item.dataKey === "correlation" ? corr(Number(item.value)) : percent(Number(item.value)), color: String(item.color) }))} />
            ) : null} />
            <Legend iconType="circle" formatter={(key) => (key === "correlation" ? `Stock–bond correlation (${data.window} months)` : "Inflation, trailing average (right)")} />
            <Line yAxisId="corr" dataKey="correlation" stroke={colorFor(0)} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line yAxisId="infl" dataKey="inflation" stroke={colorFor(2)} strokeWidth={1.5} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="grid cols-2 section">
        <div className="scroll-x">
          <table className="table">
            <thead><tr><th>Decade</th><th className="right">Correlation</th><th className="right">Inflation</th></tr></thead>
            <tbody>
              {data.decades.map((row) => (
                <tr key={row.decade}>
                  <td>{row.decade}{row.months < 120 && <span className="small muted"> ({row.months} months)</span>}</td>
                  <td className={`right ${row.correlation < 0 ? "up" : ""}`}>{corr(row.correlation)}</td>
                  <td className="right">{percent(row.inflation)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div style={{ height: 260 }}>
          <ResponsiveContainer>
            <LineChart data={data.path_2022} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="month" tickFormatter={(m) => monthLabel(String(m)).slice(0, 3)} tickLine={false} axisLine={false} />
              <YAxis domain={["auto", "auto"]} tickFormatter={(v) => percent(Number(v) - 1, 0)} width={48} tickLine={false} axisLine={false} />
              <Tooltip content={({ active, payload, label }) => active && payload?.length ? (
                <Tip title={monthLabel(String(label))} rows={payload.map((item) => ({ label: String(item.dataKey), value: percent(Number(item.value) - 1), color: String(item.color) }))} />
              ) : null} />
              <Legend iconType="circle" />
              {PORTFOLIOS.map((name, index) => (
                <Line key={name} dataKey={name} stroke={colorFor(index)} strokeWidth={name === "60/40" || name === "Risk parity" ? 2.4 : 1.4}
                  dot={false} isAnimationActive={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
          <p className="small muted">2022, cumulative return through each month-end.</p>
        </div>
      </div>
      <div className="scroll-x section">
        <table className="table">
          <thead>
            <tr><th>Portfolio</th><th className="right">Yearly growth</th><th className="right">Volatility</th><th className="right">Worst fall</th>
              <th className="right">Growth, bonds hedging</th><th className="right">Growth, bonds not hedging</th></tr>
          </thead>
          <tbody>
            {PORTFOLIOS.map((name) => (
              <tr key={name}>
                <td>{name}</td>
                <td className="right">{percent(data.full[name].cagr)}</td>
                <td className="right">{percent(data.full[name].volatility)}</td>
                <td className="right down">{percent(data.full[name].max_drawdown)}</td>
                <td className="right">{negative ? percent(negative[name].cagr) : "—"}</td>
                <td className="right">{positive ? percent(positive[name].cagr) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        Full period from {monthLabel(data.full_start)}, after three years of history for the risk-parity weights. "Bonds hedging" means months
        when the trailing {data.window}-month correlation was negative ({negative?.months ?? 0} months); "not hedging", positive ({positive?.months ?? 0}).
        {negative && positive && <> Mixing in bonds cut 60/40's volatility by {percent(negative.volatility_saved, 0)} against the average of its parts when bonds were hedging, and by {percent(positive.volatility_saved, 0)} when they were not.</>}
        {" "}Risk parity weights each asset by the inverse of its trailing volatility and borrows at the bill rate to match 60/40's volatility, so in 2022 it held mostly bonds, levered.
      </p>
      <ul className="small muted">{data.limits.map((limit) => <li key={limit}>{limit}</li>)}</ul>
      <p className="small muted">
        Sources: <a href={data.sources.market_url} target="_blank" rel="noreferrer">{data.sources.market}</a>{" "}
        <a href={data.sources.bonds_url} target="_blank" rel="noreferrer">{data.sources.bonds}</a>{" "}
        <a href={data.sources.cpi_url} target="_blank" rel="noreferrer">{data.sources.cpi}</a>
      </p>
    </Card>
  );
}
