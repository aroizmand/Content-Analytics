"""Claude pre-tags posts (hook, pillar, series, topic, location, YouTube CTA) and proposes
IG reel <-> YT Short links. The creator reviews tags in the dashboard.

Tags are inferred from captions/titles only: the spoken/visual hook in the video itself is
not visible here, so hook_type is a best guess from the text (see `confidence`).
Reviewed tags (content_tags.reviewed = 1) are never overwritten.
"""
import json
from datetime import datetime

import anthropic

from .config import CLAUDE_MODEL
from .credentials import get_secret
from .db import connect

# $ per 1M tokens (input, output). Update if pricing or model changes.
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}

# Broad on purpose: creators of any niche should find their hooks here. Keys are stored in
# content_tags, so never rename one (add new ones instead); "unclear" stays last.
HOOK_TYPES = ["question", "bold_claim", "curiosity_gap", "story_opener", "surprising_fact", "list_or_ranking",
              "how_to", "myth_or_mistake", "warning", "comparison", "review_or_test", "cost_or_challenge",
              "transformation", "relatable_pov", "audience_callout", "honest_confession", "emotional", "humor",
              "trend_format", "series_episode", "place_reveal", "announcement", "unclear"]
PILLARS = ["educational", "entertainment", "behind_the_scenes", "personal_story", "other"]

SYSTEM = """You tag social posts for a creator using Content Analytics (Instagram and YouTube).

Content pillars:
- educational: explainers, tutorials, demonstrations, or useful information.
- entertainment: humor, stories, challenges, or other content made primarily to entertain.
- behind_the_scenes: process, preparation, or a look behind the finished content.
- personal_story: experience, reflection, or a creator's point of view.
- other: none of the above (e.g. updates, promotions).

Hook types (judge from the first line of the caption/title, which usually mirrors the on-screen hook).
Pick the single closest one; use "unclear" only when none fits or the text gives no hook at all.
- question: opens with a question ("Why does nobody talk about ...?")
- bold_claim: a strong opinion or superlative ("This is the best ...", "X is overrated")
- curiosity_gap: withholds the payoff ("I didn't expect what happened next", "Wait for it")
- story_opener: drops into a story ("So this happened ...", "Last week I ...")
- surprising_fact: a stat or fact that surprises ("90% of people ...", "This costs less than a coffee")
- list_or_ranking: a list, ranking or tier list ("5 things ...", "Top 3 ...", "Ranking every ...")
- how_to: a tutorial, tip or recipe ("How to ...", "3 ways to ...", "Do this instead")
- myth_or_mistake: corrects a belief or mistake ("Stop doing X", "You're doing X wrong", "Myth: ...")
- warning: a caution or urgency ("Don't buy X before watching", "Avoid this ...")
- comparison: A vs B ("Cheap vs expensive ...", "X or Y?", "Before you choose between ...")
- review_or_test: tries or rates something ("I tried the viral ...", "Honest review of ...", "Testing ...")
- cost_or_challenge: a constraint or challenge ("I tried X for 30 days", "Only $20 for ...", "24 hours in ...")
- transformation: before/after or a result first ("From 0 to ...", "Before vs after", "How I went from ...")
- relatable_pov: a relatable situation ("POV: ...", "When you ...", "Me every time ...")
- audience_callout: addresses a specific viewer ("If you're a beginner ...", "This is for anyone who ...")
- honest_confession: admits something personal ("I have to admit ...", "Nobody knows this but ...")
- emotional: leads with feeling ("This made me cry", "The kindest thing happened", nostalgia, gratitude)
- humor: a joke, skit or absurd opener made to get a laugh
- trend_format: follows a known trend, meme or sound format
- series_episode: part of a numbered or recurring series ("Day 5 of ...", "Part 2", "Episode 3")
- place_reveal: opens by revealing a place, venue or setting ("Inside the city's oldest ...")
- announcement: news or a milestone ("Big news", "It's finally here", "We hit 10K")
- unclear: none of the above

Fields:
- series: a recurring named series if the text clearly indicates one, else "".
- topic: 2-6 words, specific to the post.
- location: "Country / region or city" as specific as the text allows, else "".
- has_youtube_cta: true only if the text points viewers to YouTube or a long video (link in bio to the film, "full video on YouTube").
- confidence: 0-1, how sure you are of pillar + hook given only the text.
Tag every post you are given, one entry per post_id. Do not infer personal details that are not explicit in the post text."""

TAG_SCHEMA = {
    "type": "object",
    "properties": {
        "tags": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "post_id": {"type": "string"},
                    "hook_type": {"type": "string", "enum": HOOK_TYPES},
                    "pillar": {"type": "string", "enum": PILLARS},
                    "series": {"type": "string"},
                    "topic": {"type": "string"},
                    "location": {"type": "string"},
                    "has_youtube_cta": {"type": "boolean"},
                    "confidence": {"type": "number"},
                },
                "required": ["post_id", "hook_type", "pillar", "series", "topic", "location",
                             "has_youtube_cta", "confidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["tags"],
    "additionalProperties": False,
}

LINK_SCHEMA = {
    "type": "object",
    "properties": {
        "links": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ig_post_id": {"type": "string"},
                    "yt_post_id": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["ig_post_id", "yt_post_id", "confidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["links"],
    "additionalProperties": False,
}


class BudgetExceeded(RuntimeError):
    pass


def _budget() -> float:
    from .prefs import ai_budget
    return ai_budget()


def month_spend() -> float:
    with connect() as c:
        return c.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM ai_usage WHERE at >= date('now', 'start of month')"
                         ).fetchone()[0]


def _call(purpose: str, user: str, schema: dict, max_tokens: int = 16000,
          system: str | None = None, effort: str = "low") -> dict:
    """One structured-output Claude call: budget-guarded, cost logged to ai_usage."""
    from .prefs import ai_budget

    if month_spend() >= ai_budget():
        raise BudgetExceeded(f"Monthly AI budget ${ai_budget():.2f} reached; skipping {purpose}")
    api_key = get_secret("anthropic_api_key")
    if not api_key:
        raise RuntimeError("AI is not connected. Add an Anthropic API key in Content Analytics > Settings > Connections.")
    client = anthropic.Anthropic(api_key=api_key)
    resp = client.beta.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=max_tokens,
        system=system or SYSTEM,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    pin, pout = PRICES.get(resp.model, PRICES["claude-opus-5-5"])
    u = resp.usage
    cost = (u.input_tokens * pin + u.output_tokens * pout) / 1e6
    with connect() as c:
        c.execute("INSERT INTO ai_usage (at, purpose, model, input_tokens, output_tokens, cost_usd) VALUES (?,?,?,?,?,?)",
                  (datetime.now().isoformat(timespec="seconds"), purpose, resp.model,
                   u.input_tokens, u.output_tokens, cost))
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"{purpose}: model declined ({getattr(resp.stop_details, 'category', None)})")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"{purpose}: output hit max_tokens; use smaller batches")
    text = "".join(b.text for b in resp.content if b.type == "text")
    return json.loads(text)


def _untagged(retag: bool) -> list:
    with connect() as c:
        return c.execute(
            f"""SELECT p.platform, p.post_id, p.post_type, date(p.published_at) d, p.title, p.caption
                FROM posts p LEFT JOIN content_tags t USING (platform, post_id)
                WHERE p.post_type != 'story' AND COALESCE(p.caption, p.title, '') != ''
                  AND COALESCE(t.reviewed, 0) = 0 {'' if retag else 'AND t.post_id IS NULL'}
                ORDER BY p.published_at""").fetchall()


def tag_posts(retag: bool = False, batch_size: int = 25) -> str:
    if not get_secret("anthropic_api_key"):
        return "skipped (no Anthropic API key configured)"
    rows = _untagged(retag)
    done = 0
    for i in range(0, len(rows), batch_size):
        batch = rows[i:i + batch_size]
        posts = [{"post_id": r["post_id"], "platform": r["platform"], "type": r["post_type"], "date": r["d"],
                  "title": r["title"] if r["platform"] == "youtube" else None,
                  "text": (r["caption"] or r["title"] or "")} for r in batch]
        out = _call("tagging", "Tag these posts:\n" + json.dumps(posts, ensure_ascii=False), TAG_SCHEMA)
        plat = {r["post_id"]: r["platform"] for r in batch}
        with connect() as c:
            for t in out["tags"]:
                if t["post_id"] not in plat:
                    continue  # ignore ids not in this batch
                c.execute(
                    """INSERT INTO content_tags (platform, post_id, hook_type, pillar, series, topic, location,
                                                has_youtube_cta, confidence, model, tag_source, reviewed, updated_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,'claude',0,datetime('now'))
                       ON CONFLICT(platform, post_id) DO UPDATE SET
                         hook_type=excluded.hook_type, pillar=excluded.pillar, series=excluded.series,
                         topic=excluded.topic, location=excluded.location, has_youtube_cta=excluded.has_youtube_cta,
                         confidence=excluded.confidence, model=excluded.model, updated_at=excluded.updated_at
                       WHERE content_tags.reviewed = 0""",
                    (plat[t["post_id"]], t["post_id"], t["hook_type"], t["pillar"], t["series"] or None,
                     t["topic"], t["location"] or None, int(t["has_youtube_cta"]), t["confidence"], CLAUDE_MODEL),
                )
                done += 1
    return f"{done} posts tagged ({len(rows)} pending)"


def link_shorts() -> str:
    """Propose which IG reels and YT Shorts are the same video (unreviewed links are refreshed)."""
    if not get_secret("anthropic_api_key"):
        return "skipped (no Anthropic API key configured)"
    with connect() as c:
        yt = [dict(r) for r in c.execute(
            """SELECT post_id, date(published_at) date, title FROM posts
               WHERE platform='youtube' AND post_type='short' ORDER BY published_at""")]
        ig = [dict(r) for r in c.execute(
            """SELECT post_id, date(published_at) date, substr(caption, 1, 200) text FROM posts
               WHERE platform='instagram' AND post_type='reel' ORDER BY published_at""")]
    if not yt or not ig:
        return "nothing to link"
    prompt = ("The same video is often posted as an Instagram reel and a YouTube Short, usually within a few days, "
              "with similar wording. Return only pairs you believe are the same video (each id at most once). "
              "Skip anything uncertain.\n\nYouTube Shorts:\n" + json.dumps(yt, ensure_ascii=False) +
              "\n\nInstagram reels:\n" + json.dumps(ig, ensure_ascii=False))
    out = _call("linking", prompt, LINK_SCHEMA)
    ig_ids, yt_ids = {r["post_id"] for r in ig}, {r["post_id"] for r in yt}
    links = [l for l in out["links"] if l["ig_post_id"] in ig_ids and l["yt_post_id"] in yt_ids]
    with connect() as c:
        c.execute("DELETE FROM content_links WHERE reviewed = 0")
        c.executemany(
            "INSERT OR IGNORE INTO content_links (ig_post_id, yt_post_id, confidence) VALUES (?,?,?)",
            [(l["ig_post_id"], l["yt_post_id"], l["confidence"]) for l in links])
    return f"{len(links)} reel/short pairs proposed"


HOOK_SCHEMA = {
    "type": "object",
    "properties": {"hooks": {"type": "array", "items": {
        "type": "object",
        "properties": {"post_id": {"type": "string"}, "hook_type": {"type": "string", "enum": HOOK_TYPES},
                       "confidence": {"type": "number"}},
        "required": ["post_id", "hook_type", "confidence"], "additionalProperties": False}}},
    "required": ["hooks"], "additionalProperties": False,
}


def retag_hooks(include_reviewed: bool = False, batch_size: int = 30) -> str:
    """Re-classify only hook_type (e.g. after HOOK_TYPES grew). Pillar, series, topic, location and
    links are kept. Re-tagged posts go back to unreviewed so the creator can check the new hooks.
    Reviewed tags are only touched when include_reviewed=True (the creator asked for it)."""
    if not get_secret("anthropic_api_key"):
        return "skipped (no Anthropic API key configured)"
    with connect() as c:
        rows = c.execute(
            f"""SELECT p.platform, p.post_id, p.post_type, p.title, p.caption, t.hook_type
                FROM posts p JOIN content_tags t USING (platform, post_id)
                WHERE COALESCE(p.caption, p.title, '') != '' {'' if include_reviewed else 'AND t.reviewed = 0'}
                ORDER BY p.published_at""").fetchall()
    changed = done = 0
    for i in range(0, len(rows), batch_size):
        batch = rows[i:i + batch_size]
        posts = [{"post_id": r["post_id"], "platform": r["platform"], "type": r["post_type"],
                  "title": r["title"] if r["platform"] == "youtube" else None,
                  "text": (r["caption"] or r["title"] or "")} for r in batch]
        out = _call("hook_retag", "Classify only the hook type of each post (ignore the other fields):\n"
                    + json.dumps(posts, ensure_ascii=False), HOOK_SCHEMA)
        old = {r["post_id"]: (r["platform"], r["hook_type"]) for r in batch}
        with connect() as c:
            for h in out["hooks"]:
                if h["post_id"] not in old:
                    continue
                platform, before = old[h["post_id"]]
                c.execute("""UPDATE content_tags SET hook_type = ?, confidence = ?, model = ?, tag_source = 'claude',
                                    reviewed = 0, updated_at = datetime('now') WHERE platform = ? AND post_id = ?""",
                          (h["hook_type"], h["confidence"], CLAUDE_MODEL, platform, h["post_id"]))
                done += 1
                changed += h["hook_type"] != before
    return f"{done} hooks re-tagged ({changed} changed), month spend ${month_spend():.2f}"


def daily() -> str:
    """Daily job step: tag only new posts; re-run linking only when new reels/shorts arrived."""
    if not get_secret("anthropic_api_key"):
        return "skipped (no Anthropic API key configured)"
    new = _untagged(retag=False)
    if not new:
        return f"no new posts, {review_note()} (month spend ${month_spend():.2f})"
    parts = [tag_posts()]
    if any(r["post_type"] in ("reel", "short") for r in new):
        parts.append(link_shorts())
    return ", ".join(parts) + f", {review_note()} (month spend ${month_spend():.2f} of ${_budget():.2f})"


def pending_review() -> tuple[int, int]:
    with connect() as c:
        t = c.execute("SELECT COUNT(*) FROM content_tags WHERE reviewed = 0").fetchone()[0]
        l = c.execute("SELECT COUNT(*) FROM content_links WHERE reviewed = 0").fetchone()[0]
    return t, l


def review_note() -> str:
    t, l = pending_review()
    return (f"REVIEW: {t} tags, {l} links waiting (open Tag review in the app)"
            if t or l else "nothing to review")
