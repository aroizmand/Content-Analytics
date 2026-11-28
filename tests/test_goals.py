"""Goals: set on any catalog metric, validated against today's value, reached once
(one notification, then a prompt for the next target), and kept in history when replaced."""
import pytest
from fastapi.testclient import TestClient

from conftest import add_post, add_yt_day, days_ago

HDR = {"X-HQ-Client": "dashboard"}


@pytest.fixture
def client(db):
    from backend.app.api import app
    return TestClient(app, base_url="http://localhost")


def _yt_subs(db, followers):
    add_yt_day(db, days_ago(1), views=100, subs_gained=5, followers=followers)


def test_every_catalog_metric_has_a_current_value_row(db):
    from backend.app.goals import CATALOG, current_values

    assert set(current_values(db)) == set(CATALOG)


def test_goal_must_be_above_the_current_value(client, db):
    _yt_subs(db, 800)
    r = client.post("/api/goals/yt_subscribers", json={"target": 500}, headers=HDR)
    assert r.status_code == 422 and "already at 800" in r.json()["detail"]
    assert client.post("/api/goals/nope", json={"target": 5}, headers=HDR).status_code == 422
    assert client.post("/api/goals/yt_subscribers", json={"target": 1000, "target_date": "2001-01-01"},
                       headers=HDR).status_code == 422


def test_set_reach_notify_once_then_set_next(client, db, monkeypatch):
    from backend.app import alerts, goals

    _yt_subs(db, 800)
    m = client.post("/api/goals/yt_subscribers", json={"target": 1000}, headers=HDR).json()["metrics"]
    g = next(x for x in m if x["key"] == "yt_subscribers")["goal"]
    assert g["baseline"] == 800 and g["achieved_at"] is None and abs(g["progress"] - 0.8) < 1e-9

    add_yt_day(db, days_ago(0), views=100, subs_gained=250, followers=1050)
    assert [x["key"] for x in goals.check_reached(db)] == ["yt_subscribers"]
    assert goals.check_reached(db) == []  # stamped once
    db.commit()

    sent = []
    monkeypatch.setattr(alerts, "notify", lambda title, body: sent.append(title) or True)
    found = alerts.alerts(db)
    assert [a["level"] for a in found if a["key"].startswith("goal_reached")] == ["success"]
    alerts.notify_new(found)
    alerts.notify_new(alerts.alerts(db))
    assert len(sent) == 1 and "Goal reached" in sent[0]

    g = next(x for x in client.get("/api/goals").json()["metrics"] if x["key"] == "yt_subscribers")["goal"]
    assert g["achieved_at"] and g["suggested_next"] > 1050

    nxt = client.post("/api/goals/yt_subscribers", json={"target": 2500}, headers=HDR).json()
    g = next(x for x in nxt["metrics"] if x["key"] == "yt_subscribers")["goal"]
    assert g["target"] == 2500 and g["achieved_at"] is None and g["baseline"] == 1050
    assert [(h["target"], h["outcome"]) for h in nxt["history"]] == [(1000, "achieved")]
    assert not [a for a in alerts.alerts(db) if a["key"].startswith("goal_reached")]


def test_remove_goal_keeps_history(client, db):
    add_post(db, "instagram", "p1", "reel", days_ago(3), views=500)
    client.post("/api/goals/ig_posts_30d", json={"target": 12}, headers=HDR)
    r = client.delete("/api/goals/ig_posts_30d", headers=HDR).json()
    assert next(x for x in r["metrics"] if x["key"] == "ig_posts_30d")["goal"] is None
    assert r["history"][0]["outcome"] == "removed" and r["history"][0]["final_value"] == 1
    assert client.delete("/api/goals/ig_posts_30d", headers=HDR).status_code == 404


def test_goals_feed_overview_runway_and_quests(client, db):
    from backend.app import game, runway

    _yt_subs(db, 800)
    client.post("/api/goals/yt_watch_hours", json={"target": 3000}, headers=HDR)
    client.post("/api/goals/yt_views_28d", json={"target": 50000}, headers=HDR)
    simple = client.get("/api/simple").json()["goals"]
    assert {g["key"]: g["status"] for g in simple} == {"yt_watch_hours": "collecting", "yt_views_28d": "tracking"}
    assert runway.runway(db)["target"] == 3000
    titles = [q["title"] for q in game.compute_quests(db)["main"]]
    assert any("50,000 YouTube views" in t for t in titles)


def test_suggest_next_is_a_round_number_above_both():
    from backend.app.goals import suggest_next

    assert suggest_next(1050, 1000) == 1750
    assert suggest_next(12, 10) == 20
    assert suggest_next(None, None) == 10
