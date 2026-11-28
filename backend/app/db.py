import sqlite3
from pathlib import Path

from .config import DB_PATH

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
VIEWS_PATH = Path(__file__).with_name("views.sql")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        _migrate(conn)
        conn.executescript(VIEWS_PATH.read_text(encoding="utf-8"))


# Columns added after a table was first created (CREATE TABLE IF NOT EXISTS won't add them).
_ADDED_COLUMNS = {
    "content_tags": {"location": "TEXT", "has_youtube_cta": "INTEGER", "confidence": "REAL", "model": "TEXT"},
    "goals": {"achieved_at": "TEXT", "achieved_value": "REAL"},
}


def _migrate(conn: sqlite3.Connection) -> None:
    # Instagram timestamps were stored as '...+0000', which SQLite date() can't parse.
    conn.execute("""UPDATE posts SET published_at = substr(published_at, 1, length(published_at) - 2)
                    || ':' || substr(published_at, -2)
                    WHERE platform = 'instagram' AND published_at GLOB '*[+-][0-9][0-9][0-9][0-9]'""")
    for table, cols in _ADDED_COLUMNS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col, typ in cols.items():
            if col not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")


def set_state(key: str, value) -> None:
    with connect() as c:
        c.execute("""INSERT INTO app_state (key, value, updated_at) VALUES (?, ?, datetime('now','localtime'))
                     ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
                  (key, None if value is None else str(value)))


def get_state(key: str, default=None):
    with connect() as c:
        r = c.execute("SELECT value FROM app_state WHERE key=?", (key,)).fetchone()
    return r[0] if r else default


def backup(keep: int = 14) -> str:
    """Consistent copy of the live DB (safe while in use); keeps the newest `keep` files.
    The finished copy is then mirrored to BACKUP_MIRROR_DIR (OneDrive) for off-PC safety."""
    import shutil
    from datetime import datetime

    from .config import BACKUP_MIRROR_DIR, DATA_DIR

    folder = DATA_DIR / "backups"
    folder.mkdir(exist_ok=True)
    dest = folder / f"analytics-{datetime.now():%Y%m%d-%H%M}.db"
    with connect() as src:
        dst = sqlite3.connect(dest)
        src.backup(dst)
        dst.close()
    for old in sorted(folder.glob("analytics-*.db"))[:-keep]:
        old.unlink()
    set_state("backup_local", dest.name)

    if BACKUP_MIRROR_DIR is None:
        return f"{dest} (no off-PC mirror configured)"
    try:
        BACKUP_MIRROR_DIR.mkdir(parents=True, exist_ok=True)
        tmp = BACKUP_MIRROR_DIR / (dest.name + ".partial")  # rename at the end so sync never sees half a file
        shutil.copy2(dest, tmp)
        tmp.replace(BACKUP_MIRROR_DIR / dest.name)
        for old in sorted(BACKUP_MIRROR_DIR.glob("analytics-*.db"))[:-keep]:
            old.unlink()
        set_state("backup_mirror_ok", datetime.now().isoformat(timespec="seconds"))
        set_state("backup_mirror_error", None)
        return f"{dest} + mirrored to {BACKUP_MIRROR_DIR}"
    except Exception as e:  # never fail the job over the mirror; alerts pick it up
        set_state("backup_mirror_error", f"{type(e).__name__}: {e}")
        return f"{dest} (mirror FAILED: {e})"
