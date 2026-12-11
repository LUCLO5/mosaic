import type { ReactNode } from "react";
import { ago, sourceName } from "../format";
import type { Panel } from "../types";

interface TileProps {
  title: string;
  panel?: Panel;
  className?: string;
  children?: ReactNode;
}

/** One tile of the mosaic: title, where the data came from, how fresh it is. */
export function Tile({ title, panel, className = "", children }: TileProps) {
  return (
    <section className={`tile ${className}`} aria-label={title}>
      <header>
        <h2>{title}</h2>
        {panel?.status === "ok" && panel.source && (
          <span className="provenance">
            {sourceName(panel.source)}
            {panel.fetched_at && <>, {ago(panel.fetched_at)}</>}
          </span>
        )}
      </header>
      <div className="body">{panel && panel.status !== "ok" ? <Unavailable panel={panel} /> : children}</div>
    </section>
  );
}

const STATUS_TEXT: Record<string, string> = {
  needs_setup: "Not connected yet.",
  needs_site: "No site picked yet.",
  not_found: "Nothing found for this ticker.",
  error: "The source didn't answer.",
  live_only: "Live mode only.",
};

export function Unavailable({ panel }: { panel: Panel }) {
  return (
    <div className="empty">
      <strong>{STATUS_TEXT[panel.status] ?? "Unavailable."}</strong> {panel.message}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}
