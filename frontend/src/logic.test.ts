import { describe, expect, it } from "vitest";
import { urlFor } from "./api";
import { ago, compact, day, money, pct, signClass } from "./format";
import { mosaic, readPanel } from "./tessera";
import type { Panel } from "./types";

const panel = (kind: string, summary: Panel["summary"], status: Panel["status"] = "ok"): Panel => ({
  kind, status, source: "x", fetched_at: null, cached: false, rows: [], summary, message: "",
});

describe("format", () => {
  it("formats percentages, money and big numbers", () => {
    expect(pct(0.1234)).toBe("12.3%");
    expect(pct(0.05, 1, true)).toBe("+5.0%");
    expect(pct(null)).toBe("–");
    expect(money(-1234.5)).toBe("-$1,234.50");
    expect(compact(2_500_000_000)).toBe("2.5B");
    expect(compact(123_400_000_000)).toBe("123B");
    expect(compact(950)).toBe("950");
  });

  it("keeps dates in UTC so they never shift a day", () => {
    expect(day("2026-01-01")).toBe("Jan 1, 2026");
  });

  it("describes freshness", () => {
    const now = new Date("2026-12-11T12:00:00Z");
    expect(ago("2026-12-11T11:58:00Z", now)).toBe("2 min ago");
    expect(ago("2026-12-09T12:00:00Z", now)).toBe("2 d ago");
  });

  it("classes signs", () => {
    expect(signClass(0.1)).toBe("up");
    expect(signClass(-0.1)).toBe("down");
    expect(signClass(0)).toBe("");
  });
});

describe("api routing", () => {
  it("calls the API in live mode", () => {
    expect(urlFor("/api/ticker/nvda", false)).toBe("/api/ticker/nvda");
  });
  it("reads static JSON in demo mode", () => {
    expect(urlFor("/api/ticker/nvda", true, "/mosaic/")).toBe("/mosaic/data/NVDA/ticker.json");
    expect(urlFor("/api/earnings/ibm", true, "/mosaic/")).toBe("/mosaic/data/IBM/earnings.json");
    expect(urlFor("/api/signals", true, "/")).toBe("/data/signals.json");
  });
});

describe("mosaic bar", () => {
  it("reads each source", () => {
    expect(readPanel(panel("prices", { chg_1m: 0.05 }), "prices").reading).toBe("up");
    expect(readPanel(panel("options", { put_call_volume: 1.4 }), "options").reading).toBe("down");
    expect(readPanel(panel("insider", { buyers: 0, sellers: 3, window_days: 180 }), "insider").reading).toBe("down");
    expect(readPanel(panel("news", { avg_sentiment: 0.02 }), "news").reading).toBe("flat");
  });

  it("marks missing sources as off with the setup hint", () => {
    const t = readPanel(panel("imagery", {}, "needs_site"), "imagery");
    expect(t.reading).toBe("off");
    expect(mosaic({}).map((x) => x.reading)).toEqual(Array(8).fill("off"));
  });
});
