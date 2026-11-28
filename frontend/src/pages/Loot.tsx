import { useMemo, useState } from "react";
import { useApi } from "../api";
import { Loading, PILLAR_LABEL, PLATFORM_LABEL, RARITY_LABEL, fmt, fmtDate, label } from "../components/ui";

const RARITY_ORDER = ["legendary", "epic", "rare", "common", "unknown"];
const RCOLOR: Record<string, string> = {
  legendary: "var(--r-legendary)", epic: "var(--r-epic)", rare: "var(--r-rare)", common: "var(--r-common)", unknown: "var(--r-relic)",
};
const FORMAT_LABEL: Record<string, string> = { reel: "Reel", post: "Post", carousel: "Carousel", short: "Short", long: "Long-form" };

export function Thumb({ p, h = 150 }: { p: any; h?: number }) {
  const [broken, setBroken] = useState(false);
  const src = p.platform === "youtube" ? `https://i.ytimg.com/vi/${p.post_id}/hqdefault.jpg` : p.thumbnail_url;
  return (
    <div style={{ height: h, borderRadius: 8, overflow: "hidden", position: "relative",
      background: `linear-gradient(135deg, ${p.platform === "youtube" ? "rgba(217,89,38,.25)" : "rgba(57,135,229,.25)"}, #0b111c)` }}>
      {src && !broken
        ? <img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)}
            style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }} />
        : <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: "var(--text-muted)", fontSize: 28 }} aria-hidden>
            {p.platform === "youtube" ? "▶" : "◆"}</div>}
    </div>
  );
}

export default function Loot({ openPost }: any) {
  const { data, error } = useApi<any[]>("/api/posts");
  const [platform, setPlatform] = useState("all");
  const [format, setFormat] = useState("all");
  const [rarity, setRarity] = useState("all");
  const [pillar, setPillar] = useState("all");
  const [sort, setSort] = useState("views");
  const [q, setQ] = useState("");

  const items = useMemo(() => {
    if (!data) return [];
    let xs = data.filter((p) => (platform === "all" || p.platform === platform) && (format === "all" || p.post_type === format)
      && (rarity === "all" || p.rarity === rarity) && (pillar === "all" || p.pillar === pillar)
      && (!q || `${p.title} ${p.caption} ${p.topic} ${p.location}`.toLowerCase().includes(q.toLowerCase())));
    const key: Record<string, (p: any) => number> = {
      views: (p) => p.views ?? -1, newest: (p) => +new Date(p.published ?? 0), saves: (p) => p.saves ?? -1,
      rarity: (p) => -RARITY_ORDER.indexOf(p.rarity) * 1e9 + (p.views ?? 0),
    };
    return [...xs].sort((a, b) => key[sort](b) - key[sort](a));
  }, [data, platform, format, rarity, pillar, sort, q]);

  if (!data) return <Loading error={error} />;
  const counts = Object.fromEntries(RARITY_ORDER.map((r) => [r, data.filter((p) => p.rarity === r).length]));

  return (
    <div>
      <div className="panel fade-in" style={{ marginBottom: 16 }}>
        <div className="panel-head">
          <div>
            <h2 className="panel-title">Loot vault · {data.length} items</h2>
            <div className="panel-sub">Rarity = views rank within the same platform + format: top 5% Legendary, next 15% Epic, next 30% Rare. Relics are 2022–23 posts Meta returns no stats for.</div>
          </div>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          {RARITY_ORDER.map((r) => (
            <button key={r} className="chip" onClick={() => setRarity(rarity === r ? "all" : r)}
              style={{ cursor: "pointer", background: rarity === r ? "var(--accent-soft)" : "transparent", borderColor: RCOLOR[r] }}>
              <span className="dot" style={{ background: RCOLOR[r], marginRight: 6 }} />{RARITY_LABEL[r]} <b>{counts[r]}</b>
            </button>
          ))}
        </div>
      </div>

      <div className="controls">
        <div className="seg">{["all", "instagram", "youtube"].map((p) => <button key={p} className={platform === p ? "on" : ""} onClick={() => setPlatform(p)}>{p === "all" ? "All" : PLATFORM_LABEL[p]}</button>)}</div>
        <select value={format} onChange={(e) => setFormat(e.target.value)} aria-label="Format">
          <option value="all">All formats</option>{Object.entries(FORMAT_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={pillar} onChange={(e) => setPillar(e.target.value)} aria-label="Pillar">
          <option value="all">All pillars</option>{Object.entries(PILLAR_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
          <option value="views">Sort: views</option><option value="rarity">Sort: rarity</option>
          <option value="newest">Sort: newest</option><option value="saves">Sort: saves</option>
        </select>
        <input type="text" placeholder="Search caption, topic, place…" value={q} onChange={(e) => setQ(e.target.value)} style={{ minWidth: 220 }} />
        <span className="muted" style={{ fontSize: 12 }}>{items.length} shown</span>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(210px, 1fr))", gap: 14 }}>
        {items.map((p) => (
          <button key={p.platform + p.post_id} onClick={() => openPost(p.platform, p.post_id)} className="fade-in"
            style={{
              textAlign: "left", cursor: "pointer", padding: 10, borderRadius: 12, background: "var(--surface-1)",
              border: `1px solid ${RCOLOR[p.rarity]}`, position: "relative",
              boxShadow: p.rarity === "legendary" ? "0 0 22px rgba(245,165,36,.25)" : p.rarity === "epic" ? "0 0 16px rgba(144,133,233,.18)" : "none",
              transition: "transform .15s",
            }}
            onMouseEnter={(e) => (e.currentTarget.style.transform = "translateY(-3px)")}
            onMouseLeave={(e) => (e.currentTarget.style.transform = "none")}>
            <Thumb p={p} />
            <div style={{ position: "absolute", top: 16, left: 16, display: "flex", gap: 6 }}>
              <span className="tag" style={{ background: "rgba(7,10,16,.85)", borderColor: RCOLOR[p.rarity], color: "var(--text-primary)", margin: 0 }}>
                {RARITY_LABEL[p.rarity]}
              </span>
            </div>
            <div style={{ position: "absolute", top: 16, right: 16 }}>
              <span className="tag" style={{ background: "rgba(7,10,16,.85)", margin: 0 }}>
                <span className="dot" style={{ background: p.platform === "youtube" ? "var(--series-2)" : "var(--series-1)", marginRight: 5 }} />
                {FORMAT_LABEL[p.post_type] ?? p.post_type}
              </span>
            </div>
            <div style={{ marginTop: 8, fontSize: 13, lineHeight: 1.35, height: 36, overflow: "hidden" }}>
              {(p.title || p.caption || "").split("\n")[0]}
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 8 }}>
              <span className="mono" style={{ fontSize: 18, fontWeight: 600 }}>{p.views != null ? fmt(p.views) : fmt(p.likes)}</span>
              <span className="muted" style={{ fontSize: 11 }}>{p.views != null ? "views" : "likes"} · {fmtDate(p.published)}</span>
            </div>
            <div style={{ marginTop: 4 }}>{p.pillar && <span className="tag">{label(p.pillar)}</span>}{p.location && <span className="tag">◍ {p.location.split(" / ")[0]}</span>}</div>
          </button>
        ))}
      </div>
      {!items.length && <div className="empty">No loot matches these filters.</div>}
    </div>
  );
}
