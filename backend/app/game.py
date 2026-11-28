"""Game layer: turns real metrics into a character sheet (level, species, class, hex stats,
quests, badges). Every number is derived from measured data with a visible formula, so the
fun framing never hides what the data actually says.
"""
import math
from statistics import median

# ---------------------------------------------------------------- tuning (edit freely)
XP_WEIGHTS = {  # what one unit is worth in XP
    "views_per_100": 1,         # every 100 views, both platforms
    "ig_follower": 5,
    "yt_subscriber": 20,
    "long_watch_hour": 10,      # lifetime long-form watch hours
    "post": 10,                 # published reels/posts/videos (stories excluded)
}
LEVEL_K = 20                     # xp needed for level L = LEVEL_K * L^2

SPECIES = [  # evolution stage by total audience (IG followers + YT subs)
    (0, "Egg", "Unhatched. Every channel starts here."),
    (500, "Newcomer", "A small, real audience is forming."),
    (5_000, "Rising creator", "Content is reaching a growing audience."),
    (25_000, "Established creator", "A substantial audience is taking shape."),
    (100_000, "Leading creator", "A large and engaged audience."),
]
CLASSES = {
    "educational": ("Teacher", "Makes useful ideas easier to understand."),
    "entertainment": ("Storyteller", "Keeps viewers interested through stories and humor."),
    "behind_the_scenes": ("Maker", "Shows the process behind the finished work."),
    "personal_story": ("Observer", "Shares experiences and a distinct point of view."),
}
MOVES = {  # one per tagging.HOOK_TYPES key (except "unclear"); a test keeps them in step
    "cost_or_challenge": "The Gambit", "series_episode": "Chapter Strike", "bold_claim": "War Cry",
    "curiosity_gap": "Smoke Bomb", "place_reveal": "Unveil", "question": "Riddle",
    "honest_confession": "Open Hand", "humor": "Jester's Feint", "how_to": "Field Manual",
    "story_opener": "Campfire Tale", "surprising_fact": "Lightning Fact", "list_or_ranking": "Ranked Strike",
    "myth_or_mistake": "Myth Breaker", "warning": "Warning Shot", "comparison": "The Duel",
    "review_or_test": "Trial by Fire", "transformation": "Metamorphosis", "relatable_pov": "Mirror Image",
    "audience_callout": "Rallying Call", "emotional": "Heartstring", "trend_format": "Wave Rider",
    "announcement": "Herald's Horn",
}
STAT_TARGETS = {"reach": 20_000, "resonance": 40, "retention": 0.5, "pull": 5, "bridge": 2, "consistency": 24}


def _one(c, sql, args=()):
    r = c.execute(sql, args).fetchone()
    return r[0] if r else None


def _clamp(x):
    return max(0, min(100, round(x)))


def _latest_followers(c, platform):
    return _one(c, "SELECT followers FROM account_daily WHERE platform=? AND followers IS NOT NULL "
                   "ORDER BY date DESC LIMIT 1", (platform,)) or 0


def _latest_post_metrics(c):
    return c.execute(
        """SELECT p.platform, p.post_id, p.post_type, p.published_at, p.duration_s, t.pillar, t.hook_type,
                  t.location, m.views, m.saves, m.shares, m.reach, m.avg_view_duration_s, m.watch_minutes
           FROM posts p
           LEFT JOIN content_tags t USING (platform, post_id)
           LEFT JOIN post_metrics_daily m ON m.platform = p.platform AND m.post_id = p.post_id
                AND m.date = (SELECT MAX(date) FROM post_metrics_daily x
                              WHERE x.platform = p.platform AND x.post_id = p.post_id)
           WHERE p.post_type != 'story'""").fetchall()


def compute_xp(c, posts) -> dict:
    ig_views = sum(p["views"] or 0 for p in posts if p["platform"] == "instagram")
    yt_views = _one(c, "SELECT total_views FROM account_daily WHERE platform='youtube' AND total_views IS NOT NULL "
                       "ORDER BY date DESC LIMIT 1") or 0
    long_hours = sum((p["watch_minutes"] or 0) for p in posts if p["post_type"] == "long") / 60
    parts = {
        "views": (ig_views + yt_views) / 100 * XP_WEIGHTS["views_per_100"],
        "ig_followers": _latest_followers(c, "instagram") * XP_WEIGHTS["ig_follower"],
        "yt_subscribers": _latest_followers(c, "youtube") * XP_WEIGHTS["yt_subscriber"],
        "long_watch_hours": long_hours * XP_WEIGHTS["long_watch_hour"],
        "posts": len(posts) * XP_WEIGHTS["post"],
    }
    xp = sum(parts.values())
    level = int(math.sqrt(xp / LEVEL_K))
    cur, nxt = LEVEL_K * level ** 2, LEVEL_K * (level + 1) ** 2
    return {"xp": round(xp), "level": level, "level_floor_xp": cur, "next_level_xp": nxt,
            "progress": (xp - cur) / (nxt - cur) if nxt > cur else 0,
            "breakdown": [{"source": k, "xp": round(v)} for k, v in parts.items()],
            "weights": XP_WEIGHTS, "formula": f"level = floor(sqrt(xp / {LEVEL_K}))"}


def compute_stats(c, posts) -> list[dict]:
    reels = sorted([p for p in posts if p["platform"] == "instagram" and p["post_type"] == "reel"
                    and p["views"] is not None], key=lambda p: p["published_at"] or "", reverse=True)[:20]
    longs = [p for p in posts if p["post_type"] == "long" and p["views"]]
    stats = []

    v = median([p["views"] for p in reels]) if reels else 0
    stats.append(dict(key="reach", label="Reach", value=v, unit="median views, last 20 reels",
                      score=_clamp(100 * math.log10(max(v, 100) / 100) / math.log10(STAT_TARGETS["reach"] / 100)),
                      target=STAT_TARGETS["reach"], n=len(reels),
                      formula="log scale: 100 views = 0, 20K views = 100"))

    reach = sum(p["reach"] or 0 for p in reels)
    ss = sum((p["saves"] or 0) + (p["shares"] or 0) for p in reels)
    x = 1000 * ss / reach if reach else 0
    stats.append(dict(key="resonance", label="Resonance", value=round(x, 1), unit="saves+shares per 1K reach, last 20 reels",
                      score=_clamp(100 * x / STAT_TARGETS["resonance"]), target=STAT_TARGETS["resonance"],
                      n=len(reels), formula="linear: 40 per 1K reach = 100"))

    num = sum((p["avg_view_duration_s"] or 0) * p["views"] for p in longs)
    den = sum((p["duration_s"] or 0) * p["views"] for p in longs)
    x = num / den if den else 0
    stats.append(dict(key="retention", label="Retention", value=round(100 * x, 1), unit="% of long-form video watched (view-weighted)",
                      score=_clamp(100 * x / STAT_TARGETS["retention"]), target=50, n=len(longs),
                      formula="linear: 50% average watched = 100"))

    r = c.execute("SELECT SUM(subs_gained - subs_lost), SUM(views), SUM(instagram_views) FROM gold_video_sources").fetchone()
    net, ytv, igv = (r[0] or 0), (r[1] or 0), (r[2] or 0)
    x = 1000 * net / ytv if ytv else 0
    stats.append(dict(key="pull", label="Pull", value=round(x, 2), unit="net YouTube subs per 1K views",
                      score=_clamp(100 * x / STAT_TARGETS["pull"]), target=STAT_TARGETS["pull"], n=None,
                      formula="linear: 5 subs per 1K views = 100"))

    ig_reel_views = sum(p["views"] or 0 for p in posts if p["platform"] == "instagram")
    x = 1000 * igv / ig_reel_views if ig_reel_views else 0
    stats.append(dict(key="bridge", label="Bridge", value=round(x, 2), unit="YouTube views from Instagram per 1K IG views",
                      score=_clamp(100 * x / STAT_TARGETS["bridge"]), target=STAT_TARGETS["bridge"], n=None,
                      formula="linear: 2 per 1K = 100. Lifetime; YouTube only reports referrers it can see"))

    n = _one(c, """SELECT SUM(CASE WHEN post_type='long' THEN 3 ELSE 1 END) FROM posts
                   WHERE post_type IN ('reel','post','carousel','long') AND published_at >= date('now','-56 day')""") or 0
    stats.append(dict(key="consistency", label="Consistency", value=n, unit="posts in last 8 weeks (long-form video = 3)",
                      score=_clamp(100 * n / STAT_TARGETS["consistency"]), target=STAT_TARGETS["consistency"], n=None,
                      formula="linear: 3 per week = 100"))
    return stats


def _country(loc):
    return (loc or "").split(" / ")[0].strip() or None


CLASS_MIN_POSTS, MOVE_MIN_POSTS = 8, 4
VIDEO_FORMATS = ("reel", "short", "long")


def _best_by(posts, field: str, allowed, min_n: int) -> dict | None:
    """Best tag value by median *views index* across all video formats, where index = a post's views
    divided by the median views of its own platform + format. Raw views can't be compared across
    formats (a typical reel gets far more views than a typical long-form video), the index can."""
    vids = [p for p in posts if p["post_type"] in VIDEO_FORMATS and p["views"] is not None]
    groups: dict[tuple, list] = {}
    for p in vids:
        groups.setdefault((p["platform"], p["post_type"]), []).append(p["views"])
    typical = {k: median(v) for k, v in groups.items()}
    by_value: dict[str, list] = {}
    for p in vids:
        base = typical[(p["platform"], p["post_type"])]
        if p[field] in allowed and base > 0:
            by_value.setdefault(p[field], []).append(p["views"] / base)
    ranked = [{"value": k, "n": len(v), "index": median(v)} for k, v in by_value.items() if len(v) >= min_n]
    return max(ranked, key=lambda r: r["index"]) if ranked else None


def compute_identity(c, posts, stats) -> dict:
    audience = _latest_followers(c, "instagram") + _latest_followers(c, "youtube")
    stage_i = max(i for i, s in enumerate(SPECIES) if audience >= s[0])
    stage = SPECIES[stage_i]
    nxt = SPECIES[stage_i + 1] if stage_i + 1 < len(SPECIES) else None

    ig_v = sum(p["views"] or 0 for p in posts if p["platform"] == "instagram")
    yt_v = sum(p["views"] or 0 for p in posts if p["platform"] == "youtube")
    form = "Reelborn" if ig_v > 3 * yt_v else ("Screenborn" if yt_v > 3 * ig_v else "Dual-Realm")

    best_p = _best_by(posts, "pillar", CLASSES, CLASS_MIN_POSTS)
    best_h = _best_by(posts, "hook_type", MOVES, MOVE_MIN_POSTS)

    countries: dict[str, int] = {}
    for p in posts:
        k = _country(p["location"])
        if k:
            countries[k] = countries.get(k, 0) + 1
    affinity = sorted(countries.items(), key=lambda kv: -kv[1])[:3]

    strong = max(stats, key=lambda s: s["score"])
    weak = min(stats, key=lambda s: s["score"])
    cls = CLASSES.get(best_p["value"]) if best_p else (
        "Drifter", f"Class unlocks once one content type has {CLASS_MIN_POSTS}+ tagged videos (reels, Shorts or long-form).")
    move = MOVES.get(best_h["value"]) if best_h else None
    lore = (f"A {form} {stage[1]} of the {cls[0]} class. {cls[1]} "
            f"Strongest at {strong['label']} ({strong['score']}/100), weakest at {weak['label']} ({weak['score']}/100)"
            + (f"; signature move: {move}." if move else ".")
            + (f" Most at home in {affinity[0][0]}." if affinity else ""))
    return {
        "name": _channel_name(), "title": f"{form} {stage[1]}",
        "species": {"name": stage[1], "description": stage[2], "audience": audience,
                    "next": {"name": nxt[1], "at": nxt[0]} if nxt else None},
        "form": {"name": form, "why": f"Instagram {ig_v:,} vs YouTube {yt_v:,} lifetime post views"},
        "class": {"name": cls[0], "description": cls[1],
                  "why": (f"strongest content type across reels, Shorts and long-form: {best_p['value']} "
                          f"({best_p['index']:.2f}× your typical views for each format, n={best_p['n']})") if best_p else None},
        "signature_move": {"name": move, "why": f"strongest hook with {MOVE_MIN_POSTS}+ videos: {best_h['value']} "
                           f"({best_h['index']:.2f}× your typical views for each format, n={best_h['n']})"} if best_h else None,
        "affinity": [{"country": k, "posts": v} for k, v in affinity],
        "strongest": strong["key"], "weakest": weak["key"],
        "lore": lore,
        "basis": "Derived from measured metrics + Claude's content tags (tags are Claude's judgement).",
    }


def _channel_name() -> str:
    from .prefs import get
    return get("channel_name") or "Creator"


def compute_quests(c) -> dict:
    main = []
    from .goals import CATALOG, name

    for g in c.execute("SELECT * FROM gold_goals WHERE target IS NOT NULL"):
        has_pace = CATALOG.get(g["key"], {}).get("pace", False)
        main.append({"key": g["key"], "title": f"Reach {g['target']:,.0f} {name(g['key'])}",
                     "current": g["current"], "target": g["target"], "baseline": g["baseline"],
                     "baseline_date": g["baseline_date"],
                     "progress": min((g["current"] or 0) / g["target"], 1), "eta": g["projected_date"] if has_pace else None,
                     "pace_per_day": g["pace_per_day"] if has_pace else None, "note": g["note"],
                     "done": bool(g["achieved_at"]),
                     "reward": "Audience milestone" if g["key"] in ("ig_followers", "yt_subscribers") else "Creator milestone"})
    if any(q["key"] == "ig_followers" for q in main):
        return {"main": main, "side": _side_quests(c)}
    f = _latest_followers(c, "instagram")
    nxt = next(m for m in [1_500, 2_500, 5_000, 10_000, 25_000, 50_000, 100_000, 10**9] if m > f)
    main.append({"key": "ig_next", "title": f"Grow Instagram to {nxt:,} followers", "current": f, "target": nxt,
                 "baseline": f, "progress": f / nxt, "eta": None, "pace_per_day": None,
                 "note": "next round milestone (no target set in goals)", "reward": f"Unlocks the {nxt:,} badge"})
    return {"main": main, "side": _side_quests(c)}


def _side_quests(c) -> list[dict]:
    side = []
    def add(title, done, detail):
        side.append({"title": title, "done": bool(done), "detail": detail})
    longs = _one(c, "SELECT COUNT(*) FROM posts WHERE post_type='long' AND published_at >= date('now','start of month')") or 0
    add("Publish a long-form video this month", longs, f"{longs} this month. Long-form videos bring ~13x more subs per view.")
    taps = _one(c, """SELECT COALESCE(SUM(value),0) FROM post_metrics_extra e JOIN posts p USING (platform, post_id)
                      WHERE e.metric='link_clicks' AND p.published_at >= date('now','-30 day')""") or 0
    add("Get a tap on a YouTube link sticker (30 days)", taps, f"{taps:.0f} link-sticker taps captured")
    big = _one(c, """SELECT COUNT(*) FROM silver_post_age WHERE platform='instagram' AND post_type='reel'
                     AND published >= date('now','-30 day') AND views_latest >= 10000""") or 0
    add("Land a 10K+ reel (30 days)", big, f"{big} reels over 10K in the last 30 days")
    ext = _one(c, "SELECT COALESCE(SUM(yt_external_views),0) FROM silver_daily WHERE date >= date('now','-30 day')") or 0
    add("Send 50 outside visitors to YouTube (30 days)", ext >= 50, f"{ext:.0f} views from outside sites")
    themed = _one(c, """SELECT COUNT(*) FROM posts p JOIN content_tags t USING (platform, post_id)
                        WHERE t.pillar IS NOT NULL AND t.pillar != 'other'
                          AND p.published_at >= date('now','-30 day')""") or 0
    add("Publish a themed post (30 days)", themed, f"{themed} posts with a content pillar")
    return side


def compute_badges(c, posts) -> list[dict]:
    ig = [p for p in posts if p["platform"] == "instagram" and p["post_type"] == "reel" and p["views"]]
    best = max((p["views"] for p in ig), default=0)
    over10k = sum(p["views"] > 10_000 for p in ig)
    longs = sum(p["post_type"] == "long" for p in posts)
    subs, fol = _latest_followers(c, "youtube"), _latest_followers(c, "instagram")
    themed = sum(bool(p["pillar"] and p["pillar"] != "other") for p in posts)
    countries = len({_country(p["location"]) for p in posts if _country(p["location"])})
    hours = _one(c, "SELECT current FROM gold_goals WHERE key='yt_watch_hours'") or 0

    def b(key, name, desc, cur, goal):
        return {"key": key, "name": name, "description": desc, "unlocked": cur >= goal,
                "current": cur, "goal": goal, "progress": min(1, cur / goal) if goal else 1}
    return [
        b("viral", "Viral", "A reel past 100K views", best, 100_000),
        b("six_shooter", "Six Shooter", "Six reels over 10K", over10k, 6),
        b("filmmaker", "Filmmaker", "Publish 2 long-form videos", longs, 2),
        b("auteur", "Auteur", "Publish 10 long-form videos", longs, 10),
        b("centurion", "Centurion", "100 YouTube subscribers", subs, 100),
        b("thousand_strong", "Thousand Strong", "1,000 YouTube subscribers", subs, 1_000),
        b("ig_1k", "First Thousand", "1,000 Instagram followers", fol, 1_000),
        b("ig_5k", "Five Thousand", "5,000 Instagram followers", fol, 5_000),
        b("ig_10k", "Ten Thousand", "10,000 Instagram followers", fol, 10_000),
        b("themed_posts", "Theme finder", "Tag 5 posts with a content pillar", themed, 5),
        b("globetrotter", "Globetrotter", "Posts from 5 countries", countries, 5),
        b("hundred_hours", "Hundred Hours", "100 long-form watch hours (12 months)", round(hours), 100),
        b("watch_1000", "1,000 watch hours", "1,000 long-form watch hours", round(hours), 1_000),
    ]


def character(c) -> dict:
    posts = _latest_post_metrics(c)
    stats = compute_stats(c, posts)
    return {"xp": compute_xp(c, posts), "stats": stats, "identity": compute_identity(c, posts, stats),
            "quests": compute_quests(c), "badges": compute_badges(c, posts)}
