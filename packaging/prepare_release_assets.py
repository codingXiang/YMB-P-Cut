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
DOWNLOAD_BAT_NAME = "下載並組合GPU版.bat"
ROLLING_TAG = "windows-pc-latest"
ROLLING_TITLE = "最新測試版 (windows-pc)"
DEFAULT_REPO = "codingXiang/YMB-P-Cut"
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


def _codes(text: str) -> str:
    return ",".join(str(ord(char)) for char in text)


def release_page_url(repo: str, tag: str) -> str:
    return f"https://github.com/{repo}/releases/tag/{tag}"


def release_asset_url(repo: str, tag: str, filename: str) -> str:
    return f"https://github.com/{repo}/releases/download/{tag}/{filename}"


def build_download_bat(
    *,
    repo: str,
    tag: str,
    parts: list[tuple[str, str]],
    full_sha256: str,
) -> str:
    """ASCII .bat that extracts an ASCII PowerShell script and runs it.

    The script downloads this release's GPU parts, checks SHA256, and joins
    them beside the .bat. Messages are Traditional Chinese via character codes
    so the file does not depend on the console code page while cmd parses it.
    """
    part_lines = []
    for name, digest in parts:
        url = release_asset_url(repo, tag, name)
        part_lines.append(
            f"  [pscustomobject]@{{ Name = '{name}'; Url = '{url}'; Sha = '{digest}' }}"
        )
    part_block = ",`n".join(part_lines)
    page = release_page_url(repo, tag)
    ps1 = f"""$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
function T([int[]]$codes) {{ -join ($codes | ForEach-Object {{ [char]$_ }}) }}
function Say([int[]]$codes) {{ Write-Host (T $codes) }}
$dest = $env:YMB_DEST
if ([string]::IsNullOrWhiteSpace($dest)) {{ $dest = (Get-Location).Path }}
$dest = $dest.TrimEnd('\\','/')
$fullName = '{GPU_ZIP_NAME}'
$fullSha = '{full_sha256}'
$page = '{page}'
$parts = @(
{part_block}
)
function Fail([string]$detail, [bool]$needsLogin) {{
  Say @({_codes('失敗。')})
  if ($detail) {{ Write-Host $detail }}
  if ($needsLogin) {{
    Say @({_codes('若這個倉庫需要登入，請用瀏覽器登入 GitHub，打開下面的 Release 頁面，把每一個 .zip.001 分段、rejoin-gpu-zip.bat 和 SHA256SUMS.txt 下載到同一個資料夾，再雙擊 rejoin-gpu-zip.bat。')})
  }}
  Write-Host $page
  exit 1
}}
Say @({_codes('開始下載 NVIDIA 版。請不要關掉這個視窗。')})
$index = 0
foreach ($part in $parts) {{
  $index++
  $target = Join-Path $dest $part.Name
  Write-Host ((T @({_codes('正在下載第 ')})) + $index + (T @({_codes(' 段，共 ')})) + $parts.Count + (T @({_codes(' 段')})) )
  $request = [System.Net.HttpWebRequest]::Create($part.Url)
  $request.UserAgent = 'YMB-P-Cut'
  $request.Timeout = 3600000
  $request.ReadWriteTimeout = 3600000
  $request.AllowAutoRedirect = $true
  try {{
    $response = $request.GetResponse()
  }} catch [System.Net.WebException] {{
    $status = 0
    if ($_.Exception.Response) {{ $status = [int]$_.Exception.Response.StatusCode }}
    Fail ((T @({_codes('下載失敗，HTTP ')})) + $status + ' ' + $_.Exception.Message) $true
  }}
  $status = [int]$response.StatusCode
  if ($status -ge 400) {{
    $response.Dispose()
    Fail ((T @({_codes('下載失敗，HTTP ')})) + $status) $true
  }}
  $length = $response.ContentLength
  $inputStream = $response.GetResponseStream()
  $output = [System.IO.File]::Create($target)
  $shown = -1
  try {{
    $buffer = New-Object byte[] 1048576
    $got = [int64]0
    while (($count = $inputStream.Read($buffer, 0, $buffer.Length)) -gt 0) {{
      $output.Write($buffer, 0, $count)
      $got += $count
      if ($length -gt 0) {{
        $pct = [int](($got * 100) / $length)
        if ($pct -ge ($shown + 5)) {{
          $shown = $pct
          Write-Host ((T @({_codes('第 ')})) + $index + (T @({_codes(' 段已完成 ')})) + $pct + '%')
        }}
      }}
    }}
  }} finally {{
    $output.Dispose()
    $inputStream.Dispose()
    $response.Dispose()
  }}
  $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $target).Hash.ToLower()
  if ($hash -ne $part.Sha) {{
    Fail ((T @({_codes('SHA256 不符：')})) + $part.Name + ' ' + $hash) $false
  }}
  Say @({_codes('這一段檢查通過。')})
}}
Say @({_codes('正在組成完整壓縮檔。')})
$joined = Join-Path $dest $fullName
if (Test-Path -LiteralPath $joined) {{ Remove-Item -LiteralPath $joined -Force }}
$joinedStream = [System.IO.File]::Create($joined)
try {{
  foreach ($part in $parts) {{
    $partStream = [System.IO.File]::OpenRead((Join-Path $dest $part.Name))
    try {{ $partStream.CopyTo($joinedStream) }} finally {{ $partStream.Dispose() }}
  }}
}} finally {{
  $joinedStream.Dispose()
}}
$joinedHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $joined).Hash.ToLower()
if ($joinedHash -ne $fullSha) {{
  Fail ((T @({_codes('組合後的 SHA256 不符：')})) + $joinedHash) $false
}}
Say @({_codes('完成。完整壓縮檔在：')})
Write-Host $joined
Say @({_codes('請對這個 zip 按右鍵，選「解壓縮全部」，再雙擊「啟動 YMB P-Cut.vbs」。')})
exit 0
"""
    header = """@echo off
setlocal
chcp 65001 >nul
set "YMB_SELF=%~f0"
set "YMB_DEST=%~dp0"
set "YMB_PS1=%TEMP%\\ymb-gpu-download.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$src=$env:YMB_SELF; $dst=$env:YMB_PS1; $keep=$false; $out=New-Object System.Collections.Generic.List[string]; foreach($l in (Get-Content -LiteralPath $src)){ if($l -eq '###YMB-PS1###'){ $keep=$true; continue }; if($keep){ [void]$out.Add($l) } }; if($out.Count -lt 1){ exit 1 }; [System.IO.File]::WriteAllLines($dst, [string[]]$out.ToArray())"
if errorlevel 1 goto startfail
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%YMB_PS1%"
set "RC=%ERRORLEVEL%"
del "%YMB_PS1%" >nul 2>&1
goto finish
:startfail
set "RC=1"
:finish
powershell.exe -NoProfile -Command "Write-Host (-join ([char]0x8ACB,[char]0x6309,[char]0x4EFB,[char]0x610F,[char]0x9375,[char]0x95DC,[char]0x9589))"
pause >nul
exit /b %RC%
###YMB-PS1###
"""
    return header + ps1


def _notes(
    version: str,
    gpu_split: bool,
    gpu_digest: str,
    part_names: list[str],
    *,
    repo: str,
) -> str:
    version_text = version or "這次版本"
    page = release_page_url(repo, version_text)
    if version_text == ROLLING_TAG:
        heading = ROLLING_TITLE
    else:
        heading = f"YMB P-Cut {version_text}"
    if gpu_split:
        listed = "\n".join(f"- `{name}`" for name in part_names)
        gpu_section = f"""## NVIDIA 版（有 NVIDIA 顯示卡）

這個檔案比 GitHub 單檔上限大，所以分成幾段。你不用自己一段一段下載。

1. 在這個頁面只下載 `{DOWNLOAD_BAT_NAME}`。
2. 把它放到一個空的資料夾。
3. 雙擊它。它會下載下面的分段、檢查 SHA256、組成 `{GPU_ZIP_NAME}`。
4. 對那個 zip 按右鍵，選「解壓縮全部」。不要在壓縮檔預覽裡直接執行。
5. 雙擊「啟動 YMB P-Cut.vbs」。

分段檔名：

{listed}

完整壓縮檔的 SHA256 是 `{gpu_digest}`。

若你已經自己把每一段都下載下來，把它們和 `rejoin-gpu-zip.bat`、`SHA256SUMS.txt` 放在同一個資料夾，雙擊 `rejoin-gpu-zip.bat`。
"""
    else:
        gpu_section = f"""## NVIDIA 版（有 NVIDIA 顯示卡）

1. 點 `{GPU_ZIP_NAME}` 下載。
2. 按右鍵，選「解壓縮全部」。
3. 雙擊「啟動 YMB P-Cut.vbs」。

SHA256 是 `{gpu_digest}`。
"""
    return f"""# {heading}

這是給同事用的免安裝版。不需要另外安裝 Python 或 FFmpeg。

這個頁面：{page}

## CPU 版（一般電腦）

1. 點 `YMB-P-Cut-Portable-windows-x64.zip` 下載。
2. 按右鍵，選「解壓縮全部」。不要在壓縮檔預覽裡直接執行。
3. 雙擊「啟動 YMB P-Cut.vbs」。

{gpu_section}"""


def prepare_release_dir(
    cpu: Path,
    gpu: Path,
    out_dir: Path,
    *,
    version: str = "",
    repo: str = DEFAULT_REPO,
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
    if gpu_split:
        part_records = [(path.name, sha256_file(path)) for path in gpu_files if path.name != gpu.name]
        bat = build_download_bat(repo=repo, tag=version, parts=part_records, full_sha256=gpu_digest)
        (out_dir / DOWNLOAD_BAT_NAME).write_bytes(bat.replace("\n", "\r\n").encode("ascii"))
    part_names = [path.name for path in gpu_files if path.name != gpu.name]
    notes = _notes(version, gpu_split, gpu_digest, part_names, repo=repo)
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
    parser.add_argument("--repo", default=DEFAULT_REPO)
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
        args.cpu, args.gpu, args.out, version=args.version, repo=args.repo,
        asset_limit=args.asset_limit, part_size=args.part_size,
    )
    print(f"gpu_split={str(result['gpu_split']).lower()} cpu_split={str(result['cpu_split']).lower()}")
    print(f"gpu_sha256={result['gpu_digest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
