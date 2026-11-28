"""Desktop launcher for a source checkout (run with pythonw, no console).

Same as the packaged ContentAnalytics.exe with no arguments: starts the local server if
the app isn't already answering on its port, then opens the dashboard in an Edge app window.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.desktop import open_window  # noqa: E402

open_window()
