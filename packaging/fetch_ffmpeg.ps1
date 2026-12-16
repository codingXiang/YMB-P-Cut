param(
    [Parameter(Mandatory = $true)][string]$Destination,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$PSNativeCommandUseErrorActionPreference = $false

$Version = "2026-12-14-git-60a52807d7"
$Url = "https://github.com/GyanD/codexffmpeg/releases/download/$Version/ffmpeg-$Version-essentials_build.zip"
$Ffmpeg = Join-Path $Destination "ffmpeg.exe"
$Ffprobe = Join-Path $Destination "ffprobe.exe"

if ((-not $Force) -and (Test-Path -LiteralPath $Ffmpeg) -and (Test-Path -LiteralPath $Ffprobe)) {
    Write-Host "FFmpeg already present in $Destination"
    return
}

New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$Temp = Join-Path ([System.IO.Path]::GetTempPath()) ("ymb-ffmpeg-" + [guid]::NewGuid().ToString("n"))
New-Item -ItemType Directory -Force -Path $Temp | Out-Null
try {
    $Zip = Join-Path $Temp "ffmpeg.zip"
    Write-Host "Downloading pinned FFmpeg essentials $Version"
    Invoke-WebRequest -Uri $Url -OutFile $Zip
    $Extract = Join-Path $Temp "extract"
    Expand-Archive -Path $Zip -DestinationPath $Extract
    $Exe = Get-ChildItem -Path $Extract -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
    if (-not $Exe) { throw "The FFmpeg archive does not contain ffmpeg.exe." }
    Copy-Item -Path (Join-Path $Exe.Directory.FullName "*") -Destination $Destination -Force
    $License = Get-ChildItem -Path $Extract -Recurse -File |
        Where-Object { $_.Name -match '^(LICENSE|COPYING)' } |
        Select-Object -First 1
    if ($License) {
        Copy-Item -LiteralPath $License.FullName -Destination (Join-Path $Destination "FFMPEG-LICENSE.txt") -Force
    }
}
finally {
    Remove-Item -LiteralPath $Temp -Recurse -Force -ErrorAction SilentlyContinue
}

if (-not (Test-Path -LiteralPath $Ffprobe)) { throw "ffprobe.exe was not included in the FFmpeg archive." }

$Filters = & $Ffmpeg -hide_banner -filters
if ($LASTEXITCODE -ne 0) { throw "The bundled ffmpeg.exe failed to start." }
$HasAss = $false
foreach ($Line in ($Filters -split "`n")) {
    if ($Line -like "* ass *") { $HasAss = $true }
}
if (-not $HasAss) { throw "The bundled ffmpeg.exe does not include the ASS subtitle filter." }
Write-Host "Bundled FFmpeg is ready: $Ffmpeg"
