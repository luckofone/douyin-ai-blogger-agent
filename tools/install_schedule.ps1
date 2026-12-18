# Register a daily Windows Task Scheduler task (runs only when the user is logged on, interactive).
# ASCII-only on purpose, safe for Windows PowerShell 5.1.
param(
    [string]$Time = "",
    [string]$TaskName = ""
)
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$cfgPath = Join-Path $ProjectRoot "config.json"
$cfg = Get-Content -Raw -Encoding UTF8 $cfgPath | ConvertFrom-Json
if (-not $Time) { $Time = $cfg.schedule.time }
if (-not $TaskName) { $TaskName = $cfg.schedule.task_name }
$PublishTime = $cfg.schedule.publish_time
if (-not $PublishTime) { $PublishTime = "19:00" }

$venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    throw "Virtual environment not found. Run: powershell -ExecutionPolicy Bypass -File tools\setup.ps1"
}
$runner = Join-Path $ProjectRoot "agent.py"
if (-not (Test-Path $runner)) { throw "agent.py not found in $ProjectRoot" }
$wrapper = Join-Path $PSScriptRoot "run_scheduled.ps1"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$wrapper`"" `
    -WorkingDirectory $ProjectRoot
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 6) -MultipleInstances IgnoreNew
$description = "AI Daily Blogger Agent: run at $Time, fill the Douyin publish page, then auto-click publish at $PublishTime (delayed auto-publish; native scheduling needs >=2h lead)"

try {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
        -Principal $principal -Description $description -Force | Out-Null
} catch {
    Write-Host "Failed to register task: $($_.Exception.Message)"
    Write-Host "If this is a permission error, open PowerShell and run the script again, or use Task Scheduler GUI."
    exit 1
}

$info = Get-ScheduledTaskInfo -TaskName $TaskName -ErrorAction SilentlyContinue
Write-Host "Scheduled task registered: $TaskName"
Write-Host "  Daily at:  $Time"
Write-Host "  Publish at: $PublishTime (auto-click after filling the page)"
if ($info) { Write-Host "  Next run:  $($info.NextRunTime)" }
Write-Host "  Runs as:   $user (interactive, only when logged on)"
Write-Host "  Note: keep the PC on and logged in; do not close the browser window before $PublishTime."
Write-Host "  Douyin native scheduling requires >=2 hours lead, so 18:30 cannot natively schedule 19:00;"
Write-Host "  this task opens at $Time, fills the form, waits, and clicks publish at $PublishTime automatically."
Write-Host ""
Write-Host "Other commands:"
Write-Host "  Check:     Get-ScheduledTaskInfo -TaskName $TaskName"
Write-Host "  Run now:   Start-ScheduledTask -TaskName $TaskName"
Write-Host "  Uninstall: powershell -ExecutionPolicy Bypass -File tools\uninstall_schedule.ps1"
