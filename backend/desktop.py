"""Desktop entry point. In the packaged build this is ContentAnalytics.exe; from source it is
`python -m backend.desktop`.

  (no args)          open the dashboard window, starting the local server if needed
  --serve            run the local server (what the logon task and the launcher start)
  --daily            run the data sync once (what the scheduled task runs)
  --mcp              Claude Desktop's read-only connection (stdio; registered from Settings)
  --install          register the Windows scheduled tasks for this copy of the app
  --uninstall        remove the scheduled tasks and stop the server
  --uninstall --purge  also delete saved connections and the local analytics folder

Everything here is per-user: no administrator rights are needed.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from xml.sax.saxutils import escape

if __package__ in (None, ""):  # PyInstaller runs this file as a script
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "backend"

from backend.app.config import APP_NAME, DATA_DIR, FROZEN, PORT, REPO_ROOT  # noqa: E402
from backend.serve import URL, port_in_use, redirect_logs, shifu_running  # noqa: E402

NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW
DETACHED = 0x00000008   # DETACHED_PROCESS
SERVER_TASK = f"{APP_NAME} Server"
SYNC_TASK = APP_NAME
SECRET_NAMES = ["instagram_token", "youtube_credentials", "youtube_oauth_client",
                "youtube_comments_api_key", "anthropic_api_key"]


def message(text: str, title: str = APP_NAME, error: bool = False) -> None:
    """A plain Windows message box (the packaged app has no console to print to)."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10 if error else 0x40)
    except Exception:
        print(text)


def self_command(*args: str) -> list[str]:
    """How to start this app again with arguments: the exe itself, or pythonw + module from source."""
    if FROZEN:
        return [sys.executable, *args]
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return [str(pyw if pyw.exists() else sys.executable), "-m", "backend.desktop", *args]


# ---------------------------------------------------------------- open the window
def find_edge():
    candidates = [
        shutil.which("msedge"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"),
    ]
    return next((c for c in candidates if c and os.path.exists(c)), None)


def open_window() -> None:
    if not shifu_running():
        if port_in_use():
            message(f"{APP_NAME} could not start because another program is using port {PORT}.\n\n"
                    "Restart the computer and try again. If this keeps happening, contact the person "
                    "who gave you the app.", error=True)
            return
        subprocess.Popen(self_command("--serve"), cwd=REPO_ROOT, creationflags=NO_WINDOW | DETACHED, close_fds=True)
        for _ in range(90):  # up to ~45 s on a cold start
            if shifu_running():
                break
            time.sleep(0.5)
        else:
            message(f"{APP_NAME} took too long to start.\n\nTry opening it again. Details are in:\n"
                    f"{DATA_DIR / 'logs' / 'server.log'}", error=True)
            return
    edge = find_edge()
    if edge:
        subprocess.Popen([edge, f"--app={URL}", "--window-size=1440,960"], creationflags=DETACHED, close_fds=True)
        brand_window()
    else:
        webbrowser.open(URL)


def app_icon() -> Path:
    """The .ico shipped with the app (bundled under assets/ in the packaged build)."""
    return REPO_ROOT / ("assets" if FROZEN else "scheduler") / "hq.ico"


def brand_window() -> None:
    """Make the Edge app window show as Content Analytics (own taskbar icon and group), not Edge."""
    try:
        from backend import winbrand

        relaunch = (subprocess.list2cmdline([sys.executable]) if FROZEN else
                    subprocess.list2cmdline([str(Path(sys.executable).with_name("pythonw.exe")),
                                             str(REPO_ROOT / "scheduler" / "open_hq.pyw")]))
        winbrand.brand_app_window(relaunch, str(app_icon()), (APP_NAME, f"localhost:{PORT}", f"127.0.0.1:{PORT}"),
                                  APP_NAME)
    except Exception:
        pass  # cosmetic only: the window works either way


# ---------------------------------------------------------------- scheduled sync
def wait_for_network(seconds: int = 60) -> None:
    """After waking from sleep the network can take a moment to come back."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=3).close()
            return
        except OSError:
            time.sleep(5)


def run_daily() -> None:
    redirect_logs("run_daily.log")
    try:  # a log file handed over by the Refresh button is block-buffered: show each step as it finishes
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    print(f"==== {time.strftime('%Y-%m-%d %H:%M')} sync ====", flush=True)
    wait_for_network()
    sys.argv = [sys.argv[0]]  # run_daily parses its own flags
    from backend import run_daily as job

    job.main()


# ---------------------------------------------------------------- Windows scheduled tasks
def _task_xml(description: str, triggers: str, args: list[str], time_limit: str, wake: bool) -> str:
    user = escape(f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}")
    exe, *rest = args
    arg_str = escape(subprocess.list2cmdline(rest))
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>{escape(description)}</Description></RegistrationInfo>
  <Triggers>{triggers.replace("{user}", user)}</Triggers>
  <Principals><Principal id="Author"><UserId>{user}</UserId><LogonType>InteractiveToken</LogonType>
    <RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <WakeToRun>{str(wake).lower()}</WakeToRun>
    <ExecutionTimeLimit>{time_limit}</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(exe)}</Command><Arguments>{arg_str}</Arguments>
    <WorkingDirectory>{escape(str(REPO_ROOT))}</WorkingDirectory></Exec></Actions>
</Task>"""


def task_definitions() -> dict[str, str]:
    logon = "<LogonTrigger><UserId>{user}</UserId>%s</LogonTrigger>"
    day = "".join(f"<CalendarTrigger><StartBoundary>2026-01-01T{h}:00:00</StartBoundary>"
                  "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>"
                  for h in ("08", "14", "20"))
    return {
        SERVER_TASK: _task_xml(f"Starts the {APP_NAME} dashboard server in the background at sign-in.",
                               logon % "", self_command("--serve"), "PT0S", wake=False),
        SYNC_TASK: _task_xml(f"Refreshes {APP_NAME} data from YouTube and Instagram three times a day.",
                             day + logon % "<Delay>PT5M</Delay>", self_command("--daily"), "PT30M", wake=True),
    }


def _schtasks(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["schtasks", *args], capture_output=True, text=True, creationflags=NO_WINDOW)


def install_tasks() -> None:
    for name, xml in task_definitions().items():
        with tempfile.NamedTemporaryFile("w", suffix=".xml", encoding="utf-16", delete=False) as f:
            f.write(xml)
        try:
            r = _schtasks("/Create", "/TN", name, "/XML", f.name, "/F")
        finally:
            os.unlink(f.name)
        if r.returncode != 0:
            raise SystemExit(f"Could not register the '{name}' task: {r.stderr.strip() or r.stdout.strip()}")
    _schtasks("/Run", "/TN", SERVER_TASK)


def stop_server() -> None:
    _schtasks("/End", "/TN", SERVER_TASK)
    if FROZEN:  # also any copy started by the launcher; never touches other apps' processes
        subprocess.run(["taskkill", "/F", "/IM", Path(sys.executable).name, "/FI", f"PID ne {os.getpid()}"],
                       capture_output=True, creationflags=NO_WINDOW)


def run_mcp() -> None:
    """Claude Desktop's read-only connection over stdin/stdout. Nothing else may write to stdout."""
    if sys.stdout is None or sys.stdin is None:  # windowless exe: attach to the pipes Claude Desktop passed
        sys.stdin = open(0, "r", encoding="utf-8", closefd=False)
        sys.stdout = open(1, "w", encoding="utf-8", closefd=False)
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    from backend import mcp_server

    mcp_server.server.run("stdio")


def uninstall(purge: bool) -> None:
    stop_server()
    for name in (SERVER_TASK, SYNC_TASK):
        _schtasks("/Delete", "/TN", name, "/F")
    try:  # the entry would point at an exe that is about to be deleted
        from backend.app import claude_desktop

        if FROZEN:
            claude_desktop.unregister()
    except Exception:
        pass
    if purge:
        from backend.app.credentials import delete_secret

        for name in SECRET_NAMES:
            try:
                delete_secret(name)
            except Exception:
                pass
        time.sleep(1)  # let the stopped server release the database files
        shutil.rmtree(DATA_DIR, ignore_errors=True)


def main() -> None:
    args = sys.argv[1:]
    if "--serve" in args:
        sys.argv = [sys.argv[0], "--no-browser"]
        from backend import serve
        serve.main()
    elif "--daily" in args:
        run_daily()
    elif "--mcp" in args:
        run_mcp()
    elif "--install" in args:
        install_tasks()
    elif "--uninstall" in args:
        uninstall(purge="--purge" in args)
    else:
        open_window()


if __name__ == "__main__":
    main()
