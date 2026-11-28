import { useState } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api";
import { ChartTip, Delta, Loading, Panel, Tile, axisProps, fmt, fmtFull, gridProps, shortDate } from "../components/ui";

const SERIES = [
  { key: "ig_views", title: "Instagram views / day", color: "#3987e5", p: "Instagram" },
  { key: "ig_reach", title: "Instagram reach / day", color: "#3987e5", p: "Instagram" },
  { key: "ig_follows", title: "Instagram new follows / day", color: "#3987e5", p: "Instagram" },
  { key: "yt_views", title: "YouTube views / day", color: "#d95926", p: "YouTube" },
  { key: "yt_long_watch_minutes", title: "YouTube long-form watch minutes / day", color: "#d95926", p: "YouTube" },
  { key: "yt_subs_gained", title: "YouTube subscribers gained / day", color: "#d95926", p: "YouTube" },
];

function Spark({ data, k, color, title }: any) {
  const pts = data.filter((d: any) => d[k] != null);
  const total = pts.reduce((a: number, d: any) => a + d[k], 0);
  const id = `g-${k}`;
  return (
    <Panel title={title} sub={pts.length ? `${fmtFull(total)} total · ${pts.length} days with data` : "no data in range"}>
      <div style={{ height: 150 }}>
        <ResponsiveContainer>
          <AreaChart data={pts} margin={{ top: 6, right: 6, left: -12, bottom: 0 }}>
            <defs>
              <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={color} stopOpacity={0.35} />
                <stop offset="100%" stopColor={color} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid {...gridProps} />
            <XAxis dataKey="date" {...axisProps} tickFormatter={shortDate} minTickGap={40} />
            <YAxis {...axisProps} tickFormatter={(v) => fmt(v)} width={56} />
            <Tooltip content={<ChartTip labelFmt={shortDate} rows={(p: any) => [[title.split(" /")[0], fmtFull(p[0].value), color]]} />}
              cursor={{ stroke: "rgba(34,211,238,.4)", strokeWidth: 1 }} />
            <Area type="monotone" dataKey={k} stroke={color} strokeWidth={2} fill={`url(#${id})`} dot={false}
              activeDot={{ r: 5, stroke: "#0f1420", strokeWidth: 2 }} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

function HBars({ rows, color, valueFmt = (v: number) => fmtFull(v) }: any) {
  const max = Math.max(...rows.map((r: any) => r.amount), 1);
  return (
    <div style={{ display: "grid", gap: 7 }}>
      {rows.map((r: any) => (
        <div key={r.value} title={`${r.value}: ${valueFmt(r.amount)}`}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
            <span className="secondary">{r.label ?? r.value}</span><span className="mono">{valueFmt(r.amount)}</span>
          </div>
          <div className="bar thin"><span style={{ width: `${(100 * r.amount) / max}%`, background: color, boxShadow: "none" }} /></div>
        </div>
      ))}
    </div>
  );
}

export default function Stats() {
  const [days, setDays] = useState(90);
  const ov = useApi<any>("/api/overview");
  const ts = useApi<any[]>(`/api/timeseries?days=${days}`);
  const aud = useApi<any>("/api/audience");
  const al = useApi<any>("/api/alerts");
  const fc = al.data?.follow_check;
  if (!ov.data) return <Loading error={ov.error} />;
  const { instagram: ig, youtube: yt, last_28d: w, prev_28d: pw } = ov.data;
  const goals = ov.data.goals ?? [];

  const ytAge: Record<string, number> = {};
  for (const r of aud.data?.yt_age_gender ?? []) {
    const age = r.value.split("|")[0].replace("age", "");
    ytAge[age] = (ytAge[age] ?? 0) + r.amount;
  }

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="grid g4">
        <Tile label="Instagram followers" color="var(--series-1)" value={fmtFull(ig?.followers)}
          foot="Current account total" />
        <Tile label="YouTube subscribers" color="var(--series-2)" value={fmtFull(yt?.followers)}
          foot={<>+{fmtFull(w?.yt_subs_gained)} / −{fmtFull(w?.yt_subs_lost)} in 28d <Delta cur={w?.yt_subs_gained} prev={pw?.yt_subs_gained} /></>} />
        <Tile label="Long-form watch hours · 28d" color="var(--series-2)" value={fmtFull(w?.yt_long_hours, 1)}
          foot={<Delta cur={w?.yt_long_hours} prev={pw?.yt_long_hours} />} />
        <Tile label="Platform ratio · 28d" value={<span style={{ fontSize: 20 }}>{fmt((w?.ig_views ?? 0) / Math.max(w?.yt_views ?? 1, 1), 1)}×</span>}
          foot="Instagram views per YouTube view, last 28 days" />
        <Tile label="Instagram views · 28d" color="var(--series-1)" value={fmt(w?.ig_views)} foot={<Delta cur={w?.ig_views} prev={pw?.ig_views} />} />
        <Tile label="Instagram reach · 28d" color="var(--series-1)" value={fmt(w?.ig_reach)} foot="daily reach, summed (accounts can repeat)" />
        <Tile label="YouTube views · 28d" color="var(--series-2)" value={fmt(w?.yt_views)} foot={<Delta cur={w?.yt_views} prev={pw?.yt_views} />} />
        <Tile label="Instagram follows · 28d" color="var(--series-1)" value={`+${fmtFull(w?.ig_follows)}`}
          title={fc?.message}
          foot={<>−{fmtFull(w?.ig_unfollows)} unfollows ·{" "}
            {fc?.status === "confirmed" ? <span style={{ color: "var(--good)" }}>✓ reading confirmed</span>
              : fc?.status === "collecting" ? <span className="muted">check: {fc.days}/7 days</span>
              : fc ? <span style={{ color: "var(--serious)" }}>⚠ reading doesn't match (hover)</span> : "unverified"}</>} />
      </div>

      <Panel title="Telemetry" sub="Small multiples: one measure per chart, so each keeps its own scale"
        right={<div className="seg">{[30, 90, 365].map((d) => <button key={d} className={days === d ? "on" : ""} onClick={() => setDays(d)}>{d}d</button>)}</div>}>
        {!ts.data ? <Loading error={ts.error} /> : (
          <div className="grid g3">
            {SERIES.map((s) => <Spark key={s.key} data={ts.data} k={s.key} color={s.color} title={s.title} />)}
          </div>
        )}
        <div className="note">YouTube's last 2–3 days are usually empty (its analytics lag). Instagram day totals can lag up to 48h.</div>
      </Panel>

      <div className="grid g3">
        <Panel title="Goals ledger" className="span2">
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Goal</th><th className="num">Baseline</th><th className="num">Now</th><th className="num">Target</th><th className="num">Pace / day</th><th>ETA</th></tr></thead>
              <tbody>
                {goals.map((g: any) => (
                  <tr key={g.key}>
                    <td>{g.name ?? g.key.replace(/_/g, " ")}<div className="muted" style={{ fontSize: 11 }}>{g.note}</div></td>
                    <td className="num">{fmtFull(g.baseline)}</td>
                    <td className="num">{fmtFull(g.current, 1)}</td>
                    <td className="num">{g.target ? fmtFull(g.target) : "—"}</td>
                    <td className="num">{g.pace_per_day != null ? fmtFull(g.pace_per_day, 2) : "—"}</td>
                    <td>{g.projected_date ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
        <Panel title="YouTube traffic · 90d" sub="Where YouTube views come from">
          {aud.data && <HBars color="var(--series-2)" rows={aud.data.yt_traffic.sort((a: any, b: any) => b.amount - a.amount).slice(0, 8)
            .map((r: any) => ({ ...r, label: r.value.replace(/_/g, " ").toLowerCase() }))} />}
        </Panel>
      </div>

      <div className="grid g3">
        <Panel title="Instagram followers · age">
          {aud.data && <HBars color="var(--series-1)" rows={[...aud.data.ig_age].sort((a: any, b: any) => a.value.localeCompare(b.value))} />}
        </Panel>
        <Panel title="Instagram followers · gender">
          {aud.data && <HBars color="var(--series-1)" rows={aud.data.ig_gender.map((r: any) => ({ ...r, label: { F: "Women", M: "Men", U: "Unknown" }[r.value as string] ?? r.value }))} />}
        </Panel>
        <Panel title="YouTube viewers · age" sub="% of views, last 90 days">
          {aud.data && <div style={{ height: 180 }}>
            <ResponsiveContainer>
              <BarChart data={Object.entries(ytAge).map(([age, v]) => ({ age, v }))} margin={{ left: -18, right: 4 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="age" {...axisProps} />
                <YAxis {...axisProps} unit="%" />
                <Tooltip cursor={{ fill: "rgba(34,211,238,.06)" }} content={<ChartTip rows={(p: any) => [["Share of views", `${p[0].value.toFixed(1)}%`, "#d95926"]]} />} />
                <Bar dataKey="v" fill="#d95926" radius={[4, 4, 0, 0]} maxBarSize={28} />
              </BarChart>
            </ResponsiveContainer>
          </div>}
        </Panel>
      </div>
    </div>
  );
}
