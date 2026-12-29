import { percent, ratio } from "../format";
import { Card, Stat } from "./ui";

interface Deflation { trials: number | null; annual_threshold: number | null; dsr: number | null }
export interface Selection {
  best: string; best_annual_sharpe: number | null; best_psr: number | null;
  annual_sharpe_sd: number | null; average_correlation: number | null;
  counted: Deflation; effective: Deflation; max_trials_at_95: number | null; beyond_max: boolean; confidence: number;
  rules: { name: string; annual_sharpe: number | null; skewness: number | null; kurtosis: number | null; psr: number | null }[];
  limits: string[];
}

const chance = (value: number | null) => (value == null ? "—" : percent(value, 1));

export default function SelectionCheck({ data }: { data: Selection }) {
  const n = data.counted.trials ?? data.rules.length;
  const passes = (data.counted.dsr ?? 0) >= data.confidence;
  const survives = data.max_trials_at_95 == null ? `Fewer than ${n}` : data.beyond_max
    ? `More than ${data.max_trials_at_95.toLocaleString()}` : data.max_trials_at_95.toLocaleString();
  return (
    <Card title={`Is the winner just the luckiest of ${n}?`}
      sub="Probabilistic and deflated Sharpe ratios: the chance the best rule's true return per risk beats cash, allowing for how many rules were tried">
      <p>
        <strong>{data.best}</strong> had the highest return per risk ({ratio(data.best_annual_sharpe)}). Allowing for the {n} rules tried,
        the chance its true return per risk beats cash is <strong>{chance(data.counted.dsr)}</strong>,{" "}
        {passes ? `above the ${percent(data.confidence, 0)} bar.` : `below the ${percent(data.confidence, 0)} bar.`}
      </p>
      <div className="grid cols-4">
        <Stat label="Before allowing for selection" value={chance(data.best_psr)} note="Probabilistic Sharpe ratio" />
        <Stat label={`After allowing for ${n} rules`} value={chance(data.counted.dsr)} tone={passes ? "up" : "down"}
          note={`Bar to beat: ${ratio(data.counted.annual_threshold)} return per risk`} />
        <Stat label="Allowing for their overlap" value={chance(data.effective.dsr)}
          note={`Average correlation ${ratio(data.average_correlation)} ≈ ${ratio(data.effective.trials, 1)} independent rules`} />
        <Stat label={`Rules it could survive at ${percent(data.confidence, 0)}`} value={survives} note="Independent rules with this spread of results" />
      </div>
      <div className="scroll-x section">
        <table className="table">
          <thead>
            <tr>
              <th>Strategy</th><th className="right">Return per risk</th><th className="right">Skewness</th>
              <th className="right">Kurtosis</th><th className="right">Chance it beats cash</th>
            </tr>
          </thead>
          <tbody>
            {data.rules.map((rule) => (
              <tr key={rule.name}>
                <td>{rule.name === data.best ? <strong>{rule.name}</strong> : rule.name}</td>
                <td className="right">{ratio(rule.annual_sharpe)}</td>
                <td className="right">{ratio(rule.skewness)}</td>
                <td className="right">{ratio(rule.kurtosis, 1)}</td>
                <td className="right">{chance(rule.psr)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        The more rules you try, the higher the best one's return per risk will be by luck alone. The bar to beat is the return per risk the
        best of {n} skill-less rules would be expected to show, given that the rules' results spread by {ratio(data.annual_sharpe_sd)}.
        Negative skewness and fat tails (kurtosis above 3) make a Sharpe ratio less reliable. Method: Bailey and López de Prado (2012, 2014).
      </p>
      <ul className="small muted">
        {data.limits.map((limit) => <li key={limit}>{limit}</li>)}
      </ul>
    </Card>
  );
}
