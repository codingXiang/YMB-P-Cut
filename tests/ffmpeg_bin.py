"""Locate FFmpeg for integration tests without a hardcoded Homebrew path."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def ffmpeg_dir() -> Path:
    override = os.environ.get("YMB_PCUT_FFMPEG_DIR")
    if override:
        return Path(override)
    for candidate in (
        Path("/opt/homebrew/opt/ffmpeg-full/bin"),
        Path("/usr/local/opt/ffmpeg-full/bin"),
    ):
        if (candidate / "ffmpeg").is_file() or (candidate / "ffmpeg.exe").is_file():
            return candidate
    found = shutil.which("ffmpeg")
    if not found:
        raise RuntimeError("測試需要 ffmpeg，但 PATH 與 Homebrew ffmpeg-full 都找不到")
    return Path(found).resolve().parent


def tool(name: str) -> Path:
    folder = ffmpeg_dir()
    for candidate in (folder / f"{name}.exe", folder / name):
        if candidate.is_file():
            return candidate
    return folder / name
