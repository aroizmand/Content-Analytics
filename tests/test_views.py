"""Silver/gold SQL views: the layer every page reads from."""
from conftest import add_ig_day, add_yt_day, days_ago


def test_silver_daily_maps_instagram_metrics(db):
    add_ig_day(db, days_ago(2), views=1000, reach=700, follows=12, unfollows=3, followers=1400)
    r = db.execute("SELECT * FROM silver_daily WHERE date=?", (days_ago(2),)).fetchone()
    assert (r["ig_views"], r["ig_reach"], r["ig_follows"], r["ig_unfollows"], r["ig_followers"]) == (1000, 700, 12, 3, 1400)


def test_silver_daily_youtube_split_defaults_to_zero_when_day_exists(db):
    # A YouTube day with views but no long-form split row means 0 long-form minutes, not NULL...
    add_yt_day(db, days_ago(5), views=50)
    r = db.execute("SELECT yt_long_watch_minutes, yt_external_views FROM silver_daily WHERE date=?", (days_ago(5),)).fetchone()
    assert r["yt_long_watch_minutes"] == 0 and r["yt_external_views"] == 0
    # ...while a day with no YouTube data at all stays NULL (so it isn't counted as a zero day).
    add_ig_day(db, days_ago(1), views=10)
    r = db.execute("SELECT yt_long_watch_minutes FROM silver_daily WHERE date=?", (days_ago(1),)).fetchone()
    assert r["yt_long_watch_minutes"] is None


def test_gold_goals_are_not_seeded_with_another_creator_targets(db):
    assert db.execute("SELECT COUNT(*) FROM gold_goals").fetchone()[0] == 0


def test_long_form_hours_goal_sums_trailing_year(db):
    db.execute("""INSERT INTO goals (key, platform, metric, baseline, baseline_date, target, target_date, note)
                  VALUES ('yt_watch_hours', 'youtube', 'long_form_watch_hours', 0, date('now'), 4000, NULL, NULL)""")
    add_yt_day(db, days_ago(10), views=100, long_minutes=600)    # 10 h, inside the window
    add_yt_day(db, days_ago(400), views=100, long_minutes=6000)  # outside the 365-day window
    g = db.execute("SELECT current FROM gold_goals WHERE key='yt_watch_hours'").fetchone()
    assert abs(g["current"] - 10) < 0.01
