"""Windows/portable launcher that records startup failures instead of exiting silently.

``pythonw.exe`` has no console. A missing DLL or a broken virtualenv used to close
the process before this file could run. The portable ``.vbs`` runs a console
preflight first; this module handles every error that happens after Python starts.
"""
from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
import threading
import traceback
from datetime import datetime
from pathlib import Path
from types import TracebackType

import app_paths


_LOG_HANDLE = None


def _timestamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log_path() -> Path:
    try:
        directory = app_paths.log_dir()
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return directory / "startup.log"
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "YMB P-Cut" / "logs"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback / "startup.log"


def _append(text: str) -> Path:
    path = log_path()
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)
        if not text.endswith("\n"):
            handle.write("\n")
    _mirror(path, text)
    return path


def _mirror(path: Path, text: str) -> None:
    """Also append to gui.log beside the app when that folder is writable.

    Older instructions tell people to look for gui.log in the program folder.
    """
    try:
        target = app_paths.app_dir() / "gui.log"
        with target.open("a", encoding="utf-8") as handle:
            handle.write(text)
            if not text.endswith("\n"):
                handle.write("\n")
    except OSError:
        pass


def record_exception(exc_type: type[BaseException] | None, exc: BaseException | None,
                     tb: TracebackType | None, heading: str = "啟動失敗") -> Path:
    lines = [f"\n[{_timestamp()}] {heading}\n"]
    lines.append(f"python={sys.executable}\n")
    lines.append(f"prefix={sys.prefix}\n")
    lines.append(f"app_dir={app_paths.app_dir()}\n")
    lines.append(f"portable={app_paths.portable_mode()}\n")
    if exc_type is None and exc is not None:
        exc_type = type(exc)
    formatted = "".join(traceback.format_exception(exc_type, exc, tb))
    lines.append(formatted if formatted.endswith("\n") else formatted + "\n")
    return _append("".join(lines))


def show_error_dialog(exc: BaseException, path: Path) -> None:
    message = f"{exc}\n\n錯誤紀錄：\n{path}\n\n請把這個檔案交給維護人員，不要附上 API 金鑰。"
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("YMB P-Cut 啟動失敗", message)
        root.destroy()
    except Exception:
        pass


def _handle(exc_type, exc, tb, heading: str = "啟動失敗") -> None:
    path = record_exception(exc_type, exc, tb, heading)
    if exc is not None:
        show_error_dialog(exc, path)


def _thread_hook(args: threading.ExceptHookArgs) -> None:
    _handle(args.exc_type, args.exc_value, args.exc_traceback, "背景工作失敗")


def gui_ready_path() -> Path:
    """Flag written only after the window exists.

    The ``.vbs`` launcher treats a later nonzero exit as a startup failure
    when this file is missing. Closing or killing the window after it appeared
    leaves the file in place, so that exit does not raise the startup dialog.
    """
    return log_path().parent / "gui.ready"


def clear_gui_ready() -> None:
    try:
        gui_ready_path().unlink(missing_ok=True)
    except OSError:
        pass


def mark_gui_ready() -> None:
    path = gui_ready_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("ready\n", encoding="utf-8")
    _append(f"[{_timestamp()}] GUI_READY")


def install_hooks() -> None:
    global _LOG_HANDLE
    app_paths.prepare_process_environment()
    path = log_path()
    _LOG_HANDLE = path.open("a", encoding="utf-8")
    faulthandler.enable(_LOG_HANDLE, all_threads=True)
    sys.excepthook = _handle
    threading.excepthook = _thread_hook
    try:
        import tkinter as tk

        def _tk_report(self, exc_type, exc, tb) -> None:
            _handle(exc_type, exc, tb, "視窗操作失敗")

        tk.Tk.report_callback_exception = _tk_report
    except Exception:
        pass
    _append(
        f"[{_timestamp()}] 啟動 python={sys.executable} portable={app_paths.portable_mode()} app={app_paths.app_dir()}"
    )
    try:
        import device_policy
        # summary() logs once, after the probe returns. Capturing a timestamp
        # before that call wrote a second device line with an earlier clock.
        device_policy.summary()
    except Exception as exc:
        _append(f"[{_timestamp()}] 運算：CPU（啟動時偵測失敗：{exc}）")


def smoke() -> int:
    """Open the real window without entering the event loop, then close it."""
    temp = Path(tempfile.mkdtemp(prefix="ymb-gui-smoke-"))
    os.environ["YMB_PCUT_PROJECTS_ROOT"] = str(temp / "projects")
    os.environ["YMB_PCUT_SETTINGS_DIR"] = str(temp / "settings")
    import factory

    ffmpeg = Path(factory._require_program("ffmpeg")).resolve()
    bin_dir = (app_paths.app_dir() / "bin").resolve()
    if ffmpeg.parent != bin_dir:
        raise RuntimeError(f"ffmpeg 不是隨附版本：{ffmpeg}")
    import gui

    app = gui.VideoFactoryApp()
    try:
        app.update_idletasks()
        title = app.title()
    finally:
        app.destroy()
    if title != "公司短影音工廠":
        raise RuntimeError(f"視窗標題不正確：{title}")
    print(f"gui-smoke-ok {ffmpeg}")
    return 0


def main(argv: list[str] | None = None) -> int:
    install_hooks()
    clear_gui_ready()
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if "--vbs-check" in args:
            mark_gui_ready()
            print("vbs-check-ready")
            return 0
        if "--smoke" in args:
            return smoke()
        import gui
        code = int(gui.main())
        _append(f"[{_timestamp()}] 視窗已關閉 code={code}")
        return code
    except Exception as exc:
        if "--smoke" in args or "--vbs-check" in args:
            path = record_exception(type(exc), exc, exc.__traceback__, "煙霧測試失敗")
            print(f"gui-smoke-fail {exc}\nlog={path}", file=sys.stderr)
            return 1
        _handle(type(exc), exc, exc.__traceback__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
