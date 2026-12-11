/** Number and date formatting shared by every tile. Missing values render as an en dash. */

const DASH = "–";

export function pct(x: number | null | undefined, digits = 1, signed = false): string {
  if (x == null || !Number.isFinite(x)) return DASH;
  const s = (x * 100).toFixed(digits);
  return `${signed && x > 0 ? "+" : ""}${s}%`;
}

export function num(x: number | null | undefined, digits = 2): string {
  if (x == null || !Number.isFinite(x)) return DASH;
  return x.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function money(x: number | null | undefined, digits = 2): string {
  if (x == null || !Number.isFinite(x)) return DASH;
  const sign = x < 0 ? "-" : "";
  return `${sign}$${num(Math.abs(x), digits)}`;
}

/** 1234567 -> "1.2M", 2.5e9 -> "2.5B" */
export function compact(x: number | null | undefined): string {
  if (x == null || !Number.isFinite(x)) return DASH;
  const abs = Math.abs(x);
  const units: [number, string][] = [
    [1e12, "T"],
    [1e9, "B"],
    [1e6, "M"],
    [1e3, "K"],
  ];
  for (const [size, suffix] of units) {
    if (abs >= size) return `${(x / size).toFixed(abs / size >= 100 ? 0 : 1)}${suffix}`;
  }
  return x.toFixed(0);
}

/** How long ago, for "fetched 5 min ago". */
export function ago(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return "";
  const secs = Math.max(0, (now.getTime() - new Date(iso).getTime()) / 1000);
  if (secs < 60) return "just now";
  if (secs < 3600) return `${Math.floor(secs / 60)} min ago`;
  if (secs < 86400) return `${Math.floor(secs / 3600)} h ago`;
  return `${Math.floor(secs / 86400)} d ago`;
}

/** "2026-12-11" -> "Dec 11, 2026" (dates stay in UTC so they never shift a day). */
export function day(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}

export function signClass(x: number | null | undefined): "up" | "down" | "" {
  if (x == null || !Number.isFinite(x) || x === 0) return "";
  return x > 0 ? "up" : "down";
}

const SOURCE_NAMES: Record<string, string> = {
  sec_edgar: "SEC EDGAR",
  alpha_vantage: "Alpha Vantage",
  polymarket: "Polymarket",
  kalshi: "Kalshi",
  skyfi: "SkyFi",
  alpaca: "Alpaca",
  sample: "Sample data",
};

/** "sec_edgar, kalshi" -> "SEC EDGAR, Kalshi". Unknown (MCP) sources keep their configured name. */
export function sourceName(raw: string | null | undefined): string {
  if (!raw) return "";
  return raw
    .split(",")
    .map((s) => SOURCE_NAMES[s.trim()] ?? s.trim())
    .join(", ");
}
