import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { Loading, Panel, axisProps, fmt, fmtFull, gridProps, label } from "../components/ui";

const DIMS = [["pillar", "Pillar"], ["hook_type", "Hook"], ["series", "Series"], ["country", "Country"], ["youtube_cta", "YouTube CTA"]];
const METRICS = [
  ["median_views", "Median views", (v: number) => fmt(v)],
  ["saves_per_1k_reach", "Saves / 1K reach", (v: number) => fmtFull(v, 1)],
  ["shares_per_1k_reach", "Shares / 1K reach", (v: number) => fmtFull(v, 1)],
  ["avg_watch_s", "Avg watch (s)", (v: number) => fmtFull(v, 1)],
  ["over_10k", "Posts over 10K", (v: number) => fmtFull(v)],
] as const;
const FORMATS = [["instagram|reel", "IG reels"], ["youtube|short", "YT Shorts"], ["youtube|long", "YT long-form"]];

function Tip({ active, payload, metricLabel, f }: any) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <div className="tt">
      <div className="tt-title">{label(r.value)}</div>
      <div className="tt-row"><span>{metricLabel}</span><b>{f(r.metric)}</b></div>
      <div className="tt-row"><span>Posts (n)</span><b>{r.n}</b></div>
      <div className="tt-row"><span>Best</span><b>{fmtFull(r.best_views)}</b></div>
      <div className="tt-row"><span>Over 10K</span><b>{r.over_10k}</b></div>
      {r.caution && <div style={{ color: "var(--warning)", marginTop: 4 }}>⚠ {r.caution}</div>}
    </div>
  );
}

function TimingChart({ rows, title, med }: any) {
  return (
    <Panel title={title} sub={`Median views index (1.0 = typical reel, ${fmt(med)} views). Faded = fewer than 5 reels.`}>
      <div style={{ height: 210 }}>
        <ResponsiveContainer>
          <BarChart data={rows} margin={{ top: 16, right: 4, left: -8, bottom: 0 }} barCategoryGap={6}>
            <CartesianGrid {...gridProps} />
            <XAxis dataKey="label" {...axisProps} interval={0} tick={{ ...axisProps.tick, fontSize: 10 }} />
            <YAxis {...axisProps} width={40} tickFormatter={(v) => v.toFixed(1)} />
            <Tooltip cursor={{ fill: "rgba(255,255,255,.04)" }} content={({ active, payload }: any) => {
              if (!active || !payload?.length) return null;
              const r = payload[0].payload;
              return (
                <div className="tt">
                  <div className="tt-title">{r.label}</div>
                  <div className="tt-row"><span>Reels (n)</span><b>{r.n}</b></div>
                  <div className="tt-row"><span>Median index</span><b>{r.median_index ?? "—"}</b></div>
                  <div className="tt-row"><span>Median views</span><b>{fmtFull(r.median_views)}</b></div>
                  <div className="tt-row"><span>Over 10K</span><b>{r.over_10k}</b></div>
                  {r.small && <div style={{ color: "var(--warning)", marginTop: 4 }}>⚠ too few to judge</div>}
                </div>
              );
            }} />
            <Bar isAnimationActive={false} dataKey="median_index" radius={[4, 4, 0, 0]} maxBarSize={34}>
              {rows.map((r: any) => <Cell key={r.label} fill="#3987e5" fillOpacity={r.small ? 0.35 : 1} />)}
              <LabelList dataKey="n" position="top" formatter={(n: number) => `n=${n}`} style={{ fill: "#85858c", fontSize: 10 }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

function WhenToPost() {
  const { data } = useApi<any>("/api/timing");
  if (!data || !data.n) return null;
  return (
    <div style={{ marginTop: 24 }}>
      <h2 className="panel-title" style={{ marginBottom: 8 }}>When to post · Instagram reels</h2>
      <div className="callout weak" style={{ marginBottom: 12 }}>
        <b>Weak evidence.</b> {data.n} reels spread over 7 days and 6 time blocks leaves only a handful per group, and lifetime views
        favour older posts. Times are in this PC's time zone ({data.tz}), not where you were when posting. Treat any gap here as a
        hypothesis to test, not a schedule.
      </div>
      <div className="grid g2">
        <TimingChart rows={data.weekday} title="By weekday posted" med={data.overall_median} />
        <TimingChart rows={data.block} title="By hour of day posted" med={data.overall_median} />
      </div>
    </div>
  );
}

export default function Patterns() {
  const { data, error } = useApi<any[]>("/api/patterns");
  const [fmtKey, setFmtKey] = useState("instagram|reel");
  const [metric, setMetric] = useState<string>("median_views");
  const [hideSmall, setHideSmall] = useState(false);
  const [platform, postType] = fmtKey.split("|");
  const m = METRICS.find((x) => x[0] === metric)!;

  const byDim = useMemo(() => {
    const out: Record<string, any[]> = {};
    for (const [d] of DIMS) {
      out[d] = (data ?? [])
        .filter((r) => r.platform === platform && r.post_type === postType && r.dimension === d && (!hideSmall || !r.caution))
        .map((r) => ({ ...r, metric: r[metric] ?? 0, name: label(r.value) }))
        .sort((a, b) => b.metric - a.metric)
        .slice(0, 12);
    }
    return out;
  }, [data, platform, postType, metric, hideSmall]);

  if (!data) return <Loading error={error} />;

  return (
    <div>
      <div className="controls">
        <div className="seg">{FORMATS.map(([k, l]) => <button key={k} className={fmtKey === k ? "on" : ""} onClick={() => setFmtKey(k)}>{l}</button>)}</div>
        <div className="seg">{METRICS.map(([k, l]) => <button key={k} className={metric === k ? "on" : ""} onClick={() => setMetric(k)}>{l}</button>)}</div>
        <label className="secondary" style={{ fontSize: 13, display: "flex", gap: 6, alignItems: "center" }}>
          <input type="checkbox" checked={hideSmall} onChange={(e) => setHideSmall(e.target.checked)} /> Hide groups with n &lt; 8
        </label>
      </div>
      <div className="callout" style={{ marginBottom: 16 }}>
        Medians, not averages: one 128K reel would distort every average. Faded bars marked ⚠ have fewer than 8 posts: <b>too few to judge</b>.
        Lifetime views favour older posts; day-7 views fill in for new posts as daily snapshots accumulate.
      </div>
      <div className="grid g2">
        {DIMS.map(([d, title]) => {
          const rows = byDim[d];
          return (
            <Panel key={d} title={`By ${title}`} sub={`${m[1]} · ${rows.reduce((a, r) => a + r.n, 0)} posts`}>
              {!rows.length ? <div className="empty">No data for this format.</div> : (
                <div style={{ height: Math.max(120, rows.length * 34 + 30) }}>
                  <ResponsiveContainer>
                    <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 56, top: 0, bottom: 0 }} barCategoryGap={6}>
                      <CartesianGrid {...gridProps} horizontal={false} vertical />
                      <XAxis type="number" {...axisProps} tickFormatter={(v) => m[2](v)} />
                      <YAxis type="category" dataKey="name" {...axisProps} width={150}
                        tick={{ fill: "#a9b6cc", fontSize: 11, fontFamily: "Inter" }} />
                      <Tooltip cursor={{ fill: "rgba(34,211,238,.06)" }} content={<Tip metricLabel={m[1]} f={m[2]} />} />
                      <Bar dataKey="metric" radius={[0, 4, 4, 0]} maxBarSize={22}>
                        {rows.map((r) => <Cell key={r.value} fill={platform === "youtube" ? "#d95926" : "#3987e5"} fillOpacity={r.caution ? 0.35 : 1} />)}
                        <LabelList dataKey="n" position="right" formatter={(n: number) => `n=${n}`} style={{ fill: "#6f7d96", fontSize: 10, fontFamily: "JetBrains Mono" }} />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Panel>
          );
        })}
        <Panel title="Reading this honestly">
          <ul className="secondary" style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6, fontSize: 13 }}>
            <li>Tags come from captions (Claude's judgement), so a hook is a guess at what's on screen.</li>
            <li>A higher median with small n is a hypothesis to test with more posts, not a conclusion.</li>
            <li>Saves per 1K reach is the best "people want to come back" signal on Instagram.</li>
            <li>Shorts have little variance (~1–3K views each); patterns there are weak by nature.</li>
          </ul>
        </Panel>
      </div>
      <WhenToPost />
    </div>
  );
}
