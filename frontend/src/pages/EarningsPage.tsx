import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { compact, day, num, pct, sourceName } from "../format";
import type { Check } from "../types";
import { useAsync } from "../useAsync";

const STATUS_WORD: Record<Check["status"], string> = { ok: "Clear", watch: "Watch", flag: "Flag", "n/a": "No data" };

const COMPONENT_NAMES: Record<string, string> = {
  DSRI: "Receivables to sales",
  GMI: "Gross margin",
  AQI: "Asset quality",
  SGI: "Sales growth",
  DEPI: "Depreciation",
  SGAI: "SG&A to sales",
  TATA: "Accruals to assets",
  LVGI: "Leverage",
};

function CheckTile({ c }: { c: Check }) {
  const years = [...new Set(c.inputs.map((i) => i.fiscal_end))].sort();
  const fields = [...new Set(c.inputs.map((i) => i.field))];
  return (
    <section className="tile check" aria-label={c.name}>
      <header><h2>{c.name}</h2><span className="provenance">{c.threshold}</span></header>
      <div className="verdict">
        <span className={`v status-${c.status}`}>{c.display}</span>
        <span className={`pill status-${c.status}`}>{STATUS_WORD[c.status]}</span>
      </div>
      <p className="lede">{c.explanation}</p>
      {c.details.components && (
        <div className="components">
          {Object.entries(c.details.components).map(([k, v]) => (
            <div key={k}><b>{COMPONENT_NAMES[k] ?? k}</b><span className="num">{num(v, 3)}</span></div>
          ))}
        </div>
      )}
      <details>
        <summary>Where these numbers come from</summary>
        <table style={{ marginTop: 6 }}>
          <thead>
            <tr><th>Line item</th>{years.map((y) => <th className="num" key={y}>FY ending {day(y)}</th>)}</tr>
          </thead>
          <tbody>
            {fields.map((f) => (
              <tr key={f}>
                <td>{c.inputs.find((i) => i.field === f)?.label}</td>
                {years.map((y) => {
                  const i = c.inputs.find((x) => x.field === f && x.fiscal_end === y);
                  if (!i) return <td key={y} />;
                  const v = compact(i.value);
                  return (
                    <td key={y} className="num" title={i.tag ?? "Not reported"}>
                      {i.url ? <a href={i.url} target="_blank" rel="noreferrer">{v}</a> : v}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        <p className="faint" style={{ fontSize: 12.5 }}>Hover a number for its XBRL tag; click it to open the filing.</p>
      </details>
    </section>
  );
}

export function EarningsPage() {
  const { symbol = "" } = useParams();
  const { data, error, loading } = useAsync(() => api.earnings(symbol), [symbol]);

  if (error) return <div className="error">{error} <Link to="/">Pick another ticker</Link></div>;
  if (!data) return <p className="muted">{loading ? `Reading ${symbol.toUpperCase()}'s filings...` : ""}</p>;
  const r = data.report;
  const flags = r.checks.filter((c) => c.status === "flag").length;
  const watches = r.checks.filter((c) => c.status === "watch").length;

  return (
    <>
      <div className="headline">
        <h1>{data.symbol}</h1>
        <span className="company">{data.company ?? ""}</span>
        <div className="quote">
          <span>
            Earnings quality for the fiscal year ending {day(r.fiscal_end)}:{" "}
            {flags ? <strong className="down">{flags} flagged</strong> : <strong className="up">nothing flagged</strong>}
            {watches ? <>, <strong style={{ color: "var(--watch)" }}>{watches} to watch</strong></> : null}.
          </span>
          <span className="faint">Data from {sourceName(data.source)}</span>
        </div>
      </div>
      {r.checks.length === 0 ? (
        <div className="error">{r.note}</div>
      ) : (
        <div className="checks">{r.checks.map((c) => <CheckTile key={c.id} c={c} />)}</div>
      )}
      {r.history.length > 1 && (
        <section className="tile" style={{ marginTop: "var(--grout-gap)" }} aria-label="History">
          <header><h2>By year</h2></header>
          <table>
            <thead>
              <tr><th>Fiscal year ending</th><th className="num">Revenue</th><th className="num">Net income</th>
                <th className="num">Operating cash flow</th><th className="num">Cash conversion</th>
                <th className="num">Accruals ratio</th><th className="num">M-score</th></tr>
            </thead>
            <tbody>
              {[...r.history].reverse().map((h) => (
                <tr key={h.fiscal_end}>
                  <td className="mono">{h.fiscal_end}</td>
                  <td className="num">{compact(h.revenue)}</td>
                  <td className="num">{compact(h.net_income)}</td>
                  <td className="num">{compact(h.cfo)}</td>
                  <td className="num">{h.cash_conversion != null ? `${num(h.cash_conversion)}x` : "–"}</td>
                  <td className="num">{pct(h.accruals_ratio)}</td>
                  <td className={`num ${h.m_score != null && h.m_score > -1.78 ? "down" : ""}`}>{num(h.m_score)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      <p className="faint" style={{ marginTop: 14 }}>{r.note} <Link to={`/t/${data.symbol}`}>Back to {data.symbol}</Link></p>
    </>
  );
}
