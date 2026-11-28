import { FormEvent, useEffect, useState } from "react";
import { deleteJSON, getJSON, invalidate, postJSON } from "../api";
import { fmtDate, fmtFull, Panel, PLATFORM_COLOR } from "../components/ui";
import Setup from "./Setup";

// Settings: goals, account connections and preferences, each changeable at any time.
// Sub-pages live in the hash: #settings/goals, #settings/connections, #settings/preferences.

const SECTIONS = [
  { id: "goals", label: "Goals" },
  { id: "connections", label: "Connections" },
  { id: "preferences", label: "Preferences" },
];

const readSection = () => {
  const [tab, sub] = location.hash.replace("#", "").split("/");
  if (tab === "setup") return "connections"; // old links
  return SECTIONS.some((s) => s.id === sub) ? sub : "goals";
};

type Goal = {
  target: number; target_date: string | null; baseline: number | null; baseline_date: string;
  pace_per_day: number | null; projected_date: string | null; achieved_at: string | null;
  achieved_value: number | null; progress: number | null; suggested_next: number | null;
};
type Metric = {
  key: string; platform: string; name: string; unit: string; decimals: number; pace: boolean;
  current: number | null; note: string; goal: Goal | null;
};
type GoalsData = { metrics: Metric[]; history: any[] };

const OUTCOME: Record<string, [string, string]> = {
  achieved: ["✓ Reached", "var(--success)"], replaced: ["Replaced", "var(--text-secondary)"], removed: ["Removed", "var(--text-muted)"],
};

/** "Error: /api/x: 422 {"detail":"..."}" -> just the server's sentence. */
const errText = (e: unknown) => {
  const s = String(e);
  const m = s.match(/\{"detail":"(.*)"\}\s*$/);
  return m ? m[1].replace(/\\"/g, '"') : s.replace(/^Error: /, "");
};

function afterGoalChange() {
  // every page that shows goals reads one of these
  for (const p of ["/api/simple", "/api/overview", "/api/character", "/api/runway", "/api/alerts", "/api/goals"]) invalidate(p);
}

function GoalForm({ m, initial, submitLabel, onSave, onCancel }: {
  m: Metric; initial?: number | null; submitLabel: string;
  onSave: (target: number, date: string | null) => Promise<void>; onCancel?: () => void;
}) {
  const [target, setTarget] = useState(initial ? String(initial) : "");
  const [date, setDate] = useState(m.goal?.target_date && !m.goal.achieved_at ? m.goal.target_date : "");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try { await onSave(Number(target), date || null); } finally { setBusy(false); }
  };
  return (
    <form className="goal-form" onSubmit={submit}>
      <label className="setup-label">Target ({m.unit})
        <input type="number" min="0" step="any" value={target} required onChange={(e) => setTarget(e.target.value)}
          placeholder={m.current != null ? `now ${fmtFull(m.current, m.decimals)}` : ""} />
      </label>
      <label className="setup-label">By (optional)
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </label>
      <div className="goal-form-actions">
        <button className="setup-button" type="submit" disabled={busy || !target}>{busy ? "Saving…" : submitLabel}</button>
        {onCancel && <button type="button" className="setup-link" onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  );
}

function GoalCard({ m, onSave, onRemove }: {
  m: Metric; onSave: (key: string, target: number, date: string | null) => Promise<void>; onRemove: (key: string) => void;
}) {
  const g = m.goal!;
  const [editing, setEditing] = useState(false);
  const pct = Math.min(100, Math.max(0, 100 * (g.progress ?? 0)));
  const reached = !!g.achieved_at;
  return (
    <div className={`goal-card${reached ? " reached" : ""}`}>
      <div className="goal-card-head">
        <b><span className="goal-dot" style={{ background: PLATFORM_COLOR[m.platform] }} aria-hidden />{m.name}</b>
        {!reached && <span className="help-muted">{pct.toFixed(0)}%</span>}
      </div>
      {reached && <div className="conn-ok goal-reached-badge">🎉 Reached on {fmtDate(g.achieved_at!.slice(0, 10))}</div>}
      <div className="goal-numbers">
        <span className="goal-now">{fmtFull(m.current, m.decimals)}</span>
        <span className="help-muted"> / {fmtFull(g.target)} {m.unit}</span>
      </div>
      <div className="bar"><span style={{ width: `${Math.max(pct, 0.8)}%`, background: reached ? "var(--success)" : PLATFORM_COLOR[m.platform] }} /></div>
      <div className="goal-meta">
        <span>Set {fmtDate(g.baseline_date)}{g.baseline != null && ` at ${fmtFull(g.baseline, m.decimals)}`}</span>
        {g.target_date && <span>Due {fmtDate(g.target_date)}</span>}
        {!reached && g.projected_date && <span>At current pace: {fmtDate(g.projected_date)}</span>}
        {!reached && m.pace && g.pace_per_day != null && <span>Pace {fmtFull(g.pace_per_day, 2)}/day</span>}
      </div>
      {reached && !editing ? (
        <div className="goal-next">
          <p>Nice work. What's next? A good next step would be <b>{fmtFull(g.suggested_next)}</b>.</p>
          <GoalForm m={m} initial={g.suggested_next} submitLabel="Set next target"
            onSave={(t, d) => onSave(m.key, t, d)} />
          <button className="setup-link" onClick={() => onRemove(m.key)}>Done with this goal, archive it</button>
        </div>
      ) : editing ? (
        <GoalForm m={m} initial={g.target} submitLabel="Save target"
          onSave={async (t, d) => { await onSave(m.key, t, d); setEditing(false); }} onCancel={() => setEditing(false)} />
      ) : (
        <div className="goal-actions">
          <button className="setup-link inline" onClick={() => setEditing(true)}>Change target</button>
          <button className="setup-link danger" onClick={() => onRemove(m.key)}>Remove</button>
        </div>
      )}
    </div>
  );
}

function Goals() {
  const [data, setData] = useState<GoalsData | null>(null);
  const [adding, setAdding] = useState<string>("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => { getJSON<GoalsData>("/api/goals").then(setData).catch((e) => setError(String(e))); }, []);

  const save = async (key: string, target: number, date: string | null) => {
    setError(""); setMessage("");
    try {
      setData(await postJSON(`/api/goals/${key}`, { target, target_date: date }));
      afterGoalChange();
      setAdding("");
      setMessage("Goal saved.");
    } catch (e) {
      setError(errText(e));
    }
  };
  const remove = async (key: string) => {
    setError(""); setMessage("");
    try { setData(await deleteJSON(`/api/goals/${key}`)); afterGoalChange(); setMessage("Goal archived. It's in the history below."); }
    catch (e) { setError(errText(e)); }
  };

  if (!data) return <Panel>{error ? <div className="setup-notice error">{error}</div> : <div className="loading">Loading…</div>}</Panel>;
  const active = data.metrics.filter((m) => m.goal);
  const free = data.metrics.filter((m) => !m.goal);
  const pick = free.find((m) => m.key === adding);

  return (
    <>
      <Panel title="Your goals" sub="The app checks them after every refresh. When you reach one you get a notification, and you can set the next target right here.">
        {(message || error) && <div className={error ? "setup-notice error" : "setup-notice"} role={error ? "alert" : "status"}>{error || message}</div>}
        {active.length ? (
          <div className="goal-grid">
            {active.map((m) => <GoalCard key={m.key} m={m} onSave={save} onRemove={remove} />)}
          </div>
        ) : <div className="empty">No goals yet. Add your first one below. Followers or subscribers are a good start.</div>}
      </Panel>

      {free.length > 0 && (
        <Panel title="Add a goal">
          <label className="setup-label">What do you want to grow?
            <select value={adding} onChange={(e) => setAdding(e.target.value)}>
              <option value="">Choose a metric…</option>
              {["youtube", "instagram"].map((p) => (
                <optgroup key={p} label={p === "youtube" ? "YouTube" : "Instagram"}>
                  {free.filter((m) => m.platform === p).map((m) => (
                    <option key={m.key} value={m.key}>{m.name}{m.current != null ? ` (now ${fmtFull(m.current, m.decimals)})` : ""}</option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
          {pick && <>
            <p className="help-muted" style={{ marginTop: 8 }}>{pick.note}.{pick.current == null && " There's no data for this yet. Connect the account and refresh first, or set a target anyway."}</p>
            <GoalForm key={pick.key} m={pick} submitLabel="Add goal" onSave={(t, d) => save(pick.key, t, d)} onCancel={() => setAdding("")} />
          </>}
        </Panel>
      )}

      {data.history.length > 0 && (
        <Panel title="Goal history">
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Goal</th><th className="num">Started at</th><th className="num">Target</th><th className="num">Ended at</th><th>Set</th><th>Ended</th><th>Result</th></tr></thead>
              <tbody>
                {data.history.map((h) => {
                  const [label, color] = OUTCOME[h.outcome] ?? [h.outcome, "var(--text-muted)"];
                  return (
                    <tr key={h.id}>
                      <td>{h.name}</td>
                      <td className="num">{fmtFull(h.baseline)}</td>
                      <td className="num">{fmtFull(h.target)}</td>
                      <td className="num">{fmtFull(h.final_value)}</td>
                      <td>{fmtDate(h.baseline_date)}</td>
                      <td>{fmtDate(h.achieved_at?.slice(0, 10) ?? h.ended_on)}</td>
                      <td style={{ color, fontWeight: 600 }}>{label}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </>
  );
}

function Preferences() {
  const [prefs, setPrefs] = useState<Record<string, any> | null>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  useEffect(() => {
    getJSON<Record<string, any>>("/api/preferences").then((p) => {
      setPrefs(p); setForm(Object.fromEntries(Object.entries(p).map(([k, v]) => [k, String(v)])));
    }).catch((e) => setErr(String(e)));
  }, []);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setMsg(""); setErr("");
    const renamed = (prefs?.channel_name ?? "") !== (form.channel_name ?? "").trim();
    try {
      setPrefs(await postJSON("/api/preferences", Object.fromEntries(Object.entries(form).map(([k, v]) => [k, k === "channel_name" ? v : Number(v)]))));
      invalidate("/api/meta"); invalidate("/api/character"); invalidate("/api/mediakit"); invalidate("/api/debrief"); invalidate("/api/alerts");
      setMsg("Preferences saved.");
      if (renamed) setTimeout(() => location.reload(), 600); // re-brand the header and window title
    } catch (e) { setErr(errText(e)); }
  };
  if (!prefs) return <Panel>{err ? <div className="setup-notice error">{err}</div> : <div className="loading">Loading…</div>}</Panel>;
  const text = (key: string, label: string, help: string, placeholder: string) => (
    <label className="setup-label">{label}
      <input type="text" maxLength={60} placeholder={placeholder} value={form[key] ?? ""}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
      <span className="help-muted">{help}</span>
    </label>
  );
  const field = (key: string, label: string, help: string, step: string) => (
    <label className="setup-label">{label}
      <input type="number" step={step} min="0" value={form[key] ?? ""} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
      <span className="help-muted">{help}</span>
    </label>
  );
  return (
    <Panel title="Preferences">
      <form className="setup-form prefs-form" onSubmit={submit}>
        {(msg || err) && <div className={err ? "setup-notice error" : "setup-notice"}>{err || msg}</div>}
        {text("channel_name", "Your channel name",
          "Shown at the top of the app, in the window title, on your game character and in the media kit.", "e.g. Wander Lab")}
        {field("ai_monthly_budget_usd", "Monthly AI budget (US$)",
          "AI tagging, post notes and monthly reviews stop for the rest of the month when this is reached. Set 0 to turn AI spending off.", "0.5")}
        {field("weekly_content_hours", "Hours per week you can spend on content",
          "The monthly review suggests 3 actions for next month that fit inside this time.", "0.5")}
        <button className="setup-button" type="submit">Save preferences</button>
      </form>
    </Panel>
  );
}

export default function Settings() {
  const [section, setSection] = useState(readSection);
  useEffect(() => {
    const on = () => setSection(readSection());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  return (
    <div className="settings-page">
      <div className="seg settings-tabs" role="tablist">
        {SECTIONS.map((s) => (
          <button key={s.id} role="tab" aria-selected={section === s.id} className={section === s.id ? "on" : ""}
            onClick={() => { location.hash = `settings/${s.id}`; }}>{s.label}</button>
        ))}
      </div>
      {section === "goals" && <Goals />}
      {section === "connections" && <Setup />}
      {section === "preferences" && <Preferences />}
    </div>
  );
}
