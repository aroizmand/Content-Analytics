import { useMemo, useState } from "react";
import { useApi } from "../api";
import { Loading, Panel, fmt, fmtFull, label, shortDate } from "../components/ui";

const PCOLOR: Record<string, string> = { instagram: "#3987e5", youtube: "#d95926" };
const FORMAT: Record<string, string> = { reel: "Reel", post: "Photo", carousel: "Carousel", short: "Short", long: "Long-form" };
const median = (xs: number[]) => {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

type Col = { k: string; t: string; num?: boolean; fmt?: (v: any, r: any) => any; title?: string };
const COLS: Col[] = [
  { k: "published", t: "Published", fmt: (v) => v ? shortDate(v) : "—" },
  { k: "title", t: "Post" },
  { k: "pillar", t: "Pillar", fmt: (v) => label(v) },
  { k: "hook_type", t: "Hook", fmt: (v) => label(v) },
  { k: "views", t: "Views", num: true, fmt: (v) => fmtFull(v) },
  { k: "index", t: "Index", num: true, fmt: (v) => v == null ? "—" : `${v.toFixed(2)}`, title: "Views ÷ median views of the same platform + format. 1.00 = typical." },
  { k: "views_d7", t: "Views d7", num: true, fmt: (v) => fmtFull(v), title: "Views 7 days after posting (only for posts tracked daily since then)" },
  { k: "reach", t: "Reach", num: true, fmt: (v) => fmtFull(v) },
  { k: "likes", t: "Likes", num: true, fmt: (v) => fmtFull(v) },
  { k: "comments", t: "Comments", num: true, fmt: (v) => fmtFull(v) },
  { k: "shares", t: "Shares", num: true, fmt: (v) => fmtFull(v) },
  { k: "saves", t: "Saves", num: true, fmt: (v) => fmtFull(v) },
  { k: "eng", t: "Eng. rate", num: true, fmt: (v) => v == null ? "—" : `${(100 * v).toFixed(1)}%`, title: "(likes + comments + shares + saves) ÷ reach on Instagram, ÷ views on YouTube" },
  { k: "avg_view_duration_s", t: "Avg watch", num: true, fmt: (v) => v == null ? "—" : `${v.toFixed(v < 10 ? 1 : 0)}s` },
];

export default function Content({ openPost }: any) {
  const { data, error } = useApi<any[]>("/api/posts");
  const [platform, setPlatform] = useState("all");
  const [format, setFormat] = useState("all");
  const [pillar, setPillar] = useState("all");
  const [days, setDays] = useState(0);
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<{ k: string; dir: 1 | -1 }>({ k: "published", dir: -1 });
  const [limit, setLimit] = useState(50);

  const rows = useMemo(() => {
    if (!data) return [];
    const groups: Record<string, number[]> = {};
    for (const p of data) if (p.views != null) (groups[`${p.platform}|${p.post_type}`] ??= []).push(p.views);
    const med = Object.fromEntries(Object.entries(groups).map(([k, v]) => [k, median(v)]));
    return data.map((p) => {
      const inter = (p.likes ?? 0) + (p.comments ?? 0) + (p.shares ?? 0) + (p.saves ?? 0);
      const base = p.platform === "instagram" ? p.reach : p.views;
      const m = med[`${p.platform}|${p.post_type}`];
      return { ...p, title: (p.title || p.caption || "").split("\n")[0], eng: base ? inter / base : null,
               index: p.views != null && m ? p.views / m : null };
    });
  }, [data]);

  const pillars = useMemo(() => [...new Set(rows.map((r) => r.pillar).filter(Boolean))].sort(), [rows]);
  const formats = useMemo(() => [...new Set(rows.filter((r) => platform === "all" || r.platform === platform).map((r) => r.post_type))], [rows, platform]);

  const shown = useMemo(() => {
    const cutoff = days ? new Date(Date.now() - days * 864e5).toISOString().slice(0, 10) : "";
    const ql = q.toLowerCase();
    const xs = rows.filter((r) => (platform === "all" || r.platform === platform) && (format === "all" || r.post_type === format)
      && (pillar === "all" || r.pillar === pillar) && (!cutoff || (r.published ?? "") >= cutoff)
      && (!ql || `${r.title} ${r.caption} ${r.topic} ${r.location}`.toLowerCase().includes(ql)));
    return xs.sort((a, b) => {
      const av = a[sort.k], bv = b[sort.k];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return (av < bv ? -1 : av > bv ? 1 : 0) * sort.dir;
    });
  }, [rows, platform, format, pillar, days, q, sort]);

  if (!data) return <Loading error={error} />;

  const views = shown.map((r) => r.views).filter((v) => v != null);
  const engs = shown.map((r) => r.eng).filter((v) => v != null);
  const summary = [
    ["Posts", fmtFull(shown.length)],
    ["Total views", fmt(views.reduce((a, b) => a + b, 0))],
    ["Median views", fmtFull(median(views))],
    ["Median eng. rate", engs.length ? `${(100 * (median(engs) as number)).toFixed(1)}%` : "—"],
    ["Over 10K views", fmtFull(views.filter((v) => v > 10000).length)],
  ];
  const sel = (v: string, set: (s: string) => void, opts: [string, string][]) => (
    <select value={v} onChange={(e) => { set(e.target.value); setLimit(50); }}>{opts.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
  );

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="controls" style={{ marginBottom: 0 }}>
        <div className="seg">
          {[["all", "All platforms"], ["instagram", "Instagram"], ["youtube", "YouTube"]].map(([k, l]) => (
            <button key={k} className={platform === k ? "on" : ""} onClick={() => { setPlatform(k); setFormat("all"); setLimit(50); }}>{l}</button>
          ))}
        </div>
        {sel(format, setFormat, [["all", "All formats"], ...formats.map((f) => [f, FORMAT[f] ?? f] as [string, string])])}
        {sel(pillar, setPillar, [["all", "All pillars"], ...pillars.map((p) => [p, label(p)] as [string, string])])}
        <div className="seg">
          {[[0, "All time"], [30, "30d"], [90, "90d"], [365, "1y"]].map(([d, l]) => (
            <button key={d} className={days === d ? "on" : ""} onClick={() => { setDays(d as number); setLimit(50); }}>{l}</button>
          ))}
        </div>
        <input type="text" placeholder="Search caption, topic, place…" value={q} onChange={(e) => setQ(e.target.value)} style={{ minWidth: 220 }} />
      </div>

      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 12 }}>
        {summary.map(([l, v]) => (
          <div key={l} className="panel pro-kpi"><div className="tile-label">{l}</div><div className="tile-value" style={{ fontSize: 24 }}>{v}</div></div>
        ))}
      </div>

      <Panel title="All posts" sub="Click a column to sort, a row for details. Lifetime totals as of the last sync; stories excluded.">
        <div className="table-wrap">
          <table className="data sortable">
            <thead>
              <tr>
                {COLS.map((c) => (
                  <th key={c.k} className={c.num ? "num" : ""} title={c.title} aria-sort={sort.k === c.k ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
                    onClick={() => setSort((s) => ({ k: c.k, dir: s.k === c.k ? (-s.dir as 1 | -1) : c.num || c.k === "published" ? -1 : 1 }))}>
                    {c.t}{sort.k === c.k ? (sort.dir === 1 ? " ↑" : " ↓") : ""}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {shown.slice(0, limit).map((r) => (
                <tr key={r.platform + r.post_id} style={{ cursor: "pointer" }} onClick={() => openPost(r.platform, r.post_id)}>
                  {COLS.map((c) => c.k === "title" ? (
                    <td key={c.k} style={{ maxWidth: 340 }}>
                      <div style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.title || "(no caption)"}</div>
                      <div className="muted" style={{ fontSize: 11 }}><span className="dot" style={{ background: PCOLOR[r.platform], marginRight: 5 }} />
                        {r.platform === "instagram" ? "Instagram" : "YouTube"} · {FORMAT[r.post_type] ?? r.post_type}</div>
                    </td>
                  ) : (
                    <td key={c.k} className={c.num ? "num" : ""} style={c.k === "index" && r.index != null ? { color: r.index >= 1.5 ? "var(--good)" : r.index < 0.67 ? "var(--serious)" : undefined } : c.num ? undefined : { whiteSpace: "nowrap" }}>
                      {c.fmt ? c.fmt(r[c.k], r) : r[c.k] ?? "—"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {shown.length > limit && <button className="btn" style={{ marginTop: 12 }} onClick={() => setLimit((l) => l + 100)}>Show more ({shown.length - limit} left)</button>}
      </Panel>
    </div>
  );
}
