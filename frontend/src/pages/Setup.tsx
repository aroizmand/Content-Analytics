import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import { deleteJSON, getJSON, postJSON } from "../api";
import { Panel } from "../components/ui";

type SetupStatus = {
  instagram: boolean;
  youtube: boolean;
  youtube_client: boolean;
  youtube_comments: boolean;
  claude: boolean;
};

function SecretForm({ label, placeholder, configured, saving, onSave }: {
  label: string;
  placeholder: string;
  configured: boolean;
  saving: boolean;
  onSave: (secret: string) => Promise<boolean>;
}) {
  const [secret, setSecret] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (await onSave(secret)) setSecret("");
  };
  return (
    <form className="setup-form" onSubmit={submit}>
      <label className="setup-label">
        {label}
        <input type="password" autoComplete="new-password" value={secret}
          onChange={(event) => setSecret(event.target.value)} placeholder={placeholder} />
      </label>
      <button className="setup-button" type="submit" disabled={saving || !secret.trim()}>
        {saving ? "Saving…" : configured ? "Replace connection" : "Connect"}
      </button>
    </form>
  );
}

function ClaudeDesktop() {
  const [st, setSt] = useState<{ installed: boolean; connected: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  useEffect(() => { getJSON("/api/claude-desktop").then(setSt).catch(() => {}); }, []);
  const act = async (connect: boolean) => {
    setBusy(true); setMsg(""); setErr("");
    try {
      setSt(connect ? await postJSON("/api/claude-desktop", {}) : await deleteJSON("/api/claude-desktop"));
      setMsg(connect ? "Added. Now fully quit Claude Desktop (right-click its icon by the clock → Quit) and open it again."
                     : "Removed. Restart Claude Desktop to apply.");
    } catch (e) {
      const m = String(e).match(/\{"detail":"(.*)"\}/);
      setErr(m ? m[1] : String(e));
    } finally { setBusy(false); }
  };
  return (
    <Panel title="Claude Desktop (optional)" right={<GuideLink section="claude-desktop" />}
      sub={st?.connected ? <span className="conn-ok">✓ Connected</span> : <span className="conn-off">Not connected</span>}>
      <p>Lets you ask Claude about your numbers in the Claude Desktop app ("Which reels grew my followers most this month?"). It uses your normal Claude subscription, not an API key, and can only read your analytics, never change them.</p>
      {(msg || err) && <div className={err ? "setup-notice error" : "setup-notice"}>{err || msg}</div>}
      {st && !st.installed && <p className="setup-help">Install Claude Desktop from claude.ai/download and open it once, then come back here.</p>}
      <div style={{ display: "flex", gap: 14, alignItems: "center", marginTop: 8 }}>
        <button className="setup-button" disabled={busy || !st?.installed} onClick={() => act(true)}>
          {st?.connected ? "Re-add to Claude Desktop" : "Add to Claude Desktop"}
        </button>
        {st?.connected && <button className="setup-link danger" onClick={() => act(false)}>Remove</button>}
      </div>
    </Panel>
  );
}

function GuideLink({ section }: { section: string }) {
  return <a className="setup-guide-link" href={`#help/${section}`}>How do I get this? →</a>;
}

export default function Setup() {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    const next = await getJSON<SetupStatus>("/api/setup");
    setStatus(next);
  }, []);

  useEffect(() => { refresh().catch((e) => setError(String(e))); }, [refresh]);

  const run = async (key: string, action: () => Promise<unknown>, success: string): Promise<boolean> => {
    setBusy(key);
    setError("");
    setMessage("");
    try {
      await action();
      await refresh();
      setMessage(success);
      return true;
    } catch (e) {
      setError(String(e));
      return false;
    } finally {
      setBusy(null);
    }
  };

  const saveSecret = (path: string, secret: string) =>
    postJSON(path, { secret });

  const uploadOAuth = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      const client_config = JSON.parse(await file.text());
      await run("youtube-client",
        () => postJSON("/api/setup/youtube/client", { client_config }),
        "Google OAuth file saved securely. Next, connect your YouTube channel.");
    } catch (e) {
      setError(`Could not read that JSON file: ${String(e)}`);
    }
  };

  const remove = (service: string, label: string) =>
    run(service, () => deleteJSON(`/api/setup/${service}`), `${label} disconnected.`);

  const stateLabel = (connected: boolean) => connected
    ? <span className="conn-ok">✓ Connected</span>
    : <span className="conn-off">Not connected</span>;

  return (
    <div className="setup-page">
      <div className="setup-intro">
        <h2>Connect your accounts</h2>
        <p>Follow the steps below. The app stores your keys in Windows Credential Manager, the secure place Windows keeps your passwords, and never shows them again.</p>
        <p>New to this? The <a href="#help/start">step-by-step guide</a> explains each connection and gives you a message to paste into an AI assistant if you get stuck.</p>
      </div>
      {(message || error) && <div className={error ? "setup-notice error" : "setup-notice"} role={error ? "alert" : "status"}>{error || message}</div>}

      <div className="setup-grid">
        <Panel title="Instagram" sub={status ? stateLabel(status.instagram) : "Checking connection…"} right={<GuideLink section="instagram" />}>
          <p>Connect an Instagram professional account (Business or Creator) linked to a Facebook Page.</p>
          <SecretForm label="Instagram Page access token" placeholder="Paste the Page token from Meta Graph API Explorer"
            configured={status?.instagram ?? false} saving={busy === "instagram"}
            onSave={(secret) => run("instagram", () => saveSecret("/api/setup/instagram", secret), "Instagram connected.")} />
          {status?.instagram && <button className="setup-link danger" onClick={() => remove("instagram", "Instagram")}>Disconnect Instagram</button>}
        </Panel>

        <Panel title="YouTube" sub={stateLabel(status?.youtube ?? false)} right={<GuideLink section="youtube" />}>
          <p>Google asks you to create a Desktop OAuth file once. Then the app opens Google's sign-in page and connects your channel.</p>
          <ol className="setup-steps">
            <li>In Google Cloud, create a project and enable <b>YouTube Data API v3</b> and <b>YouTube Analytics API</b>.</li>
            <li>Create an OAuth client ID with application type <b>Desktop app</b>, then download its JSON file.</li>
            <li>Choose that downloaded JSON file here:</li>
          </ol>
          <label className="setup-button file-button">
            {busy === "youtube-client" ? "Saving file…" : "Choose Google OAuth JSON"}
            <input type="file" accept=".json,application/json" onChange={uploadOAuth} disabled={busy !== null} />
          </label>
          <div className="setup-status">{status?.youtube_client ? <span className="conn-ok">✓ OAuth file ready</span> : "OAuth file not added"}</div>
          <button className="setup-button" disabled={!status?.youtube_client || busy !== null}
            onClick={() => run("youtube", () => postJSON("/api/setup/youtube/connect", {}),
              "YouTube connected. Google's browser window can now be closed.")}>
            {busy === "youtube" ? "Waiting for Google sign-in…" : status?.youtube ? "Reconnect YouTube" : "Connect YouTube"}
          </button>
          {status?.youtube && <button className="setup-link danger" onClick={() => remove("youtube", "YouTube")}>Disconnect YouTube</button>}
          <p className="setup-help">Only read-only channel and analytics access is requested.</p>
        </Panel>

        <Panel title="YouTube comments (optional)" sub={stateLabel(status?.youtube_comments ?? false)} right={<GuideLink section="comments" />}>
          <p>This separate API key lets the app read public comments. It does not grant permission to post or edit.</p>
          <SecretForm label="YouTube Data API key" placeholder="Paste the restricted API key"
            configured={status?.youtube_comments ?? false} saving={busy === "youtube-comments"}
            onSave={(secret) => run("youtube-comments", () => saveSecret("/api/setup/youtube-comments", secret), "YouTube comments key saved.")} />
          {status?.youtube_comments && <button className="setup-link danger" onClick={() => remove("youtube-comments", "YouTube comments")}>Remove key</button>}
        </Panel>

        <Panel title="AI insights (optional)" sub={stateLabel(status?.claude ?? false)} right={<GuideLink section="claude" />}>
          <p>An Anthropic API key enables automatic content tags, post notes, and monthly reviews. Selected post text and metrics are sent to Anthropic for these features; API use is billed separately from a Claude subscription.</p>
          <SecretForm label="Anthropic API key" placeholder="Paste the API key from your Anthropic Console"
            configured={status?.claude ?? false} saving={busy === "claude"}
            onSave={(secret) => run("claude", () => saveSecret("/api/setup/claude", secret), "AI connection verified and saved.")} />
          {status?.claude && <button className="setup-link danger" onClick={() => remove("claude", "AI")}>Disconnect AI</button>}
        </Panel>
      </div>

      <ClaudeDesktop />

      <Panel title="Local storage and privacy">
        <p>The app runs locally. Tokens and OAuth credentials are kept in Windows Credential Manager. Analytics are stored in your local app-data folder (%LOCALAPPDATA%content-analytics) with daily backups. The app requests read-only access wherever the provider supports it. If you enable AI insights, selected post text and metrics are sent to Anthropic for processing.</p>
      </Panel>
    </div>
  );
}
