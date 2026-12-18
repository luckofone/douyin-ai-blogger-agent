# Remove the daily Windows Task Scheduler task. ASCII-only, safe for Windows PowerShell 5.1.
param([string]$TaskName = "")
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$cfgPath = Join-Path $ProjectRoot "config.json"
if (-not $TaskName) {
    $cfg = Get-Content -Raw -Encoding UTF8 $cfgPath | ConvertFrom-Json
    $TaskName = $cfg.schedule.task_name
}
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($task) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed scheduled task: $TaskName"
} else {
    Write-Host "Scheduled task not found: $TaskName"
}
