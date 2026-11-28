import { useState } from "react";
import { invalidate, postJSON, useApi } from "../api";
import { Loading, Panel, fmtDate, fmtFull } from "../components/ui";

const VERDICT: Record<string, { icon: string; text: string; color: string }> = {
  better: { icon: "▲", text: "Looks better", color: "var(--good)" },
  worse: { icon: "▼", text: "Looks worse", color: "var(--serious)" },
  same: { icon: "=", text: "No clear change", color: "var(--text-secondary)" },
  too_early: { icon: "⧗", text: "Too early", color: "var(--text-muted)" },
  too_few: { icon: "…", text: "Too few posts", color: "var(--text-muted)" },
  no_data: { icon: "?", text: "No data", color: "var(--text-muted)" },
};
const STATUS_ORDER = ["running", "planned", "done", "dropped"];
const STATUS_TITLE: Record<string, string> = { running: "Running", planned: "Planned", done: "Done", dropped: "Dropped" };
const monthName = (m: string) => new Date(m + "-01T00:00:00").toLocaleDateString(undefined, { month: "long", year: "numeric" });

export function VerdictChip({ v, why }: { v?: string | null; why?: string | null }) {
  if (!v) return <span className="muted">not started</span>;
  const s = VERDICT[v];
  return <span style={{ color: s.color, fontWeight: 600 }}>{s.icon} {s.text}{why ? <span className="muted" style={{ fontWeight: 400 }}> · {why}</span> : null}</span>;
}

function Compare({ r }: any) {
  const digits = r.unit === "%" || r.unit === "hours" ? 1 : r.before != null && r.before < 10 ? 2 : 0;
  const max = Math.max(r.before ?? 0, r.during ?? 0, 1e-9);
  const row = (name: string, val: number | null, n: number, color: string, range: string) => (
    <div style={{ display: "grid", gridTemplateColumns: "64px 1fr 90px", gap: 10, alignItems: "center", fontSize: 13 }}
      title={`${range} · ${n} ${r.unit === "views" && r.metric_label.includes("reel") ? "reels" : "days/posts"} counted`}>
      <span className="secondary">{name}</span>
      <div className="bar" style={{ height: 10 }}>
        <span style={{ width: `${val == null ? 0 : Math.max((100 * val) / max, 1)}%`, background: color, boxShadow: "none", borderRadius: "0 4px 4px 0" }} />
      </div>
      <span className="mono" style={{ textAlign: "right" }}>{val == null ? "—" : fmtFull(val, digits)}{r.unit === "%" ? "%" : ""}</span>
    </div>
  );
  return (
    <div style={{ display: "grid", gap: 6, marginTop: 10 }}>
      {row("Before", r.before, r.before_n, "#6f7d96", `${fmtDate(r.before_from)} – ${fmtDate(r.before_to)}`)}
      {row("During", r.during, r.during_n, "var(--series-1)", `${r.days} days`)}
      <div className="muted" style={{ fontSize: 12 }}>
        {r.metric_label} ({r.unit}). Before = {r.before_from === "2000-01-01" ? "all earlier long-form videos" : `${fmtDate(r.before_from)} – ${fmtDate(r.before_to)}`}
        {" "}({r.before_n} counted) · during = {r.days} days ({r.during_n} counted)
      </div>
    </div>
  );
}

function Card({ e, metrics, save }: any) {
  const [busy, setBusy] = useState(false);
  const act = async (body: any) => { setBusy(true); try { await save(e.id, body); } finally { setBusy(false); } };
  const r = e.result;
  return (
    <div className="panel fade-in" style={{ display: "grid", gap: 8, opacity: e.status === "dropped" ? 0.6 : 1 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
        <b style={{ fontSize: 15, flex: "1 1 320px" }}>{e.title}</b>
        <span className="tag">{e.source === "debrief" ? `from ${monthName(e.source_month)} debrief` : "own idea"}
          {e.hours_per_week ? ` · ~${e.hours_per_week} h/wk` : ""}</span>
      </div>
      {e.hypothesis && <div className="secondary" style={{ fontSize: 13 }}>{e.hypothesis}</div>}
      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", fontSize: 13 }}>
        <label className="muted">Measured by</label>
        <select value={e.metric ?? ""} disabled={busy} onChange={(ev) => act({ metric: ev.target.value })}
          title={metrics.find((m: any) => m.key === e.metric)?.description}>
          {metrics.map((m: any) => <option key={m.key} value={m.key}>{m.label}</option>)}
        </select>
        {e.started_on && (
          <label className="muted">Started{" "}
            <input type="date" value={e.started_on} disabled={busy} onChange={(ev) => ev.target.value && act({ started_on: ev.target.value })}
              style={{ background: "var(--surface-2)", color: "var(--text-primary)", border: "1px solid var(--line)", borderRadius: 8, padding: "4px 6px" }} />
          </label>
        )}
        {e.ended_on && <span className="muted">Ended {fmtDate(e.ended_on)}</span>}
      </div>
      {r && <div><VerdictChip v={r.verdict} why={r.why} /><Compare r={r} /></div>}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 4 }}>
        {e.status === "planned" && <button className="btn primary" disabled={busy} onClick={() => act({ status: "running" })}>▶ Start today</button>}
        {e.status === "running" && <button className="btn primary" disabled={busy} onClick={() => act({ status: "done" })}>✓ Mark done</button>}
        {(e.status === "done" || e.status === "dropped") && <button className="btn" disabled={busy} onClick={() => act({ status: e.started_on ? "running" : "planned" })}>↺ Reopen</button>}
        {e.status === "running" && <button className="btn" disabled={busy} onClick={() => act({ status: "planned" })}>Not started yet</button>}
        {e.status !== "dropped" && <button className="btn danger" disabled={busy} onClick={() => act({ status: "dropped" })}>✕ Drop</button>}
      </div>
    </div>
  );
}

function AddForm({ metrics, onAdd }: any) {
  const [title, setTitle] = useState("");
  const [hyp, setHyp] = useState("");
  const [metric, setMetric] = useState("");
  return (
    <form style={{ display: "grid", gap: 8 }} onSubmit={async (ev) => {
      ev.preventDefault();
      if (!title.trim()) return;
      await onAdd({ title, hypothesis: hyp || null, metric: metric || null });
      setTitle(""); setHyp(""); setMetric("");
    }}>
      <input type="text" placeholder="What will you try? e.g. Open every reel with the cost or challenge" value={title} onChange={(e) => setTitle(e.target.value)} />
      <input type="text" placeholder="Why you think it works (optional)" value={hyp} onChange={(e) => setHyp(e.target.value)} />
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <select value={metric} onChange={(e) => setMetric(e.target.value)}>
          <option value="">Metric: pick automatically</option>
          {metrics.map((m: any) => <option key={m.key} value={m.key}>{m.label}</option>)}
        </select>
        <button className="btn primary" type="submit" disabled={!title.trim()}>+ Add experiment</button>
      </div>
    </form>
  );
}

export default function Lab() {
  const { data, error, reload } = useApi<any>("/api/experiments");
  const [msg, setMsg] = useState<string | null>(null);
  const [month, setMonth] = useState<string>("");
  const [showDropped, setShowDropped] = useState(false);
  if (!data) return <Loading error={error} />;

  const refresh = () => { invalidate("/api/experiments"); invalidate("/api/simple"); reload(); };
  const save = async (id: number, body: any) => {
    try { await postJSON(`/api/experiments/${id}`, body); setMsg(null); } catch (e) { setMsg(String(e)); }
    refresh();
  };
  const add = async (body: any) => {
    try { await postJSON("/api/experiments", body); setMsg(null); } catch (e) { setMsg(String(e)); }
    refresh();
  };
  const imp = async () => {
    const m = month || data.debrief_months[0];
    try { const r = await postJSON(`/api/experiments/import/${m}`, {}); setMsg(`${r.added} action(s) added from ${monthName(m)}.`); }
    catch (e) { setMsg(String(e)); }
    refresh();
  };

  const groups = STATUS_ORDER.map((s) => [s, data.experiments.filter((e: any) => e.status === s)] as const);
  const { min_days, min_posts, threshold } = data.rules;

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="grid g3">
        <Panel title="Experiment lab" className="span2"
          sub="Did you do the debrief actions, and did the number move?">
          <div className="secondary" style={{ fontSize: 13, display: "grid", gap: 6 }}>
            <div>Each experiment is measured automatically: the days since you clicked <b>Start</b> vs an equally long stretch just before (at least 28 days).</div>
            <div>Verdict rule: under {min_days} days is <i>too early</i>; post-based metrics need {min_posts}+ posts on each side; a change of ±{100 * threshold}% or more counts as better or worse.</div>
            <div className="muted">This is a before/after comparison, not proof. Other things change at the same time (a viral reel, season, posting volume).</div>
          </div>
        </Panel>
        <Panel title="Add">
          <AddForm metrics={data.metrics} onAdd={add} />
          {data.debrief_months.length > 0 && (
            <div style={{ display: "flex", gap: 8, marginTop: 12, flexWrap: "wrap", alignItems: "center" }}>
              <select value={month} onChange={(e) => setMonth(e.target.value)}>
                {data.debrief_months.map((m: string) => <option key={m} value={m}>{monthName(m)} debrief</option>)}
              </select>
              <button className="btn" onClick={imp}>Import its actions</button>
            </div>
          )}
          <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>Actions from each new full-month debrief are added automatically.</div>
        </Panel>
      </div>
      {msg && <div className="callout">{msg}</div>}
      {groups.map(([s, list]) => list.length === 0 || (s === "dropped" && !showDropped) ? (
        s === "dropped" && list.length > 0 ? <button key={s} className="btn" style={{ justifySelf: "start" }} onClick={() => setShowDropped(true)}>Show {list.length} dropped</button> : null
      ) : (
        <section key={s} style={{ display: "grid", gap: 10 }}>
          <h2 className="panel-title">{STATUS_TITLE[s]} · {list.length}</h2>
          <div className="grid g2">{list.map((e: any) => <Card key={e.id} e={e} metrics={data.metrics} save={save} />)}</div>
        </section>
      ))}
      {data.experiments.length === 0 && <Panel><div className="empty">No experiments yet. Add one above or import a debrief's actions.</div></Panel>}
    </div>
  );
}
