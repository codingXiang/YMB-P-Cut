"""Run OpenAI Whisper with the current interpreter.

Portable builds must not call ``.venv\\Scripts\\whisper.exe`` or
``Scripts\\whisper.exe``. Those setuptools launchers store the absolute path of
the Python that created them, so they exit immediately on another computer.
"""
from __future__ import annotations

from whisper.transcribe import cli


if __name__ == "__main__":
    cli()
