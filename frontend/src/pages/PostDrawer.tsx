import { useEffect } from "react";
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { ChartTip, Loading, PLATFORM_LABEL, RARITY_LABEL, axisProps, fmtDate, fmtFull, gridProps, label, shortDate } from "../components/ui";
import { Thumb } from "./Loot";

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;

export default function PostDrawer({ platform, postId, onClose }: any) {
  const { data: p, error } = useApi<any>(`/api/posts/${platform}/${postId}`);
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    addEventListener("keydown", k);
    return () => removeEventListener("keydown", k);
  }, [onClose]);

  const color = platform === "youtube" ? "#d95926" : "#3987e5";
  const ret = p?.retention?.map((r: any) => ({ ...r, t: r.elapsed_ratio * (p.duration_s ?? 0), pct: r.audience_watch_ratio * 100 })) ?? [];
  const at30 = ret.find((r: any) => r.t >= 30);
  const extra = Object.fromEntries((p?.extra ?? []).map((e: any) => [e.metric, e.value]));

  return (
    <div role="dialog" aria-modal="true" aria-label="Post details" onClick={onClose}
      style={{ position: "fixed", inset: 0, background: "rgba(3,5,9,.6)", backdropFilter: "blur(3px)", zIndex: 50, display: "flex", justifyContent: "flex-end" }}>
      <aside onClick={(e) => e.stopPropagation()} className="fade-in"
        style={{ width: "min(560px, 100%)", height: "100%", overflowY: "auto", background: "var(--surface-1)", borderLeft: "1px solid var(--line-strong)", padding: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <span className="tile-label">{PLATFORM_LABEL[platform]} · item inspect</span>
          <button className="btn" onClick={onClose} aria-label="Close">✕</button>
        </div>
        {!p ? <Loading error={error} /> : (
          <div style={{ display: "grid", gap: 16 }}>
            <Thumb p={p} h={220} />
            <div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 6 }}>
                <span className="tag">{RARITY_LABEL[p.rarity] ?? "—"}{p.rank_in_format ? ` · #${p.rank_in_format} of ${p.format_count}` : ""}</span>
                <span className="tag">{p.post_type}</span>
                <span className="tag">{fmtDate(p.published)}</span>
                {p.duration_s ? <span className="tag">{mmss(p.duration_s)}</span> : null}
              </div>
              <div style={{ fontSize: 16, fontWeight: 600 }}>{p.title?.split("\n")[0] || "(no caption)"}</div>
              {p.caption && p.caption !== p.title && <p className="secondary" style={{ whiteSpace: "pre-wrap", fontSize: 13, maxHeight: 120, overflow: "auto" }}>{p.caption}</p>}
              <a href={p.url} target="_blank" rel="noreferrer">Open on {PLATFORM_LABEL[platform]} ↗</a>
            </div>

            <div className="grid g3" style={{ gap: 8 }}>
              {[["Views", p.views], ["Likes", p.likes], ["Comments", p.comments], ["Shares", p.shares], ["Saves", p.saves], ["Reach", p.reach],
                ["Avg watch", p.avg_view_duration_s != null ? `${p.avg_view_duration_s.toFixed(1)}s` : null],
                ["Day 7 views", p.views_d7], ["Subs gained", extra.subscribers_gained]]
                .filter(([, v]) => v !== null && v !== undefined)
                .map(([k, v]: any) => (
                  <div key={k} style={{ border: "1px solid var(--line)", borderRadius: 8, padding: "8px 10px" }}>
                    <div className="tile-label" style={{ fontSize: 9 }}>{k}</div>
                    <div className="mono" style={{ fontSize: 17 }}>{typeof v === "number" ? fmtFull(v) : v}</div>
                  </div>
                ))}
            </div>

            {p.verdict ? (
              <div style={{ border: "1px solid var(--line-strong)", borderRadius: 10, padding: 14, background: "var(--accent-soft)" }}>
                <div className="panel-title" style={{ marginBottom: 8 }}>✦ Field notes</div>
                <div style={{ display: "grid", gap: 8, fontSize: 13, lineHeight: 1.5 }}>
                  <div><span className="tile-label" style={{ fontSize: 9 }}>Data shows</span><div>{p.verdict.verdict}</div></div>
                  <div><span className="tile-label" style={{ fontSize: 9 }}>Inferred</span><div className="secondary">{p.verdict.likely_why}</div></div>
                  <div><span className="tile-label" style={{ fontSize: 9 }}>Next time</span><div>{p.verdict.next_time}</div></div>
                </div>
                <div className="note">Claude, {fmtDate(p.verdict.created_at?.slice(0, 10))}, from numbers as of then. Cached, not regenerated.</div>
              </div>
            ) : p.views != null && <div className="muted" style={{ fontSize: 12 }}>✦ Field notes are written once a post is 7 days old.</div>}

            {ret.length > 0 && (
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Retention curve</div>
                <div className="panel-sub" style={{ marginBottom: 8 }}>
                  % of viewers still watching at each moment.{at30 && <> At 0:30: <b className="mono" style={{ color: "var(--text-primary)" }}>{at30.pct.toFixed(0)}%</b>.</>}
                </div>
                <div style={{ height: 200 }}>
                  <ResponsiveContainer>
                    <AreaChart data={ret} margin={{ left: -14, right: 8, top: 6 }}>
                      <defs><linearGradient id="ret" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={color} stopOpacity={0.35} /><stop offset="100%" stopColor={color} stopOpacity={0} /></linearGradient></defs>
                      <CartesianGrid {...gridProps} />
                      <XAxis dataKey="t" type="number" domain={[0, "dataMax"]} {...axisProps} tickFormatter={mmss} />
                      <YAxis {...axisProps} unit="%" domain={[0, (max: number) => Math.max(100, Math.ceil(max / 10) * 10)]} />
                      {p.duration_s > 30 && <ReferenceLine x={30} stroke="rgba(250,178,25,.6)" strokeDasharray="4 4" label={{ value: "0:30", fill: "#fab219", fontSize: 10, position: "top" }} />}
                      <Tooltip content={<ChartTip labelFmt={mmss} rows={(pl: any) => [["Still watching", `${pl[0].value.toFixed(1)}%`, color],
                        ["vs similar videos", pl[0].payload.relative_retention?.toFixed(2) ?? "—"]]} />} cursor={{ stroke: "rgba(34,211,238,.4)" }} />
                      <Area type="monotone" dataKey="pct" stroke={color} strokeWidth={2} fill="url(#ret)" dot={false} activeDot={{ r: 5, stroke: "#0f1420", strokeWidth: 2 }} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
                <div className="note">Above 100% means rewatching. "vs similar videos": 0.5 = average for YouTube videos of similar length.</div>
              </div>
            )}

            {p.history?.length > 1 && (
              <div>
                <div className="panel-title" style={{ marginBottom: 8 }}>Views over time (our snapshots)</div>
                <div style={{ height: 140 }}>
                  <ResponsiveContainer>
                    <AreaChart data={p.history} margin={{ left: -14, right: 8 }}>
                      <CartesianGrid {...gridProps} />
                      <XAxis dataKey="date" {...axisProps} tickFormatter={shortDate} minTickGap={30} />
                      <YAxis {...axisProps} />
                      <Tooltip content={<ChartTip labelFmt={shortDate} rows={(pl: any) => [["Total views", fmtFull(pl[0].value), color]]} />} />
                      <Area type="monotone" dataKey="views" stroke={color} strokeWidth={2} fill="none" dot={false} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {p.sources && (
              <div>
                <div className="panel-title" style={{ marginBottom: 8 }}>Where viewers came from</div>
                <table className="data"><tbody>
                  {[["Shorts feed", p.sources.shorts_feed], ["Subscribers", p.sources.subscriber_feed], ["Search", p.sources.search],
                    ["Suggested", p.sources.suggested], ["Channel pages", p.sources.channel_browse], ["Outside sites", p.sources.external],
                    ["…of which Instagram", p.sources.instagram_views]].map(([k, v]: any) => (
                    <tr key={k}><td>{k}</td><td className="num">{fmtFull(v ?? 0)}</td></tr>))}
                </tbody></table>
              </div>
            )}

            <div>
              <div className="panel-title" style={{ marginBottom: 8 }}>Tags {p.reviewed ? <span className="tag">reviewed</span> : <span className="tag" style={{ color: "var(--warning)" }}>unreviewed</span>}</div>
              {p.pillar ? (
                <table className="data"><tbody>
                  <tr><td>Pillar</td><td>{label(p.pillar)}</td></tr>
                  <tr><td>Hook</td><td>{label(p.hook_type)}</td></tr>
                  <tr><td>Series</td><td>{p.series ?? "—"}</td></tr>
                  <tr><td>Topic</td><td>{p.topic ?? "—"}</td></tr>
                  <tr><td>Location</td><td>{p.location ?? "—"}</td></tr>
                  <tr><td>YouTube CTA</td><td>{p.has_youtube_cta ? "yes" : "no"}</td></tr>
                </tbody></table>
              ) : <div className="muted">Not tagged yet.</div>}
              <div className="note">Tags are Claude's reading of the caption, not the video itself.</div>
            </div>
            {p.linked?.length > 0 && <div className="muted">Same video on {p.linked.map((l: any) => PLATFORM_LABEL[l.platform]).join(", ")} (linked).</div>}
          </div>
        )}
      </aside>
    </div>
  );
}
