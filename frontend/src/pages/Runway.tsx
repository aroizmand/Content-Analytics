import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { ChartTip, Loading, Panel, axisProps, fmt, fmtFull, gridProps } from "../components/ui";

const YT = "#d95926";
const monthLabel = (m: string) => new Date(m + "-01T00:00:00").toLocaleDateString(undefined, { month: "short", year: "2-digit" });

type P = { films_per_year: number; views_x: number; retention_x: number; decay: number };

function Slider({ label, value, min, max, step, fmtv, onChange, hint }: any) {
  return (
    <label style={{ display: "grid", gap: 4, fontSize: 13 }}>
      <span style={{ display: "flex", justifyContent: "space-between" }}>
        <span className="secondary">{label}</span><b className="mono">{fmtv(value)}</b>
      </span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} style={{ width: "100%" }} />
      {hint && <span className="muted" style={{ fontSize: 11 }}>{hint}</span>}
    </label>
  );
}

export default function Runway() {
  const base = useApi<any>("/api/runway");
  const [p, setP] = useState<P | null>(null);
  const [q, setQ] = useState<string | null>(null);
  useEffect(() => { if (base.data && !p) setP(pick(base.data.defaults)); }, [base.data]);
  useEffect(() => {  // debounce slider changes into one request
    if (!p) return;
    const t = setTimeout(() => setQ(`/api/runway?films_per_year=${p.films_per_year}&views_x=${p.views_x}&retention_x=${p.retention_x}&decay=${p.decay}`), 250);
    return () => clearTimeout(t);
  }, [p]);
  const r = useApi<any>(q);
  const d = r.data ?? base.data;
  if (!d || !p) return <Loading error={base.error} />;
  const def = d.defaults;
  const set = (k: keyof P) => (v: number) => setP({ ...p, [k]: v });

  const chart = [
    { label: "Now", proj: d.trailing_now },
    ...d.months.map((m: string, i: number) => ({ label: monthLabel(m), proj: d.projection[i] })),
  ];
  const last = d.projection[d.projection.length - 1];
  const pct = (100 * last) / d.target;

  return (
    <div className="grid" style={{ gap: 16 }}>
      <Panel>
        <div style={{ fontSize: 17, lineHeight: 1.55 }}>
          {d.month_hit
            ? <>At these settings you reach <b>{fmtFull(d.target)} hours</b> in <b>{monthLabel(d.hit_month_label)}</b>.</>
            : <>At these settings you'd have about <b>{fmtFull(last)} hours</b> in 3 years: <b>{pct.toFixed(0)}%</b> of the {fmtFull(d.target)}-hour target.</>}
          {" "}Each long-form video earns about <b>{fmtFull(d.per_film_12mo)} hours</b> in its first 12 months.
        </div>
        <div className="secondary" style={{ marginTop: 8, fontSize: 14 }}>
          To reach {fmtFull(d.target)} within 3 years at today's views per video you'd need <b>{d.films_needed_3y ? `~${d.films_needed_3y} long-form videos a year` : "more than 100 long-form videos a year"}</b>.
          Or, per video: <b>{d.views_x_needed[6]}× today's views</b> at 6 videos a year, <b>{d.views_x_needed[12]}×</b> at 12, <b>{d.views_x_needed[24]}×</b> at 24.
        </div>
        <div className="muted" style={{ marginTop: 8, fontSize: 12 }}>
          The {fmtFull(d.target)}-hour target comes from your YouTube watch-hours goal. <a href="#settings/goals">Change it in Settings → Goals</a>.
        </div>
      </Panel>

      <div className="grid g3">
        <Panel title="Levers" sub="Drag to test a plan. Defaults come from your long-form videos.">
          <div style={{ display: "grid", gap: 16 }}>
            <Slider label="Long-form videos per year" value={p.films_per_year} min={1} max={52} step={1} fmtv={(v: number) => v} onChange={set("films_per_year")}
              hint={`Last 12 months: ${def.films_per_year}`} />
            <Slider label="Views per video" value={p.views_x} min={0.5} max={15} step={0.5} fmtv={(v: number) => `${v}×`} onChange={set("views_x")}
              hint="× your long-form videos so far (bigger audience, better packaging, IG bridge)" />
            <Slider label="Average view duration" value={p.retention_x} min={0.5} max={2.5} step={0.05} fmtv={(v: number) => `${v.toFixed(2)}×`} onChange={set("retention_x")}
              hint="× today's (hours = views × time watched, so this scales hours 1:1)" />
            <Slider label="Monthly decay after month 1" value={p.decay} min={0.5} max={0.98} step={0.01} fmtv={(v: number) => v.toFixed(2)} onChange={set("decay")}
              hint="Assumption: share of last month's hours a video still earns. Higher = longer tail." />
            <button className="btn" onClick={() => setP(pick(def))}>Reset to data</button>
          </div>
        </Panel>
        <Panel title="Trailing 12-month long-form hours" sub="Now + 36-month projection at the settings on the left" className="span2">
          <div style={{ height: 320 }}>
            <ResponsiveContainer>
              <LineChart data={chart} margin={{ top: 16, right: 28, left: 0, bottom: 0 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="label" {...axisProps} interval={5} />
                <YAxis {...axisProps} width={56} tickFormatter={(v) => fmt(v)} domain={[0, (max: number) => Math.max(max, d.target) * 1.05]} />
                <ReferenceLine y={d.target} stroke="#9a9aa0" strokeDasharray="5 4"
                  label={{ value: `${fmtFull(d.target)} h target`, fill: "#a8a8ad", fontSize: 11, position: "insideTopRight" }} />
                <Tooltip cursor={{ stroke: "#555" }} content={<ChartTip rows={(pl: any) => [["Trailing 12-mo hours", fmtFull(pl[0].value), YT]]} />} />
                <Line isAnimationActive={false} dataKey="proj" stroke={YT} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: "#000", strokeWidth: 2 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="note">Now: {fmtFull(d.trailing_now, 1)} h (YouTube's split, includes unlisted/private). Hours older than 12 months drop out of the window.</div>
        </Panel>
      </div>

      <Panel title="Scenarios" sub="Steady-state hours per year = long-form videos per year × hours per video in its first 12 months. Views per video fixed at the slider value.">
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>Long-form videos per year</th><th className="num">Avg view as today</th><th className="num">+25% avg view</th><th className="num">+50% avg view</th></tr></thead>
            <tbody>
              {d.scenarios.map((s: any) => (
                <tr key={s.films_per_year}>
                  <td>{s.films_per_year}{s.films_per_year === 2 ? " (≈ your pace)" : ""}</td>
                  {["now", "plus25", "plus50"].map((k) => (
                    <td key={k} className="num">{fmtFull(s[k].steady_hours)} h/yr
                      <div style={{ fontSize: 11, color: s[k].month_hit ? "var(--good)" : "var(--text-muted)" }}>
                        {s[k].month_hit ? `${fmtFull(d.target)} by ${monthLabel(d.months[s[k].month_hit - 1])}` : "not within 3 years"}</div></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="grid g2">
        <Panel title="Your long-form videos (measured)">
          <table className="data">
            <thead><tr><th>Video</th><th className="num">Age</th><th className="num">Views</th><th className="num">Hours, first 30 days</th><th className="num">Recent h/day</th><th className="num">Total h</th></tr></thead>
            <tbody>
              {d.films.map((f: any) => (
                <tr key={f.post_id}>
                  <td>{f.title}</td><td className="num">{f.age_days}d</td><td className="num">{fmtFull(f.views_total)}</td>
                  <td className="num">{fmtFull(f.hours_first30, 1)}{f.age_days < 30 ? "*" : ""}</td>
                  <td className="num">{f.tail_hours_per_day != null ? fmtFull(f.tail_hours_per_day, 2) : "—"}</td>
                  <td className="num">{fmtFull(f.hours_total, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="note">* still inside its first 30 days. Recent h/day = average of the last 14 days (videos 21+ days old).</div>
        </Panel>
        <Panel title="What's measured vs assumed">
          <ul className="secondary" style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6, fontSize: 13 }}>
            <li><b>Measured:</b> each long-form video's daily views and watch time (YouTube Analytics), your trailing 12-month hours.</li>
            <li><b>From {def.n_mature} long-form video{def.n_mature === 1 ? "" : "s"}:</b> a new one earns {fmtFull(def.hours_first30, 1)} h in month 1, then {fmtFull(def.tail_hours_per_day, 2)} h/day. With so few films this is a starting point, not a forecast.</li>
            <li><b>Assumed:</b> the tail shrinks by the decay factor each month; videos are spread evenly over the year; views and watch time scale hours linearly.</li>
            <li><b>Not modelled:</b> a video taking off in search or suggested videos months later, which is how most channels actually cross the threshold.</li>
          </ul>
        </Panel>
      </div>
    </div>
  );
}

function pick(d: any): P {
  return { films_per_year: d.films_per_year, views_x: d.views_x, retention_x: d.retention_x, decay: d.decay };
}
