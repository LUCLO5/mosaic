import { mosaic } from "../tessera";
import type { Panel } from "../types";

/** One tessera per source. Color shows what that source says; grey means not connected. */
export function MosaicBar({ panels }: { panels: Record<string, Panel> }) {
  const tiles = mosaic(panels);
  return (
    <div className="mosaic-bar" role="list" aria-label="What each source says">
      {tiles.map((t) => (
        <div
          key={t.kind}
          role="listitem"
          className={`tessera ${t.reading}`}
          title={`${t.label}: ${t.detail}`}
          aria-label={`${t.label}: ${t.reading === "off" ? "not connected" : t.reading}. ${t.detail}`}
        >
          <span>{t.label}</span>
          <span className="detail">{t.reading === "off" ? "off" : t.detail}</span>
        </div>
      ))}
    </div>
  );
}
