"""Read-only environment inspector for LocalDesk Assistant.

Works on Windows 11 (target PC) and Linux (development/CI). Makes ZERO system
changes, installs nothing, writes no files, and outputs a JSON report to stdout.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

TOOLS = ("py", "python", "python3", "node", "npm", "ollama", "ffmpeg", "espeak-ng", "git")


def _run_cmd(args: list[str], timeout: float = 5.0) -> str | None:
    """Run a read-only command safely with shell=False."""
    try:
        completed = subprocess.run(  # noqa: S603
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
        out = (completed.stdout or completed.stderr or "").strip()
        if completed.returncode == 0 and out:
            return out
        return out if out else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _disk_info(path: Path) -> dict[str, float]:
    usage = shutil.disk_usage(path)
    gb = 1024**3
    return {
        "total_gb": round(usage.total / gb, 2),
        "used_gb": round(usage.used / gb, 2),
        "free_gb": round(usage.free / gb, 2),
    }


def _memory_info() -> dict[str, float | None]:
    try:
        import psutil  # type: ignore[import-untyped]

        vm = psutil.virtual_memory()
        gb = 1024**3
        return {
            "total_gb": round(vm.total / gb, 2),
            "available_gb": round(vm.available / gb, 2),
            "percent_used": round(vm.percent, 1),
        }
    except Exception:
        if sys.platform == "linux" and Path("/proc/meminfo").exists():
            info: dict[str, int] = {}
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    info[parts[0].rstrip(":")] = int(parts[1])
            kb_to_gb = 1024**2
            total = info.get("MemTotal")
            avail = info.get("MemAvailable")
            return {
                "total_gb": round(total / kb_to_gb, 2) if total else None,
                "available_gb": round(avail / kb_to_gb, 2) if avail else None,
                "percent_used": round((1 - avail / total) * 100, 1) if total and avail else None,
            }
        return {"total_gb": None, "available_gb": None, "percent_used": None}


def _windows_details() -> dict[str, Any]:
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        return {"error": "PowerShell not found"}
    script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$os=Get-CimInstance Win32_OperatingSystem;"
        "$cpu=Get-CimInstance Win32_Processor | Select-Object -First 1;"
        "$gpu=Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,AdapterRAM;"
        "$np=Get-AppxPackage Microsoft.WindowsNotepad | Select-Object -First 1 Name,Version;"
        "$aud=Get-CimInstance Win32_SoundDevice | Select-Object Name,Status;"
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$scr=[System.Windows.Forms.Screen]::AllScreens | "
        "Select-Object DeviceName,Primary,"
        "@{N='W';E={$_.Bounds.Width}},@{N='H';E={$_.Bounds.Height}};"
        "@{os_caption=$os.Caption;os_version=$os.Version;build=$os.BuildNumber;"
        "cpu_name=$cpu.Name;cores=$cpu.NumberOfCores;threads=$cpu.NumberOfLogicalProcessors;"
        "gpus=@($gpu);notepad=$np;audio=@($aud);screens=@($scr)} | "
        "ConvertTo-Json -Depth 4 -Compress"
    )
    raw = _run_cmd([ps, "-NoProfile", "-NonInteractive", "-Command", script], timeout=15.0)
    if not raw:
        return {"error": "Failed to query Windows CIM/WMI info"}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw}


def collect_report() -> dict[str, Any]:
    """Gather read-only environment metadata without modifying the system."""
    tools: dict[str, dict[str, str | None]] = {}
    for name in TOOLS:
        path = shutil.which(name)
        version: str | None = None
        if path:
            if name in ("node", "npm", "git"):
                version = _run_cmd([path, "--version"])
            elif name in ("python", "python3"):
                version = _run_cmd([path, "--version"])
            elif name == "py":
                version = _run_cmd([path, "-0p"])
            elif name == "ollama":
                version = _run_cmd([path, "--version"])
            elif name == "ffmpeg":
                out = _run_cmd([path, "-version"])
                version = out.splitlines()[0] if out else None
            elif name == "espeak-ng":
                version = _run_cmd([path, "--version"])
        tools[name] = {"path": path, "version": version}

    ollama_models = None
    if tools["ollama"]["path"]:
        ollama_models = _run_cmd([tools["ollama"]["path"], "list"], timeout=10.0)  # type: ignore[list-item]

    if sys.platform == "win32":
        target_root = Path(os.environ.get("SystemDrive", "C:") + "\\")
    else:
        target_root = Path("/")
    report: dict[str, Any] = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "python_executable": sys.executable,
            "python_version": platform.python_version(),
            "python_64bit": sys.maxsize > 2**32,
            "cpu_count_logical": os.cpu_count(),
        },
        "memory": _memory_info(),
        "disk": _disk_info(target_root if target_root.exists() else Path.cwd()),
        "tools": tools,
        "ollama_models_raw": ollama_models,
        "ollama_host_env": os.environ.get("OLLAMA_HOST"),
        "windows_details": _windows_details() if sys.platform == "win32" else None,
        "checks": {
            "is_windows_11_target": sys.platform == "win32",
            "python_recommended_312": sys.version_info[:2] == (3, 12),
            "ollama_present": tools["ollama"]["path"] is not None,
            "ollama_loopback_safe": (os.environ.get("OLLAMA_HOST") or "127.0.0.1")
            in {
                "127.0.0.1",
                "127.0.0.1:11434",
                "localhost",
                "localhost:11434",
                "[::1]",
                "[::1]:11434",
            },
        },
    }
    return report


def main() -> int:
    print(json.dumps(collect_report(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
