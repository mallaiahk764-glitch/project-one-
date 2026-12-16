# Non-admin Windows 11 development setup for LocalDesk Assistant
# Does NOT modify global Python, Windows security policies, or existing repo files outside desktop_assistant/
# Always invokes the signed `python.exe -m ...` launcher so Windows Smart App Control is respected.

param(
    [switch]$InstallOcr,
    [switch]$InstallVoice
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "==> Checking Python 3.12 (recommended) or 3.11..."
$pyExe = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & py -3.12 --version >$null 2>$null
    $has312 = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $prevPref
    if ($has312) {
        $pyExe = @("py", "-3.12")
    } else {
        Write-Warning "Python 3.12 not found via 'py -3.12'. Using default 'python' (3.11+ supported)..."
    }
}
if (-not $pyExe) {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        throw "Python not found. Install Python 3.12 per-user: winget install -e --id Python.Python.3.12 --scope user"
    }
    $pyExe = @("python")
}

if (-not (Test-Path "$ProjectRoot\.venv")) {
    Write-Host "==> Creating isolated virtual environment at desktop_assistant\.venv..."
    if ($pyExe.Length -eq 2) {
        & $pyExe[0] $pyExe[1] -m venv .venv
    } else {
        & $pyExe[0] -m venv .venv
    }
}

$VenvPython = "$ProjectRoot\.venv\Scripts\python.exe"
& $VenvPython -m pip install --upgrade pip
Write-Host "==> Installing LocalDesk core + dev dependencies (M1)..."
& $VenvPython -m pip install -e ".[windows,dev]"

if ($InstallOcr) {
    Write-Host "==> Installing optional OCR extra (rapidocr) via python -m pip..."
    & $VenvPython -m pip install -e ".[ocr]"
}

if ($InstallVoice) {
    Write-Host "==> Installing optional Voice extra (pinning av<19 for faster-whisper) via python -m pip..."
    & $VenvPython -m pip install -e ".[voice]" "av>=11,<19"
}

Write-Host "==> Running read-only environment inspection..."
& $VenvPython "$ProjectRoot\scripts\inspect_windows_env.py"

Write-Host "`nSetup complete! Launch with: .\scripts\run_dev.ps1"
