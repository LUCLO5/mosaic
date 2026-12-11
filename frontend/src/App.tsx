import { useState } from "react";
import { HashRouter, Link, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { DEMO, api } from "./api";
import { EarningsPage } from "./pages/EarningsPage";
import { SignalLab } from "./pages/SignalLab";
import { TickerPage } from "./pages/TickerPage";
import { useAsync } from "./useAsync";

const PICKS = ["NVDA", "AAPL", "MSFT", "TSLA", "IBM"];

function Logo() {
  return (
    <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
      <rect x="2" y="2" width="13" height="13" rx="1.5" fill="#D8B25C" />
      <rect x="17" y="2" width="13" height="13" rx="1.5" fill="#4DB59A" />
      <rect x="2" y="17" width="13" height="13" rx="1.5" fill="#2E4775" />
      <rect x="17" y="17" width="13" height="13" rx="1.5" fill="#E2634E" />
    </svg>
  );
}

function Search() {
  const [value, setValue] = useState("");
  const nav = useNavigate();
  return (
    <form
      className="search"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        const t = value.trim().toUpperCase();
        if (t) nav(`/t/${t}`);
        setValue("");
      }}
    >
      <label htmlFor="q" className="faint" style={{ fontSize: 13 }}>Ticker</label>
      <input id="q" value={value} onChange={(e) => setValue(e.target.value)} placeholder="Look up a ticker" autoComplete="off" />
    </form>
  );
}

function Home() {
  const index = useAsync(() => (DEMO ? api.demoIndex() : Promise.resolve(null)), []);
  const picks = DEMO ? index.data?.symbols.map((s) => s.symbol) ?? [] : PICKS;
  return (
    <div className="welcome">
      <h1>Many small public facts, one picture.</h1>
      <p>
        Mosaic puts prices, options, news, insider and congressional trades, prediction-market odds, satellite
        imagery and your own position on one screen, then lets you test whether a signal actually beat the market.
        You bring the thesis.
      </p>
      <div className="picks">
        {picks.map((t) => <Link key={t} to={`/t/${t}`}>{t}</Link>)}
      </div>
      {DEMO && (
        <p style={{ fontSize: 15 }}>
          This is the public demo, built from SEC filings. <a href="https://github.com/LUCLO5/mosaic">Run it yourself</a>{" "}
          with your own keys to light up every source.
        </p>
      )}
    </div>
  );
}

function Shell() {
  const health = useAsync(() => api.health(), []);
  const mode = health.data?.mode;
  const active = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");
  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/" className="brand"><Logo /> Mosaic</Link>
        <nav className="nav" aria-label="Main">
          <NavLink to="/lab" className={active}>Signal lab</NavLink>
          <NavLink to="/earnings/NVDA" className={active}>Earnings quality</NavLink>
        </nav>
        <Search />
        {mode === "sample" && <span className="mode sample" title="Synthetic data. Add keys in .env for real data.">Sample data</span>}
        {mode === "demo" && <span className="mode demo">Public demo</span>}
        {mode === "live" && <span className="mode">Live</span>}
        {health.error && <span className="mode" style={{ color: "var(--down)" }}>API offline</span>}
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/t/:symbol" element={<TickerPage />} />
          <Route path="/lab" element={<SignalLab />} />
          <Route path="/earnings/:symbol" element={<EarningsPage />} />
        </Routes>
      </main>
      <footer className="footer">
        <span>Research tool, not financial advice.</span>
        <a href="https://github.com/LUCLO5/mosaic">Source on GitHub</a>
        <span>MIT license</span>
      </footer>
    </div>
  );
}

export default function App() {
  return (
    <HashRouter>
      <Shell />
    </HashRouter>
  );
}
