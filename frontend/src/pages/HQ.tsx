import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from "recharts";
import { useApi } from "../api";
import { Loading, Panel, Progress, fmt, fmtDate, fmtFull, label } from "../components/ui";

const SPECIES_TRACK = [
  { name: "Egg", at: 0 }, { name: "Newcomer", at: 500 }, { name: "Rising creator", at: 5000 },
  { name: "Established creator", at: 25000 }, { name: "Leading creator", at: 100000 },
];
const XP_SOURCE: Record<string, string> = {
  views: "Views (1 XP / 100)", ig_followers: "IG followers (5 XP each)", yt_subscribers: "YT subscribers (20 XP each)",
  long_watch_hours: "Long-form watch hours (10 XP each)", posts: "Posts published (10 XP each)",
};

function Sigil({ level, progress }: { level: number; progress: number }) {
  const r = 70, c = 2 * Math.PI * r;
  return (
    <svg width="170" height="170" viewBox="0 0 170 170" role="img" aria-label={`Level ${level}`}>
      <defs>
        <radialGradient id="core" cx="50%" cy="45%" r="60%">
          <stop offset="0%" stopColor="#163250" />
          <stop offset="100%" stopColor="#0a0f19" />
        </radialGradient>
      </defs>
      <circle cx="85" cy="85" r={r} fill="none" stroke="rgba(120,180,255,.12)" strokeWidth="6" />
      <circle cx="85" cy="85" r={r} fill="none" stroke="#f5c542" strokeWidth="6" strokeLinecap="round"
        strokeDasharray={`${c * progress} ${c}`} transform="rotate(-90 85 85)"
        style={{ filter: "drop-shadow(0 0 6px rgba(245,197,66,.6))", transition: "stroke-dasharray 1s" }} />
      <g style={{ transformOrigin: "85px 85px", animation: "spin 40s linear infinite" }}>
        <circle cx="85" cy="85" r="58" fill="none" stroke="rgba(34,211,238,.35)" strokeDasharray="2 7" />
      </g>
      <polygon points="85,32 131,58 131,112 85,138 39,112 39,58" fill="url(#core)" stroke="#22d3ee" strokeWidth="1.5"
        style={{ filter: "drop-shadow(0 0 10px rgba(34,211,238,.35))" }} />
      <text x="85" y="76" textAnchor="middle" fill="#6f7d96" fontSize="10" fontFamily="Orbitron" letterSpacing="3">LEVEL</text>
      <text x="85" y="108" textAnchor="middle" fill="#eef3fb" fontSize="34" fontFamily="Orbitron" fontWeight="700">{level}</text>
      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
    </svg>
  );
}

function RadarTip({ active, payload }: any) {
  if (!active || !payload?.length) return null;
  const s = payload[0].payload;
  return (
    <div className="tt">
      <div className="tt-title">{s.label} · <b className="mono">{s.score}/100</b></div>
      <div>{fmtFull(s.value, 2)} <span className="muted">{s.unit}</span></div>
      <div className="muted" style={{ marginTop: 4 }}>Target {fmtFull(s.target)} · {s.formula}</div>
      {s.n != null && <div className="muted">n = {s.n}</div>}
    </div>
  );
}

export default function HQ({ go }: any) {
  const { data, error } = useApi<any>("/api/character");
  if (!data) return <Loading error={error} />;
  const { xp, stats, identity: id, quests, badges } = data;
  const strong = stats.find((s: any) => s.key === id.strongest);
  const weak = stats.find((s: any) => s.key === id.weakest);
  const aud = id.species.audience;
  const stageIdx = SPECIES_TRACK.findIndex((s, i) => aud >= s.at && aud < (SPECIES_TRACK[i + 1]?.at ?? Infinity));

  return (
    <div className="grid" style={{ gap: 16 }}>
      {/* ---------- character card ---------- */}
      <div className="grid g3">
        <Panel className="span2" style={{ padding: 22 }}>
          <div style={{ display: "flex", gap: 24, alignItems: "center", flexWrap: "wrap" }}>
            <Sigil level={xp.level} progress={xp.progress} />
            <div style={{ flex: 1, minWidth: 260 }}>
              <div className="tile-label">Character</div>
              <div className="display" style={{ fontSize: 26, fontWeight: 700, margin: "4px 0" }}>{id.name}</div>
              <div style={{ fontSize: 18, color: "var(--accent)", fontFamily: "var(--font-display)", letterSpacing: ".08em" }}>
                {id.title}
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "12px 0" }}>
                <span className="chip" title={id.class.why ?? ""}>Class <b>{id.class.name}</b></span>
                {id.signature_move && <span className="chip" title={id.signature_move.why}>Signature move <b>{id.signature_move.name}</b></span>}
                <span className="chip" title={id.form.why}>Form <b>{id.form.name}</b></span>
                {id.affinity.map((a: any) => (
                  <span className="chip" key={a.country} title={`${a.posts} posts tagged here`}>◍ <b>{a.country}</b></span>
                ))}
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }} className="secondary">
                <span>XP <b className="mono" style={{ color: "var(--xp)" }}>{fmtFull(xp.xp)}</b></span>
                <span className="mono muted">{fmtFull(xp.next_level_xp - xp.xp)} XP to level {xp.level + 1}</span>
              </div>
              <Progress value={xp.progress} kind="xp" label="XP to next level" />
            </div>
          </div>
          <p style={{ margin: "18px 0 0", fontSize: 15, lineHeight: 1.6 }} className="secondary">{id.lore}</p>
          <div className="note">{id.basis}</div>
        </Panel>

        <Panel title="Evolution" sub={`${fmtFull(aud)} total audience (IG followers + YT subs)`}>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {SPECIES_TRACK.map((s, i) => {
              const done = i < stageIdx, cur = i === stageIdx;
              const next = SPECIES_TRACK[i + 1];
              const prog = cur && next ? (aud - s.at) / (next.at - s.at) : done ? 1 : 0;
              return (
                <div key={s.name} style={{ opacity: i > stageIdx ? 0.45 : 1 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                    <span style={{ fontFamily: "var(--font-display)", letterSpacing: ".08em", color: cur ? "var(--accent)" : undefined }}>
                      {done ? "✓ " : cur ? "▶ " : "○ "}{s.name}
                    </span>
                    <span className="mono muted">{fmt(s.at)}+</span>
                  </div>
                  {cur && next && <><Progress value={prog} thin /><div className="muted" style={{ fontSize: 11, marginTop: 3 }}>
                    {fmtFull(next.at - aud)} more to evolve into {next.name}</div></>}
                </div>
              );
            })}
          </div>
          <div className="note">{id.species.description}</div>
        </Panel>
      </div>

      {/* ---------- hex + stat list ---------- */}
      <div className="grid g2">
        <Panel title="Attribute hex" sub="Each axis is scored 0–100 against a target. Hover for the formula.">
          <div style={{ height: 340 }}>
            <ResponsiveContainer>
              <RadarChart data={stats} outerRadius={window.innerWidth < 720 ? "52%" : "72%"}>
                <PolarGrid gridType="polygon" stroke="rgba(120,180,255,.16)" />
                <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                <PolarAngleAxis dataKey="label"
                  tick={({ x, y, payload, textAnchor }: any) => {
                    const s = stats.find((t: any) => t.label === payload.value);
                    return (
                      <g>
                        <text x={x} y={y} textAnchor={textAnchor} fill="#a9b6cc" fontSize={window.innerWidth < 720 ? 9 : 11} fontFamily="Orbitron" letterSpacing="1">{payload.value.toUpperCase()}</text>
                        <text x={x} y={y + 15} textAnchor={textAnchor} fill="#eef3fb" fontSize="13" fontFamily="JetBrains Mono">{s?.score}</text>
                      </g>
                    );
                  }} />
                <Radar dataKey="score" stroke="#3987e5" strokeWidth={2} fill="#3987e5" fillOpacity={0.28}
                  dot={{ r: 4, fill: "#3987e5", stroke: "#0f1420", strokeWidth: 2 }} isAnimationActive animationDuration={900} />
                <Tooltip content={<RadarTip />} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel title="Attributes" sub="Buff = strongest axis · Debuff = weakest axis">
          <div style={{ display: "grid", gap: 12 }}>
            {stats.map((s: any) => (
              <div key={s.key} title={`${s.formula}${s.n != null ? ` · n=${s.n}` : ""}`}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 13 }}>
                  <span>
                    <b style={{ fontFamily: "var(--font-display)", letterSpacing: ".08em", fontSize: 12 }}>{s.label.toUpperCase()}</b>
                    {s.key === id.strongest && <span className="tag" style={{ color: "var(--good)", borderColor: "rgba(12,163,12,.5)" }}>▲ buff</span>}
                    {s.key === id.weakest && <span className="tag" style={{ color: "var(--serious)", borderColor: "rgba(236,131,90,.5)" }}>▼ debuff</span>}
                  </span>
                  <span className="mono">{s.score}<span className="muted">/100</span></span>
                </div>
                <Progress value={s.score / 100} thin label={s.label} />
                <div className="muted" style={{ fontSize: 11, marginTop: 3 }}>{fmtFull(s.value, 2)} {s.unit} · target {fmtFull(s.target)}</div>
              </div>
            ))}
          </div>
          <div className="callout weak" style={{ marginTop: 14 }}>
            <b>Debuff: {weak.label}.</b> {fmtFull(weak.value, 2)} {weak.unit} vs target {fmtFull(weak.target)}.{" "}
            {weak.key === "bridge" && "Reels reach hundreds of thousands, but almost none of that crosses to YouTube."}{" "}
            <a href="#bridge" onClick={(e) => { e.preventDefault(); go(weak.key === "bridge" ? "bridge" : "stats"); }}>Inspect →</a>
          </div>
          {strong && <div className="note">Buff: {strong.label} ({fmtFull(strong.value, 2)} {strong.unit}).</div>}
        </Panel>
      </div>

      {/* ---------- quests ---------- */}
      <div className="grid g2">
        <Panel title="Main quests" sub="ETA = straight line at the last-90-day pace" right={<button className="setup-link inline" onClick={() => go("settings/goals")}>Edit goals →</button>}>
          <div style={{ display: "grid", gap: 16 }}>
            {quests.main.map((q: any) => (
              <div key={q.key}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                  <b>{q.title}{q.done && <span className="tag" style={{ color: "var(--success)", marginLeft: 8 }}>complete · set the next one</span>}</b>
                  <span className="mono">{fmtFull(q.current, 1)}<span className="muted"> / {fmtFull(q.target)}</span></span>
                </div>
                <Progress value={q.progress} label={q.title} />
                <div className="muted" style={{ fontSize: 12, marginTop: 4, display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                  <span>{(q.progress * 100).toFixed(1)}% · {q.baseline_date ? `from ${fmtFull(q.baseline)} on ${fmtDate(q.baseline_date)}` : "toward this milestone"}</span>
                  <span>{q.eta ? <>ETA <b className="secondary">{fmtDate(q.eta)}</b>{new Date(q.eta).getFullYear() > 2035 && " (pace far too slow)"}</> : q.note}</span>
                </div>
                <div className="muted" style={{ fontSize: 11 }}>Reward: {q.reward}</div>
              </div>
            ))}
          </div>
        </Panel>
        <Panel title="Side quests" sub="Rolling windows; auto-checked from your data">
          <div style={{ display: "grid", gap: 10 }}>
            {quests.side.map((q: any) => (
              <div key={q.title} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                <span aria-label={q.done ? "done" : "open"} style={{
                  width: 20, height: 20, flex: "none", borderRadius: 5, display: "grid", placeItems: "center", fontSize: 12,
                  border: `1px solid ${q.done ? "var(--good)" : "var(--line-strong)"}`, color: q.done ? "var(--good)" : "var(--text-muted)",
                  background: q.done ? "rgba(12,163,12,.12)" : "transparent",
                }}>{q.done ? "✓" : ""}</span>
                <div>
                  <div style={{ textDecoration: q.done ? "none" : undefined }}>{q.title} {q.done ? <span className="tag" style={{ color: "var(--good)" }}>complete</span> : <span className="tag">open</span>}</div>
                  <div className="muted" style={{ fontSize: 12 }}>{q.detail}</div>
                </div>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      {/* ---------- badges + xp ---------- */}
      <div className="grid g3">
        <Panel title="Achievements" sub={`${badges.filter((b: any) => b.unlocked).length} of ${badges.length} unlocked`} className="span2">
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: 10 }}>
            {badges.map((b: any) => (
              <div key={b.key} title={b.description} style={{
                border: `1px solid ${b.unlocked ? "rgba(245,197,66,.45)" : "var(--line)"}`, borderRadius: 10, padding: 12,
                background: b.unlocked ? "linear-gradient(160deg, rgba(245,197,66,.10), transparent)" : "transparent",
                opacity: b.unlocked ? 1 : 0.6,
              }}>
                <div style={{ fontSize: 22, filter: b.unlocked ? "drop-shadow(0 0 6px rgba(245,197,66,.6))" : "grayscale(1)" }} aria-hidden>
                  {b.unlocked ? "🏅" : "🔒"}
                </div>
                <div style={{ fontFamily: "var(--font-display)", fontSize: 12, letterSpacing: ".06em", margin: "6px 0 2px" }}>{b.name}</div>
                <div className="muted" style={{ fontSize: 11, minHeight: 30 }}>{b.description}</div>
                {!b.unlocked && <><Progress value={b.progress} thin label={b.name} />
                  <div className="mono muted" style={{ fontSize: 10, marginTop: 3 }}>{fmt(b.current)} / {fmt(b.goal)}</div></>}
              </div>
            ))}
          </div>
        </Panel>
        <Panel title="How XP is earned" sub={xp.formula}>
          <div style={{ display: "grid", gap: 10 }}>
            {xp.breakdown.map((b: any) => (
              <div key={b.source}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                  <span className="secondary">{XP_SOURCE[b.source] ?? label(b.source)}</span>
                  <span className="mono">{fmtFull(b.xp)}</span>
                </div>
                <Progress value={b.xp / xp.xp} kind="xp" thin label={b.source} />
              </div>
            ))}
          </div>
          <div className="note">Weights live in backend/app/game.py. XP rewards outcomes (audience, views, watch time), not effort.</div>
        </Panel>
      </div>
    </div>
  );
}
