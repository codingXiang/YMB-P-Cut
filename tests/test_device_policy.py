"""GPU detection must fail closed onto CPU."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import device_policy  # noqa: E402
import factory  # noqa: E402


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

    def test_live_probe_does_not_raise_without_a_gpu(self) -> None:
        selected = device_policy.probe()
        self.assertEqual(selected["whisper_device"], "cpu")
        self.assertIn(selected["encoder"], {"libx264", "h264_nvenc"})
        self.assertTrue(selected["summary"])
