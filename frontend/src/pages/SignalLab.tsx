import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { DEMO, api } from "../api";
import { Empty } from "../components/Tile";
import { day, num, pct, signClass, sourceName } from "../format";
import type { BacktestView, EventOutcome, Signal } from "../types";
import { useAsync } from "../useAsync";

const HORIZON_LABEL: Record<number, string> = { 5: "1 week", 20: "1 month", 60: "3 months" };

function ExcessBars({ events, horizon }: { events: EventOutcome[]; horizon: number }) {
  const pts = events.filter((e) => e.excess[horizon] != null);
  if (!pts.length) return <Empty>No event has {HORIZON_LABEL[horizon] ?? `${horizon} days`} of history after it yet.</Empty>;
  const W = 760, H = 220, pad = { l: 44, r: 8, t: 12, b: 28 };
  const vals = pts.map((e) => e.excess[horizon]);
  const lim = Math.max(0.02, ...vals.map(Math.abs));
  const y = (v: number) => pad.t + ((lim - v) / (2 * lim)) * (H - pad.t - pad.b);
  const bw = Math.min(28, (W - pad.l - pad.r) / pts.length);
  const ticks = [-lim, -lim / 2, 0, lim / 2, lim];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Excess return versus SPY ${HORIZON_LABEL[horizon] ?? horizon} after each event`}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--ink-faint)" : "var(--rule)"} strokeWidth={t === 0 ? 1 : 0.5} />
          <text x={pad.l - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--ink-faint)" fontFamily="var(--mono)">
            {pct(t, 0, true)}
          </text>
        </g>
      ))}
      {pts.map((e, i) => {
        const v = e.excess[horizon];
        return (
          <rect key={e.event_date} x={pad.l + i * bw + bw * 0.15} width={Math.max(1, bw * 0.7)}
            y={Math.min(y(v), y(0))} height={Math.max(1, Math.abs(y(v) - y(0)))}
            fill={v >= 0 ? "var(--up)" : "var(--down)"}>
            <title>{`${day(e.event_date)}: ${pct(v, 1, true)} vs SPY`}</title>
          </rect>
        );
      })}
      {pts.length * bw < 220 ? (
        <text x={pad.l} y={H - 8} fontSize="11" fill="var(--ink-faint)">
          {pts.length === 1 ? day(pts[0].event_date) : `${day(pts[0].event_date)} to ${day(pts[pts.length - 1].event_date)}`}
        </text>
      ) : (
        <>
          <text x={pad.l} y={H - 8} fontSize="11" fill="var(--ink-faint)">{day(pts[0].event_date)}</text>
          <text x={pad.l + pts.length * bw} y={H - 8} fontSize="11" fill="var(--ink-faint)" textAnchor="end">
            {day(pts[pts.length - 1].event_date)}
          </text>
        </>
      )}
    </svg>
  );
}

function Results({ r }: { r: BacktestView }) {
  const [horizon, setHorizon] = useState(r.stats.find((s) => s.horizon === 20)?.horizon ?? r.stats[0]?.horizon ?? 20);
  return (
    <section className="tile" aria-label="Results">
      <header>
        <h2>{r.signal.name} on {r.symbol}</h2>
        <span className="provenance">vs {r.benchmark}, data from {sourceName(r.sources.join(","))}</span>
      </header>
      {r.warnings.map((w) => <div className="warning" key={w}>{w}</div>)}
      <table>
        <thead>
          <tr>
            <th>Held for</th><th className="num">Events</th><th className="num">Beat SPY</th>
            <th className="num">Avg excess</th><th className="num">Median excess</th>
            <th className="num">Avg return</th><th className="num">Sharpe</th><th className="num">Max drawdown</th>
          </tr>
        </thead>
        <tbody>
          {r.stats.map((s) => (
            <tr key={s.horizon}>
              <td>{HORIZON_LABEL[s.horizon] ?? `${s.horizon} days`} <span className="faint">({s.horizon} trading days)</span></td>
              <td className="num">{s.n}</td>
              <td className="num">{pct(s.hit_rate, 0)}</td>
              <td className={`num ${signClass(s.avg_excess)}`}>{pct(s.avg_excess, 2, true)}</td>
              <td className={`num ${signClass(s.median_excess)}`}>{pct(s.median_excess, 2, true)}</td>
              <td className="num">{pct(s.avg_return, 2, true)}</td>
              <td className="num">{num(s.sharpe)}</td>
              <td className={`num ${s.max_drawdown ? "down" : ""}`}>{pct(s.max_drawdown, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ display: "flex", alignItems: "baseline", gap: 12, margin: "18px 0 6px" }}>
        <h2 style={{ fontSize: 15, margin: 0 }}>Excess return after each event</h2>
        <div className="nav" role="group" aria-label="Holding period">
          {r.stats.map((s) => (
            <a href="#" key={s.horizon} className={s.horizon === horizon ? "active" : ""} aria-pressed={s.horizon === horizon}
              onClick={(e) => { e.preventDefault(); setHorizon(s.horizon); }}>
              {HORIZON_LABEL[s.horizon] ?? `${s.horizon}d`}
            </a>
          ))}
        </div>
      </div>
      <ExcessBars events={r.events} horizon={horizon} />
      <details style={{ marginTop: 10 }}>
        <summary className="muted" style={{ cursor: "pointer" }}>Every event ({r.events.length})</summary>
        <div className="scroll" style={{ overflow: "auto", marginTop: 8 }}>
          <table>
            <thead><tr><th>Became public</th><th>Entered at close of</th>{r.stats.map((s) => <th className="num" key={s.horizon}>{s.horizon}d vs SPY</th>)}</tr></thead>
            <tbody>
              {[...r.events].reverse().map((e) => (
                <tr key={e.event_date}>
                  <td className="mono">{e.event_date}</td>
                  <td className="mono">{e.entry_date}</td>
                  {r.stats.map((s) => (
                    <td key={s.horizon} className={`num ${signClass(e.excess[s.horizon])}`}>{pct(e.excess[s.horizon], 1, true)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      <p className="faint" style={{ fontSize: 13, marginTop: 12 }}>
        Each event enters at the first close after the information became public and is measured against {r.benchmark}{" "}
        over the same days. No costs, slippage or taxes. Past results don't predict future ones.
      </p>
    </section>
  );
}

export function SignalLab() {
  const [params] = useSearchParams();
  const signals = useAsync(() => api.signals(), []);
  const index = useAsync(() => (DEMO ? api.demoIndex() : Promise.resolve(null)), []);
  const [symbol, setSymbol] = useState((params.get("symbol") ?? "").toUpperCase());
  const [signalId, setSignalId] = useState("insider_cluster");
  const [values, setValues] = useState<Record<string, number>>({});
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [result, setResult] = useState<BacktestView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const signal: Signal | undefined = useMemo(
    () => signals.data?.find((s) => s.id === signalId),
    [signals.data, signalId],
  );
  useEffect(() => {
    if (signal) setValues(Object.fromEntries(Object.entries(signal.params).map(([k, p]) => [k, p.default])));
  }, [signal]);
  useEffect(() => {
    if (DEMO && !symbol && index.data?.symbols.length) setSymbol(index.data.symbols[0].symbol);
  }, [index.data, symbol]);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!symbol) return;
    setRunning(true);
    setError(null);
    try {
      setResult(await api.backtest({ symbol, signal: signalId, params: values, start: start || undefined, end: end || undefined }));
    } catch (err) {
      setResult(null);
      setError((err as Error).message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <>
      <div className="headline"><h1>Signal lab</h1>
        <span className="company">Did this signal beat the market after it happened?</span></div>
      <div className="lab">
        <form className="tile" onSubmit={run} aria-label="Back-test settings">
          <div className="field">
            <label htmlFor="sym">Ticker</label>
            {DEMO && index.data ? (
              <select id="sym" value={symbol} onChange={(e) => setSymbol(e.target.value)}>
                {index.data.symbols.map((s) => <option key={s.symbol} value={s.symbol}>{s.symbol}</option>)}
              </select>
            ) : (
              <input id="sym" className="ticker" value={symbol} placeholder="e.g. NVDA" required
                onChange={(e) => setSymbol(e.target.value.toUpperCase().trim())} />
            )}
          </div>
          <div className="field">
            <label htmlFor="sig">Signal</label>
            <select id="sig" value={signalId} onChange={(e) => setSignalId(e.target.value)}>
              {signals.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
            {signal && <span className="help">{signal.description}</span>}
          </div>
          {signal && Object.entries(signal.params).map(([k, p]) => (
            <div className="field" key={k}>
              <label htmlFor={k}>{p.label}</label>
              <input id={k} type="number" min={p.min} max={p.max} step={p.step} disabled={DEMO}
                value={values[k] ?? p.default}
                onChange={(e) => setValues({ ...values, [k]: Number(e.target.value) })} />
            </div>
          ))}
          {!DEMO && (
            <div className="row2">
              <div className="field"><label htmlFor="start">From</label>
                <input id="start" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></div>
              <div className="field"><label htmlFor="end">To</label>
                <input id="end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></div>
            </div>
          )}
          <button className="primary" type="submit" disabled={running || !symbol}>
            {running ? "Testing..." : "Run back-test"}
          </button>
          {DEMO && (
            <p className="help faint" style={{ fontSize: 12.5 }}>
              {index.data?.symbols.find((s) => s.symbol === symbol)?.backtests.length
                ? "The demo shows precomputed results with default settings."
                : "Back-tests need price history, which the demo can't republish. Run Mosaic locally to test any signal."}
            </p>
          )}
        </form>
        <div>
          {error && <div className="error">{error}</div>}
          {result ? <Results r={result} /> : !error && (
            <section className="tile">
              <Empty>
                Pick a ticker and a signal, then run the back-test. Mosaic finds every time the signal fired,
                enters at the next close and compares the stock with SPY one week, one month and three months later.
                {symbol && <> Or go back to <Link to={`/t/${symbol}`}>{symbol}</Link>.</>}
              </Empty>
            </section>
          )}
        </div>
      </div>
    </>
  );
}
