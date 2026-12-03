# PyInstaller recipe for ContentAnalytics.exe (one folder, no console window).
# Built by packaging\build.ps1; frontend\dist must already be built.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent

hidden = (collect_submodules("uvicorn") + collect_submodules("backend")
          + collect_submodules("keyring.backends")
          + collect_submodules("mcp", filter=lambda n: not n.startswith("mcp.cli")))  # mcp.cli needs typer; unused
datas = [
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
    (str(ROOT / "backend" / "app" / "schema.sql"), "backend/app"),
    (str(ROOT / "backend" / "app" / "views.sql"), "backend/app"),
    (str(ROOT / "scheduler" / "hq.ico"), "assets"),               # window/taskbar icon (backend/winbrand.py)
]
datas += collect_data_files("googleapiclient")      # API discovery documents
datas += copy_metadata("keyring")                   # keyring finds its backends via entry points
datas += copy_metadata("google-api-python-client")
datas += copy_metadata("mcp")                       # Claude Desktop connection (--mcp)

a = Analysis(
    [str(ROOT / "backend" / "desktop.py")],
    pathex=[str(ROOT)],
    hiddenimports=hidden,
    datas=datas,
    excludes=["tkinter", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ContentAnalytics",
    icon=str(ROOT / "scheduler" / "hq.ico"),
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ContentAnalytics")
