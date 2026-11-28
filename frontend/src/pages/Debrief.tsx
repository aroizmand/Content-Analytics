import { useState } from "react";
import { invalidate, postJSON, useApi } from "../api";
import { Loading, Panel, Progress, fmtDate } from "../components/ui";

const GRADE_TEXT: Record<string, string> = { S: "Exceptional", A: "Strong", B: "Solid", C: "Weak", D: "Poor" };
const monthName = (m: string) => new Date(m + "-01T00:00:00").toLocaleDateString(undefined, { month: "long", year: "numeric" });

function List({ icon, items, tone }: { icon: string; items: string[]; tone?: string }) {
  return (
    <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 10 }}>
      {items.map((t, i) => (
        <li key={i} style={{ display: "flex", gap: 10, fontSize: 14, lineHeight: 1.5 }}>
          <span aria-hidden style={{ color: tone ?? "var(--accent)", flex: "none", width: 16 }}>{icon}</span>
          <span className="secondary">{t}</span>
        </li>
      ))}
    </ul>
  );
}

export default function Debrief({ openPost }: any) {
  const { data, error, reload } = useApi<any>("/api/debrief");
  const [sel, setSel] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  if (!data) return <Loading error={error} />;

  const generate = async (month: string) => {
    setBusy(true); setMsg(null);
    try { await postJSON(`/api/debrief/${month}/generate`, {}); invalidate("/api/"); reload(); setSel(month); }
    catch (e) { setMsg(String(e)); }
    finally { setBusy(false); }
  };

  const reviews = data.reviews;
  const r = reviews.find((x: any) => x.month === sel) ?? reviews[0];
  const cur = data.current_month;
  const hours = r ? r.actions.reduce((a: number, x: any) => a + x.hours_per_week, 0) : 0;
  const weekly = data.weekly_content_hours ?? 9;

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="controls" style={{ marginBottom: 0 }}>
        <div className="seg">
          {reviews.map((x: any) => (
            <button key={x.month} className={r?.month === x.month ? "on" : ""} onClick={() => setSel(x.month)}>
              {monthName(x.month)}{x.partial ? " (so far)" : ""} · <b className="mono">{x.grade}</b>
            </button>
          ))}
        </div>
        <button className="btn" disabled={busy} onClick={() => generate(cur)}
          title="Writes a debrief for the month in progress (partial data). Costs ~$0.10 of your monthly AI budget.">
          {busy ? <span className="pulse">✦ Writing debrief… (~1 min)</span> : `✦ Debrief ${monthName(cur)} so far`}
        </button>
        <span className="muted" style={{ fontSize: 12 }}>AI spend this month ${data.ai_spend_month.toFixed(2)} / ${(data.ai_budget ?? 5).toFixed(2)} · a full-month debrief is written automatically on the 1st</span>
      </div>
      {msg && <div className="callout weak">{msg}</div>}

      {!r ? <Panel><div className="empty">No debrief yet. The first one is written automatically at the start of next month, or generate one above.</div></Panel> : (
        <>
          <Panel style={{ padding: 22 }}>
            <div style={{ display: "flex", gap: 22, alignItems: "center", flexWrap: "wrap" }}>
              <div style={{
                width: 108, height: 108, flex: "none", display: "grid", placeItems: "center", borderRadius: 16,
                border: "1px solid var(--line-strong)", background: "radial-gradient(circle at 50% 40%, rgba(34,211,238,.18), transparent 70%)",
              }} aria-label={`Grade ${r.grade}: ${GRADE_TEXT[r.grade]}`}>
                <div style={{ textAlign: "center" }}>
                  <div className="display" style={{ fontSize: 46, fontWeight: 700, color: "var(--accent)", lineHeight: 1 }}>{r.grade}</div>
                  <div className="tile-label" style={{ fontSize: 9, marginTop: 6 }}>{GRADE_TEXT[r.grade]}</div>
                </div>
              </div>
              <div style={{ flex: 1, minWidth: 260 }}>
                <div className="tile-label">Mission debrief · {monthName(r.month)}{r.partial ? " · month in progress" : ""}</div>
                <div style={{ fontSize: 22, fontWeight: 600, margin: "6px 0 8px" }}>{r.headline}</div>
                <p className="secondary" style={{ margin: 0, fontSize: 15, lineHeight: 1.6 }}>{r.summary}</p>
              </div>
            </div>
            <div className="note">Written by Claude ({r.model}) on {fmtDate(r.created_at?.slice(0, 10))} from the numbers in this dashboard. Grade is Claude's judgement vs the previous month and goal pace.</div>
          </Panel>

          <div className="grid g2">
            <Panel title="Data shows" sub="Measured facts"><List icon="✓" items={r.data_shows} /></Panel>
            <div className="grid" style={{ gap: 16 }}>
              <Panel title="Inferred" sub="Hypotheses to test, not conclusions"><List icon="◇" items={r.inferred} tone="var(--accent-2)" /></Panel>
              <Panel title="Weak spots"><List icon="▼" items={r.weak_spots} tone="var(--serious)" /></Panel>
            </div>
          </div>

          <Panel title="Mission orders · next month" sub={`${hours.toFixed(1)} h/week of your ~${weekly} h budget (change it in Settings → Preferences)`}>
            <Progress value={hours / weekly} label={`Hours used of ${weekly}h/week`} />
            <div className="grid g3" style={{ marginTop: 14 }}>
              {r.actions.map((a: any, i: number) => (
                <div key={i} style={{ border: "1px solid var(--line-strong)", borderRadius: 10, padding: 14, background: "var(--surface-2)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "baseline" }}>
                    <span className="tile-label">Order {i + 1}</span>
                    <span className="mono" style={{ color: "var(--xp)" }}>{a.hours_per_week} h/wk</span>
                  </div>
                  <div style={{ fontWeight: 600, margin: "6px 0" }}>{a.title}</div>
                  <div className="secondary" style={{ fontSize: 13 }}>{a.why}</div>
                  <div className="note">Watch: {a.metric_to_watch}</div>
                </div>
              ))}
            </div>
          </Panel>

          {r.best_post_detail && (
            <Panel title="Post of the month">
              <button className="btn" onClick={() => openPost(r.best_post_detail.platform, r.best_post_detail.post_id)} style={{ textAlign: "left" }}>
                ◆ {(r.best_post_detail.title || r.best_post_detail.caption || "").split("\n")[0]} <span className="muted">· {r.best_post_detail.platform} {r.best_post_detail.post_type} · inspect →</span>
              </button>
            </Panel>
          )}
        </>
      )}
    </div>
  );
}
