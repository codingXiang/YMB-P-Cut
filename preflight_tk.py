"""Confirm the portable interpreter can import Tk before the window starts.

The launcher runs this with python.exe so a missing DLL still leaves a console
or a non-zero exit code. Failures are written under user-data/logs.
"""
from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    log = Path(__file__).resolve().parent / "user-data" / "logs" / "preflight.txt"
    log.parent.mkdir(parents=True, exist_ok=True)
    try:
        import tkinter
        log.write_text(f"ok\npython={sys.executable}\nprefix={sys.prefix}\ntk={tkinter.TkVersion}\n", encoding="utf-8")
        return 0
    except Exception as exc:
        log.write_text(f"fail\npython={sys.executable}\n{exc}\n", encoding="utf-8")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
