import { useState } from "react";
import { invalidate, postJSON, useApi } from "../api";
import { Loading, Panel, fmtFull, shortDate } from "../components/ui";

const PCOLOR: Record<string, string> = { instagram: "#3987e5", youtube: "#d95926" };

export default function Comments({ openPost }: any) {
  const { data, error, reload } = useApi<any>("/api/comments");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  if (!data) return <Loading error={error} />;
  const t = data.themes?.output;
  const run = async () => {
    setBusy(true); setMsg(null);
    try { const r = await postJSON("/api/comments/analyze?days=365", {}); setMsg(r.message); invalidate("/api/comments"); reload(); }
    catch (e) { setMsg(String(e)); }
    finally { setBusy(false); }
  };
  const s = t?.sentiment;

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="controls" style={{ marginBottom: 0 }}>
        <button className="btn" disabled={busy} onClick={run} title="Re-reads the last 12 months of comments with Claude (~$0.20 of your monthly AI budget)">
          {busy ? <span className="pulse">Reading comments… (~1 min)</span> : "↻ Refresh themes"}
        </button>
        <span className="muted" style={{ fontSize: 12 }}>
          {Object.entries(data.counts).map(([p, n]) => `${fmtFull(n as number)} ${p === "instagram" ? "Instagram" : "YouTube"} comments`).join(" · ")}
          {data.themes && <> · themes written {data.themes.created_at.slice(0, 16)} from {data.themes.n_comments} comments</>}
          {" "}· rewritten automatically once a month
        </span>
      </div>
      {msg && <div className="callout">{msg}</div>}
      {data.yt_key !== "ok" && (
        <div className="callout weak">YouTube comments aren't included yet: add a YouTube Data API key from the Setup page.</div>
      )}

      {!t ? <Panel><div className="empty">No themes yet. Click Refresh themes.</div></Panel> : (
        <>
          <Panel title="Summary" sub="Claude's reading of the comments: an interpretation, not a measurement">
            <p style={{ margin: 0, fontSize: 15, lineHeight: 1.6 }}>{t.summary}</p>
            {s && (
              <div style={{ marginTop: 14 }}>
                <div className="bar" style={{ display: "flex", height: 10 }} title="Rough estimate">
                  <span style={{ width: `${s.positive_pct}%`, background: "var(--good)", borderRadius: 0 }} />
                  <span style={{ width: `${s.neutral_pct}%`, background: "#6b6b70", borderRadius: 0, marginLeft: 2 }} />
                  <span style={{ width: `${s.negative_pct}%`, background: "var(--serious)", borderRadius: 0, marginLeft: 2 }} />
                </div>
                <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>
                  <span style={{ color: "var(--good)" }}>■</span> Positive {s.positive_pct}% · <span style={{ color: "#6b6b70" }}>■</span> Neutral {s.neutral_pct}% ·{" "}
                  <span style={{ color: "var(--serious)" }}>■</span> Negative {s.negative_pct}% (rough estimate). {s.note}
                </div>
              </div>
            )}
          </Panel>

          <Panel title="Themes" sub="Most common first. Counts are approximate.">
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>Theme</th><th className="num">~Comments</th><th>What people say</th><th>Content idea</th></tr></thead>
                <tbody>
                  {t.themes.map((th: any) => (
                    <tr key={th.theme}>
                      <td style={{ fontWeight: 600, minWidth: 180 }}>{th.theme}</td>
                      <td className="num">{th.approx_comments}</td>
                      <td style={{ minWidth: 260 }}>{th.description}
                        {th.examples.map((e: string, i: number) => <div key={i} className="muted" style={{ fontSize: 12, fontStyle: "italic", marginTop: 3 }}>“{e}”</div>)}</td>
                      <td style={{ minWidth: 200 }} className="secondary">{th.content_idea || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <div className="grid g2">
            <Panel title="Questions viewers ask" sub="Similar questions merged">
              <table className="data">
                <thead><tr><th>Question</th><th className="num">Times</th></tr></thead>
                <tbody>
                  {t.questions.map((q: any) => (
                    <tr key={q.question}><td>{q.question}<div className="muted" style={{ fontSize: 11 }}>on: {q.on_post}</div></td><td className="num">{q.times_asked}</td></tr>
                  ))}
                </tbody>
              </table>
            </Panel>
            <Panel title="Requests" sub="Things viewers explicitly asked to see">
              {t.requests.length ? (
                <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 8, fontSize: 14 }}>{t.requests.map((r: string) => <li key={r}>{r}</li>)}</ul>
              ) : <div className="muted">None found.</div>}
              <div className="note">{t.caveats}</div>
            </Panel>
          </div>
        </>
      )}

      <Panel title="Latest comments" sub="Newest first, top-level only">
        <table className="data">
          <thead><tr><th>Comment</th><th>On</th><th className="num">Likes</th><th>Date</th></tr></thead>
          <tbody>
            {data.recent.map((r: any, i: number) => (
              <tr key={i} style={{ cursor: "pointer" }} onClick={() => openPost(r.platform, r.post_id)}>
                <td>{r.text}</td>
                <td style={{ maxWidth: 260 }}><div style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  <span className="dot" style={{ background: PCOLOR[r.platform], marginRight: 6 }} />{(r.post || "").split("\n")[0]}</div></td>
                <td className="num">{r.like_count ?? 0}</td>
                <td style={{ whiteSpace: "nowrap" }}>{r.date ? shortDate(r.date) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}
