"""Claude Desktop registration: merges into an existing config without touching other servers,
removes cleanly, and refuses when Claude Desktop was never installed."""
import json

import pytest


@pytest.fixture
def appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return tmp_path


def test_register_merges_and_unregister_removes(appdata):
    from backend.app import claude_desktop as cd

    cfg = appdata / "Roaming" / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(json.dumps({"mcpServers": {"other-app": {"command": "x"}}, "theme": "dark"}))
    assert cd.installed() and not cd.connected()

    cd.register()
    data = json.loads(cfg.read_text())
    assert data["mcpServers"]["other-app"] == {"command": "x"} and data["theme"] == "dark"
    assert data["mcpServers"][cd.NAME]["args"][-1] == "--mcp"
    assert cd.connected() and cfg.with_suffix(".json.bak").exists()

    cd.unregister()
    assert cd.NAME not in json.loads(cfg.read_text())["mcpServers"] and not cd.connected()


def test_register_needs_claude_desktop(appdata):
    from backend.app import claude_desktop as cd

    assert not cd.installed()
    with pytest.raises(RuntimeError):
        cd.register()
    assert cd.unregister() == []  # nothing to clean up, nothing created
