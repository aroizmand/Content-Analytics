"""Re-classify only the hook style of tagged posts with the current HOOK_TYPES list.

  python -m backend.scripts.retag_hooks                       # unreviewed tags only
  python -m backend.scripts.retag_hooks --include-reviewed    # also overwrite reviewed hooks

Pillar, topic, series, location and reel/Short links are kept. Re-tagged posts return to
Tag review. Costs a little AI budget (~$0.30 per 100 posts). A database backup is made first.
"""
import sys

from backend.app import tagging
from backend.app.db import backup, init_db

if __name__ == "__main__":
    init_db()
    print("backup:", backup())
    print(tagging.retag_hooks(include_reviewed="--include-reviewed" in sys.argv))
