import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { ChartTip, Loading, Panel, axisProps, fmt, fmtFull, gridProps, label, shortDate } from "../components/ui";

const IG = "#3987e5";
const YT = "#d95926";
const PCOLOR: Record<string, string> = { instagram: IG, youtube: YT };
const PNAME: Record<string, string> = { instagram: "Instagram", youtube: "YouTube" };
const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
const Sw = ({ c }: { c: string }) => <span className="dot" style={{ background: c, marginRight: 6 }} />;

function Change({ cur, prev, count }: { cur: number | null; prev: number | null; count?: boolean }) {
  if (cur == null) return <span className="muted">no data</span>;
  if (!prev) return <span className="muted">no prior data</span>;
  const d = cur - prev;
  const up = d >= 0;
  const pct = (100 * d) / Math.abs(prev);
  const txt = count ? `${up ? "+" : ""}${d}` : Math.abs(pct) > 300 ? `${(cur / prev).toFixed(1)}×` : `${up ? "+" : "−"}${Math.abs(pct).toFixed(1)}%`;
  return <span className={`delta ${up ? "up" : "down"}`}>{up ? "▲" : "▼"} {txt}</span>;
}

function Spark({ data, k, color, name }: any) {
  const pts = data.filter((d: any) => d[k] != null);
  if (pts.length < 7) return <div className="pro-spark-empty muted">trend after 7 days of data</div>;
  return (
    <div style={{ height: 40, marginTop: 8 }}>
      <ResponsiveContainer>
        <AreaChart data={pts} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
          <Tooltip cursor={{ stroke: "#444" }} content={<ChartTip labelFmt={shortDate} rows={(p: any) => [[name, fmtFull(p[0].value, 1), color]]} />} />
          <XAxis dataKey="date" hide />
          <Area isAnimationActive={false} type="monotone" dataKey={k} stroke={color} strokeWidth={1.5} fill={color} fillOpacity={0.12} dot={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

function Kpis({ s, ts, ov }: any) {
  const p = Object.fromEntries(s.pulse.map((x: any) => [x.key, x]));
  const series = ts.map((d: any) => ({
    ...d,
    ig_net: d.ig_follows == null ? null : d.ig_follows - (d.ig_unfollows ?? 0),
    yt_net: d.yt_subs_gained == null ? null : d.yt_subs_gained - (d.yt_subs_lost ?? 0),
    yt_long_h: d.yt_long_watch_minutes == null ? null : d.yt_long_watch_minutes / 60,
  }));
  const igF = ov.instagram?.followers, ytF = ov.youtube?.followers;
  const cards = [
    { l: "Instagram followers", v: fmtFull(igF), c: IG, foot: <span className="muted">Current account total</span>, k: "ig_followers", base: true },
    { l: "YouTube subscribers", v: fmtFull(ytF), c: YT, foot: <span className="muted">Current account total</span>, k: "yt_subscribers", base: true },
    { l: "Instagram views · 28d", v: fmt(p.ig_views.cur), c: IG, foot: <Change cur={p.ig_views.cur} prev={p.ig_views.prev} />, k: "ig_views" },
    { l: "YouTube views · 28d", v: fmt(p.yt_views.cur), c: YT, foot: <Change cur={p.yt_views.cur} prev={p.yt_views.prev} />, k: "yt_views" },
    { l: "Instagram net follows · 28d", v: fmtFull(p.ig_net_follows.cur), c: IG, foot: <Change cur={p.ig_net_follows.cur} prev={p.ig_net_follows.prev} />, k: "ig_net" },
    { l: "YouTube net subscribers · 28d", v: fmtFull(p.yt_net_subs.cur), c: YT, foot: <Change cur={p.yt_net_subs.cur} prev={p.yt_net_subs.prev} />, k: "yt_net" },
    { l: "Long-form watch hours · 28d", v: fmtFull(p.yt_long_hours.cur, 1), c: YT, foot: <Change cur={p.yt_long_hours.cur} prev={p.yt_long_hours.prev} />, k: "yt_long_h" },
    { l: "Posts published · 28d", v: fmtFull((p.ig_posts.cur ?? 0)), c: IG, foot: <><Change cur={p.ig_posts.cur} prev={p.ig_posts.prev} count /> <span className="muted">Instagram, excl. stories</span></>, k: null },
  ];
  return (
    <div className="grid g4">
      {cards.map((c) => (
        <div key={c.l} className="panel pro-kpi">
          <div className="tile-label"><Sw c={c.c} />{c.l}</div>
          <div className="tile-value">{c.v}</div>
          <div className="tile-foot">{c.foot}{c.k && !(c as any).base && <span className="muted">vs prior 28d</span>}</div>
          {c.k && <Spark data={series} k={c.k} color={c.c} name={c.l} />}
        </div>
      ))}
    </div>
  );
}

const STATUS: Record<string, [string, string]> = {
  on_track: ["On track", "var(--good)"], off_track: ["Off track", "var(--serious)"],
  stalled: ["Stalled", "var(--serious)"], collecting: ["Collecting data", "var(--text-muted)"],
  reached: ["Reached", "var(--success)"], tracking: ["Tracking", "var(--text-secondary)"],
};

function Goals({ goals, go }: any) {
  const edit = <button className="setup-link inline" onClick={() => go("settings/goals")}>{goals.length ? "Edit goals →" : "Set goals →"}</button>;
  if (!goals.length) {
    return (
      <Panel title="Goals" right={edit}>
        <div className="empty">No goals yet. Set targets for followers, subscribers, watch hours, views or posting in Settings → Goals, and the app tracks your progress and tells you when you reach one.</div>
      </Panel>
    );
  }
  return (
    <Panel title="Goals" sub="Pace = last 90 days. Needed = daily pace to reach the target by its date (or within 3 years)." right={edit}>
      <div className="table-wrap">
        <table className="data">
          <thead><tr><th>Goal</th><th className="num">Current</th><th className="num">Target</th><th style={{ width: "22%" }}>Progress</th>
            <th className="num">Pace / day</th><th className="num">Needed / day</th><th>Projected</th><th>Status</th></tr></thead>
          <tbody>
            {goals.map((g: any) => {
              const [st, col] = STATUS[g.status];
              const d = g.decimals ?? 0;
              return (
                <tr key={g.key}>
                  <td><Sw c={PCOLOR[g.platform]} />{g.name}</td>
                  <td className="num">{fmtFull(g.current, d)}</td>
                  <td className="num">{fmtFull(g.target)}</td>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <div className="bar" style={{ flex: 1 }}><span style={{ width: `${Math.min(Math.max(100 * g.pct, 0.8), 100)}%`, background: PCOLOR[g.platform] }} /></div>
                      <span className="mono" style={{ fontSize: 12, width: 44, textAlign: "right" }}>{(100 * g.pct).toFixed(1)}%</span>
                    </div>
                  </td>
                  <td className="num">{g.pace_per_day == null ? "—" : fmtFull(g.pace_per_day, 2)}</td>
                  <td className="num">{g.need_per_day == null ? "—" : fmtFull(g.need_per_day, 2)}</td>
                  <td>{g.eta ? (g.eta_years > 20 ? "20+ years" : new Date(g.eta).toLocaleDateString(undefined, { month: "short", year: "numeric" })) : "—"}</td>
                  <td style={{ color: col, fontWeight: 600, whiteSpace: "nowrap" }}>{g.status === "reached" ? "✓ " : g.status === "on_track" ? "● " : g.status === "collecting" || g.status === "tracking" ? "○ " : "▲ "}{st}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

function Weekly({ weekly }: any) {
  const charts = [
    { k: "ig_views", t: "Instagram views", c: IG }, { k: "yt_views", t: "YouTube views", c: YT },
    { k: "ig_net_follows", t: "Instagram net follows", c: IG }, { k: "yt_net_subs", t: "YouTube net subscribers", c: YT },
  ];
  return (
    <Panel title="Weekly trend" sub="Last 12 complete weeks (Mon–Sun). Dashed line = 12-week average. Each chart has its own scale.">
      <div className="grid g4">
        {charts.map(({ k, t, c }) => {
          const pts = weekly.filter((w: any) => w[k] != null);
          const avg = pts.length ? pts.reduce((a: number, w: any) => a + w[k], 0) / pts.length : 0;
          const last = pts[pts.length - 1]?.[k];
          return (
            <div key={k}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                <span><Sw c={c} />{t}</span><span className="muted">last week <b className="mono" style={{ color: "var(--text-primary)" }}>{fmt(last)}</b></span>
              </div>
              <div style={{ height: 150, marginTop: 6 }}>
                <ResponsiveContainer>
                  <BarChart data={weekly} margin={{ top: 4, right: 0, left: -8, bottom: 0 }} barCategoryGap={3}>
                    <CartesianGrid {...gridProps} />
                    <XAxis dataKey="week" {...axisProps} tickFormatter={shortDate} minTickGap={24} />
                    <YAxis {...axisProps} width={52} tickFormatter={(v) => fmt(v)} />
                    <ReferenceLine y={avg} stroke="#777" strokeDasharray="4 4" />
                    <Tooltip cursor={{ fill: "rgba(255,255,255,.04)" }}
                      content={<ChartTip labelFmt={(w: string) => `Week of ${shortDate(w)}`} rows={(p: any) => [[t, fmtFull(p[0].value), c], ["12-week avg", fmtFull(avg)]]} />} />
                    <Bar isAnimationActive={false} dataKey={k} fill={c} radius={[3, 3, 0, 0]} maxBarSize={22} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          );
        })}
      </div>
    </Panel>
  );
}

function Traffic({ b }: any) {
  return (
    <Panel title="YouTube traffic sources · 90 days" sub="Where YouTube views come from">
      <div className="grid g3" style={{ marginBottom: 14 }}>
        <div><div className="tile-label">Views from Instagram</div><div className="pro-num">{fmtFull(b.yt_views_from_instagram_90d)}</div></div>
        <div><div className="tile-label">Per 1,000 IG views</div><div className="pro-num">{fmtFull(b.per_1k_ig_views, 2)}</div></div>
        <div><div className="tile-label">Story link taps</div><div className="pro-num">{fmtFull(b.story_link_taps)}</div></div>
      </div>
      <table className="data">
        <thead><tr><th>Source</th><th className="num">Views</th><th style={{ width: "45%" }}>Share</th></tr></thead>
        <tbody>
          {b.yt_sources_90d.map((s: any) => (
            <tr key={s.label}>
              <td>{s.label}</td><td className="num">{fmtFull(s.views)}</td>
              <td><div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <div className="bar thin" style={{ flex: 1 }}><span style={{ width: `${Math.max(100 * s.share, 0.8)}%`, background: YT }} /></div>
                <span className="mono" style={{ fontSize: 12, width: 44, textAlign: "right" }}>{(100 * s.share).toFixed(1)}%</span></div></td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

function Breakdown({ rows, overall, title, dimLabel }: any) {
  const max = Math.max(...rows.map((r: any) => r.median_views), overall);
  return (
    <Panel title={title} sub={`Instagram reels, groups with 3+ reels. Index = group median ÷ all-reel median (${fmt(overall)}).`}>
      <table className="data">
        <thead><tr><th>{dimLabel}</th><th className="num">Reels</th><th className="num">Median views</th><th style={{ width: "30%" }}>vs all reels</th><th className="num">Index</th><th className="num">&gt;10K</th></tr></thead>
        <tbody>
          {rows.map((r: any) => (
            <tr key={r.value}>
              <td>{label(r.value)}</td>
              <td className="num">{r.n}</td>
              <td className="num">{fmtFull(r.median_views)}</td>
              <td><div className="bar thin" style={{ position: "relative", overflow: "visible" }}>
                <span style={{ width: `${(100 * r.median_views) / max}%`, background: IG }} />
                <i style={{ position: "absolute", left: `${(100 * overall) / max}%`, top: -3, bottom: -3, borderLeft: "1px dashed #999" }} />
              </div></td>
              <td className="num" style={{ color: r.vs_overall >= 1.2 ? "var(--good)" : r.vs_overall <= 0.85 ? "var(--serious)" : undefined }}>{r.vs_overall.toFixed(2)}</td>
              <td className="num">{r.over_10k}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

function Films({ films }: any) {
  if (!films.length) return null;
  const marks = [30, 60, 120, 300, 600];
  return (
    <Panel title="Long-form retention" sub="% of viewers still watching at each point (YouTube Analytics). Dashed line = 0:30.">
      <div className="table-wrap">
        <table className="data">
          <thead><tr><th>Video</th><th className="num">Views</th><th className="num">Length</th><th className="num">Avg view</th>
            {marks.map((m) => <th key={m} className="num">{mmss(m)}</th>)}<th className="num">End</th></tr></thead>
          <tbody>
            {films.map((f: any) => {
              const at = (t: number) => f.checkpoints.find((c: any) => c.t === t)?.pct;
              return (
                <tr key={f.post_id}>
                  <td>{f.title}<div className="muted" style={{ fontSize: 11 }}>{shortDate(f.published)}</div></td>
                  <td className="num">{fmtFull(f.views)}</td>
                  <td className="num">{mmss(f.duration_s)}</td>
                  <td className="num">{f.avg_view_duration_s ? `${mmss(f.avg_view_duration_s)} (${f.avg_pct}%)` : "—"}</td>
                  {marks.map((m) => <td key={m} className="num">{at(m) != null ? `${at(m).toFixed(0)}%` : "—"}</td>)}
                  <td className="num">{at(f.duration_s)?.toFixed(0)}%</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="grid g2" style={{ marginTop: 14 }}>
        {films.map((f: any) => (
          <div key={f.post_id}>
            <div style={{ fontSize: 13 }}><Sw c={YT} />{f.title}</div>
            <div style={{ height: 160 }}>
              <ResponsiveContainer>
                <LineChart data={f.curve} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                  <CartesianGrid {...gridProps} />
                  <XAxis dataKey="t" type="number" domain={[0, f.duration_s]} {...axisProps} tickFormatter={mmss} />
                  <YAxis {...axisProps} width={44} domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={(v) => `${v}%`} />
                  <ReferenceLine x={30} stroke="#777" strokeDasharray="4 4" />
                  <Tooltip cursor={{ stroke: "#555" }} content={<ChartTip labelFmt={(t: number) => `At ${mmss(t)}`} rows={(p: any) => [["Still watching", `${p[0].value}%`, YT]]} />} />
                  <Line isAnimationActive={false} dataKey="pct" stroke={YT} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: "#000", strokeWidth: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        ))}
      </div>
    </Panel>
  );
}

function TopPosts({ t, openPost }: any) {
  return (
    <Panel title={`Top posts · last ${t.days} days`} sub={`${t.count} posts published. Index = views ÷ median of the same format (lifetime views).`}>
      <div className="table-wrap"><table className="data">
        <thead><tr><th>Post</th><th>Format</th><th className="num">Views</th><th className="num">Index</th></tr></thead>
        <tbody>
          {t.posts.map((p: any) => (
            <tr key={p.post_id} style={{ cursor: "pointer" }} onClick={() => openPost(p.platform, p.post_id)}>
              <td style={{ maxWidth: 260 }}><div style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.title || "(no caption)"}</div>
                <div className="muted" style={{ fontSize: 11 }}>{shortDate(p.published)}</div></td>
              <td style={{ whiteSpace: "nowrap" }}><Sw c={PCOLOR[p.platform]} />{PNAME[p.platform]} {p.post_type}</td>
              <td className="num">{fmtFull(p.views)}</td>
              <td className="num" style={{ color: p.vs_median >= 1 ? "var(--good)" : "var(--serious)" }}>{p.vs_median.toFixed(1)}×</td>
            </tr>
          ))}
        </tbody>
      </table></div>
    </Panel>
  );
}

const EXP: Record<string, [string, string]> = {
  better: ["▲ Better", "var(--good)"], worse: ["▼ Worse", "var(--serious)"], same: ["No clear change", "var(--text-secondary)"],
  too_early: ["Too early", "var(--text-muted)"], too_few: ["Too few posts", "var(--text-muted)"], no_data: ["No data", "var(--text-muted)"],
};

function Actions({ n, list, go }: any) {
  return (
    <Panel title="Actions & experiments"
      sub={n ? `${new Date(n.month + "-01T00:00:00").toLocaleDateString(undefined, { month: "long" })} review, grade ${n.grade}: ${n.headline}` : "From the monthly review"}
      right={<button className="btn" onClick={() => go("lab")}>Manage →</button>}>
      {!list.length ? <div className="muted">No open experiments.</div> : (
        <table className="data">
          <thead><tr><th>Action</th><th>Status</th><th>Result</th></tr></thead>
          <tbody>
            {list.map((e: any) => {
              const [txt, col] = e.verdict ? EXP[e.verdict] : ["—", "var(--text-muted)"];
              return (
                <tr key={e.id}>
                  <td>{e.title}<div className="muted" style={{ fontSize: 11 }}>{e.hours_per_week ? `~${e.hours_per_week} h/week · ` : ""}{e.metric_label}</div></td>
                  <td style={{ whiteSpace: "nowrap" }}>{{ running: "Running", planned: "Planned", done: "Done" }[e.status as string]}
                    {e.started_on && <div className="muted" style={{ fontSize: 11 }}>since {shortDate(e.started_on)}</div>}</td>
                  <td style={{ color: col, whiteSpace: "nowrap" }}>{txt}{e.why && <div className="muted" style={{ fontSize: 11 }}>{e.why}</div>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <div className="note">Before/after comparisons, not proof of cause.</div>
    </Panel>
  );
}

export default function Overview({ openPost, go }: any) {
  const s = useApi<any>("/api/simple");
  const ts = useApi<any[]>("/api/timeseries?days=56");
  const ov = useApi<any>("/api/overview");
  if (!s.data || !ts.data || !ov.data) return <Loading error={s.error ?? ts.error ?? ov.error} />;
  const d = s.data;
  return (
    <div className="grid" style={{ gap: 16 }}>
      <Kpis s={d} ts={ts.data} ov={ov.data} />
      <Goals goals={d.goals} go={go} />
      <Weekly weekly={d.weekly} />
      <div className="grid g2">
        <TopPosts t={d.top_recent} openPost={openPost} />
        <Actions n={d.next} list={d.experiments} go={go} />
      </div>
      <div className="grid g2">
        <Breakdown rows={d.what_works.hook_type} overall={d.what_works.overall_median} title="Performance by hook" dimLabel="Hook" />
        <Breakdown rows={d.what_works.pillar} overall={d.what_works.overall_median} title="Performance by pillar" dimLabel="Pillar" />
      </div>
      <div className="grid g3">
        <Traffic b={d.bridge} />
        <div className="span2"><Films films={d.films} /></div>
      </div>
      <div className="muted" style={{ fontSize: 12 }}>YouTube analytics lag 2–3 days; Instagram day totals can lag up to 48h. Tags (hook, pillar) are Claude's reading of captions.</div>
    </div>
  );
}
