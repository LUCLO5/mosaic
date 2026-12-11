# Mosaic

[![CI](https://github.com/LUCLO5/mosaic/actions/workflows/ci.yml/badge.svg)](https://github.com/LUCLO5/mosaic/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-d8b25c.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-4db59a.svg)

**An open-source research terminal that puts scattered market data on one screen and tests whether a signal actually beat the market.**

Prices, options, news sentiment, insider trades, congressional trades, prediction-market odds, satellite imagery and your own brokerage position, side by side for one ticker. Then a signal lab that back-tests an idea against SPY, and an earnings quality screen that reads the company's SEC filings the way an auditor would.

Named for [mosaic theory](https://en.wikipedia.org/wiki/Mosaic_theory_(investments)): analysts may combine many small public facts into an insight no single fact gives. Mosaic gathers the facts and tests ideas. You bring the thesis.

**[Try the live demo](https://luclo5.github.io/mosaic/)** (built nightly from SEC filings) or run it yourself in two minutes with no keys.

![Ticker page in sample mode](docs/img/ticker.png)

> Research tool, not financial advice.

## What's on the screen

| Tile | What it shows | Source |
| --- | --- | --- |
| Mosaic bar | One colored tile per source: what it says right now, at a glance | All of them |
| Price | Daily candles, volume, 1-day, 1-month and 1-year change | Alpaca or Alpha Vantage |
| Options | At-the-money implied volatility, put/call volume and open interest | Alpha Vantage |
| News | Headlines with ticker-specific sentiment scores | Alpha Vantage |
| Insiders | Open-market buys and sales from Form 4, dated by filing | SEC EDGAR |
| Congress | Disclosed trades by members of Congress, dated by filing | Alpha Vantage |
| Prediction markets | Open markets that name the company, with yes odds | Polymarket, Kalshi |
| Satellite | A site you choose (a factory, port or parking lot) with recent archive scenes | SkyFi, Sentinel-2 basemap |
| Your position | Shares, cost basis and unrealized P/L, read-only | Alpaca, or any broker's MCP server |

Every tile shows where its data came from and how fresh it is. A source without a key shows how to connect it instead of breaking the page.

## Signal lab

![Signal lab](docs/img/signal-lab.png)

Pick a ticker and a signal. Mosaic finds every time the signal fired, enters at the first close **after the information became public**, and compares the stock with SPY 1 week, 1 month and 3 months later: events, hit rate, average and median excess return, Sharpe ratio and max drawdown.

| Signal | Fires when | Dated by |
| --- | --- | --- |
| Insider cluster buys | 3+ different insiders buy on the open market (Form 4 code P) within 30 days | The Form 4 filing that completed the cluster |
| Congressional buys | 2+ members of Congress disclose buys within 30 days | The disclosure filing date, often weeks after the trade |
| Earnings beat | EPS beats consensus by 5%+ | The report date |
| Volume spike | Volume reaches 3x its average over the previous 20 days | That day; entry is the next close |

All thresholds are adjustable. Dating by disclosure rather than trade date avoids the look-ahead bias that makes most "follow the insiders" back-tests look better than they are. Fewer than 10 events triggers a small-sample warning. No costs or slippage are modeled.

## Earnings quality

![Earnings quality](docs/img/earnings.png)

Four screens on the latest annual filing, each linked to the XBRL tag and SEC filing behind every number:

- **Beneish M-score** ([Beneish 1999](https://doi.org/10.2469/faj.v55.n5.2296)): eight ratios that rose in companies later caught manipulating earnings. Flag above -1.78.
- **Accruals ratio** (Sloan 1996, *The Accounting Review*): profit not yet backed by cash, as a share of average assets. Flag above 10%.
- **Receivables vs revenue**: receivables growing much faster than sales. Flag above 10 points.
- **Cash conversion**: operating cash flow per dollar of net income. Flag below 0.8x.

These are screens, not verdicts. A flag is a reason to read the filing.

## Quick start

**No keys, sample data (2 minutes):**

```bash
git clone https://github.com/LUCLO5/mosaic && cd mosaic
pip install -e backend
MOSAIC_SAMPLE_DATA=true mosaic serve          # API on http://localhost:8000
cd frontend && npm install && npm run dev     # in a second terminal: http://localhost:5173
```

Sample mode generates random prices, trades and filings from the ticker symbol, clearly labeled. SEC filings, prediction markets and the satellite basemap stay real because they need no key.

**Real data:** copy `.env.example` to `.env`, add the keys you have, and set `MOSAIC_SAMPLE_DATA=false`. Every key is optional and free-tier friendly:

| Key | Unlocks | Get it |
| --- | --- | --- |
| `SEC_USER_AGENT` | Filings and insider trades (SEC requires a name and email) | Your name and email |
| `ALPHAVANTAGE_API_KEY` | Prices, news, options, earnings, congressional trades | [alphavantage.co](https://www.alphavantage.co/support/#api-key) |
| `ALPACA_KEY_ID`, `ALPACA_SECRET_KEY` | Your positions (read-only) and 10 years of daily prices | [alpaca.markets](https://alpaca.markets) (paper keys work) |
| `SKYFI_API_KEY` | Satellite archive scenes over your sites | [skyfi.com](https://app.skyfi.com) |

For satellite imagery, copy `watchlist.example.toml` to `watchlist.toml` and add the sites you care about. Mosaic never guesses locations.

**Docker:** `docker compose up`, then open http://localhost:5173.

Run commands from the repo root so Mosaic finds `.env`, `watchlist.toml` and `mcp_sources.toml`.

## Plug in any MCP server

Any [MCP](https://modelcontextprotocol.io) server can become a source with a few lines of TOML and no Python. For example, positions from a brokerage MCP server:

```toml
# mcp_sources.toml
[[source]]
name = "robinhood"
kind = "positions"
url = "https://your-mcp-server.example.com/mcp"
tool = "get_positions"
rows_path = "positions"
symbol_field = "symbol"
[source.columns]
quantity = "qty"
average_buy_price = "avg_entry"
```

See [`mcp_sources.example.toml`](mcp_sources.example.toml). Mosaic calls only the tool you name, so point it at read-only tools.

## How it works

```mermaid
flowchart TB
  subgraph Sources["Source plug-ins: one file each, or any MCP server"]
    direction LR
    AV[Alpha Vantage] ~~~ ED[SEC EDGAR] ~~~ OD[Polymarket + Kalshi] ~~~ SK[SkyFi] ~~~ BR[Alpaca or MCP broker]
  end
  Sources --> Core
  subgraph Core["Python core: FastAPI, pandas, DuckDB cache"]
    direction LR
    R[Registry + cache] ~~~ L[Signal lab] ~~~ E[Earnings quality]
  end
  Core --> Live[Live dashboard: React + TypeScript]
  Core --> Demo[GitHub Pages demo: static JSON, SEC data only]
```

- **Panels ask for kinds of data, not for sources.** The registry routes each request to the first enabled source that provides it, falls back to the next on error, and caches results in DuckDB to stay under free-tier rate limits.
- **Back end:** Python 3.11+, FastAPI, pandas, httpx, DuckDB, the official MCP Python SDK. 67 tests, run against responses captured from the real APIs.
- **Front end:** React, TypeScript, Vite, TradingView Lightweight Charts, MapLibre.
- **Demo:** a scheduled GitHub Action exports JSON and the same React build serves it from GitHub Pages. Only SEC EDGAR data (public domain) and Mosaic's own computed statistics are published.
- **Read-only by design:** nothing in Mosaic can place, change or cancel an order.

## Project layout

```
backend/mosaic/
  sources/       one file per data source (the plug-in contract is sources/base.py)
  analytics/     signals.py, backtest.py, earnings_quality.py, summaries.py
  registry.py    routes kinds of data to sources, with fallback and caching
  api.py         the HTTP API
  export_demo.py writes the static demo data
frontend/src/
  pages/         Ticker, Signal lab, Earnings quality
  components/    tiles, mosaic bar, price chart, satellite map
```

## Contributing

New sources and signals are the most useful contributions. [CONTRIBUTING.md](CONTRIBUTING.md) walks through adding each one in a single file.

Ideas on the roadmap: an MCP server mode so Claude or Grok can query Mosaic directly, more signals (short interest, 13F changes, options skew), quarterly earnings quality, and a watchlist screen that ranks tickers by how many sources agree.

## Disclaimer

Mosaic is a research tool. Nothing it shows is financial advice or a recommendation to buy or sell anything. Back-tests describe the past, ignore costs, and do not predict future returns. Check each data provider's terms before you republish anything Mosaic fetches.

## License

[MIT](LICENSE) © 2026 Lucian Lonsdale
