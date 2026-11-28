import React from "react";

export const PLATFORM_COLOR: Record<string, string> = { instagram: "var(--series-1)", youtube: "var(--series-2)" };
export const PLATFORM_LABEL: Record<string, string> = { instagram: "Instagram", youtube: "YouTube" };
export const RARITY_LABEL: Record<string, string> = {
  legendary: "Legendary", epic: "Epic", rare: "Rare", common: "Common", unknown: "Relic",
};
export const PILLAR_LABEL: Record<string, string> = {
  educational: "Educational", entertainment: "Entertainment",
  behind_the_scenes: "Behind the scenes", personal_story: "Personal story", other: "Other",
};
export const label = (s?: string | null) =>
  s ? PILLAR_LABEL[s] ?? s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase()) : "—";

export function fmt(n: number | null | undefined, digits = 0): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  const a = Math.abs(n);
  if (a >= 1e6) return (n / 1e6).toFixed(a >= 1e7 ? 0 : 1) + "M";
  if (a >= 1e4) return (n / 1e3).toFixed(a >= 1e5 ? 0 : 1) + "K";
  return n.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}
export const fmtFull = (n: number | null | undefined, digits = 0) =>
  n === null || n === undefined ? "—" : n.toLocaleString(undefined, { maximumFractionDigits: digits });
export const fmtDate = (d?: string | null) =>
  d ? new Date(d + (d.length === 10 ? "T00:00:00" : "")).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "—";
export const shortDate = (d: string) =>
  new Date(d + "T00:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });

export function Panel({ title, sub, right, children, className = "", style }: {
  title?: React.ReactNode; sub?: React.ReactNode; right?: React.ReactNode; children: React.ReactNode;
  className?: string; style?: React.CSSProperties;
}) {
  return (
    <section className={`panel fade-in ${className}`} style={style}>
      {(title || right) && (
        <div className="panel-head">
          <div>
            {title && <h2 className="panel-title">{title}</h2>}
            {sub && <div className="panel-sub">{sub}</div>}
          </div>
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

export function Delta({ cur, prev, suffix = "vs prev 28d" }: { cur?: number | null; prev?: number | null; suffix?: string }) {
  if (cur == null || !prev) return null;
  const pct = ((cur - prev) / prev) * 100;
  const up = pct >= 0;
  return (
    <span className={`delta ${up ? "up" : "down"}`} title={`${fmtFull(prev)} in the previous period`}>
      {up ? "▲" : "▼"} {pct > 300 ? `${(cur / prev).toFixed(0)}×` : `${Math.abs(pct).toFixed(0)}%`} <span className="muted" style={{ fontFamily: "var(--font-body)" }}>{suffix}</span>
    </span>
  );
}

export function Tile({ label: l, value, foot, color, title }: {
  label: string; value: React.ReactNode; foot?: React.ReactNode; color?: string; title?: string;
}) {
  return (
    <div className="panel fade-in" title={title}>
      <div className="tile-label">{color && <span className="dot" style={{ background: color, marginRight: 6 }} />}{l}</div>
      <div className="tile-value">{value}</div>
      {foot && <div className="tile-foot">{foot}</div>}
    </div>
  );
}

export function Progress({ value, kind = "", thin = false, label: l }: { value: number; kind?: string; thin?: boolean; label?: string }) {
  const pct = Math.max(0, Math.min(1, value || 0)) * 100;
  return (
    <div className={`bar ${kind} ${thin ? "thin" : ""}`} role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100} aria-label={l}>
      <span style={{ width: `${Math.max(pct, pct > 0 ? 1.5 : 0)}%` }} />
    </div>
  );
}

/** Recharts tooltip in the house style. rows: [label, value, color?] */
export function ChartTip({ active, payload, label: l, labelFmt, rows }: any) {
  if (!active || !payload?.length) return null;
  const items = rows ? rows(payload) : payload.map((p: any) => [p.name, fmtFull(p.value, 1), p.color]);
  return (
    <div className="tt">
      {l !== undefined && <div className="tt-title">{labelFmt ? labelFmt(l) : l}</div>}
      {items.map(([k, v, c]: any, i: number) => (
        <div className="tt-row" key={i}>
          <span>{c && <span className="dot" style={{ background: c, marginRight: 6 }} />}{k}</span>
          <b>{v}</b>
        </div>
      ))}
    </div>
  );
}

export const axisProps = {
  stroke: "rgba(120,180,255,0.18)",
  tick: { fill: "#6f7d96", fontSize: 11, fontFamily: "JetBrains Mono" },
  tickLine: false,
};
export const gridProps = { stroke: "rgba(120,180,255,0.07)", vertical: false };

export function Loading({ error }: { error?: string | null }) {
  return <div className="loading pulse">{error ? `SIGNAL LOST — ${error}` : "LOADING TELEMETRY…"}</div>;
}
