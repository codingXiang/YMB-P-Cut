"""Portable path resolution does not depend on a developer machine."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app_paths  # noqa: E402
import factory  # noqa: E402
import project_store  # noqa: E402
import windows_launcher  # noqa: E402


class PortablePathTests(unittest.TestCase):
    def test_short_windows_prefix_still_counts_as_inside_the_product(self) -> None:
        short_root = Path("C:/Users/RUNNER~1/Temp/product")
        long_file = Path("C:/Users/runneradmin/Temp/product/brand/fonts/a.otf")

        def canon(path: Path) -> Path:
            return Path(str(path).replace("RUNNER~1", "runneradmin"))

        with mock.patch.object(factory, "_canonical", side_effect=canon):
            self.assertTrue(factory._contains(short_root, long_file))
            self.assertEqual(factory._relative(short_root, long_file), "brand/fonts/a.otf")
            self.assertFalse(factory._contains(short_root, Path("C:/Users/runneradmin/Temp/other/a.otf")))
    def test_bundled_ffmpeg_beats_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundled = root / "bin" / "ffmpeg"
            bundled.parent.mkdir()
            bundled.write_text("#!/bin/sh\n", encoding="utf-8")
            decoy_dir = root / "decoy"
            decoy_dir.mkdir()
            (decoy_dir / "ffmpeg").write_text("#!/bin/sh\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"YMB_PCUT_APP_DIR": str(root), "PATH": str(decoy_dir)}, clear=False):
                found = factory._require_program("ffmpeg")
            self.assertEqual(Path(found), bundled)

    def test_missing_ffmpeg_is_an_explicit_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            empty = root / "empty"
            empty.mkdir()
            with mock.patch.dict(os.environ, {"YMB_PCUT_APP_DIR": str(root), "PATH": str(empty)}, clear=False):
                os.environ.pop("YMB_PCUT_FFMPEG", None)
                with self.assertRaises(factory.FactoryError) as caught:
                    factory._require_program("ffmpeg")
            self.assertIn("bin/ffmpeg", str(caught.exception))

    def test_whisper_uses_this_interpreter_instead_of_a_venv_launcher(self) -> None:
        program = factory._require_program("whisper")
        self.assertEqual(Path(program).name, "whisper_cli.py")
        command = factory._prefix_interpreter([program, "clip.wav"])
        self.assertEqual(command[0], sys.executable)
        self.assertEqual(Path(command[1]).name, "whisper_cli.py")

    def test_portable_settings_and_logs_stay_beside_the_app(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "portable-mode.txt").write_text("portable\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"YMB_PCUT_APP_DIR": str(root), "YMB_PCUT_PORTABLE": "1"}, clear=False):
                os.environ.pop("YMB_PCUT_SETTINGS_DIR", None)
                os.environ.pop("YMB_PCUT_LOG_DIR", None)
                self.assertEqual(project_store.settings_dir(), (root / "user-data").resolve())
                self.assertEqual(app_paths.log_dir(), (root / "user-data" / "logs").resolve())
                self.assertNotIn("C:\\Users", str(project_store.settings_dir()))

    def test_startup_failure_is_written_to_the_log(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"YMB_PCUT_LOG_DIR": directory}, clear=False):
                path = windows_launcher.record_exception(RuntimeError, RuntimeError("啟動測試"), None)
            text = path.read_text(encoding="utf-8")
            self.assertIn("啟動測試", text)
            self.assertIn("python=", text)
            self.assertTrue(path.is_relative_to(Path(directory).resolve()))
