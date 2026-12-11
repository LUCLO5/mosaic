import { Suspense, lazy } from "react";
import { Link, useParams } from "react-router-dom";
import { DEMO, api } from "../api";
import { MosaicBar } from "../components/MosaicBar";
import { PriceChart } from "../components/PriceChart";
import { Empty, Tile } from "../components/Tile";
import { compact, day, money, num, pct, signClass } from "../format";
import type { Panel, Row, TickerView } from "../types";
import { useAsync } from "../useAsync";

// The map library is large, so it loads only when a site is shown.
const SiteMap = lazy(() => import("../components/SiteMap").then((m) => ({ default: m.SiteMap })));

const s = (p: Panel | undefined, k: string): number | null => {
  const v = p?.summary?.[k];
  return typeof v === "number" ? v : null;
};

function Stat({ k, v, cls = "" }: { k: string; v: string; cls?: string }) {
  return (
    <div className="stat">
      <span className={`v ${cls}`}>{v}</span>
      <span className="k">{k}</span>
    </div>
  );
}

function PriceTile({ p }: { p: Panel }) {
  return (
    <Tile title="Price" panel={p} className="span-8 tall">
      <div className="stat-row">
        <Stat k="Last close" v={money(s(p, "last"))} />
        <Stat k="1 day" v={pct(s(p, "chg_1d"), 1, true)} cls={signClass(s(p, "chg_1d"))} />
        <Stat k="1 month" v={pct(s(p, "chg_1m"), 1, true)} cls={signClass(s(p, "chg_1m"))} />
        <Stat k="1 year" v={pct(s(p, "chg_1y"), 1, true)} cls={signClass(s(p, "chg_1y"))} />
      </div>
      <PriceChart rows={p.rows} />
    </Tile>
  );
}

function PositionTile({ p }: { p: Panel }) {
  const pos = p.rows[0];
  return (
    <Tile title="Your position" panel={p}>
      {!pos ? (
        <Empty>You don't hold this stock in the connected account.</Empty>
      ) : (
        <div className="stat-row">
          <Stat k="Shares" v={num(pos.qty as number, 0)} />
          <Stat k="Average cost" v={money(pos.avg_entry as number)} />
          <Stat k="Market value" v={money(pos.market_value as number)} />
          <Stat
            k="Unrealized"
            v={`${money(pos.unrealized_pl as number)} (${pct(pos.unrealized_plpc as number, 1, true)})`}
            cls={signClass(pos.unrealized_pl as number)}
          />
        </div>
      )}
    </Tile>
  );
}

function OptionsTile({ p }: { p: Panel }) {
  return (
    <Tile title="Options" panel={p}>
      <div className="stat-row">
        <Stat k="ATM implied vol" v={pct(s(p, "atm_iv"))} />
        <Stat k="Put/call volume" v={num(s(p, "put_call_volume"))} />
        <Stat k="Put/call open interest" v={num(s(p, "put_call_oi"))} />
      </div>
      <p className="lede">
        Nearest expiry {day(p.summary.nearest_expiration as string)}, chain as of {day(p.summary.as_of as string)}.
        Ratios above 1 mean more puts than calls.
      </p>
    </Tile>
  );
}

function NewsTile({ p }: { p: Panel }) {
  const avg = s(p, "avg_sentiment");
  return (
    <Tile title="News" panel={p} className="span-5">
      {avg != null && (
        <p className="lede">
          <strong className={signClass(avg)}>{num(avg)}</strong> average sentiment across {p.summary.articles}{" "}
          articles, {pct(s(p, "bullish_share"), 0)} bullish and {pct(s(p, "bearish_share"), 0)} bearish.
        </p>
      )}
      <div className="scroll" style={{ overflow: "auto" }}>
        {p.rows.slice(0, 15).map((n: Row, i) => (
          <div className="news-item" key={i}>
            {n.url ? (
              <a href={n.url as string} target="_blank" rel="noreferrer">{n.title}</a>
            ) : (
              <span className="title">{n.title}</span>
            )}
            <div className="meta">
              {n.source}, {day(n.published as string)}{" "}
              <span className={signClass(n.sentiment as number)}>{n.label}</span>
            </div>
          </div>
        ))}
      </div>
    </Tile>
  );
}

const CODES: Record<string, string> = { P: "Buy", S: "Sale", A: "Grant", M: "Exercise", F: "Tax", G: "Gift" };

function InsiderTile({ p }: { p: Panel }) {
  const span = DEMO ? "span-7" : "span-4";
  const shown = p.rows.filter((r) => r.code === "P" || r.code === "S").slice(0, 40);
  const rows = shown.length ? shown : p.rows.slice(0, 40);
  return (
    <Tile title="Insiders" panel={p} className={span}>
      <p className="lede">
        Last {p.summary.window_days ?? 180} days: <strong className="up">{p.summary.buyers ?? 0} buying</strong>{" "}
        ({money(s(p, "buy_value"), 0)}), <strong className="down">{p.summary.sellers ?? 0} selling</strong>{" "}
        ({money(s(p, "sell_value"), 0)}). Dated by Form 4 filing.
      </p>
      <div className="scroll" style={{ overflow: "auto" }}>
        <table>
          <thead>
            <tr><th>Filed</th><th>Insider</th><th>Type</th><th className="num">Value</th></tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <td className="mono">{r.filed}</td>
                <td>
                  {r.url ? <a href={r.url as string} target="_blank" rel="noreferrer">{r.owner}</a> : r.owner}
                  <div className="faint" style={{ fontSize: 12 }}>{r.title}</div>
                </td>
                <td className={r.code === "P" ? "up" : r.code === "S" ? "down" : "muted"}>
                  {CODES[r.code as string] ?? r.code}
                </td>
                <td className="num">{compact(r.value as number)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Tile>
  );
}

function CongressTile({ p }: { p: Panel }) {
  return (
    <Tile title="Congress" panel={p} className="span-3">
      <p className="lede">
        Past year: <strong className="up">{p.summary.buys ?? 0} buys</strong>,{" "}
        <strong className="down">{p.summary.sells ?? 0} sells</strong> by {p.summary.members ?? 0} members.
      </p>
      <div className="scroll" style={{ overflow: "auto" }}>
        <table>
          <thead><tr><th>Filed</th><th>Member</th><th className="num">Amount</th></tr></thead>
          <tbody>
            {p.rows.slice(0, 30).map((r, i) => (
              <tr key={i}>
                <td className="mono">{r.filed}</td>
                <td>
                  <span className={r.type === "BUY" ? "up" : "down"}>{r.type === "BUY" ? "Buy" : "Sell"}</span>{" "}
                  {r.politician}
                  <div className="faint" style={{ fontSize: 12 }}>{r.chamber === "SENATE" ? "Senate" : "House"}, {r.party}</div>
                </td>
                <td className="num">{compact(r.amount_min as number)}–{compact(r.amount_max as number)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Tile>
  );
}

function OddsTile({ p }: { p: Panel }) {
  return (
    <Tile title="Prediction markets" panel={p} className="span-5">
      {p.rows.length === 0 ? (
        <Empty>No open markets mention this company right now.</Empty>
      ) : (
        <div className="scroll" style={{ overflow: "auto" }}>
          {p.rows.slice(0, 12).map((r, i) => (
            <div className="news-item" key={i}>
              {r.url ? (
                <a href={r.url as string} target="_blank" rel="noreferrer">{r.question}</a>
              ) : (
                <span className="title">{r.question}</span>
              )}
              <div className="meta">
                <span className="num" style={{ color: "var(--ink)" }}>{pct(r.yes_price as number, 0)}</span> yes on{" "}
                {r.venue}, {compact(r.volume as number)} volume{r.end_date ? `, closes ${day(r.end_date as string)}` : ""}
              </div>
              <div className="odds-bar"><i style={{ width: `${Number(r.yes_price) * 100}%` }} /></div>
            </div>
          ))}
        </div>
      )}
    </Tile>
  );
}

function SatelliteTile({ p, view }: { p: Panel; view: TickerView }) {
  const site = view.sites[0];
  return (
    <section className="tile span-7" aria-label="Satellite">
      <header>
        <h2>Satellite{site ? `: ${site.name}` : ""}</h2>
        {p.status === "ok" && <span className="provenance">SkyFi archive</span>}
      </header>
      <div className="body">
        {site ? (
          <Suspense fallback={<div className="map" />}><SiteMap site={site} /></Suspense>
        ) : (
          <Empty>
            Pick a site that matters for {view.symbol}, such as a factory, port or store, and add it to{" "}
            <code>watchlist.toml</code>. Mosaic doesn't guess locations.
          </Empty>
        )}
        {site && p.status === "ok" && p.rows.length > 0 && (
          <div className="thumbs">
            {p.rows.slice(0, 8).map((r, i) => (
              <figure key={i}>
                {r.thumbnail && <img src={r.thumbnail as string} alt={`${r.provider} scene, ${day(r.captured as string)}`} loading="lazy" />}
                <figcaption>{day(r.captured as string)}, {r.resolution}</figcaption>
              </figure>
            ))}
          </div>
        )}
        {site && p.status !== "ok" && (
          <p className="lede" style={{ marginTop: 8 }}>
            {p.status === "needs_setup" ? "Add SKYFI_API_KEY to .env to list recent high-resolution scenes over this site." : p.message}
          </p>
        )}
      </div>
    </section>
  );
}

const VERDICT: Record<string, string> = { ok: "Clear", watch: "Watch", flag: "Flag", "n/a": "No data" };

function EarningsSummaryTile({ symbol }: { symbol: string }) {
  const { data, error } = useAsync(() => api.earnings(symbol), [symbol]);
  return (
    <section className="tile span-5" aria-label="Earnings quality">
      <header>
        <h2>Earnings quality</h2>
        {data && <span className="provenance">FY ending {day(data.report.fiscal_end)}</span>}
      </header>
      <div className="body">
        {error && <Empty>{error}</Empty>}
        {data && (
          <table>
            <tbody>
              {data.report.checks.map((c) => (
                <tr key={c.id}>
                  <td>{c.name}</td>
                  <td className={`num status-${c.status}`}>{c.display}</td>
                  <td style={{ textAlign: "right" }}><span className={`pill status-${c.status}`}>{VERDICT[c.status]}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="lede" style={{ marginTop: 10 }}>
          <Link to={`/earnings/${symbol}`}>See the ratios and the filings behind them</Link>
        </p>
      </div>
    </section>
  );
}

/** The public demo only carries SEC data, so it leads with that and previews the rest. */
function DemoTicker({ data }: { data: TickerView }) {
  return (
    <div className="tiles">
      <InsiderTile p={data.panels.insider} />
      <EarningsSummaryTile symbol={data.symbol} />
      <section className="tile span-12" aria-label="Full terminal preview">
        <header>
          <h2>Running locally, every tile fills in</h2>
          <span className="provenance">Preview with sample data</span>
        </header>
        <p className="lede">
          With your own keys Mosaic adds prices, options, news sentiment, congressional trades, prediction-market
          odds, satellite scenes and your position. <a href="https://github.com/LUCLO5/mosaic#quick-start">Set it up in two minutes</a>.
        </p>
        <img src={`${import.meta.env.BASE_URL}preview.png`} alt="Mosaic ticker page with every source connected, using sample data"
          style={{ width: "100%", borderRadius: 2, display: "block" }} loading="lazy" />
      </section>
    </div>
  );
}

export function TickerPage() {
  const { symbol = "" } = useParams();
  const { data, error, loading } = useAsync(() => api.ticker(symbol), [symbol]);

  if (error) {
    return (
      <div className="error">
        {error} <Link to="/">Pick another ticker</Link>
      </div>
    );
  }
  if (!data) return <p className="muted">{loading ? `Gathering every source for ${symbol.toUpperCase()}...` : ""}</p>;

  const P = data.panels;
  const price = P.prices;
  return (
    <>
      <div className="headline">
        <h1>{data.symbol}</h1>
        <span className="company">{data.company ?? ""}</span>
        {price?.status === "ok" && (
          <div className="quote">
            <span className="last">{money(s(price, "last"))}</span>
            <span className={signClass(s(price, "chg_1d"))}>{pct(s(price, "chg_1d"), 2, true)} on the day</span>
            <span className="faint">close of {day(price.summary.as_of as string)}</span>
          </div>
        )}
      </div>
      {Object.values(P).some((p) => p.source?.includes("sample")) && (
        <div className="banner">
          <strong>Sample data.</strong> Prices, trades, news and filings here are randomly generated so you can try
          Mosaic without keys. Add your keys to <code>.env</code> to see real data.
        </div>
      )}
      <MosaicBar panels={P} />
      {DEMO ? <DemoTicker data={data} /> : (
      <div className="tiles">
        {price?.status === "ok" ? (
          <PriceTile p={price} />
        ) : (
          <Tile title="Price" panel={price} className="span-8" />
        )}
        <div className="span-4" style={{ display: "flex", flexDirection: "column", gap: "var(--grout-gap)" }}>
          <PositionTile p={P.positions} />
          <OptionsTile p={P.options} />
          <Tile title="Go deeper" className="" >
            <p className="lede" style={{ margin: 0 }}>
              <Link to={`/earnings/${data.symbol}`}>Check {data.symbol}'s earnings quality</Link> or{" "}
              <Link to={`/lab?symbol=${data.symbol}`}>test a signal on it</Link>.
            </p>
          </Tile>
        </div>
        <NewsTile p={P.news} />
        <InsiderTile p={P.insider} />
        <CongressTile p={P.congress} />
        <OddsTile p={P.odds} />
        <SatelliteTile p={P.imagery} view={data} />
      </div>
      )}
    </>
  );
}
