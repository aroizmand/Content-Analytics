"""Desktop packaging: the app identifies itself (so it never opens another local dashboard
that happens to share a port), and the scheduled tasks it registers are valid and point at it."""
import xml.etree.ElementTree as ET

from fastapi.testclient import TestClient

NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


def test_meta_identifies_the_app(db):
    from backend.app.api import app
    from backend.app.config import APP_ID

    assert TestClient(app, base_url="http://localhost").get("/api/meta").json()["app"] == APP_ID


def test_port_is_not_the_other_dashboards():
    from backend.app.config import PORT

    assert PORT != 8787


def test_task_definitions_are_valid_and_run_this_app():
    from backend import desktop

    tasks = desktop.task_definitions()
    assert set(tasks) == {desktop.SERVER_TASK, desktop.SYNC_TASK}
    for name, xml in tasks.items():
        root = ET.fromstring(xml.split("?>", 1)[1])  # drop the UTF-16 declaration for parsing
        args = root.find("t:Actions/t:Exec/t:Arguments", NS).text
        assert ("--serve" in args) == (name == desktop.SERVER_TASK)
        assert ("--daily" in args) == (name == desktop.SYNC_TASK)
        assert root.find("t:Principals/t:Principal/t:RunLevel", NS).text == "LeastPrivilege"
    sync = ET.fromstring(tasks[desktop.SYNC_TASK].split("?>", 1)[1])
    assert len(sync.findall("t:Triggers/t:CalendarTrigger", NS)) == 3
    assert sync.find("t:Settings/t:WakeToRun", NS).text == "true"


def test_sync_before_setup_raises_no_alerts(db, monkeypatch):
    """A fresh install runs the scheduled sync before anything is connected: that must not
    show 'sync failed' banners or Windows notifications."""
    import sys

    from backend import run_daily
    from backend.app import alerts

    sent = []
    monkeypatch.setattr(alerts, "notify", lambda title, body: sent.append(title) or True)
    monkeypatch.setattr(sys, "argv", ["run_daily"])
    run_daily.main()
    assert alerts.alerts(db) == []
    assert sent == []
