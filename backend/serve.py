"""Start the dashboard: python -m backend.serve  ->  http://localhost:<config.PORT>

Safe to run windowless (pythonw) and safe to run twice: if the app is already serving on
the port, it exits quietly. If a *different* app holds the port, it says so instead of
pretending to be running. Logs go to <DATA_DIR>\\logs\\server.log when there is no console.
"""
import json
import socket
import sys
import urllib.request
import webbrowser

from .app.config import APP_ID, DATA_DIR, PORT

URL = f"http://localhost:{PORT}"
_PROBE = f"http://127.0.0.1:{PORT}"  # not "localhost": Windows tries IPv6 first and the refusal takes ~2 s


def port_in_use(port: int = PORT) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def shifu_running() -> bool:
    """True only if the server on PORT is this app (another dashboard may use the same port)."""
    try:
        with urllib.request.urlopen(_PROBE + "/api/meta", timeout=3) as r:
            return json.load(r).get("app") == APP_ID
    except Exception:
        return False


def redirect_logs(name: str) -> None:
    """Windowless builds (pythonw / packaged exe) have no stdout: write to a rotating log file."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    logs = DATA_DIR / "logs"
    logs.mkdir(exist_ok=True)
    path = logs / name
    if path.exists() and path.stat().st_size > 2_000_000:  # rotate at ~2 MB, keep 3
        for i in (2, 1):
            if (logs / f"{name}.{i}").exists():
                (logs / f"{name}.{i}").replace(logs / f"{name}.{i + 1}")
        path.replace(logs / f"{name}.1")
    log = open(path, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log


def main() -> None:
    if port_in_use():
        if shifu_running():
            return  # already running
        raise SystemExit(f"Port {PORT} is used by another program. Set SHIFU_PORT to a free port.")
    redirect_logs("server.log")

    import uvicorn

    from .app.api import app

    if "--no-browser" not in sys.argv:
        webbrowser.open(URL)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning", log_config=None)


if __name__ == "__main__":
    main()
