import { useState, type FormEvent } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { colorFor, money } from "../format";
import { Card, ErrorState, Skeleton, Stat } from "./ui";
import HedgePricing from "./HedgePricing";

const strategies = [
  { key: "unhedged", label: "Unhedged", dash: "6 4" },
  { key: "protective_put", label: "Protective put", dash: undefined },
  { key: "short_futures", label: "Short futures", dash: "2 3" },
] as const;
type Payoff = Record<(typeof strategies)[number]["key"], number> & { expiry_price: number };
interface HedgeResult { scenario: Payoff; curve: Payoff[]; assumptions: string }

const fields = [
  { name: "spot_price", label: "Starting underlying price ($)", value: 100, min: 0.01, max: 1_000_000 },
  { name: "put_strike", label: "Put strike ($)", value: 95, min: 0.01, max: 1_000_000 },
  { name: "put_premium", label: "Put premium per unit ($)", value: 2, min: 0, max: 1_000_000 },
  { name: "futures_entry", label: "Short futures entry price ($)", value: 100, min: 0.01, max: 1_000_000 },
  { name: "expiry_price", label: "Underlying price at expiry ($)", value: 80, min: 0, max: 1_000_000 },
  { name: "hedge_percent", label: "Hedge coverage (%)", value: 100, min: 0, max: 100 },
] as const;

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

export default function HedgeComparison() {
  const [url, setUrl] = useState("/api/hedge");
  const { data, error, loading } = useApi<HedgeResult>(url);
  const submitted: Record<string, string> = url.includes("?")
    ? Object.fromEntries(new URLSearchParams(url.split("?")[1]))
    : Object.fromEntries(fields.map(({ name, value }) => [name, String(value)]));

  function compare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const params = new URLSearchParams(fields.map(({ name }) => [name, String(values.get(name))]));
    setUrl(`/api/hedge?${params}`);
  }

  return (
    <Card title="Hedge Comparison Lab"
      sub="Compare expiration profit or loss per underlying unit. Each hedge covers the same share of the position.">
      <div className="stack">
        <form className="stack" onSubmit={compare}>
          <div className="grid cols-3">
            {fields.map(({ name, label, value, min, max }) => (
              <label key={name} className="field">
                <span>{label}</span>
                <input className="input" type="number" name={name} defaultValue={value} min={min} max={max} step="0.01" required />
              </label>
            ))}
          </div>
          <div><button className="button button-primary" type="submit" disabled={loading}>Compare hedges</button></div>
        </form>
        {error && <ErrorState message={error} />}
        {loading && <Skeleton height={300} />}
        {data && !loading && !error && (
          <>
            <h3>Profit or loss per unit at {usd.format(data.scenario.expiry_price)} expiry</h3>
            <div className="grid cols-3">
              {strategies.map(({ key, label }) => (
                <Stat key={key} label={label} value={usd.format(data.scenario[key])}
                  tone={data.scenario[key] === 0 ? undefined : data.scenario[key] > 0 ? "up" : "down"} />
              ))}
            </div>
            <div style={{ height: 320 }} role="group" aria-label="Expiration profit or loss for the three strategies">
              <ResponsiveContainer>
                <LineChart data={data.curve} margin={{ top: 10, right: 16, bottom: 24, left: 18 }}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="expiry_price" type="number" domain={[0, "dataMax"]} tickFormatter={(v) => money(v, true)}
                    label={{ value: "Underlying price at expiry (USD)", position: "insideBottom", offset: -12 }} />
                  <YAxis tickFormatter={(v) => money(v, true)}
                    label={{ value: "Profit or loss (USD)", angle: -90, position: "insideLeft" }} />
                  <ReferenceLine y={0} stroke="var(--faint)" />
                  <ReferenceLine x={data.scenario.expiry_price} stroke="var(--faint)" strokeDasharray="4 4" />
                  <Tooltip labelFormatter={(price) => `Expiry price: ${usd.format(Number(price))}`}
                    formatter={(value, name) => [typeof value === "number" ? usd.format(value) : "—", name]} />
                  <Legend verticalAlign="top" />
                  {strategies.map(({ key, label, dash }, index) => (
                    <Line key={key} dataKey={key} name={label} type="linear" stroke={colorFor(index)}
                      strokeWidth={2.5} strokeDasharray={dash} dot={false} isAnimationActive={false} />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
            <p className="small muted">{data.assumptions}</p>
          </>
        )}
        <HedgePricing hedge={submitted} />
      </div>
    </Card>
  );
}
