"""Reports built from the existing data: posting-time analysis, the Monday summary, and the media kit."""
import statistics
from datetime import date, datetime, timedelta

from .db import connect, get_state, set_state

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
BLOCKS = [(0, 6, "0–6h"), (6, 10, "6–10h"), (10, 14, "10–14h"), (14, 18, "14–18h"), (18, 22, "18–22h"), (22, 24, "22–24h")]
MIN_N = 5  # groups smaller than this are shown but flagged


def _latest_views(c, where: str, args=()):
    return [dict(r) for r in c.execute(f"""
        SELECT p.platform, p.post_id, p.post_type, p.published_at, COALESCE(p.title, substr(p.caption, 1, 120)) title,
               p.url, p.duration_s, m.views, m.reach, m.likes, m.comments, m.shares, m.saves, m.avg_view_duration_s
        FROM posts p JOIN post_metrics_daily m ON m.platform = p.platform AND m.post_id = p.post_id
          AND m.date = (SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform = p.platform AND x.post_id = p.post_id)
        WHERE m.views IS NOT NULL AND {where}""", args)]


# ---------------------------------------------------------------- when to post
def timing(c) -> dict:
    """IG reels: median views index by weekday and time of day posted (this PC's local time zone)."""
    reels = _latest_views(c, "p.platform='instagram' AND p.post_type='reel'")
    if not reels:
        return {"n": 0, "weekday": [], "block": []}
    med = statistics.median(r["views"] for r in reels)
    for r in reels:
        t = datetime.fromisoformat(r["published_at"]).astimezone()  # local time
        r["wd"], r["hour"], r["index"] = t.weekday(), t.hour, r["views"] / med

    def group(rows, label):
        idx = [r["index"] for r in rows]
        return {"label": label, "n": len(rows), "median_index": round(statistics.median(idx), 2) if idx else None,
                "median_views": statistics.median(r["views"] for r in rows) if rows else None,
                "over_10k": sum(r["views"] > 10000 for r in rows), "small": len(rows) < MIN_N}

    tz = datetime.now().astimezone().tzname()
    return {"n": len(reels), "overall_median": med, "tz": tz, "min_n": MIN_N,
            "weekday": [group([r for r in reels if r["wd"] == i], d) for i, d in enumerate(WEEKDAYS)],
            "block": [group([r for r in reels if a <= r["hour"] < b], lbl) for a, b, lbl in BLOCKS],
            "hours": [{"hour": h, "n": sum(r["hour"] == h for r in reels)} for h in range(24)]}


# ---------------------------------------------------------------- Monday summary
def week_numbers(c, monday: date) -> dict:
    end = monday + timedelta(days=6)
    q = """SELECT SUM(ig_views) ig_views, SUM(ig_follows) - COALESCE(SUM(ig_unfollows), 0) ig_net,
                  SUM(yt_views) yt_views, SUM(yt_subs_gained) - COALESCE(SUM(yt_subs_lost), 0) yt_net,
                  SUM(yt_long_watch_minutes) / 60.0 yt_hours, COUNT(yt_views) yt_days, COUNT(ig_views) ig_days
           FROM silver_daily WHERE date BETWEEN ? AND ?"""
    d = dict(c.execute(q, (monday.isoformat(), end.isoformat())).fetchone())
    d["posts"] = c.execute("""SELECT COUNT(*) FROM posts WHERE post_type != 'story' AND date(published_at) BETWEEN ? AND ?""",
                           (monday.isoformat(), end.isoformat())).fetchone()[0]
    return d


def _chg(cur, prev) -> str:
    if cur is None or not prev:
        return ""
    p = 100 * (cur - prev) / abs(prev)
    return f" ({'+' if p >= 0 else ''}{p:.0f}%)"


def weekly_summary(c, today: date | None = None) -> tuple[str, str]:
    today = today or date.today()
    last_mon = today - timedelta(days=today.weekday() + 7)
    cur, prev = week_numbers(c, last_mon), week_numbers(c, last_mon - timedelta(days=7))
    f = lambda v, d=0: "—" if v is None else f"{v:,.{d}f}"
    lines = [
        f"IG: {f(cur['ig_views'])} views{_chg(cur['ig_views'], prev['ig_views'])}, {f(cur['ig_net'])} net follows",
        f"YT: {f(cur['yt_views'])} views{_chg(cur['yt_views'], prev['yt_views'])}, {f(cur['yt_net'])} net subs, "
        f"{f(cur['yt_hours'], 1)} long-form h" + (f" ({cur['yt_days']}/7 days in)" if cur["yt_days"] < 7 else ""),
        f"{cur['posts']} posts published",
    ]
    title = f"Week of {last_mon:%b %d}: Creator analytics"
    return title, "\n".join(lines)


def monday_notify() -> str:
    """Daily-job step: from Monday on, send last week's summary once per week (catches up if the PC was off)."""
    from .alerts import notify
    today = date.today()
    week_key = (today - timedelta(days=today.weekday())).isoformat()
    if get_state("weekly_summary_sent") == week_key:
        return "already sent this week"
    with connect() as c:
        title, body = weekly_summary(c, today)
    ok = notify(title, body)
    if ok:
        set_state("weekly_summary_sent", week_key)
    return f"sent: {body.replace(chr(10), ' | ')}" if ok else "notification failed"


# ---------------------------------------------------------------- media kit
def _short(text: str, limit: int = 90) -> str:
    """Cut at a word boundary with an ellipsis (captions are stored truncated at 120 chars)."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",.;:-") + "…"


DEFAULT_NAME = "Your Name"
DEFAULT_BIO = "Describe what you create and who it is for."
# Editable on the page; `stat` picks the live number shown under each offer.
DEFAULT_OFFERS = [
    {"title": "Short-form feature", "stat": "reel",
     "desc": "A sponsored feature in an Instagram Reel."},
    {"title": "YouTube integration", "stat": "film",
     "desc": "A short sponsored mention in a YouTube video."},
    {"title": "Cross-platform repost", "stat": "repost",
     "desc": "Permission to repost selected content with credit."},
]


def _link_text(url: str) -> str:
    """Short, readable link for print: youtube.com/watch?v=ID -> youtu.be/ID."""
    t = (url or "").replace("https://", "").replace("www.", "").rstrip("/")
    return t.replace("youtube.com/watch?v=", "youtu.be/")


def mediakit(c) -> dict:
    import json

    def latest(platform):
        r = c.execute("""SELECT followers, date FROM account_daily WHERE platform=? AND followers IS NOT NULL
                         ORDER BY date DESC LIMIT 1""", (platform,)).fetchone()
        return dict(r) if r else {}

    def breakdown(platform, dim, metric):
        rows = [dict(r) for r in c.execute("""SELECT value, amount FROM audience_breakdown WHERE platform=? AND dimension=?
                 AND metric=? AND date=(SELECT MAX(date) FROM audience_breakdown WHERE platform=? AND dimension=?)
                 ORDER BY amount DESC""", (platform, dim, metric, platform, dim))]
        tot = sum(r["amount"] for r in rows) or 1
        return [{"value": r["value"], "share": r["amount"] / tot} for r in rows]

    def clean(t):
        return {"key": f'{t["platform"]}:{t["post_id"]}',
                "title": _short((t["title"] or "").split("\n")[0].strip()), "url": t["url"], "link": _link_text(t["url"]),
                "views": t["views"], "published": (t["published_at"] or "")[:10], "duration_s": t["duration_s"],
                "avg_view_s": t["avg_view_duration_s"]}

    m30 = dict(c.execute("""SELECT SUM(ig_views) ig_views, SUM(yt_views) yt_views, SUM(yt_watch_minutes)/60.0 yt_hours,
                            MIN(date) first_day,
                            MAX(CASE WHEN ig_views IS NOT NULL OR yt_views IS NOT NULL THEN date END) last_day
                            FROM silver_daily WHERE date >= date('now','-30 day')""").fetchone())
    reels = _latest_views(c, "p.platform='instagram' AND p.post_type='reel'")
    eng = [(r["likes"] or 0) + (r["comments"] or 0) + (r["shares"] or 0) + (r["saves"] or 0) for r in reels]
    eng_rate = [e / r["reach"] for e, r in zip(eng, reels) if r["reach"]]
    # Posts hidden from the kit (e.g. a reel whose comments turned negative); the next best fills in.
    try:
        hidden = set(json.loads(get_state("mediakit_hidden") or "[]"))
    except ValueError:
        hidden = set()
    ranked = sorted(reels, key=lambda r: r["views"], reverse=True)
    best_reels = [clean(r) for r in ranked if f'instagram:{r["post_id"]}' not in hidden][:3]
    all_films = sorted(_latest_views(c, "p.platform='youtube' AND p.post_type='long'"),
                       key=lambda f: f["published_at"], reverse=True)
    films = [clean(f) for f in all_films if f'youtube:{f["post_id"]}' not in hidden]
    hidden_items = [clean(x) for x in ranked + all_films if f'{x["platform"]}:{x["post_id"]}' in hidden]
    pillars = [dict(r) for r in c.execute("""SELECT pillar, COUNT(*) n FROM content_tags t JOIN posts p USING (platform, post_id)
                 WHERE p.post_type IN ('reel','short','long') AND pillar IS NOT NULL AND pillar != 'other'
                 GROUP BY pillar ORDER BY n DESC""")]
    ig_age = breakdown("instagram", "follower_age_30d", "accounts")
    ig, yt = latest("instagram"), latest("youtube")
    try:
        offers = json.loads(get_state("mediakit_offers") or "null") or DEFAULT_OFFERS
    except ValueError:
        offers = DEFAULT_OFFERS
    avg_view = [f["avg_view_s"] for f in films if f["avg_view_s"]]
    return {
        "as_of": max(ig.get("date") or "", yt.get("date") or ""),
        "name": get_state("mediakit_name") or get_state("channel_name") or DEFAULT_NAME,
        "bio": get_state("mediakit_bio") or DEFAULT_BIO,
        "contact": get_state("mediakit_contact") or "",
        "offers": offers,
        "handles": [],
        "followers": {"instagram": ig.get("followers"), "youtube": yt.get("followers")},
        "last_30d": m30,
        "reels": {"n": len(reels), "median_views": statistics.median([r["views"] for r in reels]) if reels else None,
                  "over_10k": sum(r["views"] > 10000 for r in reels), "best": max((r["views"] for r in reels), default=None),
                  "median_eng_rate": statistics.median(eng_rate) if eng_rate else None},
        "film_stats": {"n": len(films),
                       "avg_views": round(sum(f["views"] for f in films) / len(films)) if films else None,
                       "avg_view_s": sum(avg_view) / len(avg_view) if avg_view else None},
        "countries": {"ig_followers": breakdown("instagram", "follower_country_30d", "accounts")[:6],
                      "yt_views": breakdown("youtube", "country_90d", "views")[:6]},
        "ig_age": sorted(ig_age, key=lambda r: r["value"]),
        "ig_gender": breakdown("instagram", "follower_gender_30d", "accounts"),
        "best_reels": best_reels,
        "films": films,
        "hidden": hidden_items,
        "pillars": pillars,
    }

