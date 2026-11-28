"""YouTube ingestion: account snapshot, daily analytics, video list + per-video counters."""
import json
import re
from datetime import date, timedelta

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from ..config import YOUTUBE_SCOPES
from ..credentials import get_secret, set_secret
from ..db import connect
from ..raw import yt_exec

PLATFORM = "youtube"


def get_credentials() -> Credentials:
    saved = get_secret("youtube_credentials")
    if not saved:
        raise RuntimeError("YouTube is not connected. Open Content Analytics > Setup to connect it.")
    creds = Credentials.from_authorized_user_info(json.loads(saved), YOUTUBE_SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            raise RuntimeError("YouTube access expired or was revoked. Reconnect it from Content Analytics > Setup.") from e
        set_secret("youtube_credentials", creds.to_json())
    return creds


def _duration_seconds(iso: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _chunks(items, n):
    for i in range(0, len(items), n):
        yield items[i : i + n]


def _query(yta, **kw):
    return yt_exec(yta.reports().query(ids="channel==MINE", **kw))


def ingest_video_analytics(yta, today: str) -> int:
    """Lifetime watch minutes + avg view duration per video, onto today's snapshot row."""
    rep = _query(
        yta, startDate="2020-01-01", endDate=today, dimensions="video",
        metrics="views,estimatedMinutesWatched,averageViewDuration", sort="-views", maxResults=200,
    )
    rows = rep.get("rows", [])
    with connect() as c:
        for vid, _views, mins, avgdur in rows:
            c.execute(
                """UPDATE post_metrics_daily SET watch_minutes=?, avg_view_duration_s=?
                   WHERE platform=? AND post_id=? AND date=?""",
                (mins, avgdur, PLATFORM, vid, today),
            )
    return len(rows)


def ingest_film_daily(yta, today: str) -> int:
    """Long films only: views, watch minutes and subs per day since publish (launch tracker + runway).
    Re-fetches the whole history each run: YouTube revises recent days, and it's one call per film."""
    with connect() as c:
        films = c.execute("""SELECT post_id, date(published_at) FROM posts
                             WHERE platform=? AND post_type='long'""", (PLATFORM,)).fetchall()
    n = 0
    for vid, published in films:
        rep = _query(yta, startDate=published, endDate=today, dimensions="day", filters=f"video=={vid}",
                     metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost", sort="day")
        with connect() as c:
            for day, views, mins, sg, sl in rep.get("rows", []):
                c.execute("""INSERT INTO film_daily (post_id, date, views, watch_minutes, subs_gained, subs_lost)
                             VALUES (?,?,?,?,?,?)
                             ON CONFLICT(post_id, date) DO UPDATE SET views=excluded.views,
                               watch_minutes=excluded.watch_minutes, subs_gained=excluded.subs_gained,
                               subs_lost=excluded.subs_lost""", (vid, day, views, mins, sg, sl))
                n += 1
    return n


def ingest_retention(yta, today: str) -> int:
    """Audience retention curve per video (latest overwrites previous)."""
    with connect() as c:
        vids = c.execute(
            "SELECT post_id, published_at FROM posts WHERE platform=?", (PLATFORM,)
        ).fetchall()
    done = 0
    for v in vids:
        try:
            rep = _query(
                yta, startDate=v["published_at"][:10], endDate=today,
                dimensions="elapsedVideoTimeRatio",
                metrics="audienceWatchRatio,relativeRetentionPerformance",
                filters=f"video=={v['post_id']}",
            )
        except HttpError:
            continue  # too little data for this video
        rows = rep.get("rows", [])
        if not rows:
            continue
        with connect() as c:
            c.execute("DELETE FROM retention_curves WHERE platform=? AND post_id=?", (PLATFORM, v["post_id"]))
            c.executemany(
                """INSERT INTO retention_curves
                   (platform, post_id, elapsed_ratio, audience_watch_ratio, relative_retention, captured_at)
                   VALUES (?,?,?,?,?,?)""",
                [(PLATFORM, v["post_id"], r[0], r[1], r[2], today) for r in rows],
            )
        done += 1
    return done


def ingest_audience(yta, today: str) -> int:
    """Trailing-90-day breakdowns, stored as a snapshot dated today."""
    start = (date.today() - timedelta(days=90)).isoformat()
    specs = [
        ("traffic_source_90d", dict(dimensions="insightTrafficSourceType",
                                    metrics="views,estimatedMinutesWatched", sort="-views")),
        # Which external sites (e.g. instagram) send viewers to YouTube
        ("ext_url_90d", dict(dimensions="insightTrafficSourceDetail",
                             metrics="views,estimatedMinutesWatched",
                             filters="insightTrafficSourceType==EXT_URL", sort="-views", maxResults=25)),
        ("country_90d", dict(dimensions="country", metrics="views,estimatedMinutesWatched",
                             sort="-views", maxResults=25)),
        ("age_gender_90d", dict(dimensions="ageGroup,gender", metrics="viewerPercentage")),
    ]
    n, failed = 0, []
    for name, kw in specs:
        try:
            rep = _query(yta, startDate=start, endDate=today, **kw)
        except HttpError as e:
            failed.append(f"{name} (HTTP {e.resp.status})")
            continue
        nd = len(kw["dimensions"].split(","))
        metrics = [h["name"] for h in rep["columnHeaders"][nd:]]
        with connect() as c:
            c.execute(
                "DELETE FROM audience_breakdown WHERE platform=? AND date=? AND dimension=?",
                (PLATFORM, today, name),
            )
            for row in rep.get("rows", []):
                value = "|".join(str(x) for x in row[:nd])
                for m, amount in zip(metrics, row[nd:]):
                    c.execute(
                        """INSERT OR REPLACE INTO audience_breakdown
                           (platform, date, dimension, value, metric, amount) VALUES (?,?,?,?,?,?)""",
                        (PLATFORM, today, name, value, m, amount),
                    )
                    n += 1
    if failed:
        return f"{n} [FAILED: {', '.join(failed)}]"
    return n


def ingest_daily_breakdowns(yta, today: str, backfill_days: int) -> int:
    """Per-day views/watch minutes by content type (shorts vs long-form, 365+ days, for the
    trailing-12-month monetization number) and by traffic source (EXT_URL = outside sites)."""
    specs = [("ct", "creatorContentType", max(backfill_days, 400)),
             ("src", "insightTrafficSourceType", backfill_days)]
    n = 0
    for tag, dim, days in specs:
        start = (date.today() - timedelta(days=days)).isoformat()
        rep = _query(yta, startDate=start, endDate=today, dimensions=f"day,{dim}",
                     metrics="views,estimatedMinutesWatched")
        rows = rep.get("rows", [])
        with connect() as c:
            # Days with no row for a type mean zero; clear the window first so stale values go.
            c.execute("DELETE FROM account_metrics_daily WHERE platform=? AND date>=? AND metric LIKE ?",
                      (PLATFORM, start, f"%:{tag}:%"))
            c.executemany(
                """INSERT OR REPLACE INTO account_metrics_daily (platform, date, metric, value)
                   VALUES (?,?,?,?)""",
                [(PLATFORM, day, f"{m}:{tag}:{val}", amount)
                 for day, val, views, mins in rows
                 for m, amount in (("views", views), ("watch_minutes", mins))],
            )
        n += len(rows)
    return n


def ingest_video_sources(yta, today: str) -> str:
    """Lifetime per-video subscribers gained/lost + shares (every run), and per-video traffic
    sources + external referrers (2 calls per video, so only once per day)."""
    rep = _query(yta, startDate="2020-01-01", endDate=today, dimensions="video",
                 metrics="views,subscribersGained,subscribersLost,shares", sort="-views", maxResults=200)
    with connect() as c:
        for vid, _views, gained, lost, shares in rep.get("rows", []):
            c.execute("UPDATE post_metrics_daily SET shares=? WHERE platform=? AND post_id=? AND date=?",
                      (shares, PLATFORM, vid, today))
            c.executemany(
                """INSERT INTO post_metrics_extra (platform, post_id, date, metric, value) VALUES (?,?,?,?,?)
                   ON CONFLICT(platform, post_id, date, metric) DO UPDATE SET value=excluded.value""",
                [(PLATFORM, vid, today, "subscribers_gained", gained),
                 (PLATFORM, vid, today, "subscribers_lost", lost)])
        done = {r[0] for r in c.execute(
            "SELECT DISTINCT post_id FROM post_metrics_extra WHERE platform=? AND date=? AND metric LIKE 'src:%'",
            (PLATFORM, today))}
    todo = [r[0] for r in rep.get("rows", []) if r[0] not in done]
    failed = 0
    for vid in todo:
        try:
            src = _query(yta, startDate="2020-01-01", endDate=today, dimensions="insightTrafficSourceType",
                         metrics="views,estimatedMinutesWatched", filters=f"video=={vid}")
            ext = _query(yta, startDate="2020-01-01", endDate=today, dimensions="insightTrafficSourceDetail",
                         metrics="views,estimatedMinutesWatched", sort="-views", maxResults=25,
                         filters=f"video=={vid};insightTrafficSourceType==EXT_URL")
        except HttpError:
            failed += 1
            continue
        rows = [(PLATFORM, vid, today, f"{m}:src:{t}", v) for t, views, mins in src.get("rows", [])
                for m, v in (("views", views), ("watch_minutes", mins))]
        rows += [(PLATFORM, vid, today, f"views:ext:{d}", views) for d, views, _mins in ext.get("rows", [])]
        with connect() as c:
            c.execute("""DELETE FROM post_metrics_extra WHERE platform=? AND post_id=? AND date=?
                         AND (metric LIKE '%:src:%' OR metric LIKE 'views:ext:%')""", (PLATFORM, vid, today))
            c.executemany("INSERT INTO post_metrics_extra (platform, post_id, date, metric, value) VALUES (?,?,?,?,?)",
                          rows)
    return (f"{len(rep.get('rows', []))} videos subs, {len(todo) - failed} videos sources"
            + (f" ({failed} FAILED)" if failed else ""))


def ingest(backfill_days: int = 90) -> str:
    creds = get_credentials()
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    yta = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
    today = date.today().isoformat()

    # 1) Account snapshot
    ch = yt_exec(yt.channels().list(part="snippet,statistics,contentDetails", mine=True))["items"][0]
    stats = ch["statistics"]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    with connect() as c:
        c.execute(
            """INSERT INTO account_daily (platform, date, followers, total_views, total_posts)
               VALUES (?,?,?,?,?)
               ON CONFLICT(platform, date) DO UPDATE SET
                 followers=excluded.followers,
                 total_views=excluded.total_views,
                 total_posts=excluded.total_posts""",
            (PLATFORM, today, int(stats.get("subscriberCount", 0)),
             int(stats.get("viewCount", 0)), int(stats.get("videoCount", 0))),
        )

    # 2) Daily analytics (views, watch time, subs gained/lost)
    start = (date.today() - timedelta(days=backfill_days)).isoformat()
    rep = yt_exec(yta.reports().query(
        ids="channel==MINE", startDate=start, endDate=today, dimensions="day", sort="day",
        metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost,averageViewDuration",
    ))
    with connect() as c:
        for day, views, mins, gained, lost, avgdur in rep.get("rows", []):
            c.execute(
                """INSERT INTO account_daily
                     (platform, date, views, watch_minutes, subs_gained, subs_lost, avg_view_duration_s)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(platform, date) DO UPDATE SET
                     views=excluded.views, watch_minutes=excluded.watch_minutes,
                     subs_gained=excluded.subs_gained, subs_lost=excluded.subs_lost,
                     avg_view_duration_s=excluded.avg_view_duration_s""",
                (PLATFORM, day, views, mins, gained, lost, avgdur),
            )

    # 3) All uploads -> posts + today's counters
    video_ids, page = [], None
    while True:
        resp = yt_exec(yt.playlistItems().list(
            part="contentDetails", playlistId=uploads, maxResults=50, pageToken=page
        ))
        video_ids += [i["contentDetails"]["videoId"] for i in resp["items"]]
        page = resp.get("nextPageToken")
        if not page:
            break

    n_posts = 0
    with connect() as c:
        for batch in _chunks(video_ids, 50):
            vids = yt_exec(yt.videos().list(part="snippet,contentDetails,statistics", id=",".join(batch)))
            for v in vids["items"]:
                sn, st = v["snippet"], v.get("statistics", {})
                dur = _duration_seconds(v["contentDetails"]["duration"])
                thumbs = sn.get("thumbnails", {})
                thumb = (thumbs.get("high") or thumbs.get("default") or {}).get("url")
                c.execute(
                    """INSERT INTO posts (platform, post_id, title, caption, url, post_type,
                                          published_at, duration_s, thumbnail_url)
                       VALUES (?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(platform, post_id) DO UPDATE SET
                         title=excluded.title, caption=excluded.caption,
                         duration_s=excluded.duration_s, thumbnail_url=excluded.thumbnail_url""",
                    (PLATFORM, v["id"], sn["title"], sn.get("description"),
                     f"https://www.youtube.com/watch?v={v['id']}",
                     "short" if dur <= 180 else "long", sn["publishedAt"], dur, thumb),
                )
                c.execute(
                    """INSERT INTO post_metrics_daily (platform, post_id, date, views, likes, comments)
                       VALUES (?,?,?,?,?,?)
                       ON CONFLICT(platform, post_id, date) DO UPDATE SET
                         views=excluded.views, likes=excluded.likes, comments=excluded.comments""",
                    (PLATFORM, v["id"], today, int(st.get("viewCount", 0)),
                     int(st.get("likeCount", 0)), int(st.get("commentCount", 0))),
                )
                n_posts += 1
    title = ch["snippet"]["title"]
    extra = []
    for label, fn in [("video analytics", ingest_video_analytics),
                      ("long-form day rows", ingest_film_daily),
                      ("retention curves", ingest_retention),
                      ("audience rows", ingest_audience),
                      ("daily breakdown rows", lambda y, t: ingest_daily_breakdowns(y, t, backfill_days)),
                      ("", ingest_video_sources)]:
        try:
            extra.append(f"{fn(yta, today)} {label}".strip())
        except Exception as e:  # keep core data even if an extra report fails
            extra.append(f"{label} FAILED ({type(e).__name__}: {e})")
    return (f"channel '{title}': {stats.get('subscriberCount')} subs, {n_posts} videos, "
            f"{len(rep.get('rows', []))} analytics days, " + ", ".join(extra))
