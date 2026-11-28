"""Simple mode: one pre-digested payload that answers the core questions in plain numbers.

Every number here comes straight from silver/gold views; nothing is inferred except the
plain-language "status" words, which follow fixed rules stated next to them.
"""
import json
import statistics
from datetime import date, timedelta


def _rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def _one(c, sql, args=()):
    r = _rows(c, sql, args)
    return r[0] if r else {}


def _goals(c):
    """Progress toward every active goal (set in Settings > Goals), with pace and a plain verdict."""
    from .goals import CATALOG

    out = []
    for g in _rows(c, "SELECT * FROM gold_goals WHERE target IS NOT NULL"):
        meta = CATALOG.get(g["key"])
        if not meta:
            continue
        cur, tgt = g["current"] or 0, g["target"]
        pace = g["pace_per_day"] if meta["pace"] else None
        # Deadline: the goal's own target date, else 3 years out.
        deadline = date.fromisoformat(g["target_date"]) if g["target_date"] else date.today() + timedelta(days=round(3 * 365.25))
        days_left = max((deadline - date.today()).days, 1)
        eta = g["projected_date"] if meta["pace"] else None
        eta_years = round((date.fromisoformat(eta) - date.today()).days / 365.25, 1) if eta else None
        # Status rules: reached once current >= target; "tracking" for rolling windows (no meaningful pace);
        # on track = the projected date is on or before the deadline.
        if g["achieved_at"] or cur >= tgt:
            status = "reached"
        elif not meta["pace"]:
            status = "tracking"
        elif pace is None:
            status = "collecting"
        elif pace <= 0:
            status = "stalled"
        elif eta and date.fromisoformat(eta) <= deadline:
            status = "on_track"
        else:
            status = "off_track"
        need = (tgt - cur) / days_left if meta["pace"] and tgt > cur else None
        out.append({"key": g["key"], "name": meta["name"], "platform": g["platform"], "decimals": meta["decimals"],
                    "baseline": g["baseline"], "current": cur, "target": tgt, "target_date": g["target_date"],
                    "pct": cur / tgt if tgt else None, "pace_per_day": pace,
                    "need_per_day": round(need, 2) if need is not None else None, "eta": eta,
                    "eta_years": eta_years, "status": status})
    order = list(CATALOG)
    return sorted(out, key=lambda g: order.index(g["key"]))


def _pulse(c):
    """Last 28 days vs the 28 before, per platform."""
    q = """SELECT SUM(ig_views) ig_views, SUM(ig_follows) ig_follows, SUM(ig_unfollows) ig_unfollows,
                  SUM(yt_views) yt_views, SUM(yt_subs_gained) yt_subs_gained, SUM(yt_subs_lost) yt_subs_lost,
                  SUM(yt_long_watch_minutes)/60.0 yt_long_hours
           FROM silver_daily WHERE date >= date('now', ?) AND date < date('now', ?)"""
    cur, prev = _one(c, q, ("-28 day", "+1 day")), _one(c, q, ("-56 day", "-28 day"))
    posts = _rows(c, """SELECT platform, COUNT(*) n FROM posts WHERE post_type != 'story'
                        AND date(published_at) >= date('now','-28 day') GROUP BY platform""")
    prev_posts = _rows(c, """SELECT platform, COUNT(*) n FROM posts WHERE post_type != 'story'
                             AND date(published_at) >= date('now','-56 day') AND date(published_at) < date('now','-28 day')
                             GROUP BY platform""")
    pn = {r["platform"]: r["n"] for r in posts}
    ppn = {r["platform"]: r["n"] for r in prev_posts}

    def net(d, a, b):
        return None if d.get(a) is None else (d.get(a) or 0) - (d.get(b) or 0)

    return [
        {"key": "ig_views", "platform": "instagram", "label": "Instagram views", "cur": cur["ig_views"], "prev": prev["ig_views"]},
        {"key": "ig_net_follows", "platform": "instagram", "label": "Instagram new followers (net)",
         "cur": net(cur, "ig_follows", "ig_unfollows"), "prev": net(prev, "ig_follows", "ig_unfollows")},
        {"key": "ig_posts", "platform": "instagram", "label": "Instagram posts", "cur": pn.get("instagram", 0), "prev": ppn.get("instagram", 0)},
        {"key": "yt_views", "platform": "youtube", "label": "YouTube views", "cur": cur["yt_views"], "prev": prev["yt_views"]},
        {"key": "yt_net_subs", "platform": "youtube", "label": "YouTube new subscribers (net)",
         "cur": net(cur, "yt_subs_gained", "yt_subs_lost"), "prev": net(prev, "yt_subs_gained", "yt_subs_lost")},
        {"key": "yt_long_hours", "platform": "youtube", "label": "Long-form watch hours",
         "cur": cur["yt_long_hours"], "prev": prev["yt_long_hours"]},
    ]


def _weekly(c, weeks=12):
    """Complete Monday-Sunday weeks only (the current week and weeks with missing days are left out)."""
    today = date.today()
    this_monday = today - timedelta(days=today.weekday())
    start = this_monday - timedelta(weeks=weeks)
    data = _rows(c, """SELECT date, ig_views, yt_views, ig_follows, ig_unfollows, yt_subs_gained, yt_subs_lost
                       FROM silver_daily WHERE date >= ? AND date < ?""", (start.isoformat(), this_monday.isoformat()))
    out = []
    for w in range(weeks):
        ws = start + timedelta(weeks=w)
        days = [d for d in data if ws.isoformat() <= d["date"] < (ws + timedelta(days=7)).isoformat()]

        def wsum(k):
            vals = [d[k] for d in days if d[k] is not None]
            return sum(vals) if len(vals) == 7 else None  # incomplete week -> no bar rather than a fake dip

        ig_f, ig_u, yt_g, yt_l = wsum("ig_follows"), wsum("ig_unfollows"), wsum("yt_subs_gained"), wsum("yt_subs_lost")
        out.append({"week": ws.isoformat(), "ig_views": wsum("ig_views"), "yt_views": wsum("yt_views"),
                    "ig_net_follows": None if ig_f is None else ig_f - (ig_u or 0),
                    "yt_net_subs": None if yt_g is None else yt_g - (yt_l or 0)})
    return out


def _bridge(c):
    """Do reels send people to YouTube? 90-day totals."""
    ig_views = _one(c, "SELECT SUM(ig_views) v FROM silver_daily WHERE date >= date('now','-90 day')")["v"] or 0
    yt_views = _one(c, "SELECT SUM(yt_views) v FROM silver_daily WHERE date >= date('now','-90 day')")["v"] or 0
    from_ig = _one(c, """SELECT COALESCE(SUM(amount),0) v FROM audience_breakdown
                         WHERE platform='youtube' AND dimension='ext_url_90d' AND metric='views'
                         AND lower(value) LIKE '%instagram%'
                         AND date=(SELECT MAX(date) FROM audience_breakdown WHERE dimension='ext_url_90d')""")["v"]
    taps = _one(c, "SELECT COALESCE(SUM(value),0) v FROM post_metrics_extra WHERE metric='link_clicks'")["v"]
    traffic = _rows(c, """SELECT value, SUM(amount) amount FROM audience_breakdown
                          WHERE platform='youtube' AND dimension='traffic_source_90d' AND metric='views'
                          AND date=(SELECT MAX(date) FROM audience_breakdown WHERE dimension='traffic_source_90d')
                          GROUP BY value ORDER BY amount DESC""")
    names = {"SHORTS": "Shorts feed", "SUBSCRIBER": "Subscribers", "YT_SEARCH": "YouTube search",
             "YT_OTHER_PAGE": "Other YouTube pages", "YT_CHANNEL": "Your channel page", "EXT_URL": "Outside sites",
             "RELATED_VIDEO": "Suggested videos", "PLAYLIST": "Playlists", "NO_LINK_OTHER": "Direct / unknown",
             "NOTIFICATION": "Notifications", "END_SCREEN": "End screens", "HASHTAGS": "Hashtags"}
    total = sum(t["amount"] for t in traffic) or 1
    top = traffic[:5]
    rest = sum(t["amount"] for t in traffic[5:])
    sources = [{"label": names.get(t["value"], t["value"].replace("_", " ").title()), "views": t["amount"],
                "share": t["amount"] / total} for t in top]
    if rest:
        sources.append({"label": "Everything else", "views": rest, "share": rest / total})
    return {"ig_views_90d": ig_views, "yt_views_90d": yt_views, "yt_views_from_instagram_90d": from_ig,
            "per_1k_ig_views": round(1000 * from_ig / ig_views, 2) if ig_views else None,
            "story_link_taps": taps, "yt_sources_90d": sources}


def _interp(curve, x):
    for a, b in zip(curve, curve[1:]):
        if a["elapsed_ratio"] <= x <= b["elapsed_ratio"]:
            t = (x - a["elapsed_ratio"]) / ((b["elapsed_ratio"] - a["elapsed_ratio"]) or 1)
            return a["audience_watch_ratio"] + t * (b["audience_watch_ratio"] - a["audience_watch_ratio"])
    return curve[0]["audience_watch_ratio"] if x < curve[0]["elapsed_ratio"] else curve[-1]["audience_watch_ratio"]


def _films(c):
    """Where long-film viewers drop off: share still watching at fixed timestamps."""
    out = []
    films = _rows(c, """SELECT p.post_id, p.title, p.duration_s, date(p.published_at) published, m.views, m.avg_view_duration_s
                        FROM posts p LEFT JOIN post_metrics_daily m ON m.platform=p.platform AND m.post_id=p.post_id
                          AND m.date=(SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform=p.platform AND x.post_id=p.post_id)
                        WHERE p.platform='youtube' AND p.post_type='long' ORDER BY p.published_at DESC""")
    for f in films:
        curve = _rows(c, """SELECT elapsed_ratio, audience_watch_ratio FROM retention_curves
                            WHERE platform='youtube' AND post_id=? ORDER BY elapsed_ratio""", (f["post_id"],))
        dur = f["duration_s"] or 0
        if not curve or not dur:
            continue
        marks = [s for s in (30, 60, 120, 300, 600) if s < dur] + [dur]
        f["checkpoints"] = [{"t": s, "pct": round(100 * min(_interp(curve, s / dur), 1.0), 1)} for s in marks]
        # Curve in seconds, capped at 100% (YouTube can exceed 1.0 when people rewatch).
        f["curve"] = [{"t": round(p["elapsed_ratio"] * dur), "pct": round(100 * min(p["audience_watch_ratio"], 1.0), 1)}
                      for p in curve]
        f["avg_pct"] = round(100 * (f["avg_view_duration_s"] or 0) / dur, 1) if f["avg_view_duration_s"] else None
        out.append(f)
    return out


def _what_works(c):
    """IG reels: median views per hook type and pillar (groups with 3+ reels) vs the all-reel median."""
    reel_views = [r["views"] for r in _rows(c, """SELECT m.views FROM posts p JOIN post_metrics_daily m
                     ON m.platform=p.platform AND m.post_id=p.post_id
                     AND m.date=(SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform=p.platform AND x.post_id=p.post_id)
                     WHERE p.platform='instagram' AND p.post_type='reel' AND m.views IS NOT NULL""")]
    overall = statistics.median(reel_views) if reel_views else None
    out = {"overall_median": overall, "n_reels": len(reel_views)}
    for dim in ("hook_type", "pillar"):
        rows = _rows(c, """SELECT value, n, median_views, over_10k FROM gold_content_patterns
                           WHERE platform='instagram' AND post_type='reel' AND dimension=? AND n >= 3 AND value IS NOT NULL
                           ORDER BY median_views DESC""", (dim,))
        for r in rows:
            r["vs_overall"] = round(r["median_views"] / overall, 2) if overall else None
        out[dim] = rows
    return out


def _top_recent(c, days=30, limit=5):
    """Best posts of the last N days, scored against the median of their own format (lifetime views)."""
    posts = _rows(c, """SELECT p.platform, p.post_id, p.post_type, COALESCE(p.title, substr(p.caption,1,90)) title, p.url,
                               date(p.published_at) published, m.views
                        FROM posts p JOIN post_metrics_daily m ON m.platform=p.platform AND m.post_id=p.post_id
                          AND m.date=(SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform=p.platform AND x.post_id=p.post_id)
                        WHERE p.post_type IN ('reel','short','long') AND m.views IS NOT NULL""")
    med = {}
    for p in posts:
        med.setdefault((p["platform"], p["post_type"]), []).append(p["views"])
    med = {k: statistics.median(v) for k, v in med.items()}
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    recent = [p for p in posts if p["published"] and p["published"] >= cutoff]
    for p in recent:
        m = med[(p["platform"], p["post_type"])]
        p["format_median"] = m
        p["vs_median"] = round(p["views"] / m, 2) if m else None
        p["title"] = (p["title"] or "").split("\n")[0].strip()
    recent.sort(key=lambda p: p["vs_median"] or 0, reverse=True)
    return {"days": days, "count": len(recent), "posts": recent[:limit]}


def _next_actions(c):
    # Same debrief the experiments are imported from: the latest full month (partial only if none exists).
    r = _one(c, "SELECT month, review, partial FROM ai_reviews ORDER BY partial, month DESC LIMIT 1")
    if not r:
        return None
    rv = json.loads(r["review"])
    return {"month": r["month"], "partial": bool(r["partial"]), "grade": rv.get("grade"), "headline": rv.get("headline"),
            "actions": [{"title": a.get("title"), "hours_per_week": a.get("hours_per_week"),
                         "metric_to_watch": a.get("metric_to_watch")} for a in rv.get("actions", [])]}


def _experiments(c):
    from .experiments import METRICS, list_all
    out = []
    for e in list_all(c):
        if e["status"] == "dropped":
            continue
        r = e["result"] or {}
        out.append({"id": e["id"], "title": e["title"], "status": e["status"], "started_on": e["started_on"],
                    "source_month": e["source_month"], "hours_per_week": e["hours_per_week"],
                    "metric_label": r.get("metric_label") or (METRICS.get(e["metric"]) or ("",))[0],
                    "verdict": r.get("verdict"), "why": r.get("why")})
    return out


def simple(c):
    return {"experiments": _experiments(c), "goals": _goals(c), "pulse": _pulse(c), "weekly": _weekly(c), "bridge": _bridge(c),
            "films": _films(c), "what_works": _what_works(c), "top_recent": _top_recent(c),
            "next": _next_actions(c)}
