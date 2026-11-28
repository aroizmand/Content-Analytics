import { useEffect, useState } from "react";
import { getJSON, invalidate, postJSON, useApi } from "./api";
import { fmt } from "./components/ui";
import HQ from "./pages/HQ";
import Stats from "./pages/Stats";
import Debrief from "./pages/Debrief";
import Loot from "./pages/Loot";
import Patterns from "./pages/Patterns";
import World from "./pages/World";
import Bridge from "./pages/Bridge";
import Review from "./pages/Review";
import PostDrawer from "./pages/PostDrawer";
import Overview from "./pages/Overview";
import Content from "./pages/Content";
import Lab from "./pages/Lab";
import MediaKit from "./pages/MediaKit";
import Comments from "./pages/Comments";
import Launches from "./pages/Launches";
import Runway from "./pages/Runway";
import Settings from "./pages/Settings";
import Help from "./pages/Help";

// Game mode: the HUD views.
// `hidden` pages are reached from the ⚙ / ? buttons on the right, not the tab bar.
const TABS: { id: string; label: string; icon: string; el: any; hidden?: boolean }[] = [
  { id: "hq", label: "HQ", icon: "⬡", el: HQ },
  { id: "debrief", label: "Debrief", icon: "✦", el: Debrief },
  { id: "stats", label: "Stats", icon: "◈", el: Stats },
  { id: "loot", label: "Loot", icon: "◆", el: Loot },
  { id: "patterns", label: "Patterns", icon: "▤", el: Patterns },
  { id: "world", label: "World", icon: "◍", el: World },
  { id: "bridge", label: "Bridge", icon: "⇄", el: Bridge },
  { id: "lab", label: "Lab", icon: "⚗", el: Lab },
  { id: "review", label: "Review", icon: "✓", el: Review },
  { id: "settings", label: "Settings", icon: "⚙", el: Settings, hidden: true },
  { id: "help", label: "Help", icon: "?", el: Help, hidden: true },
];

// Pro mode: same data, business-dashboard layout. Ids differ from game ids only where the page differs.
const PRO_NAV = [
  { group: "Analytics", items: [
    { id: "overview", label: "Overview", el: Overview },
    { id: "content", label: "Content", el: Content },
    { id: "stats", label: "Performance", el: Stats },
    { id: "world", label: "Audience & geography", el: World },
  ] },
  { group: "Insights", items: [
    { id: "patterns", label: "Content patterns", el: Patterns },
    { id: "bridge", label: "Instagram → YouTube", el: Bridge },
    { id: "debrief", label: "Monthly review", el: Debrief },
    { id: "launches", label: "Video launches", el: Launches },
    { id: "runway", label: "Watch-hours runway", el: Runway },
    { id: "comments", label: "Audience voice", el: Comments },
    { id: "lab", label: "Experiments", el: Lab },
  ] },
  { group: "Share", items: [{ id: "mediakit", label: "Media kit", el: MediaKit }] },
  { group: "Manage", items: [
    { id: "review", label: "Tag review", el: Review },
    { id: "settings", label: "Settings", el: Settings },
    { id: "help", label: "Help & guide", el: Help },
  ] },
];
const PRO_PAGES = PRO_NAV.flatMap((g) => g.items);
// Game-only tabs land on their closest Pro page and back.
const TO_PRO: Record<string, string> = { hq: "overview", loot: "content" };
const TO_GAME: Record<string, string> = { overview: "hq", content: "loot" };

export type OpenPost = (platform: string, postId: string) => void;

function useHash(): [string, (t: string) => void] {
  const read = () => {
    const t = location.hash.replace("#", "").split("/")[0];
    return t === "setup" ? "settings" : t; // old #setup links open Settings > Connections
  };
  const [tab, setTab] = useState(read);
  useEffect(() => {
    const on = () => setTab(read());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  return [tab, (t) => { location.hash = t; }];
}

function useMode(): [boolean, (s: boolean) => void] {
  const read = () => {
    const q = new URLSearchParams(location.search).get("mode"); // ?mode=pro|game overrides the saved choice
    if (q) return q === "pro" || q === "simple";
    try { return ["pro", "simple"].includes(localStorage.getItem("hq-mode") ?? ""); } catch { return false; }
  };
  const [pro, set] = useState(read);
  useEffect(() => {
    document.body.classList.toggle("pro", pro);
    try { localStorage.setItem("hq-mode", pro ? "pro" : "game"); } catch { /* private mode */ }
  }, [pro]);
  return [pro, set];
}

function ModeToggle({ pro, set }: { pro: boolean; set: (s: boolean) => void }) {
  return (
    <div className="mode-toggle" role="group" aria-label="Dashboard style">
      <button className={pro ? "on" : ""} aria-pressed={pro} onClick={() => set(true)} title="Business-style dashboard">Pro</button>
      <button className={!pro ? "on" : ""} aria-pressed={!pro} onClick={() => set(false)} title="Game-style HUD with character, loot and quests">Game</button>
    </div>
  );
}

function AlertBanner({ go }: { go: (t: string) => void }) {
  const { data } = useApi<any>("/api/alerts");
  const list = data?.alerts ?? [];
  if (!list.length) return null;
  return (
    <div role="alert" style={{ display: "grid", gap: 8, marginBottom: 16 }}>
      {list.map((a: any) => {
        const crit = a.level === "critical";
        if (a.level === "success") {
          return (
            <div key={a.key} className="callout fade-in goal-banner">
              <span aria-hidden style={{ fontSize: 18 }}>🎉</span>
              <div style={{ flex: 1 }}>
                <b>{a.title}</b>
                <div className="secondary" style={{ fontSize: 13 }}>{a.detail}</div>
              </div>
              <button className="setup-button" onClick={() => go("settings/goals")}>Set next goal</button>
            </div>
          );
        }
        return (
          <div key={a.key} className="callout fade-in" style={{
            borderColor: crit ? "rgba(208,59,59,.6)" : "rgba(250,178,25,.5)",
            background: crit ? "rgba(208,59,59,.10)" : "rgba(250,178,25,.08)",
            display: "flex", gap: 12, alignItems: "flex-start",
          }}>
            <span aria-hidden style={{ color: crit ? "var(--critical)" : "var(--warning)", fontSize: 16 }}>{crit ? "⛔" : "⚠"}</span>
            <div>
              <b>{crit ? "Critical" : "Warning"}: {a.title}</b>
              <div className="secondary" style={{ fontSize: 13 }}>{a.detail}</div>
              {a.action && <div style={{ fontSize: 13, marginTop: 4 }}>Fix: <span className="mono">{a.action}</span></div>}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function RefreshButton() {
  const [state, setState] = useState<{ running: boolean; started?: string; exit_code?: number | null } | null>(null);
  const [, tick] = useState(0);
  useEffect(() => { getJSON("/api/refresh").then(setState).catch(() => {}); }, []);
  useEffect(() => {
    if (!state?.running) return;
    const t = setInterval(async () => {
      tick((n) => n + 1);
      const s = await getJSON("/api/refresh").catch(() => null);
      if (s && !s.running) { invalidate("/api/"); location.reload(); }
    }, 3000);
    return () => clearInterval(t);
  }, [state?.running]);
  const secs = state?.started ? Math.round((Date.now() - +new Date(state.started)) / 1000) : 0;
  return (
    <button className="chip" style={{ cursor: state?.running ? "progress" : "pointer", background: "transparent" }}
      disabled={state?.running} title="Pull fresh data from YouTube + Instagram now (usually 3–10 min; the very first sync can take 30–40 min)"
      onClick={async () => setState(await postJSON("/api/refresh", {}))}>
      {state?.running ? <span className="pulse">⟳ Syncing… <b>{Math.floor(secs / 60)}:{String(secs % 60).padStart(2, "0")}</b></span>
        : <>⟳ <b>Refresh data</b></>}
      {state?.exit_code ? <span style={{ color: "var(--serious)" }}> · last run failed</span> : null}
    </button>
  );
}

function HelpButton({ go }: { go: (t: string) => void }) {
  return (
    <button className="chip" style={{ cursor: "pointer", background: "transparent" }} title="Setup guide and help"
      onClick={() => go("help")}>? <b>Help</b></button>
  );
}

function SettingsButton({ go, active }: { go: (t: string) => void; active: boolean }) {
  return (
    <button className={`chip${active ? " chip-on" : ""}`} style={{ cursor: "pointer", background: "transparent" }}
      title="Goals, connections and preferences" aria-current={active} onClick={() => go("settings")}>⚙ <b>Settings</b></button>
  );
}

function SyncChip({ meta }: any) {
  if (!meta) return null;
  // AI spend is always shown (with the budget); the sync time only once a sync has finished.
  const lastSync = meta.last_runs?.map((r: any) => r.finished_at).sort().pop();
  const budget = meta.ai_budget ?? 5;
  return (
    <span className="chip" title={`Last data sync · Claude API spend this month of your $${budget.toFixed(2)} budget (change it in Settings → Preferences)`}>
      {lastSync
        ? <>Synced <b>{new Date(lastSync).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</b> · </>
        : null}
      AI <b>${(meta.ai_spend_month ?? 0).toFixed(2)}</b> / ${budget.toFixed(budget % 1 ? 2 : 0)}
    </span>
  );
}

/** The person's channel name (Settings > Preferences) brands the app; "Content Analytics" until one is set. */
function brand(meta: any) {
  const name = (meta?.channel_name ?? "").trim();
  return { name, title: name || "Content Analytics", initial: (name || "Content")[0].toUpperCase() };
}

function ProShell({ tab, go, setPro, pending, meta, openPost }: any) {
  const b = brand(meta);
  const page = PRO_PAGES.find((p) => p.id === tab) ?? PRO_PAGES[0];
  const Page = page.el;
  return (
    <div className="pro-shell">
      <aside className="pro-side">
        <div className="pro-brand">
          <span className="pro-logo" aria-hidden>{b.initial}</span>
          <div>{b.title}<small>{b.name ? "Content Analytics" : "Creator analytics"}</small></div>
        </div>
        <nav aria-label="Pages">
          {PRO_NAV.map((g) => (
            <div key={g.group} className="pro-group">
              <div className="pro-group-label">{g.group}</div>
              {g.items.map((p) => (
                <button key={p.id} className={page.id === p.id ? "active" : ""} aria-current={page.id === p.id} onClick={() => go(p.id)}>
                  {p.label}
                  {p.id === "review" && pending > 0 && <span className="count">{pending}</span>}
                </button>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      <div className="pro-main">
        <header className="pro-header">
          <h1>{page.label}</h1>
          <div className="hud-chips">
            <SyncChip meta={meta} />
            <RefreshButton />
            <HelpButton go={go} />
            <ModeToggle pro set={setPro} />
          </div>
        </header>
        <AlertBanner go={go} />
        <main key={page.id}>
          <Page openPost={openPost} go={go} />
        </main>
      </div>
    </div>
  );
}

export default function App() {
  const [tab, go] = useHash();
  const [pro, setPro] = useMode();
  const [post, setPost] = useState<{ platform: string; postId: string } | null>(null);
  const meta = useApi<any>("/api/meta");
  const ch = useApi<any>(pro ? null : "/api/character");
  const pending = (meta.data?.pending_review?.tags ?? 0) + (meta.data?.pending_review?.links ?? 0);
  const channel = meta.data?.channel_name;
  useEffect(() => { document.title = channel ? `${channel} · Content Analytics` : "Content Analytics"; }, [channel]);
  useEffect(() => {
    if (location.hash) return;
    getJSON("/api/setup").then((s: any) => {
      if (!location.hash && !(s.youtube || s.instagram)) go("help");
    }).catch(() => {});
  }, []);
  const openPost = (platform: string, postId: string) => setPost({ platform, postId });
  const switchMode = (p: boolean) => {
    const target = p ? TO_PRO[tab] : TO_GAME[tab];
    if (target) go(target);
    setPro(p);
    scrollTo(0, 0);
  };

  if (pro) {
    return (
      <>
        <ProShell tab={TO_PRO[tab] ?? tab} go={go} setPro={switchMode} pending={pending} meta={meta.data} openPost={openPost} />
        {post && <PostDrawer platform={post.platform} postId={post.postId} onClose={() => setPost(null)} />}
      </>
    );
  }

  const Page = (TABS.find((t) => t.id === tab) ?? TABS[0]).el;
  const b = brand(meta.data);
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden>
            <polygon points="16,2 29,9 29,23 16,30 3,23 3,9" fill="#0f1420" stroke="#22d3ee" strokeWidth="1.6" />
            <text x="16" y="21" fontSize="12" textAnchor="middle" fill="#22d3ee" fontFamily="Orbitron">{b.initial}</text>
          </svg>
          <div>{b.name ? `${b.name.toUpperCase()} HQ` : "CONTENT ANALYTICS"}<small>{b.name ? "CONTENT ANALYTICS" : "CREATOR · HQ"}</small></div>
        </div>
        <nav className="nav" aria-label="Views">
          {TABS.filter((t) => !t.hidden).map((t) => (
            <button key={t.id} className={tab === t.id ? "active" : ""} onClick={() => go(t.id)} aria-current={tab === t.id}>
              <span aria-hidden>{t.icon}</span>{t.label}
              {t.id === "review" && pending > 0 && <span className="count">{pending}</span>}
            </button>
          ))}
        </nav>
        <div className="hud-chips">
          <ModeToggle pro={false} set={switchMode} />
          <RefreshButton />
          <SettingsButton go={go} active={tab === "settings"} />
          <HelpButton go={go} />
          {ch.data && <span className="chip">LVL <b>{ch.data.xp.level}</b> · {fmt(ch.data.xp.xp)} XP</span>}
          <SyncChip meta={meta.data} />
        </div>
      </header>
      <AlertBanner go={go} />
      <main key={tab}>
        <Page openPost={openPost} go={go} />
      </main>
      {post && <PostDrawer platform={post.platform} postId={post.postId} onClose={() => setPost(null)} />}
    </div>
  );
}
