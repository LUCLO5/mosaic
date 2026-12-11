# Mosaic — Open-Source Research Terminal: Design

Approved 2026-12-11 by Lucian Lonsdale. Mirror of the shared design doc.

## Intent

Mosaic is an open-source research terminal that puts scattered market, account and
alternative data on one screen, so a trader can find their own edge faster. It is named
for mosaic theory: combining many small public facts into an insight no single source gives.

- **Why open source:** the value is in tying resources together; anyone clones it, adds
  their own keys, and plugs in new sources.
- **Why not shipped signals:** if every user gets the same signal, it stops working.
  Mosaic gathers and tests; the user brings the thesis.
- **Success:** people star and use the repo because it helps them generate alpha, and it
  stands as a portfolio project for finance and accounting recruiters.
- **Home:** github.com/LUCLO5/mosaic, with a public demo on GitHub Pages.

## Goals, non-goals, anti-goals

**Goals**

- One ticker page that combines price, options, news sentiment, insider and congressional
  trades, prediction-market odds, satellite imagery and the user's own position.
- A signal lab that tests whether a signal beat SPY historically.
- An earnings quality panel that flags accounting red flags.
- New sources added as plug-ins, including any MCP server.
- Runs locally with one command; a static demo anyone can open.

**Non-goals for v1**

- Placing trades. v1 is read-only.
- Real-time tick data or low-latency streaming.
- Hosting user keys or accounts on a server.

**Anti-goals (failure even if it works)**

- A tool that hands everyone the same "buy" signal.
- Anything that reads as financial advice.
- A demo that republishes data its provider forbids sharing.
- A repo that only its author can set up.

## Approaches

| Approach | Strength | Trade-off | Decision |
| --- | --- | --- | --- |
| Python core + local web dashboard | Rich charts and satellite tiles; Python is what quants use | Two parts to build | **Chosen** |
| Terminal app (Textual) | Hacker look | Satellite images and rich charts are hard in a terminal | Dropped |
| MCP server only, AI as the interface | Ties into GrokBotMCP | No visual terminal; weak portfolio demo | Later add-on |

## Architecture

One Python core fetches from source plug-ins, caches everything locally and serves both
the live dashboard and the static demo.

```mermaid
flowchart TB
  subgraph Sources["Source plug-ins (one file each; any MCP server can plug in)"]
    AV[Alpha Vantage] --- ED[SEC EDGAR] --- OD[Odds markets] --- SK[SkyFi] --- BR[Broker: Alpaca or MCP]
  end
  Sources --> Core
  subgraph Core["Python core: FastAPI, pandas, MCP Python SDK"]
    C[Cache: DuckDB] --- L[Signal lab] --- E[Earnings quality]
  end
  Core --> Live[Live dashboard: React on localhost]
  Core --> Demo[GitHub Pages demo: cached EDGAR data]
  Core -.-> MCP[MCP server, later]
```

- **Back end:** Python, FastAPI, pandas, the official MCP Python SDK, DuckDB cache.
- **Front end:** React + TypeScript (Vite), TradingView Lightweight Charts, MapLibre.
- **Run it:** `docker compose up`; keys from `.env`.
- **Demo:** a scheduled GitHub Action exports JSON; the same React build reads it on Pages.
- **Plug-in contract:** a source is one Python class that declares what it provides and
  returns tidy tables. Panels ask for data types, not sources.

## v1 features

1. **Ticker page:** price, options snapshot (IV, put/call), news sentiment, insider and
   congressional trades, prediction-market odds, satellite tile of a user-chosen site,
   the user's position. Each panel shows source and freshness; a missing source hides
   its panel instead of breaking the page.
2. **Signal lab:** pick a signal and date range; forward returns vs SPY at 5, 20 and 60
   days: hit rate, average excess return, Sharpe, max drawdown, sample size.
3. **Earnings quality panel:** accruals ratio, Beneish M-score, receivables vs revenue,
   cash conversion. Each flag links to the filing it came from.

## Constraints

- MIT license. Keys stay local in `.env`. Demo data must be shareable (SEC EDGAR is public
  domain). Free tiers first, with caching. "Not financial advice" disclaimer everywhere.
  SkyFi is reached through its own API.

## Decisions

- Name: Mosaic. Broker default: Alpaca (public API); Robinhood through an MCP source.
