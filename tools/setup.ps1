# One-time environment setup (ASCII-only on purpose, safe for Windows PowerShell 5.1).
param(
    [string]$ApiKey = "",
    [switch]$SkipInstall
)
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
Write-Host "== AI Daily Blogger setup =="
Write-Host "Project: $ProjectRoot"

$venvDir = Join-Path $ProjectRoot ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pyCmd) { throw "Python not found in PATH. Install Python 3.10+ first." }
    Write-Host "Creating virtual environment..."
    & $pyCmd.Source -m venv $venvDir
    if ($LASTEXITCODE -ne 0) { throw "Failed to create .venv" }
}

if (-not $SkipInstall) {
    Write-Host "Installing dependencies (Tsinghua PyPI mirror first)..."
    & $venvPython -m pip install --disable-pip-version-check -i "https://pypi.tuna.tsinghua.edu.cn/simple" -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Mirror install failed, retrying default PyPI..."
        & $venvPython -m pip install --disable-pip-version-check -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
    }
}

Write-Host "Checking Python packages..."
& $venvPython -c "import PIL, playwright; print('Pillow', PIL.__version__); print('Playwright OK')"
if ($LASTEXITCODE -ne 0) { throw "Import check failed. Re-run setup without -SkipInstall." }

$browsers = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
)
$found = @($browsers | Where-Object { Test-Path $_ })
if ($found.Count -gt 0) {
    Write-Host "Browser found:"
    $found | ForEach-Object { Write-Host "  $_" }
} else {
    Write-Warning "Chrome/Edge not found. Install Chrome or Edge (publisher uses one of them)."
}

$envPath = Join-Path $ProjectRoot ".env"
if (-not (Test-Path $envPath)) {
    Copy-Item (Join-Path $ProjectRoot ".env.example") $envPath
    Write-Host "Created .env from .env.example"
}

function Set-EnvValue {
    param([string]$Path, [string]$Key, [string]$Value)
    $text = ""
    if (Test-Path $Path) { $text = [IO.File]::ReadAllText($Path) }
    $pattern = "(?m)^\s*" + [regex]::Escape($Key) + "\s*=.*$"
    $line = "$Key=$Value"
    if ([regex]::IsMatch($text, $pattern)) {
        $text = [regex]::Replace($text, $pattern, $line)
    } else {
        if ($text.Length -gt 0 -and -not $text.EndsWith("`n")) { $text += "`n" }
        $text += $line + "`n"
    }
    [IO.File]::WriteAllText($Path, $text, (New-Object System.Text.UTF8Encoding($false)))
}

if ($ApiKey) {
    Set-EnvValue -Path $envPath -Key "DEEPSEEK_API_KEY" -Value $ApiKey
    Write-Host "DEEPSEEK_API_KEY saved to .env"
}

$keyText = ""
$keyOk = $false
if (Test-Path $envPath) {
    $line = Get-Content -Path $envPath -Encoding UTF8 | Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=\s*(.+)$' } | Select-Object -First 1
    if ($line -and ($line -notmatch 'your-deepseek-api-key')) { $keyOk = $true }
}
if ($keyOk) {
    Write-Host "DeepSeek API key is configured."
} else {
    Write-Warning "DeepSeek API key is NOT configured. Edit .env, or run: powershell -ExecutionPolicy Bypass -File tools\setup.ps1 -ApiKey sk-xxxx"
}

Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Douyin QR login:      .venv\Scripts\python.exe tools\login_douyin.py"
Write-Host "  2. Dry run (no publish): .venv\Scripts\python.exe agent.py generate"
Write-Host "  3. Rehearse publish:     .venv\Scripts\python.exe agent.py rehearse"
Write-Host "  4. Install 18:30 task:   powershell -ExecutionPolicy Bypass -File tools\install_schedule.ps1"
Write-Host "     (task opens at 18:30, fills the page, and auto-clicks publish at 19:00)"
