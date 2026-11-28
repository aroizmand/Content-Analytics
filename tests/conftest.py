"""Test setup: every test gets a fresh, empty database in a temp folder.

DATA_DIR is set before any backend module is imported, so the real database in
%LOCALAPPDATA% is never touched. AI and YouTube-comment keys are blanked, so nothing
calls an external API (the code skips those steps when the key is empty).
"""
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="hq-test-")
os.environ["DATA_DIR"] = _TMP
os.environ["BACKUP_MIRROR_DIR"] = "off"
os.environ["SHIFU_CREDENTIAL_SERVICE"] = "Content-analytics-test"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from backend.app import config  # noqa: E402

assert str(config.DATA_DIR) == _TMP, "tests must never run against the real DATA_DIR"


@pytest.fixture
def db(tmp_path, monkeypatch):
    """Fresh schema + views in a new database file per test; yields an open connection.
    (A new file instead of deleting the old one: Windows keeps SQLite files locked while
    any connection is still open.)"""
    from backend.app import db as dbmod

    path = tmp_path / "analytics.db"
    monkeypatch.setattr(dbmod, "DB_PATH", path)
    monkeypatch.setattr(config, "DB_PATH", path)
    dbmod.init_db()
    c = dbmod.connect()
    yield c
    c.close()


def days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


def add_ig_day(c, d: str, views=None, reach=None, follows=None, unfollows=None, followers=None):
    c.execute("INSERT OR REPLACE INTO account_daily (platform, date, followers) VALUES ('instagram', ?, ?)", (d, followers))
    for metric, v in (("views", views), ("reach", reach), ("follows_and_unfollows:FOLLOWER", follows),
                      ("follows_and_unfollows:NON_FOLLOWER", unfollows)):
        if v is not None:
            c.execute("INSERT OR REPLACE INTO account_metrics_daily (platform, date, metric, value) VALUES ('instagram',?,?,?)",
                      (d, metric, v))
    c.commit()


def add_yt_day(c, d: str, views=0, subs_gained=0, subs_lost=0, long_minutes=None, followers=None):
    c.execute("""INSERT OR REPLACE INTO account_daily (platform, date, followers, views, watch_minutes, subs_gained, subs_lost)
                 VALUES ('youtube', ?, ?, ?, ?, ?, ?)""", (d, followers, views, long_minutes or 0, subs_gained, subs_lost))
    if long_minutes is not None:
        c.execute("""INSERT OR REPLACE INTO account_metrics_daily (platform, date, metric, value)
                     VALUES ('youtube', ?, 'watch_minutes:ct:videoOnDemand', ?)""", (d, long_minutes))
    c.commit()


def add_post(c, platform, post_id, post_type, published, views, caption="", reach=None, likes=0, comments=0,
             shares=0, saves=0, duration_s=None, title=None, snapshot=None):
    c.execute("""INSERT OR REPLACE INTO posts (platform, post_id, title, caption, url, post_type, published_at, duration_s)
                 VALUES (?,?,?,?,?,?,?,?)""",
              (platform, post_id, title, caption, f"https://example.test/{post_id}", post_type, published, duration_s))
    c.execute("""INSERT OR REPLACE INTO post_metrics_daily (platform, post_id, date, views, likes, comments, shares, saves, reach)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (platform, post_id, snapshot or date.today().isoformat(), views, likes, comments, shares, saves, reach))
    c.commit()
