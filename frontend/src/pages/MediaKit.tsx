import { useEffect, useState } from "react";
import countries from "i18n-iso-countries";
import en from "i18n-iso-countries/langs/en.json";
import { invalidate, postJSON, useApi } from "../api";
import { Loading, fmt, fmtFull, label } from "../components/ui";

countries.registerLocale(en as any);
const cname = (a2: string) => countries.getName(a2, "en", { select: "alias" }) ?? a2;
const IG = "#3987e5";
const YT = "#d95926";
const pct = (v: number | null | undefined, d = 0) => (v == null ? "—" : `${(100 * v).toFixed(d)}%`);
const GENDER: Record<string, string> = { F: "Women", M: "Men", U: "Unspecified" };
const longDate = (d?: string | null) =>
  d ? new Date(d + "T00:00:00").toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" }) : "";
const shortDay = (d?: string | null) =>
  d ? new Date(d + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "";
const monthYear = (d?: string | null) =>
  d ? new Date(d + "T00:00:00").toLocaleDateString("en-US", { month: "short", year: "numeric" }) : "";
const mmss = (s?: number | null) => (s == null ? "—" : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`);

function Bars({ rows, color, name = (v: string) => v }: { rows: any[]; color: string; name?: (v: string) => string }) {
  const max = Math.max(...rows.map((r) => r.share), 0.0001);
  return (
    <div className="mk-bars">
      {rows.map((r) => (
        <div key={r.value} className="mk-bar">
          <span>{name(r.value)}</span>
          <span className="mk-track"><span style={{ width: `${(100 * r.share) / max}%`, background: color }} /></span>
          <b>{pct(r.share)}</b>
        </div>
      ))}
    </div>
  );
}

/** Click-to-edit text. Pencil and inputs never print. */
function Editable({ value, placeholder, onSave, multiline, className }: any) {
  const [v, setV] = useState(value);
  const [editing, setEditing] = useState(false);
  useEffect(() => setV(value), [value]);
  if (!editing) {
    return (
      <span className={`mk-editable ${className ?? ""}`} title="Click to edit" onClick={() => setEditing(true)}>
        {value || <span className="mk-placeholder">{placeholder}</span>}
        <span className="mk-edit no-print">✎</span>
      </span>
    );
  }
  const Tag: any = multiline ? "textarea" : "input";
  return (
    <span className="no-print" style={{ display: "flex", gap: 6, alignItems: "flex-start" }}>
      <Tag className="mk-input" value={v} placeholder={placeholder} rows={3} autoFocus onChange={(e: any) => setV(e.target.value)} />
      <button className="btn primary" onClick={async () => { await onSave(v); setEditing(false); }}>Save</button>
      <button className="btn" onClick={() => { setV(value); setEditing(false); }}>Cancel</button>
    </span>
  );
}

function WorkLink({ w, platform, onHide }: { w: any; platform: string; onHide: () => void }) {
  return (
    <div className="mk-work">
      <button className="mk-hide no-print" title="Leave this one out of the media kit" onClick={onHide}>Hide</button>
      <a href={w.url} target="_blank" rel="noreferrer" className="mk-work-title">
        <span className="dot" style={{ background: platform === "instagram" ? IG : YT, marginRight: 6 }} />{w.title || "(untitled)"}
      </a>
      <div className="mk-work-meta">
        {fmtFull(w.views)} views · {monthYear(w.published)}{w.duration_s && platform === "youtube" ? ` · ${mmss(w.duration_s)} long` : ""}
        {" · "}<a href={w.url} target="_blank" rel="noreferrer" className="mk-work-url">{w.link}</a>
      </div>
    </div>
  );
}

export default function MediaKit() {
  const { data, error, reload } = useApi<any>("/api/mediakit");
  // The saved PDF takes its default file name from the page title.
  useEffect(() => {
    const prev = document.title;
    if (data?.name) document.title = `${data.name} - Media Kit`;
    return () => { document.title = prev; };
  }, [data?.name]);
  if (!data) return <Loading error={error} />;
  const save = async (body: any) => { await postJSON("/api/mediakit", body); invalidate("/api/mediakit"); reload(); };
  const saveOffer = (i: number, patch: any) =>
    save({ offers: data.offers.map((o: any, j: number) => (j === i ? { ...o, ...patch } : o)) });
  const total = (data.followers.instagram ?? 0) + (data.followers.youtube ?? 0);
  const m = data.last_30d;
  const fs = data.film_stats;
  const offerStat = (stat: string | null) => ({
    reel: data.reels.median_views != null ? `Typical reel: ${fmtFull(data.reels.median_views)} views, ${pct(data.reels.median_eng_rate, 1)} engagement` : "",
    film: fs.avg_views != null ? `Long-form videos so far: ${fmtFull(fs.avg_views)} views each on average, ${mmss(fs.avg_view_s)} watched per view` : "",
    repost: data.reels.best != null ? `Best reel: ${fmtFull(data.reels.best)} views` : "",
  } as Record<string, string>)[stat ?? ""] ?? "";

  return (
    <div>
      <div className="controls no-print">
        <button className="btn primary" onClick={() => window.print()}>⤓ Export PDF</button>
        <span className="muted" style={{ fontSize: 12 }}>
          Opens the print dialog: choose <b>Save as PDF</b>. It prints on a white page without browser headers. Click your name, the bio,
          an offer or the contact line to edit it. Numbers refresh with every data sync.
        </span>
      </div>

      <article className="mediakit">
        <header className="mk-head">
          <div>
            <div className="mk-name"><Editable value={data.name} placeholder="Your name" onSave={(name: string) => save({ name })} /></div>
            <div className="mk-bio"><Editable value={data.bio} placeholder="Short bio" multiline onSave={(bio: string) => save({ bio })} /></div>
            <div className="mk-pillars" style={{ marginBottom: 10 }}>
              {data.pillars.map((p: any) => <span key={p.pillar} className="mk-pill">{label(p.pillar)} <small>{p.n} videos</small></span>)}
            </div>
            <div className="mk-handles">
              {data.handles.map((h: any) => (
                <a key={h.platform} href={h.url} target="_blank" rel="noreferrer">
                  <span className="dot" style={{ background: h.platform === "instagram" ? IG : YT, marginRight: 6 }} />
                  {h.platform === "instagram" ? "Instagram" : "YouTube"} {h.handle}
                </a>
              ))}
            </div>
          </div>
          <div className="mk-asof">Media kit<br /><span>{new Date((data.as_of || "2026-01-01") + "T00:00:00").toLocaleDateString("en-US", { month: "long", year: "numeric" })}</span></div>
        </header>

        <section className="mk-stats">
          <div><b>{fmtFull(total)}</b><span>Followers across platforms</span><small>{fmtFull(data.followers.instagram)} Instagram · {fmtFull(data.followers.youtube)} YouTube</small></div>
          <div><b>{fmt((m.ig_views ?? 0) + (m.yt_views ?? 0))}</b><span>Views, last 30 days</span><small>{fmt(m.ig_views)} Instagram · {fmt(m.yt_views)} YouTube</small></div>
          <div><b>{fmt(data.reels.median_views)}</b><span>Typical reel views</span><small>median of {data.reels.n} reels · {data.reels.over_10k} passed 10K</small></div>
          <div><b>{pct(data.reels.median_eng_rate, 1)}</b><span>Reel engagement</span><small>likes, comments, shares and saves ÷ reach (median)</small></div>
          <div><b>{fmtFull(m.yt_hours, 0)}</b><span>YouTube watch hours, last 30 days</span><small>all videos</small></div>
        </section>

        <section className="mk-grid">
          <div className="mk-card"><h3>Instagram followers by country</h3><Bars rows={data.countries.ig_followers} color={IG} name={cname} /></div>
          <div className="mk-card"><h3>YouTube viewers by country, last 90 days</h3><Bars rows={data.countries.yt_views} color={YT} name={cname} /></div>
          <div className="mk-card">
            <h3>Instagram followers by age</h3>
            <Bars rows={data.ig_age} color={IG} />
            <h3 style={{ marginTop: 12 }}>By gender</h3>
            <Bars rows={data.ig_gender} color={IG} name={(v) => GENDER[v] ?? v} />
          </div>
        </section>

        <section className="mk-card">
          <h3>Watch my work</h3>
          <div className="mk-work-grid">
            <div>
              <div className="mk-sub">Top reels</div>
              {data.best_reels.map((w: any) => <WorkLink key={w.url} w={w} platform="instagram" onHide={() => save({ hide: w.key })} />)}
            </div>
            <div>
              <div className="mk-sub">Long-form videos on YouTube</div>
              {data.films.map((w: any) => <WorkLink key={w.url} w={w} platform="youtube" onHide={() => save({ hide: w.key })} />)}
            </div>
          </div>
          {data.hidden.length > 0 && (
            <div className="no-print muted" style={{ fontSize: 12, marginTop: 8 }}>
              Hidden from the kit:{" "}
              {data.hidden.map((h: any) => (
                <button key={h.key} className="mk-unhide" title="Show it again" onClick={() => save({ unhide: h.key })}>
                  {h.title.slice(0, 50)} ↺
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="mk-card mk-offer-card">
          <h3>Work with me</h3>
          <div className="mk-offers">
            {data.offers.map((o: any, i: number) => (
              <div key={i} className="mk-offer">
                <div className="mk-offer-title"><Editable value={o.title} placeholder="Offer" onSave={(title: string) => saveOffer(i, { title })} /></div>
                <div className="mk-offer-desc"><Editable value={o.desc} placeholder="What you get" multiline onSave={(desc: string) => saveOffer(i, { desc })} /></div>
                {offerStat(o.stat) && <div className="mk-offer-stat">{offerStat(o.stat)}</div>}
              </div>
            ))}
          </div>
          <div className="mk-contact">
            <Editable value={data.contact} placeholder="Contact line (e.g. email for collaborations)" onSave={(contact: string) => save({ contact })} />
          </div>
        </section>

        <footer className="mk-foot">
          Figures as of {longDate(data.as_of)}. Platform views and watch hours cover {shortDay(m.first_day)} to {shortDay(m.last_day)}.
          Views on individual reels and videos are all-time totals. Source: Instagram and YouTube analytics.
        </footer>
      </article>
    </div>
  );
}
