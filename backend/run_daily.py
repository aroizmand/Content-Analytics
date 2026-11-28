"""Daily job: python -m backend.run_daily [--backfill-days N]"""
import argparse
import sys
import traceback
from datetime import datetime

from .app.credentials import get_secret
from .app.db import backup, connect, init_db
from .app import ai_review, alerts, comments, experiments, goals, reports, tagging
from .app.ingest import instagram, youtube


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill-days", type=int, default=90)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # cp1252 when redirected on Windows

    init_db()
    # An account that was never connected is "skipped", not "failed": a new install must not
    # raise sync-failure alerts (and Windows notifications) before setup is finished.
    connected = {"youtube": bool(get_secret("youtube_credentials")), "instagram": bool(get_secret("instagram_token"))}
    for name, fn in [("youtube", lambda: youtube.ingest(args.backfill_days)),
                     ("instagram", lambda: instagram.ingest(args.backfill_days)),
                     ("tagging", tagging.daily),
                     ("insights", ai_review.daily),
                     ("experiments", experiments.daily),
                     ("comments", comments.daily)]:
        started = datetime.now().isoformat(timespec="seconds")
        if not connected.get(name, True):
            print(f"[{name}] skipped: not connected yet (Setup)")
            continue
        try:
            detail, status = fn(), "ok"
        except Exception:
            detail, status = traceback.format_exc(), "error"
        with connect() as c:
            c.execute(
                "INSERT INTO ingest_runs (platform, started_at, finished_at, status, detail) VALUES (?,?,?,?,?)",
                (name, started, datetime.now().isoformat(timespec="seconds"), status, detail),
            )
        print(f"[{name}] {status}: {detail}")
    try:
        print(f"[backup] {backup()}")
    except Exception as e:
        print(f"[backup] FAILED: {e}")
    try:
        print(f"[goals] {goals.daily()}")
    except Exception as e:
        print(f"[goals] FAILED: {e}")
    try:
        print(f"[alerts] {alerts.check_and_notify()}")
    except Exception as e:
        print(f"[alerts] FAILED: {e}")
    try:
        print(f"[weekly] {reports.monday_notify() if any(connected.values()) else 'skipped: nothing connected yet'}")
    except Exception as e:
        print(f"[weekly] FAILED: {e}")


if __name__ == "__main__":
    main()
