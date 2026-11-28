"""Read-only MCP server over the analytics DB, for Claude Desktop (uses the Claude
subscription, not API credit). Launched by Claude Desktop over stdio, as
`ContentAnalytics.exe --mcp` (installed app) or `python backend\\desktop.py --mcp` (source);
Settings > Connections > Claude Desktop writes that entry (see app/claude_desktop.py).

The DB is opened with SQLite's read-only URI mode plus PRAGMA query_only, so nothing
here can modify data. Never print to stdout: stdout is the MCP protocol channel.
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # launched by path, not as a module

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

from backend.app import game  # noqa: E402
from backend.app.config import DB_PATH  # noqa: E402

INSTRUCTIONS = """Analytics for a creator using the local Content Analytics app (Instagram + YouTube).

Start with `overview`. Use `schema` before writing SQL for `query`. Prefer gold_* and silver_* views.
Caveats to state when relevant:
- Content tags (pillar, hook_type, series, location) are AI's reading of captions, not the video.
- Instagram insights may not be available for older posts; follows_and_unfollows FOLLOWER/NON_FOLLOWER readings depend on API availability.
- YouTube data lags 2-3 days; Instagram up to 48h. Post views are lifetime totals (older posts had longer).
- Small samples (n < 8) are hypotheses, not conclusions. Say what the data shows vs what you infer.
- Respect the creator's privacy and stated content preferences."""

server = MCPServer(name="content-analytics", instructions=INSTRUCTIONS)
RO = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)
MAX_ROWS = 500


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA query_only = ON")
    return c


def _rows(sql: str, args=()) -> list[dict]:
    with _conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchmany(MAX_ROWS)]


def _dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


@server.tool(annotations=RO)
def overview() -> str:
    """Character sheet (level, hex stats with formulas, quests, badges), goal progress with ETAs,
    last-28-day totals, and the latest AI debrief headline. Start here."""
    with _conn() as c:
        ch = game.character(c)
    return _dump({
        "character": {"level": ch["xp"]["level"], "xp": ch["xp"]["xp"], "title": ch["identity"]["title"],
                      "class": ch["identity"]["class"], "lore": ch["identity"]["lore"]},
        "hex_stats": [{k: s[k] for k in ("label", "score", "value", "unit", "target", "formula")} for s in ch["stats"]],
        "main_quests": ch["quests"]["main"], "side_quests": ch["quests"]["side"],
        "last_28_days": _rows("""SELECT SUM(yt_views) yt_views, SUM(yt_subs_gained) yt_subs_gained, SUM(yt_subs_lost) yt_subs_lost,
                                        ROUND(SUM(yt_long_watch_minutes)/60.0,1) yt_long_form_hours, SUM(ig_views) ig_views,
                                        SUM(ig_reach) ig_reach_summed_daily FROM silver_daily WHERE date >= date('now','-28 day')"""),
        "latest_debrief": _rows("SELECT month, json_extract(review,'$.headline') headline, json_extract(review,'$.grade') grade "
                                "FROM ai_reviews ORDER BY month DESC LIMIT 1"),
    })


@server.tool(annotations=RO)
def schema() -> str:
    """All tables and views with their columns. Bronze = raw_responses (raw API JSON, skip it);
    silver = base tables + silver_* views; gold = gold_* views (best for answering questions)."""
    with _conn() as c:
        objs = c.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') "
                         "AND name NOT LIKE 'sqlite_%' ORDER BY type DESC, name").fetchall()
        return _dump({o["name"]: {"type": o["type"], "columns": [r[1] for r in c.execute(f"PRAGMA table_info({o['name']})")]}
                      for o in objs})


@server.tool(annotations=RO)
def query(sql: str) -> str:
    """Run one read-only SQL SELECT (or WITH ... SELECT) against the analytics SQLite DB.
    Returns up to 500 rows as JSON. Dates are 'YYYY-MM-DD' text; use date('now','-N day') for windows."""
    s = sql.strip().rstrip(";")
    if not re.match(r"(?is)^\s*(select|with)\b", s) or ";" in s:
        return _dump({"error": "Only a single SELECT/WITH statement is allowed."})
    try:
        with _conn() as c:
            cur = c.execute(s)
            rows = [dict(r) for r in cur.fetchmany(MAX_ROWS + 1)]
        return _dump({"rows": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS})
    except sqlite3.Error as e:
        return _dump({"error": str(e)})


@server.tool(annotations=RO)
def search_posts(text: str = "", platform: str = "", post_type: str = "", limit: int = 20) -> str:
    """Find posts by words in caption/title/topic/location. platform: instagram|youtube; post_type:
    reel|post|carousel|short|long|story. Returns latest metrics, tags and Claude's field notes."""
    like = f"%{text.lower()}%"
    return _dump(_rows(
        """SELECT p.platform, p.post_id, p.post_type, date(p.published_at) published, p.url,
                  substr(COALESCE(p.title, p.caption), 1, 200) text, a.views_latest views, a.views_d7,
                  m.likes, m.comments, m.saves, m.shares, m.reach, m.avg_view_duration_s,
                  t.pillar, t.hook_type, t.series, t.topic, t.location, t.has_youtube_cta,
                  v.verdict, v.likely_why, v.next_time
           FROM posts p JOIN silver_post_age a USING (platform, post_id)
           LEFT JOIN content_tags t USING (platform, post_id)
           LEFT JOIN post_verdicts v USING (platform, post_id)
           LEFT JOIN post_metrics_daily m ON m.platform = p.platform AND m.post_id = p.post_id
                AND m.date = (SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform = p.platform AND x.post_id = p.post_id)
           WHERE (? = '' OR lower(COALESCE(p.title,'') || ' ' || COALESCE(p.caption,'') || ' ' || COALESCE(t.topic,'')
                  || ' ' || COALESCE(t.location,'')) LIKE ?)
             AND (? = '' OR p.platform = ?) AND (? = '' OR p.post_type = ?)
           ORDER BY a.views_latest DESC NULLS LAST LIMIT ?""",
        (text, like, platform, platform, post_type, post_type, max(1, min(limit, 100)))))


@server.tool(annotations=RO)
def debrief(month: str = "") -> str:
    """The monthly AI debrief (headline, grade, data shows, inferred, weak spots, actions).
    month = 'YYYY-MM'; empty = latest."""
    r = _rows("SELECT month, review, partial, created_at FROM ai_reviews WHERE (? = '' OR month = ?) "
              "ORDER BY month DESC LIMIT 1", (month, month))
    if not r:
        return _dump({"error": "no debrief for that month"})
    return _dump({**{k: r[0][k] for k in ("month", "partial", "created_at")}, **json.loads(r[0]["review"])})


if __name__ == "__main__":
    server.run("stdio")
