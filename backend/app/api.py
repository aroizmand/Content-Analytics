"""Read API for the dashboard (+ the tag/link review writes). Run: python -m backend.serve"""
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import ai_review, alerts, claude_desktop, comments, experiments, game, goals, prefs, reports, runway, simple
from .config import APP_ID, DATA_DIR, FROZEN, REPO_ROOT, YOUTUBE_SCOPES
from .credentials import delete_secret, get_secret, set_secret
from .db import connect, get_state, init_db, set_state
from .tagging import HOOK_TYPES, PILLARS, month_spend

app = FastAPI(title="Content Analytics")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5174"], allow_methods=["*"], allow_headers=["*"])
init_db()

# Local-only hardening:
# - Host must be localhost/127.0.0.1 (blocks DNS-rebinding pages from reading the API).
# - Writes need the X-HQ-Client header. A custom header forces a CORS preflight, which other
#   websites fail, so a page you visit can't trigger refresh/review/debrief via localhost.
ALLOWED_HOSTS = {"localhost", "127.0.0.1"}
WRITE_HEADER = "x-hq-client"


@app.middleware("http")
async def local_only(request: Request, call_next):
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
    if host not in ALLOWED_HOSTS:
        return JSONResponse({"detail": "forbidden host"}, status_code=403)
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.headers.get(WRITE_HEADER) != "dashboard":
        return JSONResponse({"detail": "missing X-HQ-Client header"}, status_code=403)
    return await call_next(request)


class SecretInput(BaseModel):
    secret: str


class OAuthClientInput(BaseModel):
    client_config: dict


class GoalInput(BaseModel):
    target: float
    target_date: str | None = None


@app.get("/api/setup")
def setup_status():
    return {
        "instagram": bool(get_secret("instagram_token")),
        "youtube": bool(get_secret("youtube_credentials")),
        "youtube_client": bool(get_secret("youtube_oauth_client")),
        "youtube_comments": bool(get_secret("youtube_comments_api_key")),
        "claude": bool(get_secret("anthropic_api_key")),
    }


# ---------------------------------------------------------------- Claude Desktop (read-only MCP connection)
@app.get("/api/claude-desktop")
def claude_desktop_status():
    return {"installed": claude_desktop.installed(), "connected": claude_desktop.connected()}


@app.post("/api/claude-desktop")
def claude_desktop_connect():
    try:
        claude_desktop.register()
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return claude_desktop_status()


@app.delete("/api/claude-desktop")
def claude_desktop_disconnect():
    claude_desktop.unregister()
    return claude_desktop_status()


# ---------------------------------------------------------------- settings: goals + preferences
@app.get("/api/goals")
def goals_get():
    with connect() as c:
        return goals.overview(c)


@app.post("/api/goals/{key}")
def goal_set(key: str, body: GoalInput):
    try:
        with connect() as c:
            goals.set_goal(c, key, body.target, body.target_date)
            return goals.overview(c)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.delete("/api/goals/{key}")
def goal_remove(key: str):
    with connect() as c:
        if not goals.remove_goal(c, key):
            raise HTTPException(404, "No goal set for that metric.")
        return goals.overview(c)


@app.get("/api/preferences")
def preferences_get():
    return prefs.all_prefs()


@app.post("/api/preferences")
def preferences_save(body: dict):
    try:
        return prefs.save(body)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/api/setup/instagram")
def setup_instagram(body: SecretInput):
    token = body.secret.strip()
    if not token:
        raise HTTPException(422, "Paste the Instagram Page access token.")
    from .ingest.instagram import Graph, GraphConnectionError, _find_ig_user

    try:
        account_id = _find_ig_user(Graph(token))
    except GraphConnectionError:
        raise HTTPException(502, "Could not reach Meta. Check the internet connection and try again.")
    except (RuntimeError, ValueError):
        raise HTTPException(400, "Meta could not find the linked Instagram professional account. Check the token permissions and selected Page.")
    set_secret("instagram_token", token)
    return {"connected": True, "account_id": account_id}


@app.post("/api/setup/youtube/client")
def setup_youtube_client(body: OAuthClientInput):
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not isinstance(body.client_config.get("installed"), dict):
        raise HTTPException(422, "Choose the OAuth JSON file for a Google Desktop app.")
    try:
        InstalledAppFlow.from_client_config(body.client_config, YOUTUBE_SCOPES)
    except (KeyError, TypeError, ValueError):
        raise HTTPException(422, "That Google OAuth file is incomplete. Download the Desktop app JSON and try again.")
    set_secret("youtube_oauth_client", json.dumps(body.client_config))
    return {"configured": True}


@app.post("/api/setup/youtube/connect")
def setup_youtube_connect():
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    client_json = get_secret("youtube_oauth_client")
    if not client_json:
        raise HTTPException(409, "Choose your Google Desktop OAuth file first.")
    try:
        flow = InstalledAppFlow.from_client_config(json.loads(client_json), YOUTUBE_SCOPES)
        credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
        youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
        channels = youtube.channels().list(part="snippet", mine=True).execute().get("items", [])
    except HttpError:
        raise HTTPException(400, "Google could not connect this channel. Check the YouTube guide and try again.")
    if not channels:
        raise HTTPException(400, "Google authorized the login, but no YouTube channel was found for that account.")
    set_secret("youtube_credentials", credentials.to_json())
    return {"connected": True, "channel": channels[0]["snippet"]["title"]}


@app.post("/api/setup/youtube-comments")
def setup_youtube_comments(body: SecretInput):
    api_key = body.secret.strip()
    if not api_key:
        raise HTTPException(422, "Paste the YouTube Data API key.")
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    try:
        youtube = build("youtube", "v3", developerKey=api_key, cache_discovery=False)
        youtube.videos().list(part="id", chart="mostPopular", regionCode="US", maxResults=1).execute()
    except HttpError:
        raise HTTPException(400, "YouTube did not accept the key. Check that YouTube Data API v3 is enabled and the key is restricted to that API.")
    set_secret("youtube_comments_api_key", api_key)
    return {"configured": True}


@app.post("/api/setup/claude")
def setup_claude(body: SecretInput):
    import anthropic

    api_key = body.secret.strip()
    if not api_key:
        raise HTTPException(422, "Paste the Anthropic API key.")
    try:
        anthropic.Anthropic(api_key=api_key).models.list(limit=1)
    except anthropic.APIError:
        raise HTTPException(400, "Anthropic did not accept that key. Check it and try again.")
    set_secret("anthropic_api_key", api_key)
    return {"configured": True}


@app.delete("/api/setup/{service}")
def remove_setup_credential(service: str):
    if service == "instagram":
        delete_secret("instagram_token")
    elif service == "youtube":
        delete_secret("youtube_credentials")
        delete_secret("youtube_oauth_client")
    elif service == "youtube-comments":
        delete_secret("youtube_comments_api_key")
    elif service == "claude":
        delete_secret("anthropic_api_key")
    else:
        raise HTTPException(404, "Unknown connection.")
    return {"ok": True}


def rows(sql, args=()):
    with connect() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def one(sql, args=()):
    r = rows(sql, args)
    return r[0] if r else None


@app.get("/api/meta")
def meta():
    return {
        "app": APP_ID,  # lets the launcher tell this server apart from other apps on localhost
        "last_runs": rows("""SELECT platform, MAX(finished_at) finished_at, status FROM ingest_runs
                             WHERE id IN (SELECT MAX(id) FROM ingest_runs GROUP BY platform) GROUP BY platform"""),
        "ai_spend_month": month_spend(),
        "ai_budget": prefs.ai_budget(),
        "channel_name": prefs.get("channel_name"),
        "pending_review": one("""SELECT (SELECT COUNT(*) FROM content_tags WHERE reviewed=0) tags,
                                        (SELECT COUNT(*) FROM content_links WHERE reviewed=0) links"""),
        "token_note": "Meta may require you to refresh or reconnect Instagram access. Check Setup if a sync fails.",
    }


@app.get("/api/alerts")
def get_alerts():
    with connect() as c:
        return {"alerts": alerts.alerts(c), "follow_check": alerts.follow_check(c)}


@app.get("/api/simple")
def simple_mode():
    with connect() as c:
        return simple.simple(c)


@app.get("/api/character")
def character():
    with connect() as c:
        return game.character(c)


@app.get("/api/overview")
def overview():
    def latest(platform):
        return one("""SELECT date, followers, total_views, total_posts FROM account_daily
                      WHERE platform=? AND followers IS NOT NULL ORDER BY date DESC LIMIT 1""", (platform,))
    window = one("""SELECT SUM(yt_views) yt_views, SUM(yt_watch_minutes)/60.0 yt_watch_hours,
                           SUM(yt_subs_gained) yt_subs_gained, SUM(yt_subs_lost) yt_subs_lost,
                           SUM(yt_long_watch_minutes)/60.0 yt_long_hours,
                           SUM(ig_views) ig_views, SUM(ig_reach) ig_reach,
                           SUM(ig_follows) ig_follows, SUM(ig_unfollows) ig_unfollows
                    FROM silver_daily WHERE date >= date('now','-28 day')""")
    prev = one("""SELECT SUM(yt_views) yt_views, SUM(ig_views) ig_views, SUM(yt_subs_gained) yt_subs_gained
                  FROM silver_daily WHERE date >= date('now','-56 day') AND date < date('now','-28 day')""")
    return {"instagram": latest("instagram"), "youtube": latest("youtube"),
            "last_28d": window, "prev_28d": prev,
            "goals": [dict(g, name=goals.name(g["key"])) for g in rows("SELECT * FROM gold_goals")]}


@app.get("/api/timeseries")
def timeseries(days: int = 90):
    return rows("SELECT * FROM silver_daily WHERE date >= date('now', ?) ORDER BY date", (f"-{days} day",))


_POSTS_SQL = """
SELECT p.platform, p.post_id, p.post_type, p.title, substr(p.caption, 1, 400) caption, p.url, p.thumbnail_url,
       date(p.published_at) published, p.duration_s,
       m.views, m.likes, m.comments, m.shares, m.saves, m.reach, m.avg_view_duration_s, m.watch_minutes,
       t.hook_type, t.pillar, t.series, t.topic, t.location, t.has_youtube_cta, t.confidence, t.reviewed,
       a.views_d1, a.views_d7, a.views_d30
FROM posts p
LEFT JOIN content_tags t USING (platform, post_id)
LEFT JOIN silver_post_age a USING (platform, post_id)
LEFT JOIN post_metrics_daily m ON m.platform = p.platform AND m.post_id = p.post_id
     AND m.date = (SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform = p.platform AND x.post_id = p.post_id)
"""


def _rarity(items):
    """Loot rarity by views percentile within platform + format: top 5% legendary, next 15% epic, next 30% rare."""
    groups = {}
    for it in items:
        groups.setdefault((it["platform"], it["post_type"]), []).append(it)
    for g in groups.values():
        ranked = sorted(g, key=lambda x: x["views"] or 0, reverse=True)
        n = len(ranked)
        for i, it in enumerate(ranked):
            pct = (i + 1) / n
            it["rarity"] = ("legendary" if pct <= 0.05 else "epic" if pct <= 0.20
                            else "rare" if pct <= 0.50 else "common") if it["views"] is not None else "unknown"
            it["rank_in_format"], it["format_count"] = i + 1, n
    return items


@app.get("/api/posts")
def posts():
    return _rarity(rows(_POSTS_SQL + " WHERE p.post_type != 'story' ORDER BY p.published_at DESC"))


@app.get("/api/posts/{platform}/{post_id}")
def post_detail(platform: str, post_id: str):
    all_posts = {(p["platform"], p["post_id"]): p for p in posts()}
    p = all_posts.get((platform, post_id))
    if not p:
        p = one(_POSTS_SQL + " WHERE p.platform=? AND p.post_id=?", (platform, post_id))
    if not p:
        raise HTTPException(404, "post not found")
    p["history"] = rows("""SELECT date, views, views_gain, gap_days FROM silver_post_daily
                           WHERE platform=? AND post_id=? ORDER BY date""", (platform, post_id))
    p["retention"] = rows("""SELECT elapsed_ratio, audience_watch_ratio, relative_retention FROM retention_curves
                             WHERE platform=? AND post_id=? ORDER BY elapsed_ratio""", (platform, post_id))
    p["extra"] = rows("""SELECT metric, value FROM post_metrics_extra e WHERE platform=? AND post_id=?
                         AND date=(SELECT MAX(date) FROM post_metrics_extra x WHERE x.platform=e.platform
                                   AND x.post_id=e.post_id) ORDER BY value DESC""", (platform, post_id))
    p["verdict"] = one("SELECT verdict, likely_why, next_time, created_at FROM post_verdicts WHERE platform=? AND post_id=?",
                       (platform, post_id))
    if platform == "youtube":
        p["sources"] = one("SELECT * FROM gold_video_sources WHERE post_id=?", (post_id,))
        p["linked"] = rows("""SELECT l.ig_post_id post_id, 'instagram' platform FROM content_links l
                              WHERE l.yt_post_id=? AND l.source != 'rejected'""", (post_id,))
    else:
        p["linked"] = rows("""SELECT l.yt_post_id post_id, 'youtube' platform FROM content_links l
                              WHERE l.ig_post_id=? AND l.source != 'rejected'""", (post_id,))
    return p


@app.get("/api/patterns")
def patterns():
    return rows("SELECT * FROM gold_content_patterns ORDER BY platform, post_type, dimension, median_views DESC")


@app.get("/api/geo")
def geo():
    def breakdown(platform, dim, metric):
        return rows("""SELECT value, amount FROM audience_breakdown WHERE platform=? AND dimension=? AND metric=?
                       AND date=(SELECT MAX(date) FROM audience_breakdown WHERE platform=? AND dimension=?)
                       ORDER BY amount DESC""", (platform, dim, metric, platform, dim))
    content = rows("""SELECT t.location, COUNT(*) posts, SUM(m.views) views
                      FROM content_tags t JOIN posts p USING (platform, post_id)
                      LEFT JOIN post_metrics_daily m ON m.platform=p.platform AND m.post_id=p.post_id
                           AND m.date=(SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform=p.platform AND x.post_id=p.post_id)
                      WHERE t.location IS NOT NULL GROUP BY t.location ORDER BY posts DESC""")
    return {
        "ig_followers_country": breakdown("instagram", "follower_country_30d", "accounts"),
        "ig_engaged_country": breakdown("instagram", "engaged_country_this_month", "accounts"),
        "yt_views_country": breakdown("youtube", "country_90d", "views"),
        "ig_followers_city": breakdown("instagram", "follower_city_30d", "accounts"),
        "content_locations": content,
    }


@app.get("/api/audience")
def audience():
    def b(platform, dim, metric):
        return rows("""SELECT value, amount FROM audience_breakdown WHERE platform=? AND dimension=? AND metric=?
                       AND date=(SELECT MAX(date) FROM audience_breakdown WHERE platform=? AND dimension=?)""",
                    (platform, dim, metric, platform, dim))
    return {"ig_age": b("instagram", "follower_age_30d", "accounts"),
            "ig_gender": b("instagram", "follower_gender_30d", "accounts"),
            "yt_age_gender": b("youtube", "age_gender_90d", "viewerPercentage"),
            "yt_traffic": b("youtube", "traffic_source_90d", "views")}


@app.get("/api/bridge")
def bridge(days: int = 90):
    return {
        "daily": rows("SELECT * FROM gold_reel_to_youtube_daily WHERE date >= date('now', ?) ORDER BY date",
                      (f"-{days} day",)),
        "videos": rows("SELECT * FROM gold_video_sources ORDER BY views DESC"),
        "ext_referrers_90d": rows("""SELECT value, amount FROM audience_breakdown WHERE platform='youtube'
                                     AND dimension='ext_url_90d' AND metric='views'
                                     AND date=(SELECT MAX(date) FROM audience_breakdown WHERE dimension='ext_url_90d')
                                     ORDER BY amount DESC"""),
        "story_link_taps": one("""SELECT COALESCE(SUM(value),0) taps, COUNT(DISTINCT post_id) stories
                                  FROM post_metrics_extra WHERE metric='link_clicks'""")
    }


# ---------------------------------------------------------------- AI debriefs
@app.get("/api/debrief")
def debriefs():
    out = []
    for r in rows("SELECT month, review, partial, model, created_at FROM ai_reviews ORDER BY month DESC"):
        rv = json.loads(r.pop("review"))
        best = rv.get("best_post")
        if best:
            rv["best_post_detail"] = one("""SELECT platform, post_id, post_type, title, substr(caption, 1, 140) caption, url
                                            FROM posts WHERE post_id=?""", (best,))
        out.append({**r, **rv})
    return {"reviews": out, "current_month": datetime.now().strftime("%Y-%m"), "ai_spend_month": month_spend(),
            "ai_budget": prefs.ai_budget(), "weekly_content_hours": prefs.get("weekly_content_hours")}


@app.post("/api/debrief/{month}/generate")
def debrief_generate(month: str):
    if len(month) != 7 or month[4] != "-":
        raise HTTPException(400, "month must be YYYY-MM")
    try:
        msg = ai_review.write_review(month, force=True)
    except Exception as e:  # budget reached, API error
        raise HTTPException(409, str(e))
    return {"ok": True, "message": msg}


# ---------------------------------------------------------------- experiment log
@app.get("/api/experiments")
def experiments_list():
    with connect() as c:
        months = [r[0] for r in c.execute("SELECT month FROM ai_reviews ORDER BY month DESC")]
        return {"experiments": experiments.list_all(c), "debrief_months": months,
                "metrics": [{"key": k, "label": v[0], "unit": v[1], "kind": v[2], "description": v[3]}
                            for k, v in experiments.METRICS.items()],
                "rules": {"min_days": experiments.MIN_DAYS, "min_posts": experiments.MIN_POSTS,
                          "threshold": experiments.THRESHOLD}}


class ExperimentIn(BaseModel):
    title: str | None = None
    hypothesis: str | None = None
    metric: str | None = None
    status: str | None = None
    started_on: str | None = None
    ended_on: str | None = None
    notes: str | None = None


def _check_exp(e: ExperimentIn):
    if e.metric is not None and e.metric not in experiments.METRICS:
        raise HTTPException(400, "unknown metric")
    if e.status is not None and e.status not in ("planned", "running", "done", "dropped"):
        raise HTTPException(400, "bad status")
    for d in (e.started_on, e.ended_on):
        if d:
            try:
                datetime.strptime(d, "%Y-%m-%d")
            except ValueError:
                raise HTTPException(400, "dates must be YYYY-MM-DD")


@app.post("/api/experiments")
def experiment_create(e: ExperimentIn):
    _check_exp(e)
    if not (e.title or "").strip():
        raise HTTPException(400, "title required")
    with connect() as c:
        c.execute("INSERT INTO experiments (title, hypothesis, metric, source) VALUES (?,?,?, 'manual')",
                  (e.title.strip(), e.hypothesis, e.metric or experiments.guess_metric(f"{e.title} {e.hypothesis or ''}")))
    return {"ok": True}


@app.post("/api/experiments/import/{month}")
def experiment_import(month: str):
    with connect() as c:
        return {"added": experiments.import_from_debrief(c, month)}


@app.post("/api/experiments/{exp_id}")
def experiment_update(exp_id: int, e: ExperimentIn):
    _check_exp(e)
    fields = {k: v for k, v in e.model_dump().items() if k in e.model_fields_set}
    today = datetime.now().strftime("%Y-%m-%d")
    # Status changes fill in the dates unless given explicitly.
    if fields.get("status") == "running":
        fields.setdefault("started_on", today)
        fields.setdefault("ended_on", None)
    elif fields.get("status") == "done":
        fields.setdefault("ended_on", today)
    elif fields.get("status") == "planned":
        fields.update(started_on=None, ended_on=None)
    if not fields:
        return {"ok": True}
    with connect() as c:
        if not c.execute("SELECT 1 FROM experiments WHERE id=?", (exp_id,)).fetchone():
            raise HTTPException(404, "experiment not found")
        c.execute(f"UPDATE experiments SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?", (*fields.values(), exp_id))
    return {"ok": True}


# ---------------------------------------------------------------- watch-hours runway + film launches
@app.get("/api/runway")
def runway_get(films_per_year: float | None = None, views_x: float | None = None,
               retention_x: float | None = None, decay: float | None = None):
    def clamp(v, lo, hi):
        return None if v is None else max(lo, min(hi, v))
    with connect() as c:
        return runway.runway(c, films_per_year=clamp(films_per_year, 0, 104), views_x=clamp(views_x, 0.1, 50),
                             retention_x=clamp(retention_x, 0.1, 5), decay=clamp(decay, 0.1, 0.99))


@app.get("/api/launches")
def launches_get():
    with connect() as c:
        return runway.launches(c)


# ---------------------------------------------------------------- reports: timing, media kit, comments
@app.get("/api/timing")
def timing():
    with connect() as c:
        return reports.timing(c)


@app.get("/api/mediakit")
def mediakit():
    with connect() as c:
        return reports.mediakit(c)


class OfferIn(BaseModel):
    title: str
    desc: str = ""
    stat: str | None = None


class MediaKitIn(BaseModel):
    name: str | None = None
    bio: str | None = None
    contact: str | None = None
    offers: list[OfferIn] | None = None
    hide: str | None = None    # "platform:post_id" to leave out of "Watch my work"
    unhide: str | None = None


@app.post("/api/mediakit")
def mediakit_save(m: MediaKitIn):
    from .db import set_state
    if m.bio is not None:
        set_state("mediakit_bio", m.bio.strip()[:600])
    if m.contact is not None:
        set_state("mediakit_contact", m.contact.strip()[:200])
    if m.name is not None:
        set_state("mediakit_name", m.name.strip()[:80])
    if m.offers is not None:
        import json
        offers = [{"title": o.title.strip()[:60], "desc": o.desc.strip()[:300],
                   "stat": o.stat if o.stat in ("reel", "film", "repost") else None}
                  for o in m.offers[:6] if o.title.strip()]
        set_state("mediakit_offers", json.dumps(offers, ensure_ascii=False))
    if m.hide or m.unhide:
        import json
        from .db import get_state
        hidden = set(json.loads(get_state("mediakit_hidden") or "[]"))
        if m.hide:
            hidden.add(m.hide[:80])
        if m.unhide:
            hidden.discard(m.unhide)
        set_state("mediakit_hidden", json.dumps(sorted(hidden)))
    return {"ok": True}


@app.get("/api/comments")
def comments_get():
    with connect() as c:
        return comments.latest(c)


@app.post("/api/comments/analyze")
def comments_analyze(days: int = 365):
    try:
        return {"ok": True, "message": comments.analyze(days if days > 0 else None)}
    except Exception as e:  # budget reached, API error
        raise HTTPException(409, str(e))


# ---------------------------------------------------------------- refresh (runs the daily job)
_job: dict = {"proc": None, "started": None}


def _job_running() -> bool:
    p = _job["proc"]
    return p is not None and p.poll() is None


@app.get("/api/refresh")
def refresh_status():
    p = _job["proc"]
    return {"running": _job_running(), "started": _job["started"],
            "exit_code": None if p is None or _job_running() else p.returncode}


@app.post("/api/refresh")
def refresh_start():
    if not _job_running():
        (DATA_DIR / "logs").mkdir(exist_ok=True)
        log = open(DATA_DIR / "logs" / "run_daily.log", "a", encoding="utf-8")
        log.write(f"==== manual refresh {datetime.now():%Y-%m-%d %H:%M} ====\n")
        log.flush()
        # The packaged exe runs the job itself via --daily; a source checkout uses the module.
        cmd = [sys.executable, "--daily"] if FROZEN else [sys.executable, "-u", "-m", "backend.run_daily"]
        _job["proc"] = subprocess.Popen(
            cmd, cwd=REPO_ROOT, stdout=log, stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _job["started"] = datetime.now().isoformat(timespec="seconds")
    return refresh_status()


# ---------------------------------------------------------------- review (writes)
@app.get("/api/review")
def review():
    tags = rows(_POSTS_SQL.replace("LEFT JOIN content_tags", "JOIN content_tags") + " WHERE t.reviewed = 0 "
                "ORDER BY t.confidence")
    links = rows("""SELECT l.*, i.caption ig_caption, date(i.published_at) ig_date, i.url ig_url,
                           y.title yt_title, date(y.published_at) yt_date, y.url yt_url
                    FROM content_links l
                    JOIN posts i ON i.platform='instagram' AND i.post_id=l.ig_post_id
                    JOIN posts y ON y.platform='youtube' AND y.post_id=l.yt_post_id
                    WHERE l.reviewed = 0 ORDER BY l.confidence""")
    return {"tags": tags, "links": links, "hook_types": HOOK_TYPES, "pillars": PILLARS}


class TagReview(BaseModel):
    platform: str
    post_id: str
    hook_type: str
    pillar: str
    series: str | None = None
    topic: str | None = None
    location: str | None = None
    has_youtube_cta: bool = False


@app.post("/api/review/tag")
def review_tag(t: TagReview):
    if t.hook_type not in HOOK_TYPES or t.pillar not in PILLARS:
        raise HTTPException(400, "invalid hook_type or pillar")
    with connect() as c:
        n = c.execute("""UPDATE content_tags SET hook_type=?, pillar=?, series=?, topic=?, location=?, has_youtube_cta=?,
                                reviewed=1, tag_source='reviewed', updated_at=datetime('now')
                         WHERE platform=? AND post_id=?""",
                      (t.hook_type, t.pillar, t.series or None, t.topic or None, t.location or None,
                       int(t.has_youtube_cta), t.platform, t.post_id)).rowcount
    if not n:
        raise HTTPException(404, "tag not found")
    return {"ok": True}


class LinkReview(BaseModel):
    ig_post_id: str
    yt_post_id: str
    keep: bool


@app.post("/api/review/link")
def review_link(l: LinkReview):
    with connect() as c:
        if l.keep:
            c.execute("UPDATE content_links SET reviewed=1 WHERE ig_post_id=? AND yt_post_id=?", (l.ig_post_id, l.yt_post_id))
        else:
            c.execute("DELETE FROM content_links WHERE ig_post_id=? AND yt_post_id=?", (l.ig_post_id, l.yt_post_id))
            c.execute("""INSERT INTO content_links (ig_post_id, yt_post_id, confidence, source, reviewed)
                         VALUES (?,?,0,'rejected',1)""", (l.ig_post_id, l.yt_post_id))
    return {"ok": True}


# ---------------------------------------------------------------- built frontend
DIST = REPO_ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = DIST / path
        return FileResponse(f if path and f.is_file() and DIST in f.resolve().parents else DIST / "index.html")
