/**
 * The mosaic bar: one tile per source, colored by what that source says right now.
 * "up" and "down" are readings of the data, not recommendations.
 */
import type { Panel } from "./types";

export type Reading = "up" | "down" | "flat" | "off";

export interface Tessera {
  kind: string;
  label: string;
  reading: Reading;
  detail: string;
}

export const LABELS: Record<string, string> = {
  prices: "Price",
  options: "Options",
  news: "News",
  insider: "Insiders",
  congress: "Congress",
  odds: "Odds",
  imagery: "Satellite",
  positions: "Position",
};

const ORDER = ["prices", "options", "news", "insider", "congress", "odds", "imagery", "positions"];

function n(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

export function readPanel(p: Panel | undefined, kind: string): Tessera {
  const label = LABELS[kind] ?? kind;
  if (!p || p.status !== "ok") {
    return { kind, label, reading: "off", detail: p?.message || "Not connected" };
  }
  const s = p.summary;
  switch (kind) {
    case "prices": {
      const m = n(s.chg_1m);
      if (m == null) return { kind, label, reading: "flat", detail: "Not enough history" };
      return {
        kind, label,
        reading: m > 0.02 ? "up" : m < -0.02 ? "down" : "flat",
        detail: `${(m * 100).toFixed(1)}% over a month`,
      };
    }
    case "options": {
      const pc = n(s.put_call_volume);
      if (pc == null) return { kind, label, reading: "flat", detail: "No volume" };
      return {
        kind, label,
        reading: pc < 0.7 ? "up" : pc > 1.0 ? "down" : "flat",
        detail: `Put/call volume ${pc.toFixed(2)}`,
      };
    }
    case "news": {
      const avg = n(s.avg_sentiment);
      if (avg == null) return { kind, label, reading: "flat", detail: "No scored articles" };
      return {
        kind, label,
        reading: avg >= 0.15 ? "up" : avg <= -0.15 ? "down" : "flat",
        detail: `Average sentiment ${avg.toFixed(2)}`,
      };
    }
    case "insider": {
      const buyers = n(s.buyers) ?? 0;
      const sellers = n(s.sellers) ?? 0;
      return {
        kind, label,
        reading: buyers > sellers ? "up" : sellers > buyers && buyers === 0 ? "down" : "flat",
        detail: `${buyers} buying, ${sellers} selling in ${s.window_days ?? 180} days`,
      };
    }
    case "congress": {
      const buys = n(s.buys) ?? 0;
      const sells = n(s.sells) ?? 0;
      return {
        kind, label,
        reading: buys > sells ? "up" : sells > buys ? "down" : "flat",
        detail: `${buys} buys, ${sells} sells disclosed this year`,
      };
    }
    case "positions": {
      const pl = n(p.rows[0]?.unrealized_pl as number);
      if (pl == null) return { kind, label, reading: "flat", detail: "No position" };
      return { kind, label, reading: pl >= 0 ? "up" : "down", detail: `Unrealized P/L ${pl.toFixed(2)}` };
    }
    default:
      return { kind, label, reading: "flat", detail: `${p.rows.length} items` };
  }
}

export function mosaic(panels: Record<string, Panel>): Tessera[] {
  return ORDER.map((k) => readPanel(panels[k], k));
}
