"""Comments + AI "comment themes": what viewers ask about and want more of.

- YouTube: commentThreads.list with a read-only API key. The OAuth login only has
  youtube.readonly, and the comment endpoint would need youtube.force-ssl, which also grants write access.
- Instagram: /{media}/comments returns ids only unless the token has instagram_manage_comments;
  we detect that and skip with a clear note instead of failing.
- Only comment text, likes and time are stored, never commenter names.
- Themes are re-written at most once a month automatically (or on demand), budget-guarded via tagging._call.
"""
import json
import re
from datetime import date, datetime, timedelta

from .credentials import get_secret
from .db import connect, get_state, set_state

MAX_COMMENTS_TO_AI = 1200
AUTO_EVERY_DAYS = 30
MIN_NEW_FOR_AUTO = 20

IG_PERMISSION_NOTE = ("Instagram comment text needs the instagram_manage_comments permission on the token "
                      "(add it in Graph API Explorer, then save the new Page token).")


def _store(c, platform, post_id, cid, parent, text, likes, ts):
    if ts and re.search(r"[+-]\d{4}$", ts):  # Instagram '+0000' -> '+00:00' so SQLite date() can read it
        ts = ts[:-2] + ":" + ts[-2:]
    c.execute("""INSERT INTO comments (platform, comment_id, post_id, parent_id, text, like_count, published_at, fetched_at)
                 VALUES (?,?,?,?,?,?,?,datetime('now','localtime'))
                 ON CONFLICT(platform, comment_id) DO UPDATE SET text=excluded.text, like_count=excluded.like_count""",
              (platform, cid, post_id, parent, text, likes, ts))


# ---------------------------------------------------------------- YouTube
def ingest_youtube() -> str:
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    from .raw import yt_exec

    key = get_secret("youtube_comments_api_key")
    if not key:
        set_state("yt_comments_key", "missing")
        return "skipped: add a YouTube comments API key from Content Analytics > Setup"
    yt = build("youtube", "v3", developerKey=key, cache_discovery=False)
    with connect() as c:
        videos = [r[0] for r in c.execute("SELECT post_id FROM posts WHERE platform='youtube'")]
        known = {r[0] for r in c.execute("SELECT comment_id FROM comments WHERE platform='youtube'")}
    new, disabled = 0, 0
    for vid in videos:
        token = None
        while True:
            try:
                res = yt_exec(yt.commentThreads().list(part="snippet,replies", videoId=vid, maxResults=100,
                                                       textFormat="plainText", order="time", pageToken=token))
            except HttpError as e:
                reason = ""
                try:
                    reason = json.loads(e.content)["error"]["errors"][0]["reason"]
                except Exception:
                    pass
                if reason in ("commentsDisabled", "videoNotFound"):
                    disabled += 1
                    break
                raise RuntimeError(
                    f"YouTube comments request failed (HTTP {e.resp.status}). Check the API key and its restrictions."
                ) from None
            stop = False
            with connect() as c:
                for th in res.get("items", []):
                    top = th["snippet"]["topLevelComment"]
                    if top["id"] in known:
                        stop = True  # newest-first: the rest is already stored
                    s = top["snippet"]
                    new += top["id"] not in known
                    _store(c, "youtube", vid, top["id"], None, s.get("textDisplay"), s.get("likeCount"), s.get("publishedAt"))
                    for rep in th.get("replies", {}).get("comments", []):
                        rs = rep["snippet"]
                        _store(c, "youtube", vid, rep["id"], top["id"], rs.get("textDisplay"), rs.get("likeCount"), rs.get("publishedAt"))
            token = res.get("nextPageToken")
            if stop or not token:
                break
    set_state("yt_comments_key", "ok")
    return f"{new} new YouTube comments ({len(videos)} videos{f', {disabled} with comments off' if disabled else ''})"


# ---------------------------------------------------------------- Instagram
def ingest_instagram() -> str:
    from .ingest.instagram import Graph, _token

    g = Graph(_token())
    with connect() as c:
        # Only posts whose comment count is higher than what we have stored.
        todo = [r[0] for r in c.execute("""
            SELECT p.post_id FROM posts p JOIN post_metrics_daily m ON m.platform=p.platform AND m.post_id=p.post_id
              AND m.date=(SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform=p.platform AND x.post_id=p.post_id)
            WHERE p.platform='instagram' AND COALESCE(m.comments,0) >
                  (SELECT COUNT(*) FROM comments k WHERE k.platform='instagram' AND k.post_id=p.post_id)""")]
    new = 0
    for pid in todo:
        items = list(g.pages(f"{pid}/comments", fields="id,text,timestamp,like_count,replies{id,text,timestamp,like_count}", limit=50))
        if items and all("text" not in i for i in items):
            set_state("ig_comments_permission", "missing")
            return f"skipped: {IG_PERMISSION_NOTE}"
        with connect() as c:
            for i in items:
                new += 1
                _store(c, "instagram", pid, i["id"], None, i.get("text"), i.get("like_count"), i.get("timestamp"))
                for r in i.get("replies", {}).get("data", []):
                    _store(c, "instagram", pid, r["id"], i["id"], r.get("text"), r.get("like_count"), r.get("timestamp"))
    set_state("ig_comments_permission", "ok")
    return f"{new} Instagram comments refreshed on {len(todo)} posts"


# ---------------------------------------------------------------- Claude themes
SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "2-3 sentences: what the audience talks about most"},
        "themes": {"type": "array", "items": {"type": "object", "properties": {
            "theme": {"type": "string"}, "approx_comments": {"type": "integer"},
            "description": {"type": "string"},
            "examples": {"type": "array", "items": {"type": "string"}, "description": "1-2 short quotes, verbatim, under 15 words"},
            "content_idea": {"type": "string", "description": "one concrete idea that fits the pillars, or empty"}},
            "required": ["theme", "approx_comments", "description", "examples", "content_idea"], "additionalProperties": False},
            "description": "3-7 themes, most common first"},
        "questions": {"type": "array", "items": {"type": "object", "properties": {
            "question": {"type": "string"}, "times_asked": {"type": "integer"}, "on_post": {"type": "string"}},
            "required": ["question", "times_asked", "on_post"], "additionalProperties": False},
            "description": "questions viewers actually asked, merged when similar, most frequent first (max 8)"},
        "requests": {"type": "array", "items": {"type": "string"}, "description": "things viewers explicitly ask to see (max 5)"},
        "sentiment": {"type": "object", "properties": {
            "positive_pct": {"type": "integer"}, "neutral_pct": {"type": "integer"}, "negative_pct": {"type": "integer"},
            "note": {"type": "string"}}, "required": ["positive_pct", "neutral_pct", "negative_pct", "note"], "additionalProperties": False},
        "caveats": {"type": "string", "description": "sample size and anything that limits the reading"},
    },
    "required": ["summary", "themes", "questions", "requests", "sentiment", "caveats"], "additionalProperties": False,
}


def _input(c, days: int | None):
    since = (date.today() - timedelta(days=days)).isoformat() if days else "0000"
    rows = c.execute("""SELECT k.platform, k.text, k.like_count, date(k.published_at) d, k.parent_id IS NOT NULL is_reply,
                               COALESCE(p.title, substr(p.caption, 1, 80)) post
                        FROM comments k JOIN posts p ON p.platform=k.platform AND p.post_id=k.post_id
                        WHERE k.text IS NOT NULL AND length(trim(k.text)) >= 3 AND date(k.published_at) >= ?
                        ORDER BY k.like_count DESC, k.published_at DESC LIMIT ?""", (since, MAX_COMMENTS_TO_AI)).fetchall()
    out = [{"platform": r["platform"], "post": (r["post"] or "").split("\n")[0][:80], "text": r["text"][:300],
            "likes": r["like_count"], "reply": bool(r["is_reply"])} for r in rows]
    return out


def analyze(days: int | None = 365) -> str:
    from .ai_review import CONTEXT
    from .config import CLAUDE_MODEL
    from .tagging import _call

    if not get_secret("anthropic_api_key"):
        return "skipped (no Anthropic API key configured)"
    with connect() as c:
        data = _input(c, days)
    if len(data) < 10:
        return f"skipped: only {len(data)} comments with text"
    prompt = ("Summarise the comment themes on these posts. Replies include the creator's own answers; focus on what the "
              "audience says, asks and requests. Quote only text that appears below. Comments:\n"
              + json.dumps(data, ensure_ascii=False))
    out = _call("comment_themes", prompt, SCHEMA, max_tokens=8000, system=CONTEXT, effort="low")
    platforms = sorted({d["platform"] for d in data})
    with connect() as c:
        c.execute("""INSERT INTO comment_themes (created_at, days, n_comments, platforms, output, model)
                     VALUES (datetime('now','localtime'),?,?,?,?,?)""",
                  (days, len(data), ",".join(platforms), json.dumps(out, ensure_ascii=False), CLAUDE_MODEL))
    return f"themes written from {len(data)} comments ({', '.join(platforms)})"


def latest(c) -> dict:
    r = c.execute("SELECT * FROM comment_themes ORDER BY id DESC LIMIT 1").fetchone()
    counts = {x[0]: x[1] for x in c.execute("SELECT platform, COUNT(*) FROM comments WHERE text IS NOT NULL GROUP BY platform")}
    top = [dict(x) for x in c.execute("""SELECT k.platform, k.text, k.like_count, date(k.published_at) date,
                COALESCE(p.title, substr(p.caption,1,80)) post, p.post_id
                FROM comments k JOIN posts p ON p.platform=k.platform AND p.post_id=k.post_id
                WHERE k.text IS NOT NULL AND k.parent_id IS NULL ORDER BY k.published_at DESC LIMIT 15""")]
    return {"themes": ({**dict(r), "output": json.loads(r["output"])} if r else None), "counts": counts,
            "recent": top, "ig_permission": get_state("ig_comments_permission"), "ig_note": IG_PERMISSION_NOTE,
            "yt_key": get_state("yt_comments_key")}


def daily() -> str:
    """Daily-job step: fetch new comments; rewrite themes when 30+ days old and 20+ new comments exist."""
    parts = []
    for name, fn in (("youtube", ingest_youtube), ("instagram", ingest_instagram)):
        if name == "instagram" and not get_secret("instagram_token"):
            parts.append("instagram skipped (not connected)")
            continue
        try:
            parts.append(fn())
        except Exception as e:  # one platform failing must not block the other
            parts.append(f"{name} failed ({type(e).__name__}). Check the connection and permissions.")
    with connect() as c:
        last = c.execute("SELECT created_at FROM comment_themes ORDER BY id DESC LIMIT 1").fetchone()
        since = last[0] if last else "0000"
        fresh = c.execute("SELECT COUNT(*) FROM comments WHERE fetched_at > ? AND text IS NOT NULL", (since,)).fetchone()[0]
    due = not last or (datetime.now() - datetime.fromisoformat(last[0]) > timedelta(days=AUTO_EVERY_DAYS) and fresh >= MIN_NEW_FOR_AUTO)
    if due:
        try:
            parts.append(analyze())
        except Exception as e:
            parts.append(f"themes failed: {str(e)[:160]}")
    return "; ".join(parts)
