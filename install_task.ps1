# Registers a Task Scheduler task "YomiageTagvoice" that starts the app (minimized) when you log on.
# Run from the app folder:   powershell -ExecutionPolicy Bypass -File .\install_task.ps1
# Remove it again with:      Unregister-ScheduledTask -TaskName YomiageTagvoice -Confirm:$false
$ErrorActionPreference = 'Stop'

# Use the virtual environment in this folder if there is one, otherwise pythonw.exe from PATH.
$pythonw = '.venv', 'venv' |
    ForEach-Object { Join-Path $PSScriptRoot "$_\Scripts\pythonw.exe" } |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $pythonw) { $pythonw = (Get-Command pythonw.exe).Source }
$app = Join-Path $PSScriptRoot 'app.py'
$user = "$env:USERDOMAIN\$env:USERNAME"

$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$app`" --minimized" -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName 'YomiageTagvoice' -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Get-ScheduledTask -TaskName 'YomiageTagvoice' | Format-List TaskName, State
