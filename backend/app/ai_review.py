"""AI insights: cached per-post verdicts ("field notes") and a monthly debrief.

Both are written by Claude from numbers we compute here (peer medians, goal progress,
hex stats), so the model interprets data rather than inventing it. Each output keeps
"what the data shows" apart from "what is inferred". Results are cached in the DB and
never regenerated unless forced, to stay inside the $5/month budget.
"""
import json
from datetime import date, datetime, timedelta
from statistics import median

from . import experiments, game, prefs
from .config import CLAUDE_MODEL
from .credentials import get_secret
from .db import connect
from .tagging import _call, month_spend

CONTEXT = """You are the analytics assistant for a creator using Content Analytics (Instagram and YouTube).

Rules:
- Only state numbers that appear in the data you are given. Never invent metrics.
- Keep "data shows" (measured) separate from "inferred" (your hypothesis). Mark hypotheses as such.
- Be direct about weak results. No hype, no filler, no generic advice ("post consistently", "engage with your audience").
- Small samples (n < 8) are hypotheses to test, not conclusions. Say so.
- Content tags (pillar, hook) are Claude's reading of captions, not the video itself.
- Respect the creator's privacy and stated content preferences.
- In prose, refer to posts by a few words of their caption/title, never by numeric ID (IDs only go in id fields).
- "experiments" lists earlier actions and whether they were started and what their before/after verdict is. Don't re-propose a running experiment as new; if one is still running and not "too_early", say what its result shows so far; if one was planned but never started, say so plainly; build on what looked better and drop what didn't (before/after is correlation, not proof).
- Give every action a "metric" from the allowed list: the one number that would show whether it worked."""

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {"verdicts": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "post_id": {"type": "string"},
            "verdict": {"type": "string", "description": "1-2 sentences, data only: how it did vs its peers"},
            "likely_why": {"type": "string", "description": "1 sentence hypothesis, starts with 'Likely' or 'Possibly'"},
            "next_time": {"type": "string", "description": "1 concrete, specific thing to repeat or change"},
        },
        "required": ["post_id", "verdict", "likely_why", "next_time"], "additionalProperties": False}}},
    "required": ["verdicts"], "additionalProperties": False,
}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "one line, max ~12 words"},
        "grade": {"type": "string", "enum": ["S", "A", "B", "C", "D"],
                  "description": "S exceptional, A strong, B solid, C weak, D poor; vs previous month and goal pace"},
        "summary": {"type": "string", "description": "2-3 sentences"},
        "data_shows": {"type": "array", "items": {"type": "string"}, "description": "4-7 measured facts with numbers"},
        "inferred": {"type": "array", "items": {"type": "string"}, "description": "2-4 hypotheses, clearly hedged"},
        "weak_spots": {"type": "array", "items": {"type": "string"}, "description": "1-3 plain statements of what is not working"},
        "best_post": {"type": "string", "description": "post_id of the month's best post, or empty"},
        "actions": {"type": "array", "items": {
            "type": "object",
            "properties": {"title": {"type": "string"}, "why": {"type": "string"},
                           "hours_per_week": {"type": "number"}, "metric_to_watch": {"type": "string"},
                           "metric": {"type": "string", "enum": list(experiments.METRICS),
                                      "description": "the auto-measured metric for this action's experiment"}},
            "required": ["title", "why", "hours_per_week", "metric_to_watch", "metric"], "additionalProperties": False},
            "description": "exactly 3 actions for next month, together within the creator's weekly_content_hours"},
    },
    "required": ["headline", "grade", "summary", "data_shows", "inferred", "weak_spots", "best_post", "actions"],
    "additionalProperties": False,
}


# ---------------------------------------------------------------- per-post verdicts
def _eligible_posts(c, force: bool) -> list:
    return c.execute(
        f"""SELECT p.platform, p.post_id, p.post_type, date(p.published_at) published, p.duration_s,
                   substr(COALESCE(p.title, p.caption), 1, 220) text,
                   t.pillar, t.hook_type, t.series, t.location, t.has_youtube_cta,
                   a.views_latest views, a.views_d7, m.likes, m.comments, m.saves, m.shares, m.reach, m.avg_view_duration_s
            FROM posts p
            JOIN silver_post_age a USING (platform, post_id)
            LEFT JOIN content_tags t USING (platform, post_id)
            LEFT JOIN post_metrics_daily m ON m.platform = p.platform AND m.post_id = p.post_id
                 AND m.date = (SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform = p.platform AND x.post_id = p.post_id)
            LEFT JOIN post_verdicts v ON v.platform = p.platform AND v.post_id = p.post_id
            WHERE p.post_type IN ('reel', 'short', 'long', 'post', 'carousel')
              AND a.views_latest IS NOT NULL AND p.published_at <= date('now', '-7 day')
              {'' if force else 'AND v.post_id IS NULL'}
            ORDER BY p.published_at DESC""").fetchall()


def _peer_stats(c) -> dict:
    """Medians per platform+format and per pillar/hook within it, for comparison."""
    rows = c.execute("""SELECT p.platform, p.post_type, t.pillar, t.hook_type, a.views_latest v,
                               1000.0 * (COALESCE(m.saves,0) + COALESCE(m.shares,0)) / NULLIF(m.reach, 0) ss
                        FROM posts p JOIN silver_post_age a USING (platform, post_id)
                        LEFT JOIN content_tags t USING (platform, post_id)
                        LEFT JOIN post_metrics_daily m ON m.platform = p.platform AND m.post_id = p.post_id
                             AND m.date = (SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform = p.platform AND x.post_id = p.post_id)
                        WHERE a.views_latest IS NOT NULL""").fetchall()
    groups: dict = {}
    for r in rows:
        for key in [(r["platform"], r["post_type"]), (r["platform"], r["post_type"], "pillar", r["pillar"]),
                    (r["platform"], r["post_type"], "hook", r["hook_type"])]:
            g = groups.setdefault(key, {"v": [], "ss": []})
            g["v"].append(r["v"])
            if r["ss"] is not None:
                g["ss"].append(r["ss"])
    return {k: {"n": len(g["v"]), "median_views": median(g["v"]),
                "median_saves_shares_per_1k_reach": round(median(g["ss"]), 1) if g["ss"] else None}
            for k, g in groups.items()}


def _post_payload(r, peers) -> dict:
    k = (r["platform"], r["post_type"])
    d = {key: r[key] for key in r.keys() if r[key] is not None and key != "text"}
    d["caption_start"] = r["text"]
    if r["reach"] and r["platform"] == "instagram":
        d["saves_shares_per_1k_reach"] = round(1000 * ((r["saves"] or 0) + (r["shares"] or 0)) / r["reach"], 1)
    d["peers_same_format"] = peers.get(k)
    if r["pillar"]:
        d["peers_same_pillar"] = peers.get(k + ("pillar", r["pillar"]))
    if r["hook_type"]:
        d["peers_same_hook"] = peers.get(k + ("hook", r["hook_type"]))
    return d


def write_verdicts(force: bool = False, limit: int | None = None, batch_size: int = 20) -> str:
    if not get_secret("anthropic_api_key"):
        return "skipped (no Anthropic API key configured)"
    with connect() as c:
        posts = _eligible_posts(c, force)[:limit]
        peers = _peer_stats(c)
    done = 0
    for i in range(0, len(posts), batch_size):
        batch = posts[i:i + batch_size]
        payload = [_post_payload(r, peers) for r in batch]
        out = _call("verdicts", "Write a verdict for each post. Compare against the peer medians given.\n"
                    + json.dumps(payload, ensure_ascii=False, default=str), VERDICT_SCHEMA, system=CONTEXT)
        ids = {r["post_id"]: r["platform"] for r in batch}
        snap = {r["post_id"]: {"views": r["views"], "views_d7": r["views_d7"]} for r in batch}
        with connect() as c:
            for v in out["verdicts"]:
                if v["post_id"] not in ids:
                    continue
                c.execute("""INSERT INTO post_verdicts (platform, post_id, verdict, likely_why, next_time, metrics, model, created_at)
                             VALUES (?,?,?,?,?,?,?,datetime('now','localtime'))
                             ON CONFLICT(platform, post_id) DO UPDATE SET verdict=excluded.verdict,
                               likely_why=excluded.likely_why, next_time=excluded.next_time, metrics=excluded.metrics,
                               model=excluded.model, created_at=excluded.created_at""",
                          (ids[v["post_id"]], v["post_id"], v["verdict"], v["likely_why"], v["next_time"],
                           json.dumps(snap[v["post_id"]]), CLAUDE_MODEL))
                done += 1
    return f"{done} verdicts written ({len(posts)} eligible)"


# ---------------------------------------------------------------- monthly debrief
def _month_bounds(month: str) -> tuple[str, str]:
    start = date.fromisoformat(month + "-01")
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return start.isoformat(), end.isoformat()


def _period_totals(c, start: str, end: str) -> dict:
    r = c.execute("""SELECT COUNT(*) days, SUM(yt_views) yt_views, ROUND(SUM(yt_watch_minutes)/60.0, 1) yt_watch_hours,
                            ROUND(SUM(yt_long_watch_minutes)/60.0, 1) yt_long_form_hours, SUM(yt_long_views) yt_long_views,
                            SUM(yt_shorts_views) yt_shorts_views, SUM(yt_subs_gained) yt_subs_gained, SUM(yt_subs_lost) yt_subs_lost,
                            SUM(yt_external_views) yt_views_from_outside_sites,
                            SUM(ig_views) ig_views, SUM(ig_reel_views) ig_reel_views, SUM(ig_story_views) ig_story_views,
                            SUM(ig_follows) ig_follows_unverified, SUM(ig_unfollows) ig_unfollows_unverified
                     FROM silver_daily WHERE date >= ? AND date < ?""", (start, end)).fetchone()
    return dict(r)


def build_review_input(c, month: str) -> dict:
    start, end = _month_bounds(month)
    prev = (date.fromisoformat(start) - timedelta(days=1)).strftime("%Y-%m")
    pstart, pend = _month_bounds(prev)
    posts = c.execute("""SELECT p.platform, p.post_id, p.post_type, date(p.published_at) published,
                                substr(COALESCE(p.title, p.caption), 1, 140) text, t.pillar, t.hook_type, t.location,
                                t.has_youtube_cta, a.views_latest views, a.views_d7, m.saves, m.shares, m.reach,
                                m.avg_view_duration_s, p.duration_s
                         FROM posts p JOIN silver_post_age a USING (platform, post_id)
                         LEFT JOIN content_tags t USING (platform, post_id)
                         LEFT JOIN post_metrics_daily m ON m.platform = p.platform AND m.post_id = p.post_id
                              AND m.date = (SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform = p.platform AND x.post_id = p.post_id)
                         WHERE p.published_at >= ? AND p.published_at < ? AND p.post_type != 'story'
                         ORDER BY a.views_latest DESC""", (start, end)).fetchall()
    stats = game.compute_stats(c, game._latest_post_metrics(c))
    return {
        "month": month,
        "this_month": _period_totals(c, start, end),
        "previous_month": _period_totals(c, pstart, pend),
        "posts_published": [{k: r[k] for k in r.keys() if r[k] is not None} for r in posts],
        "goals_now": [dict(g) for g in c.execute("SELECT key, baseline, current, target, pace_per_day, projected_date, note FROM gold_goals")],
        "hex_stats_now": [{k: s[k] for k in ("label", "score", "value", "unit", "target")} for s in stats],
        "youtube_per_format": [dict(r) for r in c.execute(
            """SELECT post_type, COUNT(*) videos, SUM(views) views, SUM(subs_gained - subs_lost) net_subs,
                      ROUND(1000.0 * SUM(subs_gained - subs_lost) / NULLIF(SUM(views), 0), 2) net_subs_per_1k_views,
                      SUM(instagram_views) views_from_instagram FROM gold_video_sources GROUP BY post_type""")],
        "patterns_ig_reels_n8plus": [dict(r) for r in c.execute(
            """SELECT dimension, value, n, median_views, saves_per_1k_reach FROM gold_content_patterns
               WHERE platform='instagram' AND post_type='reel' AND n >= 8 ORDER BY dimension, median_views DESC""")],
        "story_link_sticker_taps_this_month": c.execute(
            """SELECT COALESCE(SUM(e.value), 0) FROM post_metrics_extra e JOIN posts p USING (platform, post_id)
               WHERE e.metric = 'link_clicks' AND p.published_at >= ? AND p.published_at < ?""", (start, end)).fetchone()[0],
        "experiments": _experiments_input(c),
        "experiment_metrics": {k: v[3] for k, v in experiments.METRICS.items()},
        "weekly_content_hours": prefs.get("weekly_content_hours"),
        "data_notes": [
            _coverage_note(c),
            "YouTube's last 2-3 days are usually missing (analytics lag).",
            "Post views are lifetime totals as of today, so older posts had longer to accumulate.",
        ],
    }


def _coverage_note(c) -> str:
    """How far back this install's data goes (differs per creator and per platform)."""
    first = {r[0]: r[1] for r in c.execute("SELECT platform, MIN(date) FROM account_daily GROUP BY platform")}
    snap = c.execute("SELECT MIN(date) FROM account_daily WHERE platform='instagram' AND followers IS NOT NULL").fetchone()[0]
    parts = [f"{p.capitalize()} daily account data from {d}" for p, d in sorted(first.items()) if d]
    if snap:
        parts.append(f"Instagram follower snapshots from {snap}")
    return ("; ".join(parts) + ".") if parts else "No daily account data yet."


def _experiments_input(c) -> list[dict]:
    out = []
    for e in experiments.list_all(c):
        r = e["result"] or {}
        out.append({"title": e["title"], "from_debrief": e["source_month"], "status": e["status"],
                    "started_on": e["started_on"], "ended_on": e["ended_on"], "metric": e["metric"],
                    **({k: r.get(k) for k in ("verdict", "why", "before", "during", "before_n", "during_n", "days")} if r else {})})
    return out


def write_review(month: str | None = None, force: bool = False) -> str:
    if not get_secret("anthropic_api_key"):
        return "skipped (no Anthropic API key configured)"
    month = month or (date.today().replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    with connect() as c:
        # A debrief generated mid-month (partial=1) doesn't count: once the month is over, replace it.
        if not force and c.execute("SELECT 1 FROM ai_reviews WHERE month=? AND partial=0", (month,)).fetchone():
            return f"debrief {month} already exists"
        data = build_review_input(c, month)
    partial = month == date.today().strftime("%Y-%m")
    prompt = (f"Write the monthly debrief for {month}"
              + (" (MONTH IN PROGRESS: data is partial, say so and compare pace, not totals)" if partial else "")
              + ". Data:\n" + json.dumps(data, ensure_ascii=False, default=str))
    out = _call("monthly_review", prompt, REVIEW_SCHEMA, system=CONTEXT, effort="medium")
    with connect() as c:
        c.execute("""INSERT INTO ai_reviews (month, review, input, partial, model, created_at)
                     VALUES (?,?,?,?,?,datetime('now','localtime'))
                     ON CONFLICT(month) DO UPDATE SET review=excluded.review, input=excluded.input,
                       partial=excluded.partial, model=excluded.model, created_at=excluded.created_at""",
                  (month, json.dumps(out, ensure_ascii=False), json.dumps(data, ensure_ascii=False, default=str),
                   int(partial), CLAUDE_MODEL))
    return f"debrief {month} written (grade {out['grade']})"


def daily() -> str:
    """Daily job step: verdicts for posts that just turned 7 days old; last month's debrief once."""
    if not get_secret("anthropic_api_key"):
        return "skipped (no Anthropic API key configured)"
    parts = [write_verdicts(), write_review()]
    return ", ".join(parts) + f" (month spend ${month_spend():.2f})"
