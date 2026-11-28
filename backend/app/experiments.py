"""Experiment log: did the debrief actions get done, and did the metric move?

Each experiment has one metric measured automatically from the data (no manual logging).
Result = the experiment window [started_on, ended_on or today] vs an equally long window
right before it (at least 28 days, so post-based metrics have something to compare with).
The verdict is a fixed rule, and it's always a before/after comparison, never proof of cause.
"""
import json
import statistics
from datetime import date, timedelta

from .db import connect

MIN_DAYS = 14          # shorter windows are "too early"
MIN_POSTS = 3          # post-based metrics need this many posts in each window
THRESHOLD = 0.20       # +-20% counts as a change; anything smaller is "no clear change"
POST_MIN_AGE = 7       # only posts 7+ days old count, so new posts aren't judged on half their views

# key -> (label, unit, kind, description)
METRICS = {
    "ig_reel_median_views": ("Median views per IG reel", "views", "posts",
                             "Median lifetime views of reels published in the window (reels 7+ days old)"),
    "ig_views_per_day": ("Instagram views / day", "views", "daily", "Average daily Instagram views"),
    "ig_net_follows_per_day": ("Instagram net new followers / day", "followers", "daily", "Follows minus unfollows, daily average"),
    "yt_net_subs_per_day": ("YouTube net subscribers / day", "subs", "daily", "Subs gained minus lost, daily average"),
    "yt_long_hours_per_day": ("Long-form watch hours / day", "hours", "daily", "Long-form (non-Shorts) watch hours, daily average"),
    "yt_external_views_per_day": ("YouTube views from outside sites / day", "views", "daily",
                                  "Views arriving from outside YouTube (incl. Instagram), daily average"),
    "story_link_taps": ("Story link-sticker taps", "taps", "total", "Total link-sticker taps on stories posted in the window"),
    "film_retention_30s": ("Long-form viewers still watching at 0:30", "%", "posts",
                           "Average % still watching at 0:30, long-form videos published in the window"),
}

DAILY_SQL = {
    "ig_views_per_day": "ig_views",
    "ig_net_follows_per_day": "ig_follows - COALESCE(ig_unfollows, 0)",
    "yt_net_subs_per_day": "yt_subs_gained - COALESCE(yt_subs_lost, 0)",
    "yt_long_hours_per_day": "yt_long_watch_minutes / 60.0",
    "yt_external_views_per_day": "yt_external_views",
}


def guess_metric(text: str) -> str:
    """Pick a sensible default metric from an action's wording (editable in the Lab tab)."""
    t = (text or "").lower()
    for words, key in [(("retention", "first 30", "first 60", "first 90", "opening", "chapters", "front-load"), "film_retention_30s"),
                       (("link sticker", "link-sticker", "story", "stories"), "story_link_taps"),
                       (("bridge", "outside sites", "instagram-to", "ig-to", "to youtube", "cta"), "yt_external_views_per_day"),
                       (("long film", "long-form", "watch hours", "film"), "yt_long_hours_per_day"),
                       (("subscriber", "subs"), "yt_net_subs_per_day"),
                       (("follower", "follows"), "ig_net_follows_per_day"),
                       (("reel", "hook", "frame"), "ig_reel_median_views")]:
        if any(w in t for w in words):
            return key
    return "ig_reel_median_views"


def _measure(c, key: str, start: str, end: str):
    """Returns (value, n) for the window [start, end]; n = days with data or posts counted."""
    if key in DAILY_SQL:
        r = c.execute(f"SELECT AVG({DAILY_SQL[key]}), COUNT({DAILY_SQL[key]}) FROM silver_daily WHERE date BETWEEN ? AND ?",
                      (start, end)).fetchone()
        return (r[0], r[1])
    cutoff = (date.today() - timedelta(days=POST_MIN_AGE)).isoformat()
    if key == "ig_reel_median_views":
        vals = [r[0] for r in c.execute("""SELECT views_latest FROM silver_post_age
                    WHERE platform='instagram' AND post_type='reel' AND views_latest IS NOT NULL
                    AND published BETWEEN ? AND ? AND published <= ?""", (start, end, cutoff))]
        return (statistics.median(vals) if vals else None, len(vals))
    if key == "story_link_taps":
        r = c.execute("""SELECT COALESCE(SUM(e.value), 0), COUNT(DISTINCT p.post_id) FROM posts p
                         LEFT JOIN post_metrics_extra e ON e.platform=p.platform AND e.post_id=p.post_id AND e.metric='link_clicks'
                         WHERE p.post_type='story' AND date(p.published_at) BETWEEN ? AND ?""", (start, end)).fetchone()
        return (r[0], r[1])
    if key == "film_retention_30s":
        from .simple import _interp
        vals = []
        for pid, dur in c.execute("""SELECT post_id, duration_s FROM posts WHERE platform='youtube' AND post_type='long'
                                     AND date(published_at) BETWEEN ? AND ? AND duration_s > 30""", (start, end)).fetchall():
            curve = [dict(r) for r in c.execute("""SELECT elapsed_ratio, audience_watch_ratio FROM retention_curves
                                                   WHERE platform='youtube' AND post_id=? ORDER BY elapsed_ratio""", (pid,))]
            if curve:
                vals.append(100 * min(_interp(curve, 30 / dur), 1.0))
        return (sum(vals) / len(vals) if vals else None, len(vals))
    raise ValueError(f"unknown metric {key}")


def evaluate(c, e: dict) -> dict | None:
    """Before/after result for a started experiment."""
    if not e.get("started_on") or not e.get("metric") or e["metric"] not in METRICS:
        return None
    s = date.fromisoformat(e["started_on"])
    end = date.fromisoformat(e["ended_on"]) if e.get("ended_on") else date.today()
    days = (end - s).days + 1
    span = max(days, 28)
    before = (s - timedelta(days=span), s - timedelta(days=1))
    if e["metric"] == "film_retention_30s":  # few films: compare with every earlier film
        before = (date(2000, 1, 1), s - timedelta(days=1))
    label, unit, kind, desc = METRICS[e["metric"]]
    b_val, b_n = _measure(c, e["metric"], before[0].isoformat(), before[1].isoformat())
    d_val, d_n = _measure(c, e["metric"], s.isoformat(), end.isoformat())
    if kind == "total" and b_val is not None and d_val is not None:
        b_val = b_val * days / span  # scale the longer "before" window to the same length

    change = None
    if b_val not in (None, 0) and d_val is not None:
        change = (d_val - b_val) / abs(b_val)
    if days < MIN_DAYS:
        verdict, why = "too_early", f"{days} of {MIN_DAYS} days so far"
    elif kind == "posts" and min(b_n, d_n) < (1 if e["metric"] == "film_retention_30s" else MIN_POSTS):
        need = 1 if e["metric"] == "film_retention_30s" else MIN_POSTS
        verdict, why = "too_few", f"{d_n} posts during vs {b_n} before (need {need}+ each)"
    elif d_val is None or b_val is None:
        verdict, why = "no_data", "no data for one of the windows"
    elif b_val == 0:
        verdict, why = ("better", "up from zero") if d_val > 0 else ("same", "still zero")
    elif change >= 2:
        verdict, why = "better", f"{d_val / b_val:.1f}x before"
    elif change >= THRESHOLD:
        verdict, why = "better", f"+{100 * change:.0f}%"
    elif change <= -THRESHOLD:
        verdict, why = "worse", f"{100 * change:.0f}%"
    else:
        verdict, why = "same", f"{100 * change:+.0f}% (within +/-{100 * THRESHOLD:.0f}%)"
    return {"metric_label": label, "unit": unit, "description": desc, "days": days,
            "before_from": before[0].isoformat(), "before_to": before[1].isoformat(),
            "before": b_val, "before_n": b_n, "during": d_val, "during_n": d_n,
            "change": change, "verdict": verdict, "why": why}


def list_all(c) -> list[dict]:
    out = []
    for r in c.execute("""SELECT * FROM experiments ORDER BY
                          CASE status WHEN 'running' THEN 0 WHEN 'planned' THEN 1 WHEN 'done' THEN 2 ELSE 3 END,
                          COALESCE(started_on, created_at) DESC""").fetchall():
        e = dict(r)
        e["result"] = evaluate(c, e)
        out.append(e)
    return out


def import_from_debrief(c, month: str | None = None) -> int:
    """Turn a debrief's actions into planned experiments (idempotent).
    Default: the latest full-month debrief (partial "so far" debriefs only when asked for by month)."""
    row = c.execute("""SELECT month, review FROM ai_reviews WHERE (? IS NULL AND partial = 0) OR month = ?
                       ORDER BY month DESC LIMIT 1""", (month, month)).fetchone()
    if not row:
        return 0
    added = 0
    for a in json.loads(row["review"]).get("actions", []):
        title = a.get("title")
        if not title:
            continue
        cur = c.execute("""INSERT OR IGNORE INTO experiments (title, hypothesis, metric, source, source_month, hours_per_week, notes)
                           VALUES (?,?,?,?,?,?,?)""",
                        (title, a.get("why"), a.get("metric") if a.get("metric") in METRICS else guess_metric(f"{title} {a.get('metric_to_watch', '')}"), "debrief",
                         row["month"], a.get("hours_per_week"), f"Watch: {a.get('metric_to_watch', '')}"))
        added += cur.rowcount
    return added


def daily() -> str:
    """Daily job step: import actions from new debriefs. No API calls."""
    with connect() as c:
        n = import_from_debrief(c)
        running = c.execute("SELECT COUNT(*) FROM experiments WHERE status='running'").fetchone()[0]
    return f"{n} new from debrief, {running} running"
