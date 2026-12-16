"""Smoke test for a portable folder.

Resolves FFmpeg from this folder's ``bin`` directory, renders one short vertical
video through the real factory, and optionally checks the CPU Torch build.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import app_paths


def _fail(message: str) -> None:
    print(f"SMOKE FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-1500:]
        _fail(f"{command[0]} 失敗：{detail}")
    return result


def render_sample(ffmpeg: str, ffprobe: str) -> None:
    import factory

    filters = _run([ffmpeg, "-hide_banner", "-filters"])
    if not any(" ass " in line for line in filters.stdout.splitlines()):
        _fail(f"隨附的 ffmpeg 沒有 ASS 字幕濾鏡：{ffmpeg}")
    product_parent = Path(tempfile.mkdtemp(prefix="ymb-smoke-product-"))
    product = product_parent / "product"
    factory.init_product(product)
    media = product / "media" / "sample.mp4"
    _run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=0x345678:s=640x360:r=30:d=8",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=8",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(media),
    ])
    sources = [{
        "id": "sample",
        "file": "media/sample.mp4",
        "transcript_file": "transcripts/sample.json",
    }]
    transcript = [
        {"start": 0.0, "end": 2.5, "text": "保存方式第一段", "approved": True},
        {"start": 2.5, "end": 5.0, "text": "保存方式第二段", "approved": True},
        {"start": 5.0, "end": 7.5, "text": "保存方式第三段", "approved": True},
    ]
    (product / "sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (product / "transcripts" / "sample.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    config = json.loads((product / "config.json").read_text(encoding="utf-8"))
    config.update({
        "product_id": "smoke-product",
        "theme": {"name": "保存", "keywords": ["保存"]},
        "target_seconds": 8,
        "count": 1,
        "cta": "查看詳細資訊",
    })
    (product / "config.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    plan_path = factory.plan(product)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan.get("planned_count") != 1:
        _fail(f"規劃沒有產生 1 支影片：{plan.get('notes')}")
    manifest_path = factory.render(product, None)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    videos = manifest.get("videos") or []
    if len(videos) != 1 or videos[0].get("status") != "rendered":
        _fail(f"渲染失敗：{videos}")
    output = product / videos[0]["output_file"]
    if not output.is_file():
        _fail(f"找不到成片：{output}")
    probe = _run([
        ffprobe, "-v", "error", "-show_entries", "stream=codec_type,width,height",
        "-of", "json", str(output),
    ])
    metadata = json.loads(probe.stdout)
    video = next(item for item in metadata["streams"] if item["codec_type"] == "video")
    if (video["width"], video["height"]) != (1080, 1920):
        _fail(f"成片尺寸不是 1080x1920：{video}")
    if not any(item["codec_type"] == "audio" for item in metadata["streams"]):
        _fail("成片沒有音軌")
    print(f"render-smoke-ok {output}")


def check_runtime() -> None:
    runtime = app_paths.app_dir() / "python"
    if not runtime.is_dir():
        print("runtime-smoke-skip no bundled python (source or Linux layout)")
        return
    executable = Path(sys.executable).resolve()
    try:
        executable.relative_to(runtime.resolve())
    except ValueError:
        _fail(f"目前的 Python 不在免安裝資料夾內：{executable}")
    if os.environ.get("YMB_PCUT_REQUIRE_TORCH") == "1":
        import torch
        import whisper  # noqa: F401
        import opencc  # noqa: F401
        import keyring  # noqa: F401
        expect_cuda_build = os.environ.get("YMB_PCUT_EXPECT_CUDA_BUILD") == "1"
        if torch.version.cuda is None and expect_cuda_build:
            _fail("GPU 版應包含 CUDA Torch")
        if torch.version.cuda is not None and not expect_cuda_build:
            _fail(f"CPU 版不應包含 CUDA：{torch.version.cuda}（{torch.__version__}）")
        import device_policy
        if expect_cuda_build:
            archs = list(torch.cuda.get_arch_list())
            missing = [name for name in device_policy.REQUIRED_CUDA_ARCHS if name not in archs]
            if missing:
                _fail(f"CUDA Torch 缺少架構 {missing}，實際為 {archs}（{torch.__version__}）")
            print(f"cuda-arch-ok {' '.join(archs)}")
        try:
            gpu_present = bool(torch.cuda.is_available())
        except Exception as exc:
            gpu_present = False
            print(f"cuda-availability-failed {exc}")
        selected = device_policy.choice()
        print(f"device-smoke {selected.get('summary')}")
        if not gpu_present and selected.get("whisper_device") != "cpu":
            _fail(f"沒有可用 GPU 時不應選擇 CUDA：{selected}")
        if not gpu_present and selected.get("encoder") == "h264_nvenc":
            _fail(f"沒有可用 GPU 時不應使用 NVENC：{selected}")
        print(f"torch-smoke-ok {torch.__version__} cuda_build={torch.version.cuda}")
        import doctor
        results = doctor.run_check()
        failed = [item for item in results if not item["ok"]]
        if failed:
            _fail("環境檢查未通過：" + json.dumps(failed, ensure_ascii=False))
        print("doctor-smoke-ok")


def main() -> int:
    app_paths.prepare_process_environment()
    if not app_paths.portable_mode():
        _fail("這次執行不是免安裝模式。請在含 portable-mode.txt 的資料夾執行。")
    import factory

    ffmpeg = Path(factory._require_program("ffmpeg")).resolve()
    ffprobe = Path(factory._require_program("ffprobe")).resolve()
    bin_dir = (app_paths.app_dir() / "bin").resolve()
    if ffmpeg.parent != bin_dir or ffprobe.parent != bin_dir:
        _fail(f"工具沒有從 bin 載入：ffmpeg={ffmpeg} ffprobe={ffprobe}")
    readme = app_paths.app_dir() / "README.html"
    if not readme.is_file():
        _fail("免安裝資料夾根目錄沒有 README.html")
    print(f"readme-ok {readme.name}")
    print(f"tools-smoke-ok ffmpeg={ffmpeg}")
    render_sample(str(ffmpeg), str(ffprobe))
    check_runtime()
    log_dir = app_paths.log_dir()
    if app_paths.portable_mode() and app_paths.app_dir() not in log_dir.parents and log_dir.parent != app_paths.user_data_dir():
        _fail(f"日誌目錄不在免安裝資料夾內：{log_dir}")
    print("portable-smoke-ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
