# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for LikeLinks  —  single .exe build
# Run via build.bat. config/config.json is baked into the exe.

from pathlib import Path
import playwright as _pw

SPEC_DIR    = Path(SPECPATH)                    # build/
PROJECT_DIR = SPEC_DIR.parent / "project"       # project/
DRIVER_DIR  = Path(_pw.__file__).parent / "driver"
CONFIG_JSON = PROJECT_DIR / "config" / "config.json"

if not CONFIG_JSON.exists():
    raise FileNotFoundError(
        f"\n\n  config.json не найден: {CONFIG_JSON}\n"
        f"  Скопируйте config.json.example → config.json и заполните перед сборкой.\n"
    )

a = Analysis(
    [str(PROJECT_DIR / "main.py")],
    pathex=[str(PROJECT_DIR)],
    binaries=[],
    datas=[
        # Playwright driver (node.exe + JS bundle)
        (str(DRIVER_DIR), "playwright/driver"),
        # Config baked into the exe — users get no external files
        (str(CONFIG_JSON), "config"),
    ],
    hiddenimports=[
        # GUI
        "qasync",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "PySide6.QtNetwork",
        # Playwright internals
        "playwright",
        "playwright.async_api",
        "playwright._impl._driver",
        "playwright._impl._transport",
        "playwright._impl._connection",
        "playwright._impl._playwright",
        "playwright._impl._browser_type",
        "playwright._impl._browser",
        "playwright._impl._browser_context",
        "playwright._impl._page",
        "playwright._impl._frame",
        "playwright._impl._element_handle",
        "playwright._impl._js_handle",
        "playwright._impl._network",
        "playwright._impl._keyboard",
        "playwright._impl._mouse",
        "playwright._impl._helper",
        "playwright._impl._errors",
        "playwright._impl._api_types",
        "playwright._impl._assertions",
        # HTTP
        "httpx",
        "httpx._transports.default",
        "httpx._transports.asgi",
        # Async
        "asyncio",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "numpy",
        "scipy",
        "PIL",
        "PyQt5",
        "PyQt6",
        "wx",
        "IPython",
        "notebook",
        "pandas",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

# ── Single-file exe ────────────────────────────────────────────────────
# All binaries and data are merged into one self-extracting exe.
# No COLLECT step needed.
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="LikeLinks",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,           # UPX can trigger antivirus — keep off
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,       # no black terminal window
    disable_windowed_traceback=False,
    icon=None,           # replace with "icon.ico" if you have one
)
