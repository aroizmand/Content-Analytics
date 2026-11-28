import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { ChartTip, Loading, Panel, axisProps, fmt, fmtFull, gridProps, shortDate } from "../components/ui";

// categorical slots in fixed order (validated dark steps)
const SRC = [
  ["shorts_feed", "Shorts feed", "#3987e5"], ["subscriber_feed", "Subscribers", "#d95926"], ["search", "Search", "#199e70"],
  ["suggested", "Suggested", "#c98500"], ["channel_browse", "Channel pages", "#d55181"], ["external", "Outside sites", "#008300"],
];

function Daily({ data, k, title, color }: any) {
  return (
    <div>
      <div className="tile-label" style={{ marginBottom: 4 }}><span className="dot" style={{ background: color, marginRight: 6 }} />{title}</div>
      <div style={{ height: 120 }}>
        <ResponsiveContainer>
          <AreaChart data={data} syncId="bridge" margin={{ left: -12, right: 6, top: 4 }}>
            <CartesianGrid {...gridProps} />
            <XAxis dataKey="date" {...axisProps} tickFormatter={shortDate} minTickGap={40} />
            <YAxis {...axisProps} tickFormatter={(v) => fmt(v)} width={56} />
            <Tooltip content={<ChartTip labelFmt={shortDate} rows={(p: any) => [[title, fmtFull(p[0].value), color]]} />} cursor={{ stroke: "rgba(34,211,238,.4)" }} />
            <Area type="monotone" dataKey={k} stroke={color} strokeWidth={2} fill={color} fillOpacity={0.12} dot={false} connectNulls={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function FunnelStep({ label, value, sub, ratio }: any) {
  return (
    <div style={{ flex: 1, minWidth: 150 }}>
      <div className="panel" style={{ textAlign: "center", padding: "14px 10px" }}>
        <div className="tile-label">{label}</div>
        <div className="tile-value" style={{ fontSize: 26 }}>{value}</div>
        <div className="muted" style={{ fontSize: 11 }}>{sub}</div>
      </div>
      {ratio && <div className="mono" style={{ textAlign: "center", fontSize: 11, color: "var(--serious)", marginTop: 4 }}>{ratio}</div>}
    </div>
  );
}

export default function Bridge() {
  const { data, error } = useApi<any>("/api/bridge?days=90");
  if (!data) return <Loading error={error} />;
  const d = data.daily;
  const igReel = d.reduce((a: number, r: any) => a + (r.ig_reel_views ?? 0), 0);
  const igStory = d.reduce((a: number, r: any) => a + (r.ig_story_views ?? 0), 0);
  const insta90 = data.ext_referrers_90d.filter((r: any) => /instagram/i.test(r.value)).reduce((a: number, r: any) => a + r.amount, 0);
  const subs = d.reduce((a: number, r: any) => a + (r.yt_subs_gained ?? 0), 0);
  const vids = data.videos.map((v: any) => ({ ...v, label: (v.title ?? "").slice(0, 34) + ((v.title ?? "").length > 34 ? "…" : "") }));
  const per1k = igReel ? (1000 * insta90) / igReel : 0;

  return (
    <div className="grid" style={{ gap: 16 }}>
      <Panel title="Reel → YouTube funnel · last 90 days" sub="Measured at each step; the drop between steps is the story">
        <div style={{ display: "flex", gap: 10, alignItems: "stretch", flexWrap: "wrap" }}>
          <FunnelStep label="IG reel views" value={fmt(igReel)} sub="Instagram insights" />
          <FunnelStep label="IG story views" value={fmt(igStory)} sub={`${fmtFull(data.story_link_taps?.taps)} link-sticker taps captured`} />
          <FunnelStep label="YT views from Instagram" value={fmtFull(insta90)} sub="YouTube referrers containing 'instagram'" ratio={`${per1k.toFixed(2)} per 1K reel views`} />
          <FunnelStep label="YT subscribers gained" value={fmtFull(subs)} sub="all sources (not only Instagram)" />
        </div>
        <div className="callout weak" style={{ marginTop: 14 }}>
          <b>Data shows:</b> about {per1k.toFixed(2)} YouTube views per 1,000 reel views come via Instagram. <b>Inferred:</b> reels are not currently a meaningful source of YouTube viewers.
          Test: a story with a YouTube link sticker the day a long-form video drops; link-sticker taps are captured while the story is live (24h).
        </div>
      </Panel>

      <div className="grid g2">
        <Panel title="Daily: does a big Instagram day move YouTube?" sub="Synced crosshair. Correlation only, not cause.">
          <div style={{ display: "grid", gap: 10 }}>
            <Daily data={d} k="ig_reel_views" title="IG reel views" color="#3987e5" />
            <Daily data={d} k="yt_external_views" title="YT views from outside sites" color="#d95926" />
            <Daily data={d} k="yt_subs_gained" title="YT subscribers gained" color="#d95926" />
          </div>
        </Panel>
        <Panel title="Outside sites sending YouTube viewers · 90d">
          <table className="data"><thead><tr><th>Referrer</th><th className="num">Views</th></tr></thead>
            <tbody>{data.ext_referrers_90d.map((r: any) => (
              <tr key={r.value}><td>{/instagram/i.test(r.value) ? <b>{r.value}</b> : r.value}</td><td className="num">{fmtFull(r.amount)}</td></tr>
            ))}</tbody></table>
        </Panel>
      </div>

      <Panel title="Per video: where views come from" sub="Lifetime views by source. Long-form videos convert viewers to subscribers far better than Shorts.">
        <div style={{ height: Math.max(300, vids.length * 26 + 60) }}>
          <ResponsiveContainer>
            <BarChart data={vids} layout="vertical" margin={{ left: 8, right: 20 }} barCategoryGap={4}>
              <CartesianGrid {...gridProps} horizontal={false} vertical />
              <XAxis type="number" {...axisProps} tickFormatter={(v) => fmt(v)} />
              <YAxis type="category" dataKey="label" width={230} {...axisProps} tick={{ fill: "#a9b6cc", fontSize: 11, fontFamily: "Inter" }} />
              <Tooltip cursor={{ fill: "rgba(34,211,238,.06)" }} content={<ChartTip rows={(p: any) => {
                const v = p[0].payload;
                return [...p.map((x: any) => [x.name, fmtFull(x.value), x.color]), ["Instagram (of outside)", fmtFull(v.instagram_views ?? 0)],
                  ["Net subs", `${fmtFull((v.subs_gained ?? 0) - (v.subs_lost ?? 0))} (${v.net_subs_per_1k_views ?? 0}/1K)`]];
              }} />} />
              <Legend wrapperStyle={{ fontSize: 12, color: "#a9b6cc" }} />
              {SRC.map(([k, l, c]) => <Bar key={k} dataKey={k} name={l} stackId="s" fill={c} stroke="#0f1420" strokeWidth={1} maxBarSize={18} />)}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      <Panel title="Per video ledger">
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>Video</th><th>Type</th><th className="num">Views</th><th className="num">Net subs</th><th className="num">Subs / 1K</th><th className="num">From Instagram</th><th className="num">IG % of views</th><th className="num">Linked reel views</th></tr></thead>
            <tbody>{data.videos.map((v: any) => (
              <tr key={v.post_id}>
                <td style={{ maxWidth: 320 }}>{v.title}</td><td>{v.post_type}</td>
                <td className="num">{fmtFull(v.views)}</td>
                <td className="num">{fmtFull((v.subs_gained ?? 0) - (v.subs_lost ?? 0))}</td>
                <td className="num">{v.net_subs_per_1k_views ?? "—"}</td>
                <td className="num">{fmtFull(v.instagram_views ?? 0)}</td>
                <td className="num">{v.instagram_pct != null ? `${v.instagram_pct}%` : "—"}</td>
                <td className="num">{v.linked_reel_views != null ? fmtFull(v.linked_reel_views) : "—"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
