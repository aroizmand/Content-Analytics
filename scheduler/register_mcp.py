"""Register the read-only analytics MCP server in Claude Desktop from a source checkout.

  .venv\\Scripts\\python.exe scheduler\\register_mcp.py            # add / update
  .venv\\Scripts\\python.exe scheduler\\register_mcp.py --remove   # remove

The installed app does the same from Settings > Connections > Claude Desktop.
Restart Claude Desktop afterwards (quit from the tray icon, then reopen).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app import claude_desktop  # noqa: E402

if __name__ == "__main__":
    remove = "--remove" in sys.argv
    paths = claude_desktop.unregister() if remove else claude_desktop.register()
    for p in paths:
        print(f"{'removed from' if remove else 'registered in'} {p}")
    print("Restart Claude Desktop (quit from the tray icon, then reopen).")
