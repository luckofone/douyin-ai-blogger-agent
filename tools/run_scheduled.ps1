# Wrapper invoked by Windows Task Scheduler. ASCII-only on purpose (PS 5.1 encoding safe).
$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$logDir = Join-Path $ProjectRoot "logs"
if (-not (Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}
$taskLog = Join-Path $logDir "task_scheduler.log"
$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    $stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $taskLog -Value "[$stamp] ERROR: venv python not found: $python" -Encoding UTF8
    exit 1
}

$env:PYTHONIOENCODING = "utf-8"
$utf8 = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = $utf8
try { [Console]::OutputEncoding = $utf8 } catch { }

$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $taskLog -Value "[$stamp] START agent.py run" -Encoding UTF8
$output = & $python -u (Join-Path $ProjectRoot "agent.py") run 2>&1 | ForEach-Object { "$_" }
if ($output) {
    Add-Content -Path $taskLog -Value ($output -join "`r`n") -Encoding UTF8
}
$code = $LASTEXITCODE
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $taskLog -Value "[$stamp] END exit=$code" -Encoding UTF8
exit $code
