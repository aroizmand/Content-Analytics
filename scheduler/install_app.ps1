# Installs Content Analytics as a desktop app (no admin needed). Re-run any time to repair.
#   powershell -NoProfile -ExecutionPolicy Bypass -File scheduler\install_app.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File scheduler\install_app.ps1 -Uninstall
#
# What it does:
#   1. Builds the dashboard if frontend\dist is missing (needs npm).
#   2. Registers "Content Analytics Server": starts the local server hidden at logon.
#   3. Registers the daily data job ("Content Analytics") if it isn't already.
#   4. Creates "Content Analytics" shortcuts on the Desktop and in the Start menu.
#   5. Starts the server now.
param([switch]$Uninstall)
$ErrorActionPreference = "Stop"

$repo     = Split-Path $PSScriptRoot -Parent
$pyw      = Join-Path $repo ".venv\Scripts\pythonw.exe"
$icon     = Join-Path $PSScriptRoot "hq.ico"
$launcher = Join-Path $PSScriptRoot "open_hq.pyw"
$server   = "Content Analytics Server"
$user     = "$env:USERDOMAIN\$env:USERNAME"
$links    = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "Content Analytics.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "Content Analytics.lnk")
)

if ($Uninstall) {
    Stop-ScheduledTask -TaskName $server -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $server -Confirm:$false -ErrorAction SilentlyContinue
    $links | ForEach-Object { if (Test-Path $_) { Remove-Item $_ } }
    Write-Host "Removed the server task and shortcuts. The daily data job is kept (remove it in Task Scheduler if wanted)."
    return
}

if (-not (Test-Path $pyw)) { throw "Python venv not found at $pyw. Create it first (see README)." }

# 1. dashboard build
if (-not (Test-Path (Join-Path $repo "frontend\dist\index.html"))) {
    Write-Host "Building dashboard..."
    Push-Location (Join-Path $repo "frontend")
    try { npm install --no-audit --no-fund; npm run build } finally { Pop-Location }
}

# 2. server at logon (hidden, restarts if it crashes, no time limit)
$action    = New-ScheduledTaskAction -Execute $pyw -Argument "-m backend.serve --no-browser" -WorkingDirectory $repo
$trigger   = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $server -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Write-Host "Registered '$server' (starts at logon)."

# 3. daily data job
if (-not (Get-ScheduledTask -TaskName "Content Analytics" -ErrorAction SilentlyContinue)) {
    & (Join-Path $PSScriptRoot "register_task.ps1") | Out-Null
    Write-Host "Registered daily data job 'Content Analytics' (08:00 / 14:00 / 20:00 + logon)."
} else {
    Write-Host "Daily data job already registered."
}

# 4. shortcuts
$shell = New-Object -ComObject WScript.Shell
foreach ($path in $links) {
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath = $pyw
    $lnk.Arguments = "`"$launcher`""
    $lnk.WorkingDirectory = $repo
    $lnk.IconLocation = "$icon,0"
    $lnk.Description = "Content Analytics dashboard"
    $lnk.Save()
}
Write-Host "Created shortcuts: Desktop and Start menu ('Content Analytics'). Right-click the window in the taskbar to pin it."

# 5. start now
Start-ScheduledTask -TaskName $server
Write-Host "Server starting. Open 'Content Analytics' from your Desktop or Start menu."
