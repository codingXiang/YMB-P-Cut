"""GPU detection must fail closed onto CPU."""
from __future__ import annotations

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import device_policy  # noqa: E402
import factory  # noqa: E402
import windows_launcher  # noqa: E402


class DevicePolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self._env = mock.patch.dict(os.environ, {"YMB_PCUT_LOG_DIR": self.temporary.name}, clear=False)
        self._env.start()
        device_policy.reset_for_tests()

    def tearDown(self) -> None:
        self._env.stop()
        device_policy.reset_for_tests()
        self.temporary.cleanup()

    def test_probe_process_crash_selects_cpu(self) -> None:
        completed = mock.Mock(returncode=1, stdout="", stderr="DLL load failed")
        with mock.patch.object(device_policy.subprocess, "run", return_value=completed):
            selected = device_policy.choice()
        self.assertEqual(selected["whisper_device"], "cpu")
        self.assertEqual(selected["encoder"], "libx264")
        self.assertIn("CPU", selected["summary"])
        self.assertIn("運算", (Path(self.temporary.name) / "startup.log").read_text(encoding="utf-8"))

    def test_probe_timeout_selects_cpu(self) -> None:
        with mock.patch.object(device_policy.subprocess, "run", side_effect=TimeoutError("hung")):
            selected = device_policy.choice()
        self.assertEqual(selected["whisper_device"], "cpu")
        self.assertIn("CPU", selected["summary"])

    def test_cuda_transcription_failure_retries_on_cpu(self) -> None:
        device_policy.reset_for_tests({
            "whisper_device": "cuda",
            "fp16": True,
            "encoder": "h264_nvenc",
            "gpu_name": "Test GPU",
            "notes": [],
            "summary": "運算：Test GPU（轉錄 CUDA、影片 NVENC）",
        })
        calls: list[list[str]] = []

        def run(command, **_kwargs):
            calls.append(list(command))
            if command[command.index("--device") + 1] == "cuda":
                return mock.Mock(returncode=1, stdout="", stderr="CUDA out of memory")
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(factory.subprocess, "run", side_effect=run):
            result = factory._run_whisper(["whisper", "--device", "cuda", "--fp16", "True", "clip.wav"], {})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(calls[1][calls[1].index("--device") + 1], "cpu")
        self.assertEqual(calls[1][calls[1].index("--fp16") + 1], "False")
        self.assertEqual(device_policy.choice()["whisper_device"], "cpu")
        self.assertEqual(device_policy.choice()["encoder"], "h264_nvenc")
        self.assertIn("已改回 CPU", device_policy.summary())

    def test_unrelated_whisper_error_is_not_retried(self) -> None:
        calls: list[list[str]] = []

        def run(command, **_kwargs):
            calls.append(list(command))
            return mock.Mock(returncode=1, stdout="", stderr="unsupported format")

        with mock.patch.object(factory.subprocess, "run", side_effect=run):
            result = factory._run_whisper(["whisper", "--device", "cuda", "--fp16", "True"], {})
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(calls), 1)

    def test_nvenc_probe_uses_a_frame_the_encoder_accepts(self) -> None:
        command = device_policy.nvenc_probe_command("ffmpeg")
        source = command[command.index("-i") + 1]
        self.assertIn("s=256x256", source)
        self.assertIn("format=yuv420p", source)
        self.assertNotIn("64x64", source)
        self.assertNotIn("144x144", source)
        self.assertEqual(device_policy.NVENC_PROBE_SIZE, "256x256")

    def test_nvenc_rate_control_stays_near_the_cpu_encode(self) -> None:
        device_policy.reset_for_tests({
            "whisper_device": "cuda",
            "fp16": True,
            "encoder": "h264_nvenc",
            "gpu_name": "Test GPU",
            "notes": [],
            "summary": "運算：Test GPU（轉錄 CUDA、影片 NVENC）",
        })
        args = device_policy.video_codec_args()
        self.assertEqual(args[args.index("-cq") + 1], "28")
        self.assertEqual(args[args.index("-maxrate") + 1], "2500k")
        self.assertEqual(args[args.index("-bufsize") + 1], "5000k")
        device_policy.reset_for_tests({
            "whisper_device": "cpu",
            "fp16": False,
            "encoder": "libx264",
            "gpu_name": None,
            "notes": [],
            "summary": "運算：CPU（無可用 NVIDIA GPU）",
        })
        cpu_args = device_policy.video_codec_args()
        self.assertIn("libx264", cpu_args)
        self.assertEqual(cpu_args[cpu_args.index("-crf") + 1], "20")

    def test_required_cuda_archs_cover_blackwell(self) -> None:
        self.assertEqual(
            device_policy.REQUIRED_CUDA_ARCHS,
            ("sm_75", "sm_80", "sm_86", "sm_90", "sm_100", "sm_120"),
        )

    def test_startup_logs_the_device_line_once_in_clock_order(self) -> None:
        payload = {
            "whisper_device": "cpu",
            "fp16": False,
            "encoder": "libx264",
            "gpu_name": "NVIDIA GeForce RTX 5070 Ti Laptop GPU",
            "notes": ["CUDA 測試失敗，轉錄使用 CPU：no kernel image"],
            "summary": "運算：CPU（偵測到 NVIDIA GeForce RTX 5070 Ti Laptop GPU，但測試未通過）",
        }
        completed = mock.Mock(returncode=0, stdout=__import__("json").dumps(payload, ensure_ascii=False) + "\n", stderr="")
        previous_hook = sys.excepthook
        try:
            with mock.patch.dict(os.environ, {"YMB_PCUT_APP_DIR": self.temporary.name}, clear=False):
                with mock.patch.object(device_policy.subprocess, "run", return_value=completed):
                    windows_launcher.install_hooks()
                    device_policy.summary()
        finally:
            sys.excepthook = previous_hook
        text = (Path(self.temporary.name) / "startup.log").read_text(encoding="utf-8")
        device_lines = [line for line in text.splitlines() if "運算：" in line]
        self.assertEqual(device_lines, [
            line for line in text.splitlines() if "RTX 5070 Ti" in line
        ])
        self.assertEqual(len(device_lines), 1)
        start = next(line for line in text.splitlines() if "啟動 python=" in line)
        self.assertLessEqual(start.split("]", 1)[0], device_lines[0].split("]", 1)[0])

    def test_ready_flag_is_absent_until_the_window_exists(self) -> None:
        with mock.patch.dict(os.environ, {"YMB_PCUT_APP_DIR": self.temporary.name}, clear=False):
            self._ready_flag_round_trip()

    def _ready_flag_round_trip(self) -> None:
        windows_launcher.clear_gui_ready()
        self.assertFalse(windows_launcher.gui_ready_path().exists())
        windows_launcher.mark_gui_ready()
        ready = windows_launcher.gui_ready_path()
        self.assertEqual(ready.read_text(encoding="utf-8"), "ready\n")
        self.assertEqual(ready.parent, Path(self.temporary.name).resolve())
        log = (Path(self.temporary.name) / "startup.log").read_text(encoding="utf-8")
        self.assertEqual(log.count("GUI_READY"), 1)
        windows_launcher.clear_gui_ready()
        self.assertFalse(ready.exists())

    def test_vbs_hides_the_startup_dialog_after_the_window_is_ready(self) -> None:
        text = (Path(__file__).resolve().parents[1] / "啟動 YMB P-Cut.vbs").read_text(encoding="utf-8")
        ready_check = text.index("If Not fso.FileExists(readyFlag) Then")
        dialog = text.index("stopped during startup")
        self.assertLess(ready_check, dialog)
        self.assertIn("gui.ready", text)
        declared: set[str] = set()
        for group in re.findall(r"(?m)^\s*Dim\s+(.+)$", text):
            declared.update(name.strip() for name in group.split(","))
        assigned = set(re.findall(r"(?m)^\s*(?:Set\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", text))
        self.assertIn("readyFlag", declared)
        self.assertEqual(assigned - declared, set())

    def test_live_probe_does_not_raise_without_a_gpu(self) -> None:
        selected = device_policy.probe()
        self.assertEqual(selected["whisper_device"], "cpu")
        self.assertIn(selected["encoder"], {"libx264", "h264_nvenc"})
        self.assertTrue(selected["summary"])
