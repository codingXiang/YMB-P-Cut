"""Imported automatically by the portable Python prefix.

Kept free of third-party imports so a failure here cannot hide the real error.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _utf8_stdio() -> None:
    """A cp1252 console must not crash when the app prints Traditional Chinese."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            continue


def _apply() -> None:
    _utf8_stdio()
    prefix = Path(sys.prefix).resolve()
    root = prefix.parent
    # A python._pth file turns on isolated mode, which does not add the
    # script directory. The application modules live next to the python folder.
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    os.environ.setdefault("YMB_PCUT_PORTABLE", "1")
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
    tcl_root = prefix / "tcl"
    if tcl_root.is_dir():
        if "TCL_LIBRARY" not in os.environ:
            found = sorted(path for path in tcl_root.glob("tcl*") if path.is_dir())
            if found:
                os.environ["TCL_LIBRARY"] = str(found[0])
        if "TK_LIBRARY" not in os.environ:
            found = sorted(path for path in tcl_root.glob("tk*") if path.is_dir())
            if found:
                os.environ["TK_LIBRARY"] = str(found[0])
    os.environ.setdefault("NUMBA_CACHE_DIR", str(root / "user-data" / "cache" / "numba"))
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONNOUSERSITE", "1")


try:
    _apply()
except Exception:
    pass
