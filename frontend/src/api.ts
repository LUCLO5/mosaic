import type {
  BacktestRequest,
  BacktestView,
  DemoIndex,
  EarningsView,
  Health,
  Signal,
  TickerView,
} from "./types";

/** Demo mode reads static JSON published to GitHub Pages instead of calling the API. */
export const DEMO = import.meta.env.VITE_DEMO === "1";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

/** Where a request goes. Exported for tests. */
export function urlFor(path: string, demo = DEMO, base = import.meta.env.BASE_URL): string {
  if (!demo) return path;
  const p = path.replace(/^\/api\//, "");
  const [kind, symbol] = p.split("/");
  if (kind === "ticker") return `${base}data/${symbol.toUpperCase()}/ticker.json`;
  if (kind === "earnings") return `${base}data/${symbol.toUpperCase()}/earnings.json`;
  if (kind === "signals") return `${base}data/signals.json`;
  if (kind === "index") return `${base}data/index.json`;
  throw new Error(`No demo data for ${path}`);
}

async function get<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(urlFor(path));
  } catch {
    throw new ApiError("Can't reach the Mosaic API. Start it with `mosaic serve` or `docker compose up`.", 0);
  }
  if (!res.ok) {
    if (DEMO && res.status === 404) {
      throw new ApiError("The demo only covers a few tickers. Run Mosaic locally to look up any ticker.", 404);
    }
    const body = await res.json().catch(() => ({}));
    throw new ApiError(body.detail ?? `Request failed (${res.status})`, res.status);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: (): Promise<Health> =>
    DEMO ? Promise.resolve({ version: "demo", mode: "demo", sources: [] }) : get("/api/health"),
  demoIndex: (): Promise<DemoIndex> => get("/api/index"),
  ticker: (symbol: string) => get<TickerView>(`/api/ticker/${encodeURIComponent(symbol)}`),
  earnings: (symbol: string) => get<EarningsView>(`/api/earnings/${encodeURIComponent(symbol)}`),
  signals: () => get<Signal[]>("/api/signals"),
  async backtest(req: BacktestRequest): Promise<BacktestView> {
    if (DEMO) {
      const res = await fetch(
        `${import.meta.env.BASE_URL}data/${req.symbol.toUpperCase()}/backtest/${req.signal}.json`,
      );
      if (!res.ok) {
        throw new ApiError(
          "This back-test isn't in the demo. Run Mosaic locally with your own keys to test any signal.",
          404,
        );
      }
      return res.json();
    }
    const res = await fetch("/api/backtest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req),
    }).catch(() => {
      throw new ApiError("Can't reach the Mosaic API. Start it with `mosaic serve`.", 0);
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiError(body.detail ?? `Back-test failed (${res.status})`, res.status);
    return body;
  },
};
