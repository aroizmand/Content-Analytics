import { useMemo, useState } from "react";
import { ComposableMap, Geographies, Geography, ZoomableGroup } from "react-simple-maps";
import countries from "i18n-iso-countries";
import en from "i18n-iso-countries/langs/en.json";
import world from "world-atlas/countries-110m.json";
import { useApi } from "../api";
import { Loading, Panel, fmt, fmtFull } from "../components/ui";

countries.registerLocale(en as any);
const ALIASES: Record<string, string> = { "South Korea": "KR", "North Korea": "KP", "Russia": "RU", "Taiwan": "TW", "Vietnam": "VN", "USA": "US", "UK": "GB" };
const toA2 = (name: string) => ALIASES[name] ?? countries.getAlpha2Code(name, "en") ?? null;

const LAYERS = [
  { key: "ig_followers_country", label: "IG followers", unit: "followers", color: "#3987e5", note: "Instagram followers by country (last 30 days snapshot)." },
  { key: "ig_engaged_country", label: "IG engaged", unit: "accounts", color: "#3987e5", note: "Accounts that engaged with your posts this month." },
  { key: "yt_views_country", label: "YT views", unit: "views", color: "#d95926", note: "YouTube views by country, last 90 days." },
  { key: "filmed", label: "Where you film", unit: "posts", color: "#199e70", note: "Posts by filming country, from Claude's location tags." },
];

export default function World() {
  const { data, error } = useApi<any>("/api/geo");
  const [layer, setLayer] = useState("ig_followers_country");
  const [hover, setHover] = useState<{ name: string; v: number | null; x: number; y: number } | null>(null);
  const [zoom, setZoom] = useState(1);
  const L = LAYERS.find((l) => l.key === layer)!;

  const values = useMemo(() => {
    const m: Record<string, number> = {};
    if (!data) return m;
    if (layer === "filmed") {
      for (const r of data.content_locations) {
        const a2 = toA2(r.location.split(" / ")[0]);
        if (a2) m[a2] = (m[a2] ?? 0) + r.posts;
      }
    } else for (const r of data[layer]) m[r.value] = r.amount;
    return m;
  }, [data, layer]);

  const byNumeric = useMemo(() => {
    const m: Record<string, number> = {};
    for (const [a2, v] of Object.entries(values)) {
      const num = countries.alpha2ToNumeric(a2);
      if (num) m[num] = v;
    }
    return m;
  }, [values]);

  if (!data) return <Loading error={error} />;
  const max = Math.max(...Object.values(values), 1);
  const shade = (v?: number) => (v ? 0.18 + 0.82 * (Math.log(v + 1) / Math.log(max + 1)) : 0);
  const top = Object.entries(values).sort((a, b) => b[1] - a[1]).slice(0, 12);
  const total = Object.values(values).reduce((a, b) => a + b, 0);
  const name = (a2: string) => countries.getName(a2, "en", { select: "alias" }) ?? a2;

  // where you film vs where they watch
  const filmed: Record<string, number> = {};
  for (const r of data.content_locations) { const a = toA2(r.location.split(" / ")[0]); if (a) filmed[a] = (filmed[a] ?? 0) + r.posts; }
  const igTop = data.ig_followers_country.slice(0, 5).map((r: any) => r.value);
  const filmTop = Object.entries(filmed).sort((a, b) => b[1] - a[1]).slice(0, 5).map(([k]) => k);

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="controls" style={{ marginBottom: 0 }}>
        <div className="seg">{LAYERS.map((l) => <button key={l.key} className={layer === l.key ? "on" : ""} onClick={() => setLayer(l.key)}>{l.label}</button>)}</div>
        <div className="seg"><button onClick={() => setZoom((z) => Math.min(z * 1.6, 8))} aria-label="Zoom in">＋</button><button onClick={() => setZoom((z) => Math.max(z / 1.6, 1))} aria-label="Zoom out">－</button><button onClick={() => setZoom(1)}>Reset</button></div>
        <span className="muted" style={{ fontSize: 12 }}>{L.note} Drag to pan.</span>
      </div>
      <div className="grid g3">
        <Panel className="span2" style={{ padding: 8, position: "relative" }}>
          <div style={{ position: "relative" }} onMouseLeave={() => setHover(null)}>
            <ComposableMap projection="geoEqualEarth" projectionConfig={{ scale: 165 }} width={900} height={460} style={{ width: "100%", height: "auto" }}>
              <ZoomableGroup zoom={zoom} onMoveEnd={(p: any) => setZoom(p.zoom)} center={[10, 15]}>
                <Geographies geography={world as any}>
                  {({ geographies }: any) => geographies.map((geo: any) => {
                    const v = byNumeric[geo.id];
                    return (
                      <Geography key={geo.rsmKey} geography={geo}
                        onMouseMove={(e: any) => {
                          const r = (e.currentTarget.ownerSVGElement.parentElement as HTMLElement).getBoundingClientRect();
                          setHover({ name: geo.properties.name, v: v ?? null, x: e.clientX - r.left, y: e.clientY - r.top });
                        }}
                        style={{
                          default: { fill: v ? L.color : "#1b2438", fillOpacity: v ? shade(v) : 1, stroke: "#070a10", strokeWidth: 0.5, outline: "none" },
                          hover: { fill: v ? L.color : "#26324d", fillOpacity: 1, stroke: "#22d3ee", strokeWidth: 0.9, outline: "none" },
                          pressed: { outline: "none" },
                        }} />
                    );
                  })}
                </Geographies>
              </ZoomableGroup>
            </ComposableMap>
            {hover && (
              <div className="tt" style={{ position: "absolute", left: hover.x + 14, top: hover.y + 10, pointerEvents: "none" }}>
                <div className="tt-title">{hover.name}</div>
                <b className="mono">{hover.v != null ? `${fmtFull(hover.v)} ${L.unit}` : "no data"}</b>
                {hover.v != null && total > 0 && <span className="muted"> · {((100 * hover.v) / total).toFixed(1)}%</span>}
              </div>
            )}
            <div style={{ position: "absolute", left: 12, bottom: 10, display: "flex", alignItems: "center", gap: 8, fontSize: 11 }} className="muted">
              <span>fewer</span>
              <div style={{ width: 120, height: 8, borderRadius: 4, background: `linear-gradient(90deg, ${L.color}2e, ${L.color})` }} />
              <span>more {L.unit} (log scale)</span>
            </div>
          </div>
        </Panel>
        <Panel title={`Top · ${L.label}`} sub={`${fmtFull(total)} ${L.unit} across ${Object.keys(values).length} countries`}>
          <div style={{ display: "grid", gap: 7 }}>
            {top.map(([a2, v], i) => (
              <div key={a2}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                  <span><span className="mono muted">{String(i + 1).padStart(2, "0")}</span> {name(a2)}</span>
                  <span className="mono">{fmt(v)} <span className="muted">{((100 * v) / total).toFixed(0)}%</span></span>
                </div>
                <div className="bar thin"><span style={{ width: `${(100 * v) / top[0][1]}%`, background: L.color, boxShadow: "none" }} /></div>
              </div>
            ))}
          </div>
        </Panel>
      </div>
      <div className="grid g3">
        <Panel title="Film here vs watched from" sub="Top 5 filming countries vs top 5 follower countries">
          <table className="data"><thead><tr><th>#</th><th>You film in</th><th>Followers live in</th></tr></thead>
            <tbody>{[0, 1, 2, 3, 4].map((i) => (
              <tr key={i}><td className="mono muted">{i + 1}</td><td>{filmTop[i] ? name(filmTop[i]) : "—"}</td><td>{igTop[i] ? name(igTop[i]) : "—"}</td></tr>
            ))}</tbody></table>
          <div className="note">
            {filmTop.filter((c) => igTop.includes(c)).length
              ? `Overlap: ${filmTop.filter((c) => igTop.includes(c)).map(name).join(", ")} appear in both lists.`
              : "No overlap: the places you film are not where your followers live."}
          </div>
        </Panel>
        <Panel title="Top follower cities · Instagram">
          <div style={{ display: "grid", gap: 6 }}>
            {data.ig_followers_city.slice(0, 10).map((r: any) => (
              <div key={r.value} style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                <span className="secondary">{r.value}</span><span className="mono">{fmtFull(r.amount)}</span>
              </div>
            ))}
          </div>
        </Panel>
        <Panel title="Filming log" sub="Places tagged in your posts">
          <div style={{ display: "grid", gap: 6, maxHeight: 260, overflowY: "auto" }}>
            {data.content_locations.slice(0, 30).map((r: any) => (
              <div key={r.location} style={{ display: "flex", justifyContent: "space-between", fontSize: 12, gap: 8 }}>
                <span className="secondary">◍ {r.location}</span>
                <span className="mono">{r.posts} <span className="muted">· {fmt(r.views)} views</span></span>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
