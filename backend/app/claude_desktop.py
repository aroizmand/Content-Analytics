"""Register the read-only analytics MCP server in Claude Desktop (Windows), so the creator can
ask Claude questions about their numbers using their Claude subscription (no API key).

Writes one "content-analytics" entry into claude_desktop_config.json, merging with existing
settings (a .bak copy is kept). Microsoft Store builds of Claude Desktop read their config from
%LOCALAPPDATA%\\Claude-Data\\claude_<id>\\ (older ones from the package's LocalCache), so every
location that exists is updated. Claude Desktop must be restarted afterwards.
"""
import json
import os
import shutil
import sys
from pathlib import Path

from .config import APP_ID, FROZEN

NAME = APP_ID


def entry() -> dict:
    """How Claude Desktop starts the server: the packaged exe, or the venv Python from source."""
    if FROZEN:
        return {"command": sys.executable, "args": ["--mcp"]}
    repo = Path(__file__).resolve().parents[2]
    py = repo / ".venv" / "Scripts" / "python.exe"
    return {"command": str(py if py.exists() else sys.executable), "args": [str(repo / "backend" / "desktop.py"), "--mcp"]}


def config_paths(existing_only: bool = False) -> list[Path]:
    appdata, local = os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")
    paths = [Path(appdata) / "Claude" / "claude_desktop_config.json"] if appdata else []
    if local:
        data = Path(local) / "Claude-Data"
        if data.exists():
            paths += [d / "claude_desktop_config.json" for d in data.glob("claude_*") if d.is_dir()]
        pkgs = Path(local) / "Packages"
        if pkgs.exists():
            paths += [p / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json" for p in pkgs.glob("Claude_*")]
    return [p for p in paths if p.parent.exists()] if existing_only else paths


def installed() -> bool:
    """Claude Desktop has been run on this PC (its config folder exists)."""
    return bool(config_paths(existing_only=True))


def _read(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8").strip()
    return json.loads(text) if text else {}


def connected() -> bool:
    want = entry()
    for path in config_paths(existing_only=True):
        try:
            if _read(path).get("mcpServers", {}).get(NAME) == want:
                return True
        except (OSError, ValueError):
            continue
    return False


def _write(remove: bool) -> list[str]:
    done = []
    for path in config_paths(existing_only=True):
        try:
            cfg = _read(path)
        except ValueError:
            raise RuntimeError(f"Claude Desktop's settings file is not valid JSON: {path}") from None
        servers = cfg.setdefault("mcpServers", {})
        if remove and NAME not in servers:
            continue
        if path.exists():
            shutil.copy2(path, path.with_suffix(".json.bak"))
        if remove:
            servers.pop(NAME, None)
        else:
            servers[NAME] = entry()
        path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        done.append(str(path))
    return done


def register() -> list[str]:
    if not installed():
        raise RuntimeError("Claude Desktop isn't installed on this computer yet (or hasn't been opened once).")
    return _write(remove=False)


def unregister() -> list[str]:
    return _write(remove=True)
