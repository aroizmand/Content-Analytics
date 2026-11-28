# Registers the "Content Analytics" task: runs 3x a day, and catches up at logon /
# as soon as possible after a missed start (PC was off). Wakes the PC from sleep for the
# scheduled runs (stories only have insights for 24h). Re-run to update. No admin needed.
$cmd = Join-Path $PSScriptRoot "run_daily.cmd"
$action = New-ScheduledTaskAction -Execute $cmd
$triggers = @(
    (New-ScheduledTaskTrigger -Daily -At "08:00"),
    (New-ScheduledTaskTrigger -Daily -At "14:00"),
    (New-ScheduledTaskTrigger -Daily -At "20:00"),
    (New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME")
)
$triggers[3].Delay = "PT5M"   # let the network come up after logon
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "Content Analytics" -Action $action -Trigger $triggers `
    -Settings $settings -Principal $principal -Force | Out-Null
Get-ScheduledTask -TaskName "Content Analytics" | Select-Object TaskName, State
