"""Review Claude's tags in Excel until the dashboard has a review screen.

  python -m backend.scripts.review_tags export   -> writes NEW (unreviewed) tags/links to 2 CSVs in <DATA_DIR>\\review\\
  python -m backend.scripts.review_tags export --all   -> everything, incl. already reviewed rows
  (edit in Excel: fix any tag, put 1 in `reviewed` for every row you checked, save as CSV)
  python -m backend.scripts.review_tags import   -> saves your edits; reviewed rows are never re-tagged

Allowed values: see HOOK_TYPES / PILLARS in backend/app/tagging.py (also listed in the CSV header notes).
"""
import csv
import sys

from backend.app.config import DATA_DIR
from backend.app.db import connect, init_db
from backend.app.tagging import HOOK_TYPES, PILLARS

FOLDER = DATA_DIR / "review"
TAGS = FOLDER / "tags_review.csv"
LINKS = FOLDER / "links_review.csv"
TAG_COLS = ["platform", "post_id", "post_type", "published", "views", "text", "hook_type", "pillar",
            "series", "topic", "location", "has_youtube_cta", "confidence", "reviewed"]


def export(include_reviewed: bool = False) -> None:
    where = "" if include_reviewed else "WHERE t.reviewed = 0"
    lwhere = "" if include_reviewed else "WHERE l.reviewed = 0"
    FOLDER.mkdir(exist_ok=True)
    with connect() as c:
        rows = c.execute(
            f"""SELECT p.platform, p.post_id, p.post_type, date(p.published_at) published,
                      (SELECT views FROM post_metrics_daily m WHERE m.platform=p.platform AND m.post_id=p.post_id
                       ORDER BY date DESC LIMIT 1) views,
                      replace(substr(COALESCE(p.title, p.caption), 1, 120), char(10), ' ') text,
                      t.hook_type, t.pillar, t.series, t.topic, t.location, t.has_youtube_cta,
                      round(t.confidence, 2) confidence, t.reviewed
               FROM content_tags t JOIN posts p USING (platform, post_id)
               {where}
               ORDER BY t.reviewed, t.confidence, p.published_at DESC""").fetchall()
        links = c.execute(
            f"""SELECT l.ig_post_id, l.yt_post_id, round(l.confidence, 2) confidence, l.reviewed,
                      date(i.published_at) ig_date, replace(substr(i.caption, 1, 80), char(10), ' ') ig_text,
                      date(y.published_at) yt_date, y.title yt_title
               FROM content_links l
               JOIN posts i ON i.platform='instagram' AND i.post_id=l.ig_post_id
               JOIN posts y ON y.platform='youtube' AND y.post_id=l.yt_post_id
               {lwhere}
               ORDER BY l.reviewed, l.confidence""").fetchall()
    # utf-8-sig so Excel shows emoji/Japanese correctly
    with open(TAGS, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(TAG_COLS)
        w.writerows([[r[k] for k in TAG_COLS] for r in rows])
    with open(LINKS, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        cols = ["ig_post_id", "yt_post_id", "confidence", "reviewed", "ig_date", "ig_text", "yt_date", "yt_title"]
        w.writerow(cols + ["keep"])
        w.writerows([[r[k] for k in cols] + [1] for r in links])
    if not rows and not links:
        print("Nothing to review.")
        return
    print(f"Wrote {len(rows)} tags -> {TAGS}\nWrote {len(links)} links -> {LINKS}")
    print(f"hook_type: {', '.join(HOOK_TYPES)}\npillar: {', '.join(PILLARS)}")
    print("Set reviewed=1 on rows you checked. In links, set keep=0 to reject a pair. Then run: import")


def _import() -> None:
    bad, n_tags, n_links = [], 0, 0
    with open(TAGS, newline="", encoding="utf-8-sig") as f, connect() as c:
        for r in csv.DictReader(f):
            if str(r.get("reviewed", "")).strip() not in ("1", "1.0"):
                continue
            if r["hook_type"] not in HOOK_TYPES or r["pillar"] not in PILLARS:
                bad.append(f"{r['post_id']}: hook_type={r['hook_type']!r} pillar={r['pillar']!r}")
                continue
            c.execute(
                """UPDATE content_tags SET hook_type=?, pillar=?, series=?, topic=?, location=?, has_youtube_cta=?,
                          reviewed=1, tag_source='reviewed', updated_at=datetime('now')
                   WHERE platform=? AND post_id=?""",
                (r["hook_type"], r["pillar"], r["series"] or None, r["topic"] or None, r["location"] or None,
                 1 if str(r["has_youtube_cta"]).strip() in ("1", "1.0", "true", "True", "TRUE") else 0,
                 r["platform"], r["post_id"]))
            n_tags += 1
    if LINKS.exists():
        with open(LINKS, newline="", encoding="utf-8-sig") as f, connect() as c:
            for r in csv.DictReader(f):
                if str(r.get("reviewed", "")).strip() not in ("1", "1.0"):
                    continue
                if str(r.get("keep", "1")).strip() in ("0", "0.0"):
                    c.execute("DELETE FROM content_links WHERE ig_post_id=? AND yt_post_id=?",
                              (r["ig_post_id"], r["yt_post_id"]))
                    # keep a reviewed tombstone so the pair isn't proposed again
                    c.execute("""INSERT INTO content_links (ig_post_id, yt_post_id, confidence, source, reviewed)
                                 VALUES (?,?,0,'rejected',1)""", (r["ig_post_id"], r["yt_post_id"]))
                else:
                    c.execute("UPDATE content_links SET reviewed=1 WHERE ig_post_id=? AND yt_post_id=?",
                              (r["ig_post_id"], r["yt_post_id"]))
                n_links += 1
    print(f"Saved {n_tags} reviewed tags, {n_links} reviewed links.")
    if bad:
        print("Skipped rows with invalid values:\n  " + "\n  ".join(bad))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    init_db()
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "export":
        export(include_reviewed="--all" in sys.argv)
    elif cmd == "import":
        _import()
    else:
        print(__doc__)
