# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Content Analytics: a single-user, local-only Windows dashboard for one creator's Instagram + YouTube analytics. It is a Python backend (FastAPI + SQLite) and a React/Vite frontend that is built to static files and served by the backend. It is not a hosted service and ships with an empty database. The product is generic ("Content Analytics") so it can be given to any creator. Each user's channel name (`prefs` `channel_name`) brands the header, window title, game character and media kit. Don't hard-code a creator's name, dates or personal targets anywhere, including the AI prompts.

## Commands

Run all commands from the repo root and use the venv interpreter (`.venv\Scripts\python.exe`).

```powershell
# Tests (need requirements-dev.txt installed)
.venv\Scripts\python.exe -m pytest -q tests
.venv\Scripts\python.exe -m pytest -q tests/test_runway.py::test_name   # single test

# Frontend: type-check and build to frontend/dist (the backend serves this)
cd frontend; npm run build
cd frontend; npm run dev        # Vite on :5174, proxies /api to :8790

# Backend
.venv\Scripts\python.exe -m backend.serve [--no-browser]   # http://localhost:8790; exits quietly if the app is already serving
.venv\Scripts\python.exe -m backend.desktop [--serve|--daily|--install|--uninstall [--purge]]   # what the packaged exe runs
.venv\Scripts\python.exe -m backend.run_daily [--backfill-days N]   # full ingest + AI + backup pipeline
.venv\Scripts\python.exe -m backend.scripts.summary          # sanity report from the local DB
.venv\Scripts\python.exe -m backend.scripts.auth_youtube     # one-time YouTube OAuth
```

Two ways to install:
- **Packaged (for end users).** `powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build.ps1 -Version X.Y.Z` builds `release\Content-Analytics-Setup.exe`. It runs npm build, then PyInstaller (`packaging/shifu.spec`, one folder, bundles `frontend/dist` and the `.sql` files), then Inno Setup (`packaging/installer.iss`, per-user, no admin). PyInstaller output goes to `%LOCALAPPDATA%\content-analytics-build`, outside the repo, because OneDrive sync locks folders mid-build. The person installing it needs no Python or Node. The installer runs `ContentAnalytics.exe --install` to register the scheduled tasks and `--uninstall` to remove them.
- **Source checkout (dev).** `install.bat` → `scheduler/setup.ps1` creates the venv, builds the frontend, adds the shortcuts and registers tasks via `scheduler/*.ps1`. It needs Python and Node.

There is no linter configured.

## Architecture

**Identity and isolation.** `config.py` holds `APP_ID`/`APP_NAME`/`PORT` (8790, `SHIFU_PORT` overrides). The owner runs another dashboard on this PC on port 8787, so never reuse that port. `/api/meta` returns `"app": APP_ID`, and `serve.shifu_running()` checks it, so the launcher won't open a different app that happens to hold the port. Health checks use `127.0.0.1`, not `localhost`: on Windows the IPv6 attempt takes about 2 s to be refused. When `config.FROZEN` is true (a PyInstaller build), `REPO_ROOT` is the bundle dir, `.env` is ignored, and the Refresh button runs `ContentAnalytics.exe --daily` instead of `python -m backend.run_daily`.

**Data location.** The live DB, logs and backups are in `DATA_DIR` (default `%LOCALAPPDATA%\content-analytics`), never in the repo. `backend/app/config.py` loads an optional `.env` that holds only non-secret settings. All secrets (Instagram token, YouTube OAuth client, YouTube Data API key, Anthropic key) live in Windows Credential Manager via `keyring` (`backend/app/credentials.py`, service name from `SHIFU_CREDENTIAL_SERVICE`). Don't add secrets to `.env` or the DB.

**Medallion layers in SQLite:**
- Bronze: `raw.py` stores every raw API response, gzip-compressed, append-only and deduplicated. Tokens are redacted from URLs. Silver tables can be re-derived from it.
- Silver: the base tables in `schema.sql` (`posts`, `post_metrics_daily` cumulative snapshots, `account_daily`, `account_metrics_daily`, `audience_breakdown`, `content_tags`, `app_state`, …) plus the `silver_*` views.
- Gold: the `gold_*` views in `views.sql`. API endpoints and the MCP server should read from these views and not repeat the calculations.
- `db.init_db()` runs `schema.sql` (`CREATE TABLE IF NOT EXISTS`), then `_migrate()`, then drops and recreates every view in `views.sql`. To add a column to an existing table, add it to `_ADDED_COLUMNS` in `db.py`. Changing `CREATE TABLE` alone won't update existing databases.

**Daily pipeline** (`backend/run_daily.py`). It runs these steps in order: youtube ingest → instagram ingest → tagging → AI insights → experiments → comments. Each step is isolated with try/except and its result is written to `ingest_runs`. A platform that was never connected is skipped with no row, so a fresh install doesn't show "sync failed" alerts or Windows toasts before setup. After that come the backup, alerts and the Monday weekly report. Steps that need an optional key (Anthropic, YouTube comments) skip themselves when the key is missing.

**AI features** (`tagging.py`, `ai_review.py`, `reports.py`). They use the Anthropic SDK, with the model from `CLAUDE_MODEL`, and are capped by `AI_MONTHLY_BUDGET_USD` (see `tagging.month_spend`). Outputs are cached in the DB and only regenerated when forced. Claude gets numbers computed in Python and interprets them rather than producing them. Tags are inferred from captions only, and rows with `content_tags.reviewed = 1` are never overwritten.

**API** (`backend/app/api.py`). It is one FastAPI app. All routes are under `/api/*`, and it serves `frontend/dist` (the SPA plus `/assets`). Local-only hardening middleware:
- It rejects any Host header other than `localhost`/`127.0.0.1`.
- Every POST/PUT/PATCH/DELETE must include the header `X-HQ-Client: dashboard`. The frontend's `postJSON`/`deleteJSON` in `frontend/src/api.ts` add it, and tests must too.

**Goals and preferences.** `goals.py` holds `CATALOG`, the metrics a goal can be set on. Each catalog key needs a matching row in the `silver_goal_metrics` view, and a test enforces this. `goals` keeps one active row per metric. Replacing or removing a goal moves it to `goal_history`. The daily job's `goals.daily()` stamps `achieved_at` once. `alerts.alerts()` then emits a `level: "success"` alert, which shows as a green banner, plus a single Windows toast. Success alerts never repeat, unlike problem alerts. Setting a new target clears it. Rolling metrics (`pace: False`) have no pace or ETA. Their status is "tracking". The runway target comes from the `yt_watch_hours` goal, with the legacy `app_state` value as fallback. `prefs.py` holds user-editable settings (channel name, AI budget, weekly content hours) in `app_state`, because the packaged app ignores `.env`. Use `prefs.ai_budget()`, never `config.AI_MONTHLY_BUDGET_USD` directly. SQL that stamps user-facing dates uses `date('now','localtime')`, because `'now'` is UTC.

**Presentation layers over the same data:**
- `game.py` turns metrics into an RPG character sheet (XP, level, species, hex stats, quests). The tuning constants are at the top of the file, and each number has to trace back to measured data. Class and signature move come from `_best_by`. It works across reels, Shorts and long-form, using the median *views index*: a post's views divided by the median for its own platform and format. Never compare raw views across formats, and never assume one platform or niche.
- `simple.py` builds one pre-digested "simple mode" payload.
- Frontend `App.tsx` has two modes: Game (the `NAV` tabs: HQ, Loot, …) and Pro (`PRO_NAV`, a business layout). Many pages are shared between them. `TO_PRO`/`TO_GAME` map tab ids that differ. Routing is hash-based (`#tab`, with sub-pages `#help/<section>` and `#settings/goals|connections|preferences`; old `#setup` links map to Settings → Connections). Settings and Help sit at the bottom of the Pro sidebar and are ⚙/? chips in the Game header (`hidden` entries in `TABS`). With no hash, the app opens on Help until YouTube or Instagram is connected, and on the dashboard home after that. `pages/Help.tsx` is the end-user setup guide. Each provider section includes a copyable prompt for an AI assistant. Keep it in step with `docs/USER-GUIDE.md` and with what the `/api/setup/*` endpoints validate. `useApi` caches GET responses for the whole session, so call `invalidate(prefix)` after writes.

**MCP server** (`backend/mcp_server.py`). It is a read-only stdio MCP server for Claude Desktop. It's started as `ContentAnalytics.exe --mcp` (installed) or `python backend/desktop.py --mcp` (source). `app/claude_desktop.py` writes or removes that entry in every Claude Desktop config location. It's used by the Settings → Connections button, by `scheduler/register_mcp.py`, and by `desktop.py --uninstall`. The PyInstaller spec collects `mcp` except `mcp.cli`, which needs `typer`. It opens the DB in SQLite read-only URI mode with `query_only`. Never print to stdout there, because stdout is the protocol channel.

## Tests

`tests/conftest.py` sets `DATA_DIR` to a temp folder, disables backup mirroring and uses a test credential service. It does all this before any backend import, and asserts that tests can never touch the real DB. The `db` fixture creates a new DB file for each test, because Windows keeps SQLite files locked. Use the helpers `add_post`, `add_ig_day`, `add_yt_day` and `days_ago` to seed data. Tests make no external API calls.

## Domain caveats (also surfaced to users and to the MCP server)

- YouTube data lags 2–3 days and Instagram up to 48h.
- Post views are lifetime totals. Use `silver_post_age` (views at day 1, 7 and 30) to compare posts fairly.
- Samples with n < 8 should be treated as hypotheses, not conclusions.
