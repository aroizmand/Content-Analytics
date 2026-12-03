"""Experiment verdict rules: the thing that tells you whether an action 'worked'."""
import json

from conftest import add_ig_day, add_post, days_ago

from backend.app import experiments as x


def _ig_views(db, start_ago, end_ago, per_day):
    for n in range(end_ago, start_ago + 1):
        add_ig_day(db, days_ago(n), views=per_day)


def test_too_early_under_min_days(db):
    _ig_views(db, 60, 0, 100)
    r = x.evaluate(db, {"started_on": days_ago(5), "metric": "ig_views_per_day"})
    assert r["verdict"] == "too_early"


def test_better_when_up_20_percent_or_more(db):
    _ig_views(db, 60, 21, 100)   # before window
    _ig_views(db, 20, 0, 150)    # during: +50%
    r = x.evaluate(db, {"started_on": days_ago(20), "metric": "ig_views_per_day"})
    assert r["verdict"] == "better"
    assert abs(r["change"] - 0.5) < 0.01


def test_worse_and_same(db):
    _ig_views(db, 60, 21, 100)
    _ig_views(db, 20, 0, 70)
    assert x.evaluate(db, {"started_on": days_ago(20), "metric": "ig_views_per_day"})["verdict"] == "worse"
    _ig_views(db, 20, 0, 110)  # +10%: inside the +-20% band
    assert x.evaluate(db, {"started_on": days_ago(20), "metric": "ig_views_per_day"})["verdict"] == "same"


def test_post_metrics_need_enough_posts(db):
    add_post(db, "instagram", "r1", "reel", days_ago(15) + "T10:00:00+00:00", 5000)
    r = x.evaluate(db, {"started_on": days_ago(20), "metric": "ig_reel_median_views"})
    assert r["verdict"] == "too_few"


def test_unknown_or_unstarted_experiment_has_no_result(db):
    assert x.evaluate(db, {"started_on": None, "metric": "ig_views_per_day"}) is None
    assert x.evaluate(db, {"started_on": days_ago(20), "metric": "nope"}) is None


def test_guess_metric():
    assert x.guess_metric("Tighten the first 90 seconds and add chapters") == "film_retention_30s"
    assert x.guess_metric("Add a link sticker to every story") == "story_link_taps"
    assert x.guess_metric("Publish the next long film") == "yt_long_hours_per_day"
    assert x.guess_metric("Open reels with a cost hook") == "ig_reel_median_views"


def test_import_from_debrief_is_idempotent_and_uses_given_metric(db):
    review = {"actions": [
        {"title": "A", "why": "w", "hours_per_week": 2, "metric_to_watch": "m", "metric": "yt_net_subs_per_day"},
        {"title": "B: tighten the first 60 seconds", "why": "w", "hours_per_week": 1, "metric_to_watch": "m"},
    ]}
    db.execute("INSERT INTO ai_reviews (month, review, partial) VALUES ('2026-10', ?, 0)", (json.dumps(review),))
    db.commit()
    assert x.import_from_debrief(db) == 2
    assert x.import_from_debrief(db) == 0  # second import adds nothing
    metrics = dict(db.execute("SELECT title, metric FROM experiments").fetchall())
    assert metrics["A"] == "yt_net_subs_per_day"              # Claude's choice wins
    assert metrics["B: tighten the first 60 seconds"] == "film_retention_30s"  # keyword fallback


def test_partial_debriefs_are_not_auto_imported(db):
    db.execute("INSERT INTO ai_reviews (month, review, partial) VALUES ('2026-11', ?, 1)",
               (json.dumps({"actions": [{"title": "X"}]}),))
    db.commit()
    assert x.import_from_debrief(db) == 0
    assert x.import_from_debrief(db, "2026-11") == 1  # but can be imported on request


def test_partial_debrief_is_replaced_once_the_month_is_over(db, monkeypatch):
    """A mid-month debrief (Generate button) must not block the full-month one the daily job writes."""
    from backend.app import ai_review

    calls = []
    monkeypatch.setattr(ai_review, "get_secret", lambda name: "key")
    monkeypatch.setattr(ai_review, "_call", lambda *a, **k: calls.append(a) or {"grade": "B", "actions": []})
    db.execute("INSERT INTO ai_reviews (month, review, partial) VALUES ('2020-01', '{}', 1)")
    db.commit()

    assert "written" in ai_review.write_review("2020-01")
    assert len(calls) == 1
    assert db.execute("SELECT partial FROM ai_reviews WHERE month='2020-01'").fetchone()[0] == 0
    assert "already exists" in ai_review.write_review("2020-01")  # a complete one is kept
    assert len(calls) == 1
