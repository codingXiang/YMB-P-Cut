"""Stage GitHub Release files for the portable Windows zips.

A release asset must be smaller than 2 GiB. Larger zips are split into 1.9 GB
parts named ``<file>.001``. ``SHA256SUMS.txt`` records the original zip so the
rejoin scripts can prove the parts concatenate to the same bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

# Stay under GitHub's 2 GiB release-asset cap. 1.9 GB decimal parts are smaller
# than both 2 GB and 2 GiB.
ASSET_LIMIT = 2 * 1024 * 1024 * 1024
PART_SIZE = 1_900_000_000
GPU_ZIP_NAME = "YMB-P-Cut-Portable-windows-x64-gpu.zip"
SCRIPTS = Path(__file__).resolve().parent


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def split_file(path: Path, dest_dir: Path, part_size: int) -> list[Path]:
    """Write ``path.name.001`` and the following parts. Leave ``path`` in place."""
    if part_size < 1:
        raise ValueError("part_size must be positive")
    dest_dir.mkdir(parents=True, exist_ok=True)
    parts: list[Path] = []
    index = 1
    with path.open("rb") as source:
        while True:
            block = source.read(part_size)
            if not block:
                break
            part = dest_dir / f"{path.name}.{index:03d}"
            part.write_bytes(block)
            parts.append(part)
            index += 1
    if not parts:
        part = dest_dir / f"{path.name}.001"
        part.write_bytes(b"")
        parts.append(part)
    return parts


def rejoin_files(parts: list[Path], dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as output:
        for part in parts:
            with part.open("rb") as handle:
                shutil.copyfileobj(handle, output, length=1024 * 1024)


def _checksum_line(digest: str, name: str) -> str:
    return f"{digest}  {name}"


def stage_asset(source: Path, out_dir: Path, *, asset_limit: int, part_size: int) -> tuple[str, list[Path], bool]:
    """Copy a zip, or split it when it is at least ``asset_limit`` bytes."""
    digest = sha256_file(source)
    out_dir.mkdir(parents=True, exist_ok=True)
    if source.stat().st_size < asset_limit:
        dest = out_dir / source.name
        shutil.copyfile(source, dest)
        return digest, [dest], False
    parts = split_file(source, out_dir, part_size)
    return digest, parts, True


def _notes(version: str, gpu_split: bool, gpu_digest: str, part_names: list[str]) -> str:
    version_text = version or "這次版本"
    if gpu_split:
        listed = "\n".join(f"- `{name}`" for name in part_names)
        gpu_section = f"""## NVIDIA 版要先接回來

GitHub Release 單一檔案上限是 2 GiB，所以 NVIDIA zip 分成：

{listed}

把這些分段、`rejoin-gpu-zip.bat`、`rejoin-gpu-zip.ps1` 和 `SHA256SUMS.txt` 放在同一個資料夾。

命令提示字元：

```
rejoin-gpu-zip.bat
```

PowerShell：

```
powershell -ExecutionPolicy Bypass -File .\\rejoin-gpu-zip.ps1
```

`rejoin-gpu-zip.bat` 用 `copy /b` 接回 `YMB-P-Cut-Portable-windows-x64-gpu.zip`。PowerShell 腳本會接回並核對 SHA256。完整檔的 SHA256 必須是 `{gpu_digest}`。
"""
    else:
        gpu_section = f"""## NVIDIA 版

`YMB-P-Cut-Portable-windows-x64-gpu.zip` 小於 2 GiB，這個 Release 直接附上完整檔。SHA256 是 `{gpu_digest}`。
"""
    return f"""# YMB P-Cut {version_text}

CPU 版 `YMB-P-Cut-Portable-windows-x64.zip` 可以直接解壓縮。解壓縮後雙擊「啟動 YMB P-Cut.vbs」。

{gpu_section}
## 從 GitHub Packages 下載整包

GHCR 的單層上限是 10 GB，所以 CPU 與 NVIDIA zip 各是一個 OCI artifact。

```
oras pull ghcr.io/codingxiang/ymb-p-cut-portable-cpu:{version_text}
oras pull ghcr.io/codingxiang/ymb-p-cut-portable-gpu:{version_text}
```

`windows-pc` 分支的最新成功建置也標成 `windows-pc` 和 `latest`。套件若不是公開的，先用有 `read:packages` 的 token 執行 `oras login ghcr.io`。

若登錄被大小限制拒絕，同一個 tag 會改放 `.001` 分段與這兩個重組腳本，重組方式與上面的 Release 相同。
"""


def prepare_release_dir(
    cpu: Path,
    gpu: Path,
    out_dir: Path,
    *,
    version: str = "",
    asset_limit: int = ASSET_LIMIT,
    part_size: int = PART_SIZE,
    scripts_dir: Path | None = None,
) -> dict[str, object]:
    if part_size >= asset_limit:
        raise ValueError("part_size must stay under the release asset limit")
    scripts = scripts_dir or SCRIPTS
    out_dir.mkdir(parents=True, exist_ok=True)
    cpu_digest, cpu_files, cpu_split = stage_asset(cpu, out_dir, asset_limit=asset_limit, part_size=part_size)
    gpu_digest, gpu_files, gpu_split = stage_asset(gpu, out_dir, asset_limit=asset_limit, part_size=part_size)
    lines = [_checksum_line(cpu_digest, cpu.name), _checksum_line(gpu_digest, gpu.name)]
    for path in [*cpu_files, *gpu_files]:
        if path.name not in {cpu.name, gpu.name}:
            lines.append(_checksum_line(sha256_file(path), path.name))
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if gpu_split or cpu_split:
        for name in ("rejoin-gpu-zip.bat", "rejoin-gpu-zip.ps1"):
            shutil.copyfile(scripts / name, out_dir / name)
    part_names = [path.name for path in gpu_files if path.name != gpu.name]
    notes = _notes(version, gpu_split, gpu_digest, part_names)
    (out_dir / "RELEASE-NOTES.md").write_text(notes, encoding="utf-8")
    return {
        "cpu_split": cpu_split,
        "gpu_split": gpu_split,
        "cpu_digest": cpu_digest,
        "gpu_digest": gpu_digest,
        "files": sorted(path.name for path in out_dir.iterdir() if path.is_file()),
    }


def export_parts(source: Path, out_dir: Path, *, part_size: int = PART_SIZE, scripts_dir: Path | None = None) -> list[Path]:
    """Split one zip for a registry that rejected the single layer."""
    scripts = scripts_dir or SCRIPTS
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    digest = sha256_file(source)
    parts = split_file(source, out_dir, part_size)
    lines = [_checksum_line(digest, source.name)]
    lines.extend(_checksum_line(sha256_file(part), part.name) for part in parts)
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name in ("rejoin-gpu-zip.bat", "rejoin-gpu-zip.ps1"):
        shutil.copyfile(scripts / name, out_dir / name)
    return parts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", type=Path)
    parser.add_argument("--gpu", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--version", default="")
    parser.add_argument("--asset-limit", type=int, default=ASSET_LIMIT)
    parser.add_argument("--part-size", type=int, default=PART_SIZE)
    parser.add_argument("--export-parts", type=Path)
    args = parser.parse_args(argv)
    if args.export_parts:
        if args.out is None:
            parser.error("--export-parts requires --out")
        export_parts(args.export_parts, args.out, part_size=args.part_size)
        return 0
    if args.cpu is None or args.gpu is None or args.out is None:
        parser.error("--cpu, --gpu, and --out are required")
    result = prepare_release_dir(
        args.cpu, args.gpu, args.out, version=args.version,
        asset_limit=args.asset_limit, part_size=args.part_size,
    )
    print(f"gpu_split={str(result['gpu_split']).lower()} cpu_split={str(result['cpu_split']).lower()}")
    print(f"gpu_sha256={result['gpu_digest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
