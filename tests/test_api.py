"""API: local-only hardening, and every read endpoint survives an empty or near-empty database."""
import pytest
from fastapi.testclient import TestClient

from conftest import add_ig_day, add_post, add_yt_day, days_ago

HDR = {"X-HQ-Client": "dashboard"}


@pytest.fixture
def client(db):
    from backend.app.api import app
    return TestClient(app, base_url="http://localhost")


def test_foreign_host_is_rejected(client):
    assert client.get("/api/meta", headers={"Host": "evil.example"}).status_code == 403


def test_writes_need_the_client_header(client):
    assert client.post("/api/experiments", json={"title": "x"}).status_code == 403
    assert client.post("/api/experiments", json={"title": "Try a cost hook"}, headers=HDR).status_code == 200


def test_experiment_validation(client):
    client.post("/api/experiments", json={"title": "Try"}, headers=HDR)
    eid = client.get("/api/experiments").json()["experiments"][0]["id"]
    assert client.post(f"/api/experiments/{eid}", json={"metric": "bogus"}, headers=HDR).status_code == 400
    assert client.post(f"/api/experiments/{eid}", json={"started_on": "15/11/2026"}, headers=HDR).status_code == 400
    assert client.post(f"/api/experiments/{eid}", json={"status": "running"}, headers=HDR).status_code == 200
    e = client.get("/api/experiments").json()["experiments"][0]
    assert e["status"] == "running" and e["started_on"]  # start date filled in automatically


READS = ["/api/meta", "/api/alerts", "/api/character", "/api/overview", "/api/timeseries?days=30", "/api/posts",
         "/api/patterns", "/api/geo", "/api/audience", "/api/bridge", "/api/debrief", "/api/review", "/api/simple",
         "/api/experiments", "/api/timing", "/api/mediakit", "/api/comments", "/api/runway", "/api/launches", "/api/setup", "/api/goals",
         "/api/preferences"]


@pytest.mark.parametrize("path", READS)
def test_reads_on_empty_db(client, path):
    assert client.get(path).status_code == 200, path


@pytest.mark.parametrize("path", READS)
def test_reads_with_some_data(client, db, path):
    for n in range(1, 40):
        add_ig_day(db, days_ago(n), views=100 + n, reach=80, follows=2, unfollows=1, followers=1300 + n)
        add_yt_day(db, days_ago(n + 2), views=20, subs_gained=1, long_minutes=30)
    for i in range(8):
        add_post(db, "instagram", f"r{i}", "reel", days_ago(3 * i + 8) + "T12:00:00+00:00", 1000 + 500 * i,
                 caption=f"Reel {i}", reach=800, likes=50)
    add_post(db, "youtube", "f1", "long", days_ago(20) + "T00:00:00Z", 300, title="A film", duration_s=900)
    assert client.get(path).status_code == 200, path


def test_runway_params_are_clamped(client):
    r = client.get("/api/runway?films_per_year=10000&views_x=-5").json()
    assert r["params"]["films_per_year"] == 104 and r["params"]["views_x"] == 0.1


def test_setup_status_exposes_no_credentials(client, monkeypatch):
    from backend.app import api

    values = {"instagram_token": "do-not-return-this"}
    monkeypatch.setattr(api, "get_secret", lambda name: values.get(name))
    response = client.get("/api/setup")
    assert response.status_code == 200
    assert response.json()["instagram"] is True
    assert "do-not-return-this" not in response.text


def test_instagram_setup_validates_and_does_not_return_token(client, monkeypatch):
    from backend.app import api
    from backend.app.ingest import instagram

    saved = {}
    monkeypatch.setattr(instagram, "_find_ig_user", lambda graph: "account-123")
    monkeypatch.setattr(api, "set_secret", lambda key, value: saved.update({key: value}))
    response = client.post("/api/setup/instagram", json={"secret": "page-token"}, headers=HDR)
    assert response.status_code == 200
    assert response.json() == {"connected": True, "account_id": "account-123"}
    assert saved == {"instagram_token": "page-token"}
    assert "page-token" not in response.text


def test_instagram_network_error_does_not_echo_token(client, monkeypatch):
    from backend.app.ingest import instagram

    secret = "private-page-token"

    def fail_with_url(*args, **kwargs):
        raise instagram.requests.ConnectionError(f"request failed: access_token={secret}")

    monkeypatch.setattr(instagram.requests.Session, "get", fail_with_url)
    response = client.post("/api/setup/instagram", json={"secret": secret}, headers=HDR)
    assert response.status_code == 502
    assert secret not in response.text


def test_preferences_are_editable_and_validated(client):
    assert client.get("/api/preferences").json() == {"channel_name": "", "ai_monthly_budget_usd": 5.0, "weekly_content_hours": 9.0}
    named = client.post("/api/preferences", json={"channel_name": "  Wander Lab "}, headers=HDR).json()
    assert named["channel_name"] == "Wander Lab" and client.get("/api/meta").json()["channel_name"] == "Wander Lab"
    assert client.get("/api/character").json()["identity"]["name"] == "Wander Lab"
    assert client.post("/api/preferences", json={"channel_name": "x" * 61}, headers=HDR).status_code == 422
    saved = client.post("/api/preferences", json={"ai_monthly_budget_usd": 12.5}, headers=HDR)
    assert saved.status_code == 200 and saved.json()["ai_monthly_budget_usd"] == 12.5
    assert client.get("/api/meta").json()["ai_budget"] == 12.5
    assert client.post("/api/preferences", json={"weekly_content_hours": 0}, headers=HDR).status_code == 422
    assert client.post("/api/preferences", json={"bogus": 1}, headers=HDR).status_code == 422
