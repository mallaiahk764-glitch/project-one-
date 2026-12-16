# Build LocalDesk Assistant one-dir Windows bundle (+ optional Inno Setup installer)
# Requires non-admin Python 3.12 .venv with .[windows,dev] installed.

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$VenvPython = "$ProjectRoot\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    throw "Virtual environment missing. Run .\scripts\setup_windows.ps1 first."
}

Write-Host "==> Running automated checks before packaging..."
& $VenvPython -m ruff check src tests scripts
& $VenvPython -m mypy src/localdesk
& $VenvPython -m pytest --ignore=tests/windows_manual

Write-Host "==> Building PyInstaller one-dir bundle..."
& $VenvPython -m PyInstaller --noconfirm --clean packaging\localdesk.spec

$Iscc = Get-Command iscc -ErrorAction SilentlyContinue
if ($Iscc) {
    Write-Host "==> Compiling Inno Setup per-user (non-admin) installer..."
    & $Iscc.Source packaging\installer.iss
    Write-Host "Installer built under dist\installer\"
} else {
    Write-Host "Inno Setup (iscc) not found on PATH; skipping Setup EXE compilation."
    Write-Host "Runnable bundle ready at: dist\LocalDeskAssistant\LocalDeskAssistant.exe"
}
