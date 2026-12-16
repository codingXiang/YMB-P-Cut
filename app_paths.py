"""Locations for source checkouts and the portable Windows build.

The portable folder is meant to be unzipped anywhere. Tools such as FFmpeg are
resolved from ``bin`` next to the application, and logs/settings stay in a
writable directory instead of assuming the developer machine's install paths.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def app_dir() -> Path:
    """Directory that contains the application modules and bundled assets."""
    override = os.environ.get("YMB_PCUT_APP_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def portable_mode() -> bool:
    flag = os.environ.get("YMB_PCUT_PORTABLE")
    if flag == "1":
        return True
    if flag == "0":
        return False
    return (app_dir() / "portable-mode.txt").is_file()


def models_dir() -> Path:
    return app_dir() / "models"


def user_data_dir() -> Path:
    """Writable settings directory. Portable builds keep this beside the app."""
    if portable_mode():
        return app_dir() / "user-data"
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        return (Path(appdata) if appdata else Path.home() / "AppData" / "Roaming") / "YMB P-Cut"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "YMB P-Cut"
    return Path.home() / ".local" / "share" / "ymb-p-cut"


def log_dir() -> Path:
    override = os.environ.get("YMB_PCUT_LOG_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if portable_mode():
        return user_data_dir() / "logs"
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else Path.home() / "AppData" / "Local"
        return base / "YMB P-Cut" / "logs"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "YMB P-Cut"
    return Path.home() / ".local" / "state" / "ymb-p-cut" / "logs"


def bundled_executable(name: str) -> Path | None:
    """Return a tool shipped in ``bin`` or named by ``YMB_PCUT_<NAME>``."""
    explicit = os.environ.get(f"YMB_PCUT_{name.upper()}")
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return candidate
    suffixes = (".exe", "") if os.name == "nt" else ("", ".exe")
    seen: set[str] = set()
    for suffix in suffixes:
        candidate = app_dir() / "bin" / f"{name}{suffix}"
        key = os.path.normcase(str(candidate))
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file():
            return candidate
    return None


def resolve_ffmpeg_tool(name: str) -> str | None:
    """Prefer the bundled binary, then a full Homebrew FFmpeg, then PATH."""
    if name not in {"ffmpeg", "ffprobe"}:
        raise ValueError(name)
    bundled = bundled_executable(name)
    if bundled is not None:
        return str(bundled)
    for prefix in ("/opt/homebrew", "/usr/local"):
        full = Path(prefix) / "opt/ffmpeg-full/bin" / name
        if full.is_file():
            return str(full)
    return shutil.which(name)


def venv_script(name: str) -> Path | None:
    """Project-local virtualenv console script, when a developer install exists."""
    root = app_dir()
    if sys.platform == "win32":
        candidates = [root / ".venv" / "Scripts" / f"{name}.exe", root / ".venv" / "Scripts" / name]
    else:
        candidates = [root / ".venv" / "bin" / name]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def running_bundled_python() -> bool:
    runtime = (app_dir() / "python").resolve()
    try:
        Path(sys.executable).resolve().relative_to(runtime)
    except ValueError:
        return False
    return True


def prepare_process_environment() -> None:
    """Make bundled FFmpeg and Tcl/Tk visible before the UI or tools start.

    Safe to call more than once. This does not set PYTHONHOME; the portable
    runtime uses a ``python3xx._pth`` file so it does not read another install.
    """
    root = app_dir()
    bin_dir = root / "bin"
    if bin_dir.is_dir():
        bin_text = str(bin_dir)
        current = os.environ.get("PATH", "")
        parts = [part for part in current.split(os.pathsep) if part]
        if bin_text not in parts:
            os.environ["PATH"] = bin_text + (os.pathsep + current if current else "")
        if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(bin_text)
            except OSError:
                pass
    if not portable_mode():
        return
    os.environ.setdefault("YMB_PCUT_PORTABLE", "1")
    os.environ.setdefault("PYTHONNOUSERSITE", "1")
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    os.environ.setdefault("NUMBA_CACHE_DIR", str(root / "user-data" / "cache" / "numba"))
    tcl_root = root / "python" / "tcl"
    if tcl_root.is_dir():
        if "TCL_LIBRARY" not in os.environ:
            found = sorted(path for path in tcl_root.glob("tcl*") if path.is_dir())
            if found:
                os.environ["TCL_LIBRARY"] = str(found[0])
        if "TK_LIBRARY" not in os.environ:
            found = sorted(path for path in tcl_root.glob("tk*") if path.is_dir())
            if found:
                os.environ["TK_LIBRARY"] = str(found[0])
