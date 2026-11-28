import { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { ChartTip, Loading, Panel, axisProps, fmt, fmtFull, gridProps, shortDate } from "../components/ui";

const SEL = "#d95926";    // selected film
const OTHER = "#7a7a80";  // earlier films, for comparison
const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
const SOURCES: [string, string][] = [["suggested", "Suggested videos"], ["search", "YouTube search"], ["subscriber_feed", "Subscriber feed"],
  ["channel_browse", "Channel page"], ["external", "Outside sites"], ["instagram_views", "…of which Instagram"], ["shorts_feed", "Shorts feed"]];

function Overlay({ films, sel, k, title, unit, maxDay }: any) {
  // One row per day-since-publish, one column per film.
  const rows = Array.from({ length: maxDay }, (_, i) => {
    const r: any = { day: i + 1 };
    for (const f of films) {
      const s = f.series.find((x: any) => x.day === i + 1);
      if (s) r[f.post_id] = s[k];
    }
    return r;
  });
  return (
    <Panel title={title} sub="By day since publish. Selected video in orange, earlier long-form videos in gray.">
      <div style={{ height: 240 }}>
        <ResponsiveContainer>
          <LineChart data={rows} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid {...gridProps} />
            <XAxis dataKey="day" {...axisProps} tickFormatter={(v) => `d${v}`} minTickGap={20} />
            <YAxis {...axisProps} width={52} tickFormatter={(v) => fmt(v)} />
            <Tooltip cursor={{ stroke: "#555" }} content={<ChartTip labelFmt={(v: number) => `Day ${v}`}
              rows={(pl: any) => pl.map((x: any) => [films.find((f: any) => f.post_id === x.dataKey)?.title.slice(0, 32), `${fmtFull(x.value, unit === "h" ? 1 : 0)}${unit === "h" ? " h" : ""}`, x.color])} />} />
            <Legend wrapperStyle={{ fontSize: 11 }} formatter={(v: string) => films.find((f: any) => f.post_id === v)?.title.slice(0, 40)} />
            {films.map((f: any) => (
              <Line key={f.post_id} isAnimationActive={false} dataKey={f.post_id} stroke={f.post_id === sel ? SEL : OTHER}
                strokeWidth={f.post_id === sel ? 2.5 : 1.5} dot={false} connectNulls />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

export default function Launches() {
  const { data, error } = useApi<any[]>("/api/launches");
  const [sel, setSel] = useState<string | null>(null);
  if (!data) return <Loading error={error} />;
  if (!data.length) return <Panel><div className="empty">No long-form videos yet.</div></Panel>;
  const f = data.find((x) => x.post_id === sel) ?? data[0];
  const others = data.filter((x) => x.post_id !== f.post_id);
  const maxDay = Math.min(Math.max(...data.map((x) => x.age_days), 1), 90);
  const src = f.sources;
  const srcTotal = src ? SOURCES.filter(([k]) => k !== "instagram_views").reduce((a, [k]) => a + (src[k] ?? 0), 0) : 0;

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="controls" style={{ marginBottom: 0 }}>
        <div className="seg">
          {data.map((x) => (
            <button key={x.post_id} className={x.post_id === f.post_id ? "on" : ""} onClick={() => setSel(x.post_id)}>
              {x.title.length > 42 ? x.title.slice(0, 40) + "…" : x.title} · {shortDate(x.published)}
            </button>
          ))}
        </div>
        <a className="btn" href={f.url} target="_blank" rel="noreferrer">Open on YouTube ↗</a>
      </div>

      <Panel title={`Launch scorecard · day ${f.age_days}`} sub="Cumulative totals at each checkpoint, compared with your earlier long-form videos at the same age">
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr><th>Checkpoint</th><th className="num">Views</th><th className="num">Watch hours</th><th className="num">Net subs</th>
                {others.map((o: any) => <th key={o.post_id} className="num" title={o.title}>{o.title.slice(0, 22)}… views / h</th>)}</tr>
            </thead>
            <tbody>
              {f.checkpoints.map((cp: any, i: number) => (
                <tr key={cp.day}>
                  <td>Day {cp.day}</td>
                  <td className="num">{cp.reached ? fmtFull(cp.views) : <span className="muted">day {f.age_days} now</span>}</td>
                  <td className="num">{cp.reached ? fmtFull(cp.hours, 1) : "—"}</td>
                  <td className="num">{cp.reached ? fmtFull(cp.subs) : "—"}</td>
                  {others.map((o: any) => {
                    const oc = o.checkpoints[i];
                    const better = cp.reached && oc.reached && cp.views != null && oc.views != null ? cp.views >= oc.views : null;
                    return <td key={o.post_id} className="num">{oc.reached ? <>{fmtFull(oc.views)} / {fmtFull(oc.hours, 1)}
                      {better != null && <span style={{ marginLeft: 6, color: better ? "var(--good)" : "var(--serious)" }}>{better ? "▲" : "▼"}</span>}</> : "—"}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="note">▲/▼ = the selected video's views are ahead of / behind that video at the same checkpoint.</div>
      </Panel>

      <div className="grid g2">
        <Overlay films={data} sel={f.post_id} k="cum_views" title="Cumulative views" unit="" maxDay={maxDay} />
        <Overlay films={data} sel={f.post_id} k="cum_hours" title="Cumulative watch hours" unit="h" maxDay={maxDay} />
      </div>

      <div className="grid g3">
        <Panel title="Retention" sub="% still watching (all long-form videos, first 5 minutes)" className="span2">
          <div style={{ height: 220 }}>
            <ResponsiveContainer>
              <LineChart margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="t" type="number" domain={[0, 300]} {...axisProps} tickFormatter={mmss} allowDuplicatedCategory={false} />
                <YAxis {...axisProps} width={44} domain={[0, 100]} tickFormatter={(v) => `${v}%`} />
                <ReferenceLine x={30} stroke="#666" strokeDasharray="4 4" />
                <Tooltip cursor={{ stroke: "#555" }} content={<ChartTip labelFmt={(t: number) => `At ${mmss(t)}`}
                  rows={(pl: any) => pl.map((x: any) => [data.find((d) => d.post_id === x.name)?.title.slice(0, 30), `${x.value}%`, x.color])} />} />
                {data.map((x) => (
                  <Line key={x.post_id} name={x.post_id} isAnimationActive={false} data={x.curve.filter((p: any) => p.t <= 300)} dataKey="pct"
                    stroke={x.post_id === f.post_id ? SEL : OTHER} strokeWidth={x.post_id === f.post_id ? 2.5 : 1.5} dot={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="grid g4" style={{ marginTop: 8 }}>
            {[30, 60, 120, 300].map((s) => (
              <div key={s}><div className="tile-label">At {mmss(s)}</div>
                <div className="pro-num">{f.retention[s] != null ? `${f.retention[s].toFixed(0)}%` : "—"}</div>
                <div className="muted" style={{ fontSize: 11 }}>{others.map((o: any) => o.retention[s] != null ? `${o.retention[s].toFixed(0)}%` : "—").join(" · ")} earlier</div></div>
            ))}
          </div>
        </Panel>
        <Panel title="Where its views come from" sub="Last 90 days, this video">
          {!src ? <div className="muted">No source data yet.</div> : (
            <table className="data">
              <tbody>
                {SOURCES.filter(([k]) => src[k] != null && src[k] > 0).map(([k, l]) => (
                  <tr key={k}><td style={k === "instagram_views" ? { paddingLeft: 20 } : undefined}>{l}</td>
                    <td className="num">{fmtFull(src[k])}</td>
                    <td className="num muted">{srcTotal ? `${((100 * src[k]) / srcTotal).toFixed(0)}%` : ""}</td></tr>
                ))}
              </tbody>
            </table>
          )}
          <div style={{ marginTop: 12 }}>
            <div className="tile-label">Linked Instagram reels</div>
            {f.linked_reels.length ? f.linked_reels.map((l: any) => (
              <div key={l.post_id} style={{ fontSize: 13, marginTop: 4 }}><a href={l.url} target="_blank" rel="noreferrer">{(l.title || "").split("\n")[0].slice(0, 70)}</a>
                <span className="muted"> · {shortDate(l.published)}</span></div>
            )) : <div className="muted" style={{ fontSize: 13 }}>None linked yet. Claude proposes reel ↔ video links when new posts appear; you approve them in Tag review.</div>}
          </div>
        </Panel>
      </div>
    </div>
  );
}
