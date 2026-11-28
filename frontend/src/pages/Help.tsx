import { ReactNode, useEffect, useState } from "react";
import { getJSON } from "../api";
import { Panel } from "../components/ui";

// The in-app guide. Written for someone who has never used a developer console:
// plain steps, plus a ready-made message to paste into an AI assistant (ChatGPT, Claude…)
// that tells it exactly what the app needs, so it can walk them through the current screens.

type SetupStatus = { instagram: boolean; youtube: boolean; youtube_comments: boolean; claude: boolean };

const SAFETY = `Important rules for helping me:
- Go one step at a time and wait for me to say "done" before the next step.
- Never ask me to paste a token, API key, password, or the contents of a JSON key file into this chat. If you need to see my screen, I will send a screenshot with any keys covered.
- These websites change their layout often. If a button I describe is not where you expect, ask me what I see instead of guessing.`;

const PROMPTS: Record<string, string> = {
  youtube: `I'm setting up a Windows desktop app called "Content Analytics" that reads my own YouTube channel's analytics. It is a personal app I run on my own computer, not a public product. I'm not technical, so please explain every click.

The app needs a Google "OAuth client ID" JSON file. Here is exactly what it needs:
1. A Google Cloud project (free) at console.cloud.google.com, created with the Google account that owns my YouTube channel.
2. These two APIs enabled in that project: "YouTube Data API v3" and "YouTube Analytics API".
3. The OAuth consent screen / "Google Auth Platform" set up with User type "External". Add my own Google account as a test user.
4. Then the app's publishing status set to "In production" (not "Testing"), because in Testing mode Google signs me out every 7 days. I understand Google will show an "unverified app" warning when I sign in, and that is expected for a personal app. I do NOT need to submit it for verification.
5. An OAuth client ID with application type "Desktop app". Then download its JSON file to my computer.

After that, I open Content Analytics > Settings > Connections > YouTube, click "Choose Google OAuth JSON", pick that file, and click "Connect YouTube". The app only asks for read-only access (youtube.readonly and yt-analytics.readonly).

${SAFETY}

Let's start with step 1.`,

  instagram: `I'm setting up a Windows desktop app called "Content Analytics" that reads my own Instagram account's analytics through Meta's Instagram Graph API ("Instagram API with Facebook Login"). It is a personal app on my own computer. I'm not technical, so please explain every click.

The app needs one thing from me: a Facebook **Page access token** that does not expire, for the Facebook Page that is linked to my Instagram account. Here is what I understand is needed:
1. My Instagram account must be a Professional account (Creator or Business) and be connected to a Facebook Page that I manage. Please help me check this first.
2. A Meta developer account and an app I create myself at developers.facebook.com (for my own use).
3. In the Graph API Explorer, generate a User access token for my app with these permissions: instagram_basic, instagram_manage_insights, pages_show_list, pages_read_engagement. (Optional: instagram_manage_comments, so the app can read comment text.) When Meta asks which Pages and Instagram accounts to allow, select mine.
4. Turn that into a long-lived token using the Access Token Debugger's "Extend Access Token" button.
5. Using the long-lived token, request "me/accounts?fields=name,access_token,instagram_business_account" in the Graph API Explorer, and copy the access_token of my Page from the result. A Page token obtained from a long-lived user token should not expire. Please help me confirm this in the Access Token Debugger ("Expires: Never").

After that, I paste the Page token into Content Analytics > Settings > Connections > Instagram and click "Connect". The app checks it can find my Instagram account before saving it.

${SAFETY}

Let's start with step 1.`,

  comments: `I'm setting up a Windows desktop app called "Content Analytics" that reads my YouTube analytics. I already have a Google Cloud project for it with "YouTube Data API v3" enabled. Now the app optionally wants a YouTube Data API **key**, so it can read the public comments on my videos.

Please walk me through:
1. In the same Google Cloud project, go to APIs & Services > Credentials > Create credentials > API key.
2. Edit the key and, under "API restrictions", restrict it to "YouTube Data API v3" only.
3. Leave "Application restrictions" as None. The app runs on my computer, not on a website, so a website/referrer restriction would break it.

Then I paste the key into Content Analytics > Settings > Connections > YouTube comments and click "Connect".

${SAFETY}`,

  ai: `I'm setting up a Windows desktop app called "Content Analytics" (my personal YouTube/Instagram analytics app). It has optional AI features (automatic content tags, notes on each post, a monthly review) that need an **Anthropic API key**.

Please help me:
1. Create an account at console.anthropic.com (this is separate from a normal Claude.ai chat subscription, and it is billed separately per use).
2. Add a payment method or buy a small amount of credit, and set a low monthly spend limit so I can't be surprised by a bill. The app itself also stops at about $5 a month.
3. Create an API key under Settings > API keys and copy it.

Then I paste it into Content Analytics > Settings > Connections > AI insights and click "Connect".

${SAFETY}`,

  trouble: `I'm using a Windows desktop app called "Content Analytics" that reads my own YouTube and Instagram analytics (YouTube through a Google Cloud OAuth "Desktop app" client, Instagram through a Meta Graph API Page access token). Something isn't working and I need help figuring out what to do. I'm not technical.

What I was doing:
[describe it, e.g. "clicking Connect YouTube" or "the dashboard says the Instagram sync failed"]

The exact message the app showed me:
[paste the message here, but remove any token or key if one appears]

${SAFETY}`,
};

function CopyPrompt({ id, label = "Copy message for your AI assistant" }: { id: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const [open, setOpen] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(PROMPTS[id]);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setOpen(true); // clipboard blocked: show the text so it can be selected by hand
    }
  };
  return (
    <div className="help-ai">
      <div className="help-ai-head">
        <span aria-hidden className="help-ai-icon">✦</span>
        <div>
          <b>Stuck? Ask an AI assistant to guide you.</b>
          <div className="help-muted">Copy this message, paste it into ChatGPT or Claude, and follow along with it.</div>
        </div>
      </div>
      <div className="help-ai-actions">
        <button className="setup-button" onClick={copy}>{copied ? "Copied ✓  Now paste it into your AI chat" : label}</button>
        <button className="setup-link" onClick={() => setOpen(!open)}>{open ? "Hide message" : "See the message"}</button>
      </div>
      {open && <pre className="help-prompt">{PROMPTS[id]}</pre>}
    </div>
  );
}

function Steps({ children }: { children: ReactNode }) {
  return <ol className="help-steps">{children}</ol>;
}

function Done({ children }: { children: ReactNode }) {
  return <div className="help-done"><b>You're done when:</b> {children}</div>;
}

const SECTIONS = [
  { id: "start", label: "Start here" },
  { id: "ai", label: "Getting help from AI" },
  { id: "youtube", label: "Connect YouTube" },
  { id: "instagram", label: "Connect Instagram" },
  { id: "comments", label: "YouTube comments (optional)" },
  { id: "claude", label: "AI insights (optional)" },
  { id: "claude-desktop", label: "Ask Claude about your data (optional)" },
  { id: "using", label: "Using the dashboard" },
  { id: "trouble", label: "Something's not working" },
  { id: "privacy", label: "Your data & privacy" },
];

function Check({ ok, label, children }: { ok: boolean | undefined; label?: string; children: ReactNode }) {
  return (
    <li className={ok ? "ok" : ""}>
      <span aria-hidden className="help-check">{ok ? "✓" : "○"}</span>
      <span>{children}</span>
      {ok === undefined ? <span /> : ok ? <span className="conn-ok">{label ?? "Connected"}</span> : <span className="help-muted">{label ?? "Not yet"}</span>}
    </li>
  );
}

export default function Help({ go }: { go: (tab: string) => void }) {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [section, setSection] = useState(() => location.hash.split("/")[1] || "start");

  const [goalCount, setGoalCount] = useState<number | null>(null);
  const [named, setNamed] = useState<boolean | null>(null);
  useEffect(() => {
    getJSON<SetupStatus>("/api/setup").then(setStatus).catch(() => {});
    getJSON<any>("/api/preferences").then((p) => setNamed(!!p.channel_name)).catch(() => {});
    getJSON<any>("/api/goals").then((g) => setGoalCount(g.metrics.filter((m: any) => m.goal).length)).catch(() => {});
  }, []);
  useEffect(() => {
    const on = () => setSection(location.hash.split("/")[1] || "start");
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  const show = (id: string) => { location.hash = `help/${id}`; scrollTo(0, 0); };
  const setup = <button className="setup-link inline" onClick={() => go("settings/connections")}>Settings → Connections</button>;

  const body: Record<string, ReactNode> = {
    start: <>
      <Panel title="Welcome to Content Analytics">
        <p>The app collects the analytics from your YouTube channel and Instagram account every day and shows them in one place, so you can see what's working.</p>
        <p>Everything stays on this computer. Before the app can read your numbers, you give it permission once for each account. That happens in <b>Settings → Connections</b> (the ⚙ button). This guide walks you through it, and each step has a message you can give an AI assistant if you get stuck.</p>
      </Panel>
      <Panel title="Your setup checklist" sub="Do these in order. Each one takes about 10–20 minutes the first time.">
        <ul className="help-checklist">
          <Check ok={named === null ? undefined : named} label={named ? "Done" : "Not yet"}>
            <button className="setup-link inline" onClick={() => go("settings/preferences")}>Name your dashboard</button> <span className="help-muted">(your channel name, shown at the top)</span>
          </Check>
          <Check ok={status?.youtube}><button className="setup-link inline" onClick={() => show("youtube")}>Connect YouTube</button></Check>
          <Check ok={status?.instagram}><button className="setup-link inline" onClick={() => show("instagram")}>Connect Instagram</button></Check>
          <Check ok={status?.youtube_comments}><button className="setup-link inline" onClick={() => show("comments")}>YouTube comments</button> <span className="help-muted">(optional)</span></Check>
          <Check ok={status?.claude}><button className="setup-link inline" onClick={() => show("claude")}>AI insights</button> <span className="help-muted">(optional, costs a little money)</span></Check>
          <Check ok={goalCount === null ? undefined : goalCount > 0} label={goalCount ? `${goalCount} set` : "Not yet"}>
            <button className="setup-link inline" onClick={() => go("settings/goals")}>Set your goals</button> <span className="help-muted">(followers, subscribers, watch hours…)</span>
          </Check>
        </ul>
        <p>Once YouTube or Instagram is connected, click <b>⟳ Refresh data</b> at the top of the screen. The <b>first</b> import loads 90 days of history and, if AI insights are on, reads all your existing posts, so it can take <b>30–40 minutes</b>. That's normal, so leave the app open and let it finish. After that, the app refreshes on its own three times a day while your computer is on.</p>
      </Panel>
    </>,

    ai: <Panel title="Getting help from an AI assistant">
      <p>Connecting YouTube and Instagram means clicking through Google's and Meta's websites for developers. They look intimidating, but you only do it once. An AI assistant like <b>ChatGPT</b> (chatgpt.com) or <b>Claude</b> (claude.ai) is great at guiding you through them.</p>
      <Steps>
        <li>Open the section of this guide for what you're connecting, for example <button className="setup-link inline" onClick={() => show("youtube")}>Connect YouTube</button>.</li>
        <li>Click <b>Copy message for your AI assistant</b>. It explains exactly what the app needs.</li>
        <li>Open ChatGPT or Claude in your browser, paste the message, and send it.</li>
        <li>Do one step at a time. When something looks different from what the AI describes, tell it what you see, or send it a screenshot.</li>
      </Steps>
      <div className="help-warn">
        <b>Keep your keys secret.</b> Never paste a token, API key, password, or the contents of the downloaded JSON file into an AI chat, an email or a message. Cover them before sending a screenshot. The only place they go is the app's <b>Settings → Connections</b> page.
      </div>
    </Panel>,

    youtube: <Panel title="Connect YouTube" sub="About 15 minutes · you need the Google account that owns your channel">
      <p>Google requires every app that reads YouTube analytics to have its own "OAuth client". You create a free one in Google Cloud, download it as a small file, and give that file to the app. Then you sign in with Google like on any website.</p>
      <Steps>
        <li>Go to <a href="https://console.cloud.google.com/" target="_blank" rel="noreferrer">console.cloud.google.com</a> and sign in with the Google account that owns your YouTube channel. Accept the terms if asked. It's free.</li>
        <li>Create a new project, and name it something like <i>Content Analytics</i>.</li>
        <li>In <b>APIs &amp; Services → Library</b>, search for and <b>Enable</b> both <b>YouTube Data API v3</b> and <b>YouTube Analytics API</b>.</li>
        <li>Open <b>Google Auth Platform</b> (sometimes called <b>OAuth consent screen</b>). Fill in an app name and your email, choose audience <b>External</b>, and add your own Google account as a <b>test user</b>.</li>
        <li>Under <b>Audience</b>, click <b>Publish app</b> so the status says <b>In production</b>. If you skip this, Google signs the app out every 7 days. You don't need to submit anything for verification.</li>
        <li>Under <b>Clients</b> (or <b>Credentials</b>), create an <b>OAuth client ID</b> of type <b>Desktop app</b>, then click <b>Download JSON</b>.</li>
        <li>In the app, go to {setup} → <b>YouTube</b>, click <b>Choose Google OAuth JSON</b> and pick the file you downloaded.</li>
        <li>Click <b>Connect YouTube</b>. Your browser opens Google's sign-in page. Choose your channel's account.</li>
        <li>Google will warn that it "hasn't verified this app". That's expected, because the app is the one you just created yourself. Click <b>Advanced → Go to Content Analytics (unsafe)</b>, tick the boxes and click <b>Continue</b>.</li>
      </Steps>
      <Done>Connections shows <b>YouTube</b> as <b className="conn-ok">✓ Connected</b> and the name of your channel.</Done>
      <p className="help-muted">The app only asks for read-only access. It can't upload, edit or delete anything on your channel.</p>
      <CopyPrompt id="youtube" />
    </Panel>,

    instagram: <Panel title="Connect Instagram" sub="About 20 minutes · you need the Facebook profile that manages your Page">
      <p>Instagram analytics come through Meta (Facebook's company). Meta only shares them for <b>Professional</b> Instagram accounts (Creator or Business) that are linked to a <b>Facebook Page</b>. You'll create a small app for yourself on Meta's developer site and get a "Page access token", a long code that you paste into the app.</p>
      <Steps>
        <li>In the Instagram app: <b>Settings → Account type and tools</b>. Make sure it's a <b>Creator</b> or <b>Business</b> account, and that it's connected to a Facebook Page you manage. Create a simple Page if you don't have one.</li>
        <li>Go to <a href="https://developers.facebook.com/" target="_blank" rel="noreferrer">developers.facebook.com</a>, log in with your Facebook account and register as a developer (free).</li>
        <li>Click <b>Create app</b>. It's for your own use. If Meta asks for a use case, pick the one about the Instagram API / managing your own account.</li>
        <li>Open the <a href="https://developers.facebook.com/tools/explorer/" target="_blank" rel="noreferrer">Graph API Explorer</a>, select your app, and add these permissions: <code>instagram_basic</code>, <code>instagram_manage_insights</code>, <code>pages_show_list</code>, <code>pages_read_engagement</code> (and optionally <code>instagram_manage_comments</code>). Click <b>Generate Access Token</b> and allow your Page and Instagram account.</li>
        <li>Make the token long-lived: open the <a href="https://developers.facebook.com/tools/debug/accesstoken/" target="_blank" rel="noreferrer">Access Token Debugger</a>, paste the token, click <b>Extend Access Token</b>, and copy the new token.</li>
        <li>Back in the Graph API Explorer, paste the long-lived token, run <code>me/accounts?fields=name,access_token,instagram_business_account</code>, and copy the <code>access_token</code> next to your Page's name.</li>
        <li>In the app, go to {setup} → <b>Instagram</b>, paste that Page token and click <b>Connect</b>.</li>
      </Steps>
      <Done>Connections shows <b>Instagram</b> as <b className="conn-ok">✓ Connected</b>. You can check the token in the Access Token Debugger. It should say <b>Expires: Never</b>.</Done>
      <CopyPrompt id="instagram" />
    </Panel>,

    comments: <Panel title="YouTube comments (optional)" sub="About 5 minutes · do this after YouTube is connected">
      <p>This lets the app read the public comments on your videos and summarise what your audience is saying. It uses a separate key from the same Google Cloud project.</p>
      <Steps>
        <li>In <a href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noreferrer">Google Cloud → APIs &amp; Services → Credentials</a>, click <b>Create credentials → API key</b>.</li>
        <li>Edit the key. Under <b>API restrictions</b>, choose <b>Restrict key</b> and select only <b>YouTube Data API v3</b>. Leave <b>Application restrictions</b> on <b>None</b>. Save.</li>
        <li>Copy the key, then in {setup} → <b>YouTube comments</b>, paste it and click <b>Connect</b>.</li>
      </Steps>
      <Done>Connections shows <b>YouTube comments</b> as <b className="conn-ok">✓ Connected</b>.</Done>
      <CopyPrompt id="comments" />
    </Panel>,

    claude: <Panel title="AI insights (optional)" sub="About 5 minutes · costs a few dollars a month at most">
      <p>With an Anthropic API key, the app uses Claude to tag your posts by topic and hook, write short notes on how each post did, and put together a monthly review. Without a key, everything else still works.</p>
      <Steps>
        <li>Go to <a href="https://console.anthropic.com/" target="_blank" rel="noreferrer">console.anthropic.com</a> and create an account. This is separate from a Claude.ai chat subscription and is billed separately.</li>
        <li>Under <b>Billing</b>, add a small amount of credit (for example $5) and set a monthly limit. The app also stops itself at about $5 a month.</li>
        <li>Under <b>API keys</b>, create a key and copy it.</li>
        <li>In {setup} → <b>AI insights</b>, paste it and click <b>Connect</b>.</li>
      </Steps>
      <Done>Connections shows <b>AI insights</b> as <b className="conn-ok">✓ Connected</b>. Tags and notes appear after the next refresh.</Done>
      <p className="help-muted">When AI insights are on, the text of your captions and titles and their numbers are sent to Anthropic to write the notes.</p>
      <CopyPrompt id="ai" />
    </Panel>,

    "claude-desktop": <Panel title="Ask Claude about your data (optional)" sub="About 5 minutes · needs a Claude account (free or paid)">
      <p>Connect the app to the <b>Claude Desktop</b> app and you can ask questions about your own numbers in plain language, like <i>"Which of my reels brought the most followers this month?"</i> or <i>"How is my YouTube watch-hours goal going?"</i>. This uses your normal Claude account. It doesn't need the Anthropic API key from AI insights, and Claude can only <b>read</b> your analytics, never change them.</p>
      <Steps>
        <li>Install <b>Claude Desktop</b> from <a href="https://claude.ai/download" target="_blank" rel="noreferrer">claude.ai/download</a>, sign in, and open it once.</li>
        <li>In this app, go to <button className="setup-link inline" onClick={() => go("settings/connections")}>Settings → Connections</button> and click <b>Add to Claude Desktop</b> (at the bottom).</li>
        <li>Fully quit Claude Desktop: right-click its icon next to the clock and choose <b>Quit</b>. Closing the window isn't enough. Then open it again.</li>
        <li>Start a new chat and ask something about your channel. The first time, Claude asks permission to use the "content-analytics" tools. Allow it.</li>
      </Steps>
      <Done>Claude answers with your real numbers. You'll see it using tools like <code>overview</code> or <code>query</code>.</Done>
      <p className="help-muted">Your numbers are sent to Claude only when you ask a question. If you uninstall Content Analytics, the connection is removed automatically.</p>
    </Panel>,

    using: <Panel title="Using the dashboard">
      <ul className="help-list">
        <li><b>Pro and Game.</b> The switch at the top changes the style. <b>Pro</b> is a classic business dashboard. <b>Game</b> shows the same numbers as a character with levels, stats and loot. Use whichever you like.</li>
        <li><b>⟳ Refresh data</b> pulls the latest numbers now. It usually takes 3–10 minutes (the very first sync takes longer). The app also refreshes by itself at 8:00, 14:00 and 20:00 while the computer is on.</li>
        <li><b>Data delays.</b> YouTube's numbers arrive 2–3 days late and Instagram's up to 2 days late. That's normal, because it's how Google and Meta release them.</li>
        <li><b>Lifetime views.</b> Older posts have had more time to collect views. To compare fairly, look at views after 1, 7 and 30 days in a post's details.</li>
        <li><b>Small numbers.</b> With fewer than about 8 posts of a kind, a pattern is a hint, not a rule.</li>
        <li><b>Goals.</b> In <button className="setup-link inline" onClick={() => go("settings/goals")}>Settings → Goals</button>, set targets for subscribers, followers, watch hours, views or how often you post, with an optional deadline. The app shows your progress and pace, sends a Windows notification when you reach a goal, and suggests the next one. Past goals stay in the history.</li>
        <li><b>Preferences.</b> In Settings → Preferences you can change the monthly AI budget and how many hours a week you have for content (the monthly review plans around it).</li>
        <li><b>Tag review</b> (needs AI insights): check and correct the topics the AI gave your posts. Your corrections are never overwritten.</li>
        <li><b>Settings and Help</b> are always at the top right (⚙ and ?) in Game style, and at the bottom of the menu in Pro style.</li>
        <li><b>Closing the window</b> doesn't stop the app. It keeps collecting in the background, and you can open it again any time from the Desktop or Start menu.</li>
      </ul>
    </Panel>,

    trouble: <Panel title="Something's not working">
      <ul className="help-list">
        <li><b>"YouTube access expired or was revoked."</b> Go to {setup} → YouTube and click <b>Reconnect YouTube</b>. If this happens every week, your Google app is still in <i>Testing</i>. Follow step 5 of <button className="setup-link inline" onClick={() => show("youtube")}>Connect YouTube</button>.</li>
        <li><b>Instagram stops syncing.</b> The token probably expired or a permission was removed. Make a new Page token (see <button className="setup-link inline" onClick={() => show("instagram")}>Connect Instagram</button>) and use <b>Replace connection</b> in Setup.</li>
        <li><b>"Meta could not find the linked Instagram professional account."</b> The Instagram account isn't a Creator/Business account, isn't linked to the Page, or you didn't tick the Page and Instagram account when generating the token.</li>
        <li><b>The dashboard is empty.</b> Connect at least one account, click <b>⟳ Refresh data</b> and wait for it to finish. Some older Instagram numbers aren't available, because Meta only keeps limited history.</li>
        <li><b>The app won't open.</b> Restart the computer and open it again from the Desktop shortcut.</li>
      </ul>
      <p>For anything else, copy the message below, add what you saw, and ask your AI assistant. You can also send the person who gave you the app the log files in <code>%LOCALAPPDATA%\content-analytics\logs</code>. Paste that into the File Explorer address bar to open the folder. The logs don't contain your keys.</p>
      <CopyPrompt id="trouble" label="Copy a troubleshooting message" />
    </Panel>,

    privacy: <Panel title="Your data & privacy">
      <ul className="help-list">
        <li>The app runs only on this computer. There is no Content Analytics account or server, and nobody else can see your numbers.</li>
        <li>Your keys and sign-ins are stored in <b>Windows Credential Manager</b>, the same secure place Windows keeps your Wi-Fi passwords. The app never shows them again after you save them.</li>
        <li>Your analytics are stored in <code>%LOCALAPPDATA%\content-analytics</code>, with automatic daily backups.</li>
        <li>The app only asks for read-only access. It can't post, edit or delete anything.</li>
        <li>If AI insights are on, captions, titles and their numbers are sent to Anthropic to write the notes.</li>
        <li><b>To disconnect an account</b>, use the Disconnect buttons in {setup}. To fully revoke access, also remove the app in your Google account security settings or Facebook business integrations.</li>
        <li><b>To uninstall</b>, go to Windows <b>Settings → Apps → Installed apps → Content Analytics → Uninstall</b>. The uninstaller asks whether to also delete your data and saved connections.</li>
      </ul>
    </Panel>,
  };

  return (
    <div className="help-page">
      <nav className="help-toc" aria-label="Help topics">
        {SECTIONS.map((s) => (
          <button key={s.id} className={section === s.id ? "active" : ""} aria-current={section === s.id} onClick={() => show(s.id)}>
            {s.label}
          </button>
        ))}
      </nav>
      <div className="help-body">{body[section] ?? body.start}</div>
    </div>
  );
}
