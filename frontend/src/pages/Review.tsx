import { useState } from "react";
import { invalidate, postJSON, useApi } from "../api";
import { Loading, Panel, label } from "../components/ui";

function TagRow({ t, hooks, pillars, onDone }: any) {
  const [v, setV] = useState({ hook_type: t.hook_type, pillar: t.pillar, series: t.series ?? "", topic: t.topic ?? "",
    location: t.location ?? "", has_youtube_cta: !!t.has_youtube_cta });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { await postJSON("/api/review/tag", { platform: t.platform, post_id: t.post_id, ...v }); onDone(); }
    finally { setBusy(false); }
  };
  const set = (k: string) => (e: any) => setV({ ...v, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  return (
    <div className="panel fade-in" style={{ display: "grid", gap: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
        <div><span className="tag">{t.platform} · {t.post_type}</span><span className="tag">{t.published}</span>
          <span className="tag">confidence {(t.confidence ?? 0).toFixed(2)}</span></div>
        <a href={t.url} target="_blank" rel="noreferrer">open ↗</a>
      </div>
      <div className="secondary" style={{ fontSize: 13 }}>{(t.title || t.caption || "").slice(0, 300)}</div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 8 }}>
        <label className="muted" style={{ fontSize: 11 }}>Hook<select value={v.hook_type} onChange={set("hook_type")} style={{ width: "100%" }}>{hooks.map((h: string) => <option key={h} value={h}>{label(h)}</option>)}</select></label>
        <label className="muted" style={{ fontSize: 11 }}>Pillar<select value={v.pillar} onChange={set("pillar")} style={{ width: "100%" }}>{pillars.map((p: string) => <option key={p} value={p}>{label(p)}</option>)}</select></label>
        <label className="muted" style={{ fontSize: 11 }}>Series<input type="text" value={v.series} onChange={set("series")} style={{ width: "100%" }} /></label>
        <label className="muted" style={{ fontSize: 11 }}>Topic<input type="text" value={v.topic} onChange={set("topic")} style={{ width: "100%" }} /></label>
        <label className="muted" style={{ fontSize: 11 }}>Location<input type="text" value={v.location} onChange={set("location")} style={{ width: "100%" }} /></label>
        <label className="secondary" style={{ fontSize: 13, display: "flex", gap: 6, alignItems: "center" }}><input type="checkbox" checked={v.has_youtube_cta} onChange={set("has_youtube_cta")} /> YouTube CTA</label>
      </div>
      <div><button className="btn primary" disabled={busy} onClick={save}>✓ Approve{busy ? "…" : ""}</button></div>
    </div>
  );
}

export default function Review() {
  const { data, error, reload } = useApi<any>("/api/review");
  const done = () => { invalidate("/api/"); reload(); };
  if (!data) return <Loading error={error} />;
  const empty = !data.tags.length && !data.links.length;
  return (
    <div className="grid" style={{ gap: 16 }}>
      {empty && <Panel><div className="empty"><div style={{ fontSize: 32 }}>✓</div>All clear: no new tags or links to review.<br />New posts are tagged by the daily job and appear here.</div></Panel>}
      {data.links.length > 0 && (
        <Panel title={`Same-video links · ${data.links.length}`} sub="Is this Instagram reel the same video as this YouTube Short?">
          <div style={{ display: "grid", gap: 10 }}>
            {data.links.map((l: any) => (
              <div key={l.ig_post_id + l.yt_post_id} style={{ display: "grid", gridTemplateColumns: "1fr 1fr auto", gap: 12, alignItems: "center", borderBottom: "1px solid var(--line)", paddingBottom: 10 }}>
                <div><span className="tag">IG · {l.ig_date}</span> <a href={l.ig_url} target="_blank" rel="noreferrer">{(l.ig_caption ?? "").slice(0, 80)}</a></div>
                <div><span className="tag">YT · {l.yt_date}</span> <a href={l.yt_url} target="_blank" rel="noreferrer">{l.yt_title}</a></div>
                <div style={{ display: "flex", gap: 6 }}>
                  <button className="btn primary" onClick={async () => { await postJSON("/api/review/link", { ig_post_id: l.ig_post_id, yt_post_id: l.yt_post_id, keep: true }); done(); }}>Same</button>
                  <button className="btn danger" onClick={async () => { await postJSON("/api/review/link", { ig_post_id: l.ig_post_id, yt_post_id: l.yt_post_id, keep: false }); done(); }}>Different</button>
                </div>
              </div>
            ))}
          </div>
        </Panel>
      )}
      {data.tags.map((t: any) => <TagRow key={t.platform + t.post_id} t={t} hooks={data.hook_types} pillars={data.pillars} onDone={done} />)}
    </div>
  );
}
