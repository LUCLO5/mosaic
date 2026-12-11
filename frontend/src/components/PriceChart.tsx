import { CandlestickSeries, ColorType, HistogramSeries, createChart } from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { Row } from "../types";

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** Daily candles with volume underneath, from the prices panel rows. */
export function PriceChart({ rows }: { rows: Row[] }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    const up = css("--up");
    const down = css("--down");
    const chart = createChart(ref.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: css("--ink-faint"),
        fontFamily: "JetBrains Mono, monospace",
        fontSize: 11,
        attributionLogo: true,
      },
      grid: { vertLines: { visible: false }, horzLines: { color: "rgba(44,66,107,0.45)" } },
      rightPriceScale: { borderVisible: false },
      timeScale: { borderVisible: false },
      crosshair: { horzLine: { labelBackgroundColor: css("--tile-raised") }, vertLine: { labelBackgroundColor: css("--tile-raised") } },
    });
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: up, downColor: down, borderVisible: false, wickUpColor: up, wickDownColor: down,
    });
    const volume = chart.addSeries(HistogramSeries, { priceScaleId: "", priceFormat: { type: "volume" } });
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });

    const clean = rows.filter((r) => r.date && r.close != null);
    candles.setData(
      clean.map((r) => ({
        time: r.date as string,
        open: Number(r.open ?? r.close), high: Number(r.high ?? r.close),
        low: Number(r.low ?? r.close), close: Number(r.close),
      })),
    );
    volume.setData(
      clean.map((r) => ({
        time: r.date as string,
        value: Number(r.volume ?? 0),
        color: Number(r.close) >= Number(r.open ?? r.close) ? "rgba(77,181,154,0.35)" : "rgba(226,99,78,0.35)",
      })),
    );
    // Open on the last year; the rest is a scroll away.
    if (clean.length > 260) {
      chart.timeScale().setVisibleLogicalRange({ from: clean.length - 252, to: clean.length + 2 });
    } else {
      chart.timeScale().fitContent();
    }
    return () => chart.remove();
  }, [rows]);

  return <div ref={ref} className="chart" role="img" aria-label="Daily price chart" />;
}
