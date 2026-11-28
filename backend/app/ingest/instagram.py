"""Instagram ingestion via the Meta Graph API using a Facebook Login Page token.

Pulls: account snapshot, daily account insights (with catch-up), all media + per-post
insights, live stories (insights only exist for 24h), and audience demographics.
Metrics marked "in development" by Meta are requested separately so a failure
there does not lose the core numbers.
"""
from datetime import date, datetime, time, timedelta

import requests

from ..config import GRAPH_VERSION, INSTAGRAM_USER_ID
from ..credentials import get_secret
from ..db import connect, set_state
from ..raw import record

PLATFORM = "instagram"
BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"

# Daily account metrics (period=day, metric_type=total_value).
ACCOUNT_METRICS = ["reach", "views", "accounts_engaged", "total_interactions", "likes",
                   "comments", "shares", "saves", "replies", "profile_links_taps"]

REEL_CORE = ["views", "reach", "saved", "shares", "total_interactions", "ig_reels_avg_watch_time"]
REEL_EXTRA = ["ig_reels_video_view_total_time", "reels_skip_rate", "reposts"]
FEED_CORE = ["views", "reach", "saved", "shares", "total_interactions"]
FEED_EXTRA = ["follows", "profile_visits", "reposts"]
STORY_CORE = ["views", "reach", "shares", "total_interactions", "replies", "follows", "profile_visits"]


class GraphError(RuntimeError):
    def __init__(self, status: int, err: dict):
        self.code = err.get("code")
        super().__init__(f"HTTP {status}, code {self.code}: {err.get('message')}")


class GraphConnectionError(RuntimeError):
    """Network failure without the credential-bearing request URL."""


def _token() -> str:
    token = get_secret("instagram_token")
    if not token:
        raise RuntimeError("Instagram is not connected. Open Content Analytics > Setup to connect it.")
    return token


class Graph:
    def __init__(self, token: str):
        self.s = requests.Session()
        self.token = token

    def get(self, path: str, **params) -> dict:
        params["access_token"] = self.token
        try:
            r = self.s.get(path if path.startswith("http") else f"{BASE}/{path}", params=params, timeout=60)
        except requests.RequestException:
            raise GraphConnectionError("Could not reach Meta Graph API. Check the internet connection.") from None
        record(PLATFORM, r.url, params, r.status_code, r.content)
        data = r.json()
        if "error" in data:
            err = GraphError(r.status_code, data["error"])
            if err.code == 190:
                raise RuntimeError(f"Instagram token invalid or expired ({err}). Generate a new one.") from None
            raise err
        return data

    def pages(self, path: str, **params):
        data = self.get(path, **params)
        while True:
            yield from data.get("data", [])
            nxt = data.get("paging", {}).get("next")
            if not nxt:
                return
            data = self.get(nxt)  # next URL already carries the params


def _find_ig_user(g: Graph) -> str:
    if INSTAGRAM_USER_ID:
        return INSTAGRAM_USER_ID
    # Page token: "me" is the Page itself.
    try:
        iba = g.get("me", fields="instagram_business_account").get("instagram_business_account")
        if iba:
            return iba["id"]
    except GraphError:
        pass  # user/system-user token: "me" has no such field
    for page in g.pages("me/accounts", fields="name,instagram_business_account{id,username}"):
        iba = page.get("instagram_business_account")
        if iba:
            return iba["id"]
    raise RuntimeError("No Instagram professional account was found through the token's Pages.")


def _ts(d: date) -> int:
    return int(datetime.combine(d, time.min).timestamp())


def _media_insights(g: Graph, media_id: str, metrics: list[str], **extra) -> dict:
    data = g.get(f"{media_id}/insights", metric=",".join(metrics), **extra)
    out = {}
    for m in data.get("data", []):
        if "total_value" in m:
            tv = m["total_value"]
            if tv.get("breakdowns"):
                for res in tv["breakdowns"][0].get("results", []):
                    out[f"{m['name']}:{'|'.join(res['dimension_values'])}"] = res["value"]
            else:
                out[m["name"]] = tv.get("value")
        elif m.get("values"):
            out[m["name"]] = m["values"][0].get("value")
    return out


def ingest_account_days(g: Graph, ig: str, backfill_days: int) -> int:
    """Daily account insights. Refreshes the last 3 days (data lags up to 48h) and fills
    any day in the backfill window that is missing."""
    today = date.today()
    window = [today - timedelta(days=i) for i in range(1, backfill_days + 1)]
    with connect() as c:
        have = {r[0] for r in c.execute(
            "SELECT DISTINCT date FROM account_metrics_daily WHERE platform=? AND metric='reach'", (PLATFORM,))}
    todo = [d for d in window if d >= today - timedelta(days=3) or d.isoformat() not in have]
    done = 0
    for d in sorted(todo):
        rng = dict(period="day", metric_type="total_value", since=_ts(d), until=_ts(d + timedelta(days=1)))
        vals: dict[str, float] = {}
        try:
            for m in g.get(f"{ig}/insights", metric=",".join(ACCOUNT_METRICS), **rng)["data"]:
                vals[m["name"]] = m.get("total_value", {}).get("value")
        except GraphError:
            continue  # e.g. day older than the API keeps
        for metric, bd in [("follows_and_unfollows", "follow_type"), ("views", "media_product_type")]:
            try:
                m = g.get(f"{ig}/insights", metric=metric, breakdown=bd, **rng)["data"][0]
                for res in m["total_value"]["breakdowns"][0]["results"]:
                    vals[f"{metric}:{'|'.join(res['dimension_values'])}"] = res["value"]
            except (GraphError, IndexError, KeyError):
                pass
        with connect() as c:
            c.executemany(
                """INSERT INTO account_metrics_daily (platform, date, metric, value) VALUES (?,?,?,?)
                   ON CONFLICT(platform, date, metric) DO UPDATE SET value=excluded.value""",
                [(PLATFORM, d.isoformat(), k, v) for k, v in vals.items()],
            )
            if "views" in vals:
                c.execute(
                    """INSERT INTO account_daily (platform, date, views) VALUES (?,?,?)
                       ON CONFLICT(platform, date) DO UPDATE SET views=excluded.views""",
                    (PLATFORM, d.isoformat(), vals["views"]),
                )
        done += 1
    return done


def _post_type(m: dict) -> str:
    if m.get("media_product_type") == "REELS":
        return "reel"
    if m.get("media_product_type") == "STORY":
        return "story"
    return "carousel" if m.get("media_type") == "CAROUSEL_ALBUM" else "post"


def _iso(ts: str | None) -> str | None:
    """Meta returns '...+0000'; SQLite date functions need '+00:00'."""
    if ts and len(ts) >= 5 and ts[-5] in "+-" and ts[-4:].isdigit():
        return f"{ts[:-2]}:{ts[-2:]}"
    return ts


def _store_post(c, m: dict, today: str, ins: dict) -> None:
    caption = m.get("caption") or ""
    c.execute(
        """INSERT INTO posts (platform, post_id, title, caption, url, post_type, published_at, thumbnail_url)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(platform, post_id) DO UPDATE SET
             title=excluded.title, caption=excluded.caption, url=excluded.url,
             published_at=excluded.published_at,
             thumbnail_url=COALESCE(excluded.thumbnail_url, posts.thumbnail_url)""",
        (PLATFORM, m["id"], caption.split("\n")[0][:120], caption, m.get("permalink"), _post_type(m),
         _iso(m.get("timestamp")), m.get("thumbnail_url") or m.get("media_url")),
    )
    avg_ms, total_ms = ins.get("ig_reels_avg_watch_time"), ins.get("ig_reels_video_view_total_time")
    c.execute(
        """INSERT INTO post_metrics_daily (platform, post_id, date, views, likes, comments, shares,
                                          saves, reach, watch_minutes, avg_view_duration_s)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(platform, post_id, date) DO UPDATE SET
             views=excluded.views, likes=excluded.likes, comments=excluded.comments,
             shares=excluded.shares, saves=excluded.saves, reach=excluded.reach,
             watch_minutes=excluded.watch_minutes, avg_view_duration_s=excluded.avg_view_duration_s""",
        (PLATFORM, m["id"], today, ins.get("views"), m.get("like_count"), m.get("comments_count"),
         ins.get("shares"), ins.get("saved"), ins.get("reach"),
         total_ms / 60000 if total_ms is not None else None,
         avg_ms / 1000 if avg_ms is not None else None),
    )
    core = {"views", "reach", "saved", "shares", "ig_reels_avg_watch_time", "ig_reels_video_view_total_time"}
    c.executemany(
        """INSERT INTO post_metrics_extra (platform, post_id, date, metric, value) VALUES (?,?,?,?,?)
           ON CONFLICT(platform, post_id, date, metric) DO UPDATE SET value=excluded.value""",
        [(PLATFORM, m["id"], today, k, v) for k, v in ins.items() if k not in core and v is not None],
    )


def ingest_media(g: Graph, ig: str, today: str) -> tuple[int, int]:
    fields = ("id,caption,media_type,media_product_type,permalink,timestamp,"
              "thumbnail_url,media_url,like_count,comments_count")
    n, failed = 0, 0
    for m in g.pages(f"{ig}/media", fields=fields, limit=50):
        reel = m.get("media_product_type") == "REELS"
        ins: dict = {}
        try:
            ins.update(_media_insights(g, m["id"], REEL_CORE if reel else FEED_CORE))
        except GraphError:
            failed += 1  # e.g. very old media; keep the post and its like/comment counts
        for metric in REEL_EXTRA if reel else FEED_EXTRA:
            try:
                ins.update(_media_insights(g, m["id"], [metric]))
            except GraphError:
                pass
        if not reel:  # bio-link taps attributed to this post
            try:
                ins.update(_media_insights(g, m["id"], ["profile_activity"], breakdown="action_type"))
            except GraphError:
                pass
        with connect() as c:
            _store_post(c, m, today, ins)
        n += 1
    return n, failed


def ingest_stories(g: Graph, ig: str, today: str) -> int:
    """Stories and their insights only exist for 24h, so this must run at least daily."""
    fields = "id,caption,media_type,media_product_type,permalink,timestamp,thumbnail_url,media_url"
    n = 0
    for m in g.pages(f"{ig}/stories", fields=fields):
        m.setdefault("media_product_type", "STORY")
        ins: dict = {}
        for metrics, kw in [(STORY_CORE, {}), (["link_clicks"], {}),
                            (["navigation"], {"breakdown": "story_navigation_action_type"}),
                            (["profile_activity"], {"breakdown": "action_type"})]:
            try:
                ins.update(_media_insights(g, m["id"], metrics, **kw))
            except GraphError:
                pass  # code 10 = fewer than 5 viewers
        with connect() as c:
            _store_post(c, m, today, ins)
        n += 1
    return n


def ingest_demographics(g: Graph, ig: str, today: str) -> str:
    n, failed = 0, []
    # Engaged audience rejects last_N_days since v20 (despite the docs); this_month works.
    for metric, tf, suffix in [("follower_demographics", "last_30_days", "30d"),
                               ("engaged_audience_demographics", "this_month", "this_month")]:
        for bd in ["country", "city", "age", "gender"]:
            name = f"{metric.split('_')[0]}_{bd}_{suffix}"
            try:
                data = g.get(f"{ig}/insights", metric=metric, period="lifetime", metric_type="total_value",
                             timeframe=tf, breakdown=bd)["data"]
            except GraphError as e:
                failed.append(f"{name} ({e.code})")
                continue
            results = data[0]["total_value"]["breakdowns"][0]["results"] if data else []
            with connect() as c:
                c.execute("DELETE FROM audience_breakdown WHERE platform=? AND date=? AND dimension=?",
                          (PLATFORM, today, name))
                c.executemany(
                    """INSERT INTO audience_breakdown (platform, date, dimension, value, metric, amount)
                       VALUES (?,?,?,?,?,?)""",
                    [(PLATFORM, today, name, "|".join(r["dimension_values"]), "accounts", r["value"])
                     for r in results],
                )
            n += len(results)
    return f"{n} audience rows" + (f" [FAILED: {', '.join(failed)}]" if failed else "")


def _token_warnings(g: Graph, warn_days: int = 14) -> list[str]:
    """Page tokens never expire, but Meta's 90-day data-access window does: re-approve the app
    (Graph API Explorer > Generate Access Token) before it lapses, or calls return no data."""
    try:
        d = g.get("debug_token", input_token=g.token)["data"]
    except GraphError as e:
        return [f"WARNING: could not check token ({e})"]
    out = []
    now = datetime.now().timestamp()
    # Remember the deadlines so the dashboard/alerts can warn even between runs.
    set_state("ig_token_expires", datetime.fromtimestamp(d["expires_at"]).date() if d.get("expires_at") else "never")
    set_state("ig_data_access_expires",
              datetime.fromtimestamp(d["data_access_expires_at"]).date() if d.get("data_access_expires_at") else None)
    for key, label in [("expires_at", "token expires"), ("data_access_expires_at", "data access expires")]:
        ts = d.get(key) or 0
        if ts and ts - now < warn_days * 86400:
            out.append(f"WARNING: {label} {datetime.fromtimestamp(ts).date()}; re-approve the app "
                       "in Graph API Explorer and save a fresh Page token")
    return out


def ingest(backfill_days: int = 90) -> str:
    g = Graph(_token())
    ig = _find_ig_user(g)
    today = date.today().isoformat()

    acct = g.get(ig, fields="username,followers_count,follows_count,media_count")
    with connect() as c:
        c.execute(
            """INSERT INTO account_daily (platform, date, followers, total_posts) VALUES (?,?,?,?)
               ON CONFLICT(platform, date) DO UPDATE SET
                 followers=excluded.followers, total_posts=excluded.total_posts""",
            (PLATFORM, today, acct.get("followers_count"), acct.get("media_count")),
        )

    parts = [f"@{acct.get('username')}: {acct.get('followers_count')} followers, {acct.get('media_count')} posts"]
    parts += _token_warnings(g)
    for label, fn in [("account days", lambda: ingest_account_days(g, ig, backfill_days)),
                      ("media", lambda: ingest_media(g, ig, today)),
                      ("stories", lambda: ingest_stories(g, ig, today)),
                      ("demographics", lambda: ingest_demographics(g, ig, today))]:
        try:
            res = fn()
            if label == "media":
                res = f"{res[0]} media" + (f" ({res[1]} without insights, normal for posts from before "
                                           f"the account was Creator/Business)" if res[1] else "")
            elif isinstance(res, int):
                res = f"{res} {label}"
            parts.append(str(res))
        except Exception as e:  # one failing report must not lose the others
            parts.append(f"{label} FAILED ({type(e).__name__}: {e})")
    return ", ".join(parts)
