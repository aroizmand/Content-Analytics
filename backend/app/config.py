import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# App identity. Everything that could collide with another local app on the same PC
# (port, data folder, credential-store service, scheduled tasks) is derived from here.
APP_ID = "content-analytics"
APP_NAME = "Content Analytics"
PORT = int(os.environ.get("SHIFU_PORT", "8790"))  # 8787 belongs to another local dashboard

# FROZEN: running from the packaged installer build (PyInstaller), not from a source checkout.
# REPO_ROOT is then the bundle folder, which holds frontend/dist and the .sql files.
FROZEN = bool(getattr(sys, "frozen", False))
REPO_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
if not FROZEN:
    load_dotenv(REPO_ROOT / ".env")


def _default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / APP_ID
    return Path.home() / f".{APP_ID}"


DATA_DIR = Path(os.environ.get("DATA_DIR") or _default_data_dir())
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "analytics.db"

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

INSTAGRAM_USER_ID = os.environ.get("INSTAGRAM_USER_ID")  # optional; found via the Page otherwise
GRAPH_VERSION = os.environ.get("GRAPH_VERSION", "v27.0")

# AI settings are non-secret configuration; API keys are stored in the OS credential store.
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")
AI_MONTHLY_BUDGET_USD = float(os.environ.get("AI_MONTHLY_BUDGET_USD", "5"))

# Optional backup mirror. The live database stays outside the repository.
_mirror = os.environ.get("BACKUP_MIRROR_DIR")
BACKUP_MIRROR_DIR = (None if (_mirror or "").lower() == "off"
                     else Path(_mirror) if _mirror
                     else None)
