$ErrorActionPreference = "Stop"
$repo = Split-Path $PSScriptRoot -Parent
$venvPython = Join-Path $repo ".venv\Scripts\python.exe"

function Assert-LastExitCode($message) {
    if ($LASTEXITCODE -ne 0) { throw $message }
}

$pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
if (-not $pythonLauncher) {
    throw "Python 3.11 or newer is required. Install it from https://www.python.org/downloads/ and run install.bat again."
}

Push-Location $repo
try {
    Write-Host "Creating the local Python environment..."
    & $pythonLauncher.Source -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
    Assert-LastExitCode "Install Python 3.11 or newer from https://www.python.org/downloads/ and run install.bat again."
    & $pythonLauncher.Source -3 -m venv .venv
    Assert-LastExitCode "Could not create the Python environment. Install Python 3.11+ and try again."

    Write-Host "Installing the app's Python components..."
    & $venvPython -m pip install -r requirements.txt
    Assert-LastExitCode "Python components could not be installed. Check your internet connection and try again."

    Write-Host "Creating the the app app icon..."
    & $venvPython (Join-Path $PSScriptRoot "make_icon.py")
    Assert-LastExitCode "Could not create the the app app icon."

    $node = Get-Command node -ErrorAction SilentlyContinue
    $npm = Get-Command npm -ErrorAction SilentlyContinue
    if (-not $node -or -not $npm) {
        throw "Node.js 20 or newer is required. Install it from https://nodejs.org/en/download/ and run install.bat again."
    }
    $nodeVersion = (& $node.Source -p "process.versions.node") -as [version]
    if (-not $nodeVersion -or $nodeVersion.Major -lt 20) {
        throw "The app requires Node.js 20 or newer. Install it from https://nodejs.org/en/download/ and run install.bat again."
    }

    Write-Host "Building the dashboard..."
    Push-Location (Join-Path $repo "frontend")
    try {
        & $npm.Source ci --no-audit --no-fund
        Assert-LastExitCode "Dashboard dependencies could not be installed. Check your internet connection and try again."
        & $npm.Source run build
        Assert-LastExitCode "The dashboard build failed. Contact the person who provided this app."
    } finally {
        Pop-Location
    }

    Write-Host "Creating the Content Analytics shortcuts..."
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "install_app.ps1")
    Assert-LastExitCode "Windows could not create the Content Analytics shortcuts."
    Start-Sleep -Seconds 2
    & (Join-Path $repo ".venv\Scripts\pythonw.exe") (Join-Path $PSScriptRoot "open_hq.pyw")
} finally {
    Pop-Location
}
