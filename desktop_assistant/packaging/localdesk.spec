# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-dir spec for LocalDesk Assistant (Windows 11).

One-dir layout is chosen over one-file for faster startup and fewer AV false positives.
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"

datas = [
    (str(ROOT / "config"), "config"),
    (str(SRC / "localdesk" / "ui" / "resources" / "theme.qss"), "localdesk/ui/resources"),
    (str(SRC / "localdesk" / "storage" / "migrations"), "localdesk/storage/migrations"),
]

hiddenimports = [
    "localdesk.platform.windows.dpi",
    "localdesk.platform.windows.capture",
    "localdesk.platform.windows.window",
    "localdesk.platform.windows.uia",
    "localdesk.platform.windows.input",
    "localdesk.platform.windows.apps",
    "localdesk.platform.windows.hotkey",
    "pydantic_core",
]

excludes = [
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.Qt3DCore",
    "PySide6.QtPdf",
    "tkinter",
]

a = Analysis(
    [str(SRC / "localdesk" / "__main__.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LocalDeskAssistant",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="LocalDeskAssistant",
)
