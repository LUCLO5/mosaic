export type PanelStatus = "ok" | "needs_setup" | "needs_site" | "not_found" | "error" | "live_only";

export type Row = Record<string, string | number | boolean | null>;

export interface Panel {
  kind: string;
  status: PanelStatus;
  source: string | null;
  fetched_at: string | null;
  cached: boolean;
  rows: Row[];
  summary: Record<string, number | string>;
  message: string;
}

export interface Site {
  symbol: string;
  name: string;
  lat: number;
  lon: number;
}

export interface TickerView {
  symbol: string;
  company: string | null;
  sites: Site[];
  panels: Record<string, Panel>;
  disclaimer: string;
}

export interface CheckInput {
  field: string;
  label: string;
  fiscal_end: string;
  value: number | null;
  tag: string | null;
  url: string | null;
}

export interface Check {
  id: string;
  name: string;
  status: "ok" | "watch" | "flag" | "n/a";
  value: number | null;
  display: string;
  threshold: string;
  explanation: string;
  inputs: CheckInput[];
  details: { components?: Record<string, number>; neutral?: string[]; [k: string]: unknown };
}

export interface HistoryRow {
  fiscal_end: string;
  revenue: number | null;
  net_income: number | null;
  cfo: number | null;
  accruals_ratio: number | null;
  cash_conversion: number | null;
  m_score: number | null;
}

export interface EarningsView {
  symbol: string;
  company: string | null;
  source: string;
  fetched_at: string;
  report: {
    fiscal_end: string | null;
    prior_fiscal_end: string | null;
    checks: Check[];
    history: HistoryRow[];
    note: string;
  };
}

export interface SignalParam {
  label: string;
  default: number;
  min: number;
  max: number;
  step: number;
}

export interface Signal {
  id: string;
  name: string;
  description: string;
  needs: string[];
  params: Record<string, SignalParam>;
}

export interface HorizonStats {
  horizon: number;
  n: number;
  hit_rate: number | null;
  avg_return: number | null;
  avg_excess: number | null;
  median_excess: number | null;
  sharpe: number | null;
  max_drawdown: number | null;
}

export interface EventOutcome {
  event_date: string;
  entry_date: string;
  entry_price: number;
  returns: Record<string, number>;
  excess: Record<string, number>;
}

export interface BacktestView {
  symbol: string;
  signal: Signal;
  params: Record<string, number>;
  benchmark: string;
  start: string | null;
  end: string | null;
  sources: string[];
  events: EventOutcome[];
  stats: HorizonStats[];
  warnings: string[];
}

export interface BacktestRequest {
  symbol: string;
  signal: string;
  params: Record<string, number>;
  start?: string;
  end?: string;
}

export interface SourceStatus {
  name: string;
  enabled: boolean;
  provides: string[];
  hint: string;
}

export interface Health {
  version: string;
  mode: "live" | "sample" | "demo";
  sources: SourceStatus[];
}

export interface DemoIndex {
  generated_at: string;
  symbols: { symbol: string; company: string | null; backtests: string[] }[];
}
