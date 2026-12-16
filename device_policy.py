"""Choose Whisper and FFmpeg devices, and fall back to CPU when a GPU is unusable.

Detection runs in a child process. A missing NVIDIA driver, a CPU-only Torch
build, or a crash inside CUDA cannot take down the window. The child must
finish a real tensor op before CUDA is trusted, and FFmpeg may use NVENC only
after a tiny encode succeeds.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from typing import Any, Callable

import app_paths


_CHOICE: dict[str, Any] | None = None
_LOGGED = False
_LISTENERS: list[Callable[[str], None]] = []
# x86_64 SASS baked into the torch 2.14.1+cu130 wheel. cu126 stops at sm_90,
# so a Blackwell GPU (sm_120) reports is_available() and then fails the first
# kernel. There is no torch 2.14.1 cu128 wheel to keep Maxwell/Pascal/Volta.
REQUIRED_CUDA_ARCHS = ("sm_75", "sm_80", "sm_86", "sm_90", "sm_100", "sm_120")
NVENC_PROBE_SIZE = "256x256"

_DEVICE_MARKERS = (
    "cuda",
    "cublas",
    "cudnn",
    "nvml",
    "nvenc",
    "no nvidia",
    "nvidia",
    "out of memory",
    "no kernel image",
    "driver version is insufficient",
    "error while opening encoder",
)


def looks_like_device_failure(text: str) -> bool:
    lowered = (text or "").casefold()
    return any(marker in lowered for marker in _DEVICE_MARKERS)


def reset_for_tests(choice: dict[str, Any] | None = None) -> None:
    global _CHOICE, _LOGGED
    _CHOICE = dict(choice) if choice is not None else None
    _LOGGED = choice is not None


def add_listener(callback: Callable[[str], None]) -> None:
    _LISTENERS.append(callback)


def _cpu_payload(notes: list[str], gpu_name: str | None = None) -> dict[str, Any]:
    data = {
        "whisper_device": "cpu",
        "fp16": False,
        "encoder": "libx264",
        "gpu_name": gpu_name,
        "notes": notes,
    }
    data["summary"] = _summary(data)
    return data


def _summary(data: dict[str, Any]) -> str:
    name = data.get("gpu_name") or "NVIDIA GPU"
    whisper = data.get("whisper_device")
    encoder = data.get("encoder")
    notes = [str(item) for item in data.get("notes") or []]
    failed = any("已改回 CPU" in item or "使用中失敗" in item for item in notes)
    if whisper != "cuda" and encoder != "h264_nvenc":
        if failed:
            return "運算：CPU（GPU 無法使用，已自動改回 CPU）"
        if data.get("gpu_name"):
            return f"運算：CPU（偵測到 {name}，但測試未通過）"
        return "運算：CPU（無可用 NVIDIA GPU）"
    if whisper == "cuda":
        whisper_label = "轉錄 CUDA"
    elif failed:
        whisper_label = "轉錄已改回 CPU"
    else:
        whisper_label = "轉錄 CPU"
    if encoder == "h264_nvenc":
        encoder_label = "影片 NVENC"
    elif failed:
        encoder_label = "影片已改回 CPU 編碼"
    else:
        encoder_label = "影片 CPU 編碼"
    return f"運算：{name}（{whisper_label}、{encoder_label}）"


def _nvenc_codec_args() -> list[str]:
    """VBR near the libx264 CRF 20 size of a 1080x1920 burn-in.

    CQ 20 measured about 6.4 Mbps against libx264 at about 2.2 Mbps on the
    same clips. CQ 28 with a 2.5 Mbps ceiling keeps the file in that range.
    """
    return [
        "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr",
        "-cq", "28", "-b:v", "0", "-maxrate", "2500k", "-bufsize", "5000k",
    ]


def video_codec_args() -> list[str]:
    if choice().get("encoder") == "h264_nvenc":
        return _nvenc_codec_args()
    return ["-c:v", "libx264", "-threads", "2", "-preset", "medium", "-crf", "20"]


def whisper_cli_args() -> list[str]:
    selected = choice()
    device = "cuda" if selected.get("whisper_device") == "cuda" else "cpu"
    fp16 = "True" if device == "cuda" and selected.get("fp16") else "False"
    return ["--device", device, "--fp16", fp16]


def _append_log(message: str) -> None:
    try:
        directory = app_paths.log_dir()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "startup.log"
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] {message}\n")
    except OSError:
        pass


def _notify() -> None:
    if _CHOICE is None:
        return
    text = str(_CHOICE.get("summary") or "")
    for callback in list(_LISTENERS):
        try:
            callback(text)
        except Exception:
            continue


def _probe_torch(notes: list[str]) -> tuple[str, bool, str | None]:
    try:
        import torch
    except Exception as exc:
        notes.append(f"無法載入 torch，轉錄使用 CPU：{exc}")
        return "cpu", False, None
    cuda_build = getattr(getattr(torch, "version", None), "cuda", None)
    if not cuda_build:
        notes.append("這個安裝是 CPU 版 Torch，不會載入 CUDA")
        return "cpu", False, None
    try:
        available = bool(torch.cuda.is_available())
    except Exception as exc:
        notes.append(f"CUDA 可用性檢查失敗，轉錄使用 CPU：{exc}")
        return "cpu", False, None
    if not available:
        notes.append("CUDA 版 Torch 已安裝，但沒有可用的 NVIDIA GPU 或驅動")
        return "cpu", False, None
    gpu_name = None
    try:
        gpu_name = str(torch.cuda.get_device_name(0))
    except Exception as exc:
        notes.append(f"讀不到 GPU 名稱：{exc}")
    try:
        sample = torch.zeros(4, device="cuda")
        value = float((sample + 1).sum().detach().cpu())
        torch.cuda.synchronize()
        if value != 4.0:
            raise RuntimeError(f"CUDA 加法測試結果是 {value}")
    except Exception as exc:
        notes.append(f"CUDA 測試失敗，轉錄使用 CPU：{exc}")
        return "cpu", False, gpu_name
    fp16 = False
    try:
        half = torch.ones(2, device="cuda", dtype=torch.float16)
        half_value = float((half * 2).sum().detach().cpu())
        torch.cuda.synchronize()
        fp16 = half_value == 4.0
        if not fp16:
            notes.append("CUDA 可用，但 FP16 測試結果不正確，轉錄改用 FP32")
    except Exception as exc:
        notes.append(f"CUDA 可用，但 FP16 測試失敗，轉錄改用 FP32：{exc}")
    return "cuda", fp16, gpu_name


def nvenc_probe_command(ffmpeg: str) -> list[str]:
    """Encode a frame NVENC will accept.

    64x64 and 144x144 are rejected with "Frame Dimension less than the
    minimum supported value". 160x160 works; 256x256 leaves a margin.
    """
    return [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", f"color=c=black:s={NVENC_PROBE_SIZE}:r=30:d=0.2,format=yuv420p",
        *_nvenc_codec_args(), "-frames:v", "2", "-f", "null", "-",
    ]


def _probe_nvenc(notes: list[str]) -> str:
    ffmpeg = app_paths.resolve_ffmpeg_tool("ffmpeg")
    if not ffmpeg:
        notes.append("找不到 FFmpeg，影片使用 CPU 編碼")
        return "libx264"
    command = nvenc_probe_command(ffmpeg)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    except Exception as exc:
        notes.append(f"NVENC 測試沒有完成，影片使用 CPU 編碼：{exc}")
        return "libx264"
    if result.returncode != 0:
        notes.append("NVENC 測試編碼失敗，影片使用 CPU 編碼")
        return "libx264"
    return "h264_nvenc"


def probe() -> dict[str, Any]:
    """Inspect this process. Callers that must survive a crash use choice()."""
    notes: list[str] = []
    whisper_device, fp16, gpu_name = _probe_torch(notes)
    encoder = _probe_nvenc(notes)
    data = {
        "whisper_device": whisper_device,
        "fp16": bool(fp16 and whisper_device == "cuda"),
        "encoder": encoder,
        "gpu_name": gpu_name,
        "notes": notes,
    }
    data["summary"] = _summary(data)
    return data


def _parse_probe_output(text: str) -> dict[str, Any] | None:
    for line in reversed((text or "").splitlines()):
        candidate = line.strip()
        if not candidate.startswith("{") or not candidate.endswith("}"):
            continue
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and "whisper_device" in value:
            return value
    return None


def choice() -> dict[str, Any]:
    """Return the cached device choice. A failed probe becomes CPU."""
    global _CHOICE, _LOGGED
    if _CHOICE is not None:
        return _CHOICE
    forced = os.environ.get("YMB_PCUT_WHISPER_DEVICE", "").strip().lower()
    if forced in {"cpu", "cuda"}:
        encoder = "h264_nvenc" if os.environ.get("YMB_PCUT_VIDEO_ENCODER") == "h264_nvenc" else "libx264"
        _CHOICE = _cpu_payload([f"使用環境變數覆寫：轉錄 {forced}"])
        _CHOICE["whisper_device"] = forced
        _CHOICE["fp16"] = forced == "cuda" and os.environ.get("YMB_PCUT_WHISPER_FP16") == "1"
        _CHOICE["encoder"] = encoder
        _CHOICE["summary"] = _summary(_CHOICE)
    else:
        script = str(app_paths.app_dir() / "device_policy.py")
        if not os.path.isfile(script):
            script = str(__file__) if os.path.isfile(__file__) else script
        try:
            completed = subprocess.run(
                [sys.executable, script, "--probe"],
                capture_output=True,
                text=True,
                timeout=90,
            )
            parsed = _parse_probe_output(completed.stdout)
            if parsed is None:
                detail = (completed.stderr or completed.stdout or "").strip()[-500:]
                _CHOICE = _cpu_payload([f"裝置偵測沒有回傳結果，使用 CPU：{detail or completed.returncode}"])
            else:
                _CHOICE = parsed
                _CHOICE["summary"] = _summary(_CHOICE)
        except Exception as exc:
            _CHOICE = _cpu_payload([f"裝置偵測程序失敗，使用 CPU：{exc}"])
    if not _LOGGED:
        notes = "；".join(str(item) for item in _CHOICE.get("notes") or [])
        _append_log(f"{_CHOICE['summary']}" + (f"。{notes}" if notes else ""))
        _LOGGED = True
    _notify()
    return _CHOICE


def summary() -> str:
    return str(choice().get("summary") or "運算：CPU（無可用 NVIDIA GPU）")


def note_runtime_fallback(component: str, reason: str) -> None:
    """Drop a device that failed while actually doing work."""
    global _CHOICE
    current = dict(choice())
    notes = list(current.get("notes") or [])
    notes.append(f"{component} 使用中失敗，已改回 CPU：{str(reason)[:400]}")
    if component in {"whisper", "all"}:
        current["whisper_device"] = "cpu"
        current["fp16"] = False
    if component in {"encoder", "all"}:
        current["encoder"] = "libx264"
    current["notes"] = notes
    current["summary"] = _summary(current)
    _CHOICE = current
    _append_log(current["summary"])
    _notify()


def main() -> int:
    if "--probe" in sys.argv[1:]:
        try:
            print(json.dumps(probe(), ensure_ascii=False))
        except Exception as exc:
            print(json.dumps(_cpu_payload([f"probe 例外：{exc}"]), ensure_ascii=False))
        return 0
    print(summary())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
