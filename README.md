# Content Analytics

A local Windows dashboard for a creator's Instagram and YouTube accounts. It collects performance analytics, tracks content over time, and can optionally create AI-assisted tags and reviews.

The app is a single-user local app—not a hosted service. It starts with an empty database. It does not contain another creator's analytics or login credentials.

## Install

Run **Content-Analytics-Setup.exe** and click through it. Nothing else needs to be installed first: Python and the dashboard are bundled, and no administrator rights are needed. The app installs to `%LOCALAPPDATA%\Programs\Content Analytics`, adds Desktop and Start-menu shortcuts, and opens on the built-in **Help** guide.

Windows may show "Windows protected your PC" because the installer isn't code-signed. Click **More info → Run anyway**.

To uninstall, go to **Settings → Apps → Installed apps → Content Analytics**. The uninstaller asks whether to also delete the local analytics and saved connections.

## Connect accounts

The Setup page guides you through adding:

- **Instagram**: a Page access token for a Creator or Business account linked to a Facebook Page.
- **YouTube**: a Google Desktop OAuth JSON file, followed by browser sign-in.
- **YouTube comments (optional)**: a YouTube Data API key restricted to the YouTube Data API v3.
- **AI insights (optional)**: an Anthropic API key. Anthropic API usage is billed separately from a Claude subscription.

The in-app **Help** page has step-by-step instructions and a ready-made message to paste into an AI assistant for each connection. [docs/USER-GUIDE.md](docs/USER-GUIDE.md) has the same information for reading outside the app, including the permissions, account prerequisites, and provider-console steps. Never send tokens or client-secret files in chat or commit them to Git.

## Privacy and storage

- API tokens and OAuth credentials are stored in the user's Windows Credential Manager.
- The SQLite database, logs, and local backups are under `%LOCALAPPDATA%\content-analytics`, outside the repository.
- the app requests read-only access wherever the provider supports it.
- If AI insights are enabled, selected post text and analytics are sent to Anthropic for processing.
- The default setup does not mirror backups to OneDrive or another sync folder.

## Day to day

- Open **Content Analytics** from the Desktop or Start menu.
- Choose **Refresh data** to request a sync immediately. Scheduled refreshes run three times daily when the computer is on.
- Use **Setup** to update or disconnect accounts. Stored secrets are never displayed back in the interface.

## Developer checks

```powershell
.venv\Scripts\python.exe -m pytest -q tests
cd frontend
npm run build
```

For code changes, install Python test dependencies with `.venv\Scripts\pip install -r requirements-dev.txt`.

## Building the installer

On the developer machine only (needs the `.venv`, Node.js 20+, and Inno Setup 6: `winget install JRSoftware.InnoSetup --scope user`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build.ps1 -Version 0.1.0
```

This writes `release\Content-Analytics-Setup.exe`, the single file to send. Installing a newer build over an existing one keeps the user's data and connections.

`install.bat` is the source-checkout install for development. It needs Python 3.11+ and Node.js 20+.

The app serves on port **8790** (override with `SHIFU_PORT`). It checks that the server answering on that port is the app itself, so it never opens a different local dashboard by mistake.
