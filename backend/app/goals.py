"""Goals the creator sets in Settings > Goals: at most one active target per metric.

Current values and pace come from the silver_goal_metrics view, so every number is
measured, never inferred. When a goal is reached the daily job stamps achieved_at, which
raises a one-time "goal reached" alert/notification asking for the next target. Replacing
or removing a goal moves it to goal_history, so past goals stay visible.
"""
from datetime import date, datetime

# key -> how to show it. `pace`: whether a daily pace / projected date is meaningful
# (rolling 28/30-day windows go up and down, so they only have a current value).
CATALOG = {
    "yt_subscribers": {"platform": "youtube", "name": "YouTube subscribers", "unit": "subscribers", "decimals": 0, "pace": True},
    "yt_watch_hours": {"platform": "youtube", "name": "YouTube watch hours (last 12 months, long-form)", "unit": "hours", "decimals": 1, "pace": True},
    "yt_views_28d": {"platform": "youtube", "name": "YouTube views (last 28 days)", "unit": "views", "decimals": 0, "pace": False},
    "yt_uploads_30d": {"platform": "youtube", "name": "YouTube uploads (last 30 days)", "unit": "videos", "decimals": 0, "pace": False},
    "ig_followers": {"platform": "instagram", "name": "Instagram followers", "unit": "followers", "decimals": 0, "pace": True},
    "ig_views_28d": {"platform": "instagram", "name": "Instagram views (last 28 days)", "unit": "views", "decimals": 0, "pace": False},
    "ig_median_reel_views": {"platform": "instagram", "name": "Instagram median reel views", "unit": "views", "decimals": 0, "pace": False},
    "ig_posts_30d": {"platform": "instagram", "name": "Instagram posts (last 30 days)", "unit": "posts", "decimals": 0, "pace": False},
}
MAX_TARGET = 1e12


def name(key: str) -> str:
    return CATALOG.get(key, {}).get("name", key.replace("_", " "))


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def current_values(c) -> dict[str, dict]:
    return {r["key"]: {"current": r["cur"], "pace_per_day": r["pace"], "note": r["note"]}
            for r in c.execute("SELECT key, cur, pace, note FROM silver_goal_metrics")}


def suggest_next(current: float | None, target: float | None) -> int:
    """A round number comfortably above both the current value and the goal just reached."""
    base = max(current or 0, target or 0, 1)
    want = base * 1.5
    for step in (10, 25, 50, 100, 250, 500, 1_000, 2_500, 5_000, 10_000, 25_000, 50_000, 100_000, 250_000,
                 500_000, 1_000_000, 2_500_000, 5_000_000, 10_000_000):
        if want <= step * 10:
            return int(-(-want // step) * step)  # round up to the step
    return int(want)


def _archive(c, g, outcome: str) -> None:
    c.execute("""INSERT INTO goal_history (key, platform, baseline, baseline_date, target, target_date, ended_on,
                                           outcome, final_value, achieved_at)
                 VALUES (?,?,?,?,?,?,date('now','localtime'),?,
                         (SELECT cur FROM silver_goal_metrics WHERE key = ?),?)""",
              (g["key"], g["platform"], g["baseline"], g["baseline_date"], g["target"], g["target_date"],
               "achieved" if g["achieved_at"] else outcome, g["key"], g["achieved_at"]))


def set_goal(c, key: str, target: float, target_date: str | None = None) -> dict:
    """Create or replace the goal for `key`. The baseline is today's value."""
    if key not in CATALOG:
        raise ValueError("Unknown goal.")
    if not 0 < target <= MAX_TARGET:
        raise ValueError("Choose a target above zero.")
    if target_date:
        try:
            if date.fromisoformat(target_date) <= date.today():
                raise ValueError("Choose a target date in the future.")
        except ValueError as e:
            raise ValueError(str(e) if "future" in str(e) else "Use a valid target date.") from None
    cur = current_values(c).get(key, {}).get("current")
    if cur is not None and target <= cur:
        raise ValueError(f"You're already at {cur:,.{CATALOG[key]['decimals']}f}. Pick a higher target.")
    old = c.execute("SELECT * FROM goals WHERE key = ?", (key,)).fetchone()
    if old:
        _archive(c, old, "replaced")
    c.execute("""INSERT INTO goals (key, platform, metric, baseline, baseline_date, target, target_date, note,
                                    achieved_at, achieved_value)
                 VALUES (?,?,?,?,date('now','localtime'),?,?,NULL,NULL,NULL)
                 ON CONFLICT(key) DO UPDATE SET baseline=excluded.baseline, baseline_date=excluded.baseline_date,
                   target=excluded.target, target_date=excluded.target_date, achieved_at=NULL, achieved_value=NULL""",
              (key, CATALOG[key]["platform"], CATALOG[key]["unit"], cur, target, target_date or None))
    return {"key": key, "target": target}


def remove_goal(c, key: str) -> bool:
    old = c.execute("SELECT * FROM goals WHERE key = ?", (key,)).fetchone()
    if not old:
        return False
    _archive(c, old, "removed")
    c.execute("DELETE FROM goals WHERE key = ?", (key,))
    return True


def check_reached(c) -> list[dict]:
    """Stamp goals whose current value reached the target (once). Returns the newly reached ones."""
    hit = [dict(g) for g in c.execute("""SELECT key, target, current FROM gold_goals
                                         WHERE achieved_at IS NULL AND current IS NOT NULL AND current >= target""")]
    for g in hit:
        c.execute("UPDATE goals SET achieved_at = ?, achieved_value = ? WHERE key = ?", (_now(), g["current"], g["key"]))
    return hit


def daily() -> str:
    from .db import connect

    with connect() as c:
        hit = check_reached(c)
    return ", ".join(f"reached {name(g['key'])} ({g['target']:,.0f})" for g in hit) or "no new goals reached"


def overview(c) -> dict:
    """Everything the Settings > Goals screen needs."""
    check_reached(c)  # so a refresh that crossed a target shows up immediately
    values = current_values(c)
    active = {g["key"]: dict(g) for g in c.execute("SELECT * FROM gold_goals")}
    metrics = []
    for key, meta in CATALOG.items():
        g = active.get(key)
        v = values.get(key, {})
        metrics.append({
            "key": key, **meta, "current": v.get("current"), "note": v.get("note"),
            "goal": None if not g else {
                "target": g["target"], "target_date": g["target_date"], "baseline": g["baseline"],
                "baseline_date": g["baseline_date"], "pace_per_day": g["pace_per_day"] if meta["pace"] else None,
                "projected_date": g["projected_date"] if meta["pace"] else None,
                "achieved_at": g["achieved_at"], "achieved_value": g["achieved_value"],
                "progress": (g["current"] or 0) / g["target"] if g["target"] else None,
                "suggested_next": suggest_next(g["current"], g["target"]) if g["achieved_at"] else None,
            },
        })
    history = [dict(r, name=name(r["key"])) for r in c.execute(
        "SELECT * FROM goal_history ORDER BY id DESC LIMIT 50")]
    return {"metrics": metrics, "history": history}
