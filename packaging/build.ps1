# Builds release\Content-Analytics-Setup.exe: the one file you send. The person installing
# it needs nothing else (no Python, no Node.js, no admin rights).
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build.ps1 [-Version 0.2.0]
#
# Needs on THIS machine only: the dev venv (.venv), Node.js, and Inno Setup 6
# (winget install JRSoftware.InnoSetup --scope user).
param([string]$Version = "0.1.0")
$ErrorActionPreference = "Stop"
$repo = Split-Path $PSScriptRoot -Parent
$py = Join-Path $repo ".venv\Scripts\python.exe"
# Intermediate build files live outside the repo: OneDrive/Dropbox sync locks folders mid-build
# (PyInstaller --clean then fails with "Access is denied") and would upload ~100 MB per build.
$work = Join-Path $env:LOCALAPPDATA "content-analytics-build"
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit $LASTEXITCODE)" } }

$iscc = @(
    (Get-Command iscc -ErrorAction SilentlyContinue).Source,
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found. Install it: winget install JRSoftware.InnoSetup --scope user" }

Push-Location $repo
try {
    Write-Host "1/4 Python packages"
    & $py -m pip install --quiet --disable-pip-version-check -r requirements.txt pyinstaller; Check "pip install"

    Write-Host "2/4 Dashboard"
    Push-Location frontend
    try { npm ci --no-audit --no-fund; Check "npm ci"; npm run build; Check "npm run build" } finally { Pop-Location }

    Write-Host "3/4 App bundle (PyInstaller)"
    & $py -m PyInstaller packaging\shifu.spec --noconfirm --clean `
        --distpath "$work\dist" --workpath "$work\work"; Check "PyInstaller"

    Write-Host "4/4 Installer (Inno Setup)"
    & $iscc /Qp "/DAppVersion=$Version" "/DBundleDir=$work\dist\ContentAnalytics" packaging\installer.iss; Check "Inno Setup"

    Write-Host "`nDone: $(Join-Path $repo 'release\Content-Analytics-Setup.exe')"
} finally {
    Pop-Location
}
