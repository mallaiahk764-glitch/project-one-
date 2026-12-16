# Launch LocalDesk Assistant using its isolated virtual environment
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = "$ProjectRoot\.venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    throw "Virtual environment missing. Run .\scripts\setup_windows.ps1 first."
}

& $VenvPython -m localdesk @args
