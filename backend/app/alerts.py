"""Operational alerts (dashboard banner + Windows notifications) and the follows/unfollows check.

Alerts are computed from ingest_runs and app_state, so they reflect the last job run even
when the dashboard isn't open. Each alert has a stable key; a Windows notification for the
same key is sent at most once per NOTIFY_EVERY_HOURS.
"""
import os
import subprocess
from datetime import date, datetime, timedelta

from .config import BACKUP_MIRROR_DIR
from .db import connect, get_state, set_state

STALE_HOURS = 36
TOKEN_WARN_DAYS = 14
NOTIFY_EVERY_HOURS = 20
NAMES = {"youtube": "YouTube", "instagram": "Instagram", "tagging": "Tagging", "insights": "AI insights", "experiments": "Experiments", "comments": "Comments"}
FIXES = {
    "youtube": "Open Settings > Connections and reconnect YouTube (Help > Connect YouTube explains how).",
    "instagram": "Open Settings > Connections and reconnect Instagram with a fresh Page token (Help > Connect Instagram explains how).",
}


def _first_line(detail: str | None) -> str:
    lines = [ln.strip() for ln in (detail or "").splitlines() if ln.strip()]
    return (lines[-1] if lines else "")[:300]  # traceback: the last line is the actual error


def alerts(c) -> list[dict]:
    out = []

    def add(key, level, title, detail, action=None):
        out.append({"key": key, "level": level, "title": title, "detail": detail, "action": action})

    now = datetime.now()
    for src in ("youtube", "instagram", "tagging", "insights", "experiments", "comments"):
        last = c.execute("SELECT status, finished_at, detail FROM ingest_runs WHERE platform=? ORDER BY id DESC LIMIT 1",
                         (src,)).fetchone()
        if last and last["status"] == "error":
            add(f"{src}_failed", "critical" if src in FIXES else "warning", f"{NAMES[src]} sync failed",
                f"Last run {last['finished_at']}: {_first_line(last['detail'])}", FIXES.get(src))
        if src in FIXES:
            ok = c.execute("SELECT MAX(finished_at) FROM ingest_runs WHERE platform=? AND status='ok'", (src,)).fetchone()[0]
            if ok and now - datetime.fromisoformat(ok) > timedelta(hours=STALE_HOURS):
                add(f"{src}_stale", "warning", f"No {NAMES[src]} data since {ok[:16].replace('T', ' ')}",
                    "The daily job hasn't succeeded for over 36 hours (PC off, or a failing sync).",
                    "Click Refresh data, or check the log in %LOCALAPPDATA%\\content-analytics\\logs")

    exp = get_state("ig_data_access_expires")
    if exp:
        days = (date.fromisoformat(exp) - date.today()).days
        if days < 0:
            add("ig_access_expired", "critical", "Instagram data access has expired",
                f"Meta's 90-day data access ended {exp}; Instagram returns no data until renewed.", FIXES["instagram"])
        elif days <= TOKEN_WARN_DAYS:
            add("ig_access_expiring", "warning", f"Instagram data access expires in {days} days ({exp})",
                "Meta requires re-approving the app every 90 days.", FIXES["instagram"])

    if BACKUP_MIRROR_DIR is not None:
        err = get_state("backup_mirror_error")
        ok = get_state("backup_mirror_ok")
        if err:
            add("backup_mirror_failed", "warning", "Off-PC backup failed", err, f"Check that {BACKUP_MIRROR_DIR} is writable and OneDrive is running")
        elif ok and now - datetime.fromisoformat(ok) > timedelta(days=3):
            add("backup_mirror_stale", "warning", f"No off-PC backup since {ok[:10]}", "The OneDrive copy is more than 3 days old.")

    from .prefs import ai_budget

    spend = c.execute("SELECT COALESCE(SUM(cost_usd),0) FROM ai_usage WHERE at >= date('now','start of month')").fetchone()[0]
    budget = ai_budget()
    if spend > 0 and spend >= 0.8 * budget:
        add("ai_budget", "warning", f"AI budget {100 * spend / budget:.0f}% used (${spend:.2f} of ${budget:.2f})" if budget else "AI budget is set to $0",
            "Tagging, field notes and debriefs stop at the cap until next month.", "Raise it in Settings > Preferences if you want more.")

    # Reached goals: a celebratory prompt to set the next target (until a new goal replaces it).
    from .goals import name as goal_name
    for g in c.execute("SELECT key, target, achieved_at, achieved_value FROM goals WHERE achieved_at IS NOT NULL"):
        add(f"goal_reached:{g['key']}:{g['target']:g}", "success", f"Goal reached: {g['target']:,.0f} {goal_name(g['key'])}",
            f"Reached on {datetime.fromisoformat(g['achieved_at']):%b %d, %Y}. Set your next target so you keep something to aim for.",
            "Settings > Goals")
    return out


def follow_check(c) -> dict:
    """Is follows_and_unfollows FOLLOWER/NON_FOLLOWER really follows/unfollows? Compare the summed
    reported net (follows - unfollows) with the real change in our daily follower snapshots."""
    snaps = c.execute("""SELECT date, followers FROM account_daily WHERE platform='instagram' AND followers IS NOT NULL
                         ORDER BY date""").fetchall()
    metrics = {(r[0], r[1]): r[2] for r in c.execute(
        """SELECT date, metric, value FROM account_metrics_daily WHERE platform='instagram'
           AND metric IN ('follows_and_unfollows:FOLLOWER', 'follows_and_unfollows:NON_FOLLOWER')""")}
    pairs = []
    for a, b in zip(snaps, snaps[1:]):
        if (date.fromisoformat(b["date"]) - date.fromisoformat(a["date"])).days != 1:
            continue
        f, u = metrics.get((b["date"], "follows_and_unfollows:FOLLOWER")), metrics.get((b["date"], "follows_and_unfollows:NON_FOLLOWER"))
        if f is not None and u is not None:
            pairs.append({"date": b["date"], "actual": b["followers"] - a["followers"], "follows": f, "unfollows": u})
    n = len(pairs)
    actual = sum(p["actual"] for p in pairs)
    reported = sum(p["follows"] - p["unfollows"] for p in pairs)
    follows_only = sum(p["follows"] for p in pairs)
    res = {"days": n, "actual_change": actual, "reported_net": reported, "follows_only": follows_only, "needed": 7}
    if n < 7:
        res.update(status="collecting", message=f"Needs 7 consecutive days of follower snapshots ({n} so far).")
        return res
    tol = max(5, 0.15 * abs(actual))
    if abs(reported - actual) <= tol:
        res.update(status="confirmed", message=f"Confirmed over {n} days: follows − unfollows = {reported:+.0f} vs actual {actual:+d}.")
    elif abs(follows_only - actual) <= tol:
        res.update(status="follows_are_net", message=f"FOLLOWER alone ({follows_only:+.0f}) matches the actual change ({actual:+d}); NON_FOLLOWER is not unfollows.")
    else:
        res.update(status="mismatch", message=f"Neither reading matches over {n} days: reported net {reported:+.0f}, follows {follows_only:+.0f}, actual {actual:+d}.")
    return res


def notify(title: str, body: str) -> bool:
    """Windows toast via built-in PowerShell (no extra packages). Text goes in env vars, never in the script."""
    if os.name != "nt":
        return False
    script = (
        "$null=[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
        "$x=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        "$t=$x.GetElementsByTagName('text');"
        "$null=$t.Item(0).AppendChild($x.CreateTextNode($env:HQ_TITLE));"
        "$null=$t.Item(1).AppendChild($x.CreateTextNode($env:HQ_BODY));"
        "$n=[Windows.UI.Notifications.ToastNotification]::new($x);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
        "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($n)"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                           env={**os.environ, "HQ_TITLE": title[:120], "HQ_BODY": body[:240]},
                           capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0
    except Exception:
        return False


def notify_new(found: list[dict]) -> list[str]:
    """Send a Windows notification for each warning/critical alert not notified in the last NOTIFY_EVERY_HOURS."""
    sent = []
    now = datetime.now()
    for a in found:
        last = get_state(f"notified:{a['key']}")
        if last and (a["level"] == "success" or now - datetime.fromisoformat(last) < timedelta(hours=NOTIFY_EVERY_HOURS)):
            continue  # good news is announced once; problems are repeated until fixed
        body = ("Open Content Analytics > Settings > Goals to set your next target." if a["level"] == "success"
                else a["action"] or a["detail"])
        if notify(f"Content Analytics: {a['title']}", body):
            set_state(f"notified:{a['key']}", now.isoformat(timespec="seconds"))
            sent.append(a["key"])
    return sent


def check_and_notify() -> str:
    with connect() as c:
        found = alerts(c)
    sent = notify_new(found)
    return f"{len(found)} alerts" + (f", notified: {', '.join(sent)}" if sent else "")
