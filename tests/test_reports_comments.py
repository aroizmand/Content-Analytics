"""Monday summary, posting-time analysis, media kit helpers and comment storage."""
from datetime import date, timedelta

from conftest import add_ig_day, add_post, add_yt_day, days_ago

from backend.app import comments, reports


def test_weekly_summary_uses_last_complete_week(db):
    today = date(2026, 11, 18)  # a Wednesday
    last_mon = date(2026, 11, 9)
    for i in range(7):
        d = (last_mon + timedelta(days=i)).isoformat()
        add_ig_day(db, d, views=100, follows=3, unfollows=1)
        add_yt_day(db, d, views=10, subs_gained=1)
    title, body = reports.weekly_summary(db, today)
    assert "Nov 09" in title
    assert "IG: 700 views" in body and "14 net follows" in body
    assert "YT: 70 views" in body and "7 net subs" in body


def test_monday_notify_sends_once_per_week(db, monkeypatch):
    from backend.app import alerts
    sent = []
    monkeypatch.setattr(alerts, "notify", lambda t, b: sent.append(t) or True)
    reports.monday_notify()
    reports.monday_notify()
    assert len(sent) == 1


def test_timing_groups_and_flags_small_groups(db):
    for i in range(6):
        add_post(db, "instagram", f"r{i}", "reel", days_ago(30 + i) + "T18:00:00+00:00", 1000 * (i + 1))
    t = reports.timing(db)
    assert t["n"] == 6
    assert sum(w["n"] for w in t["weekday"]) == 6
    assert sum(b["n"] for b in t["block"]) == 6
    assert all(w["small"] for w in t["weekday"] if w["n"] < reports.MIN_N)


def test_short_cuts_on_word_boundary():
    s = reports._short("word " * 40, 30)
    assert s.endswith("…") and len(s) <= 31 and "wor…" not in s
    assert reports._short("short caption") == "short caption"


def test_mediakit_on_empty_db_does_not_crash(db):
    mk = reports.mediakit(db)
    assert mk["reels"]["n"] == 0 and mk["best_reels"] == [] and mk["films"] == []
    assert mk["name"] == "Your Name" and len(mk["offers"]) == 3


def test_mediakit_links_best_reels_and_films(db):
    for i in range(5):
        add_post(db, "instagram", f"r{i}", "reel", days_ago(20 + i) + "T12:00:00+00:00", 1000 * (i + 1), caption=f"Reel {i}")
    add_post(db, "youtube", "f1", "long", days_ago(30) + "T00:00:00Z", 900, title="Film one", duration_s=1200)
    mk = reports.mediakit(db)
    assert [r["views"] for r in mk["best_reels"]] == [5000, 4000, 3000]
    assert mk["films"][0]["link"] == "example.test/f1"
    # Hiding the best reel lets the 4th one fill in, and it is listed as hidden.
    from backend.app.db import set_state
    set_state("mediakit_hidden", '["instagram:r4"]')
    mk = reports.mediakit(db)
    assert [r["views"] for r in mk["best_reels"]] == [4000, 3000, 2000]
    assert [h["key"] for h in mk["hidden"]] == ["instagram:r4"]


def test_comment_timestamps_normalized_and_no_author_column(db):
    comments._store(db, "instagram", "p1", "c1", None, "Where is this?", 2, "2026-11-01T10:00:00+0000")
    db.commit()
    ts = db.execute("SELECT published_at FROM comments WHERE comment_id='c1'").fetchone()[0]
    assert ts.endswith("+00:00")
    assert db.execute("SELECT date(published_at) FROM comments").fetchone()[0] == "2026-11-01"
    cols = {r[1] for r in db.execute("PRAGMA table_info(comments)")}
    assert not {"author", "username", "user"} & cols


def test_comment_input_skips_tiny_comments(db):
    add_post(db, "instagram", "p1", "reel", days_ago(5) + "T10:00:00+00:00", 100, caption="A reel")
    comments._store(db, "instagram", "p1", "c1", None, "🔥", 0, days_ago(2) + "T10:00:00+00:00")
    comments._store(db, "instagram", "p1", "c2", None, "What camera do you use?", 3, days_ago(2) + "T10:00:00+00:00")
    db.commit()
    texts = [x["text"] for x in comments._input(db, 365)]
    assert texts == ["What camera do you use?"]


def test_youtube_comments_skip_without_key(db):
    assert comments.ingest_youtube().startswith("skipped")


def test_youtube_comment_errors_do_not_echo_api_key(db, monkeypatch):
    import httplib2
    from googleapiclient.errors import HttpError

    secret = "private-youtube-api-key"
    monkeypatch.setattr(comments, "get_secret",
                        lambda name: secret if name == "youtube_comments_api_key" else None)
    monkeypatch.setattr("googleapiclient.discovery.build", lambda *args, **kwargs: Youtube())
    add_post(db, "youtube", "video1", "long", days_ago(5) + "T00:00:00Z", 100, title="Video")

    class Request:
        uri = f"https://youtube.googleapis.com/youtube/v3/commentThreads?key={secret}"

        def execute(self):
            raise HttpError(httplib2.Response({"status": "403"}),
                            b'{"error":{"errors":[{"reason":"quotaExceeded"}]}}', uri=self.uri)

    class Youtube:
        def commentThreads(self):
            return self

        def list(self, **kwargs):
            return Request()

    message = comments.daily()
    assert "youtube failed" in message
    assert secret not in message
