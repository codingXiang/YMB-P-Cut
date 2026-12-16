# Build a folder that can be unzipped on a clean Windows PC and launched
# without installing Python, FFmpeg, or the Visual C++ redistributable.
param(
    [string]$Output = "dist\YMB-P-Cut-Portable",
    [ValidateSet("cpu", "gpu")]
    [string]$Variant = "cpu"
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$PSNativeCommandUseErrorActionPreference = $false

$Root = Split-Path -Parent $PSScriptRoot
if (-not [System.IO.Path]::IsPathRooted($Output)) {
    $Output = Join-Path $Root $Output
}
$Output = [System.IO.Path]::GetFullPath($Output)

$Bootstrap = (Get-Command python -ErrorAction Stop).Source
$Version = (& $Bootstrap -c "import sys; print('%d.%d.%d' % sys.version_info[:3])").Trim()
$Prefix = (& $Bootstrap -c "import sys; print(sys.base_prefix)").Trim()
Write-Host "Bootstrap Python $Version at $Prefix"

if (Test-Path -LiteralPath $Output) {
    Remove-Item -LiteralPath $Output -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $Output | Out-Null
$PythonDest = Join-Path $Output "python"

$Tcl = Join-Path $Prefix "tcl"
$Tkinter = Join-Path $Prefix "DLLs\_tkinter.pyd"
if ((Test-Path -LiteralPath $Tcl) -and (Test-Path -LiteralPath $Tkinter)) {
    Write-Host "Copying Python prefix into the portable folder"
    & robocopy $Prefix $PythonDest /E /NFL /NDL /NJH /NJS /XD "__pycache__" "test" /XF "*.pyc" | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }
    $global:LASTEXITCODE = 0
}
else {
    Write-Host "Toolcache Python has no Tcl/Tk. Installing the official Python $Version build."
    $Installer = Join-Path $env:TEMP "python-$Version-amd64.exe"
    $InstallerUrl = "https://www.python.org/ftp/python/$Version/python-$Version-amd64.exe"
    Invoke-WebRequest -Uri $InstallerUrl -OutFile $Installer
    $Arguments = @(
        "/quiet", "InstallAllUsers=0", "TargetDir=$PythonDest",
        "Include_pip=1", "Include_tcltk=1", "Include_test=0", "Include_doc=0",
        "PrependPath=0", "Shortcuts=0", "Include_launcher=0", "AssociateFiles=0"
    )
    $Process = Start-Process -FilePath $Installer -ArgumentList $Arguments -Wait -PassThru
    if ($Process.ExitCode -ne 0) { throw "Official Python installer failed with exit code $($Process.ExitCode)" }
}

$PythonExe = Join-Path $PythonDest "python.exe"
if (-not (Test-Path -LiteralPath $PythonExe)) { throw "python.exe is missing from $PythonDest" }
if (-not (Test-Path -LiteralPath (Join-Path $PythonDest "tcl"))) { throw "Portable Python is missing tcl. Tk cannot start." }
if (-not (Test-Path -LiteralPath (Join-Path $PythonDest "DLLs\_tkinter.pyd"))) { throw "Portable Python is missing _tkinter.pyd." }

foreach ($Dll in @("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll")) {
    $Target = Join-Path $PythonDest $Dll
    if (-not (Test-Path -LiteralPath $Target)) {
        $Source = Join-Path $env:SystemRoot "System32\$Dll"
        if (Test-Path -LiteralPath $Source) {
            Copy-Item -LiteralPath $Source -Destination $Target
        }
    }
}

$RequirementsName = if ($Variant -eq "gpu") { "requirements-windows-gpu.lock.txt" } else { "requirements-windows.lock.txt" }
Write-Host "Installing pinned $Variant packages from $RequirementsName"
& $PythonExe -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
& $PythonExe -m pip install -r (Join-Path $Root $RequirementsName)
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
if ($Variant -eq "gpu") {
    & $PythonExe -c "import torch; assert torch.version.cuda, 'expected the CUDA wheel'; print(torch.__version__, torch.version.cuda)"
    if ($LASTEXITCODE -ne 0) { throw "Torch is not the CUDA build." }
} else {
    & $PythonExe -c "import torch; assert torch.version.cuda is None, torch.version.cuda; print(torch.__version__)"
    if ($LASTEXITCODE -ne 0) { throw "Torch is not the CPU build." }
}

$DllName = Get-ChildItem -Path $PythonDest -Filter "python3*.dll" |
    Where-Object { $_.Name -match '^python3\d+\.dll$' } |
    Select-Object -First 1
if (-not $DllName) { throw "Could not find python3xx.dll next to python.exe." }
$Pth = Join-Path $PythonDest ($DllName.BaseName + "._pth")
@(
    ($DllName.BaseName + ".zip"),
    ".",
    "..",
    "DLLs",
    "Lib",
    "Lib\site-packages",
    "import site"
) | Set-Content -LiteralPath $Pth -Encoding ascii
& $PythonExe -c "import socket, tkinter, torch; print('runtime-ok', torch.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Portable Python cannot import socket, Tk, or torch after python._pth was written." }

Copy-Item -LiteralPath (Join-Path $PSScriptRoot "sitecustomize.py") -Destination (Join-Path $PythonDest "Lib\site-packages\sitecustomize.py") -Force

# setuptools entry-point executables embed the build machine's Python path.
Get-ChildItem -Path (Join-Path $PythonDest "Scripts") -Filter "*.exe" -ErrorAction SilentlyContinue |
    Remove-Item -Force

$Pyvenv = Join-Path $PythonDest "pyvenv.cfg"
if (Test-Path -LiteralPath $Pyvenv) { Remove-Item -LiteralPath $Pyvenv -Force }
$Hits = @()
if (Test-Path -LiteralPath (Join-Path $PythonDest "Lib\site-packages")) {
    $Hits = @(Select-String -Path (Join-Path $PythonDest "Lib\site-packages\*.pth") -Pattern ([regex]::Escape($Prefix)) -SimpleMatch -ErrorAction SilentlyContinue)
}
if ($Hits.Count -gt 0) {
    throw "A site .pth file still points at the build machine: $($Hits[0].Path)"
}

Write-Host "Copying application files"
Get-ChildItem -LiteralPath $Root -File | Where-Object {
    $_.Extension -in @(".py", ".bat", ".vbs", ".md", ".txt") -and $_.Name -ne "requirements-mac.lock.txt"
} | Copy-Item -Destination $Output
Copy-Item -LiteralPath (Join-Path $Root "assets") -Destination (Join-Path $Output "assets") -Recurse
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "README.html") -Destination (Join-Path $Output "README.html") -Force
if (-not (Test-Path -LiteralPath (Join-Path $Output "README.html"))) {
    throw "README.html was not copied next to the launcher."
}
Set-Content -LiteralPath (Join-Path $Output "portable-mode.txt") -Encoding ascii -Value @"
portable
Settings and logs are stored in user-data next to this file.
"@

if ($Variant -eq "gpu") {
    Write-Host "Checking CUDA architectures in the packaged Torch"
    & $PythonExe -c "import device_policy, torch; archs=list(torch.cuda.get_arch_list()); missing=[name for name in device_policy.REQUIRED_CUDA_ARCHS if name not in archs]; assert str(torch.version.cuda or '').startswith('13.'), torch.version.cuda; assert not missing, (missing, archs, torch.__version__); print('cuda-arch-ok', torch.__version__, torch.version.cuda, ' '.join(archs))"
    if ($LASTEXITCODE -ne 0) { throw "Packaged CUDA Torch does not include sm_120 and the other required architectures." }
}

& (Join-Path $PSScriptRoot "fetch_ffmpeg.ps1") -Destination (Join-Path $Output "bin") -Force

Write-Host "Downloading the Whisper small checkpoint"
$ModelDir = Join-Path $Output "models"
New-Item -ItemType Directory -Force -Path $ModelDir | Out-Null
$ModelScript = @"
import hashlib, pathlib, socket, urllib.request, whisper
socket.setdefaulttimeout(120)
url = whisper._MODELS['small']
expected = url.rstrip('/').split('/')[-2]
dest = pathlib.Path(r'$ModelDir') / 'small.pt'
print('downloading', url)
urllib.request.urlretrieve(url, dest)
digest = hashlib.sha256()
with dest.open('rb') as handle:
    for block in iter(lambda: handle.read(1024 * 1024), b''):
        digest.update(block)
actual = digest.hexdigest()
if actual != expected:
    raise SystemExit('model hash mismatch: %s != %s' % (actual, expected))
print('model-ok', actual)
"@
& $PythonExe -c $ModelScript
if ($LASTEXITCODE -ne 0) { throw "Whisper model download failed" }

$TorchVersion = (& $PythonExe -c "import torch; print(torch.__version__)").Trim()
$Git = "unknown"
try { $Git = (& git -C $Root rev-parse --short HEAD).Trim() } catch {}
@(
    "YMB P-Cut portable Windows build",
    "git=$Git",
    "python=$Version",
    "variant=$Variant",
    "torch=$TorchVersion",
    "ffmpeg=2026-12-14-git-60a52807d7-essentials",
    "built=$([DateTimeOffset]::Now.ToString('o'))"
) | Set-Content -LiteralPath (Join-Path $Output "VERSION.txt") -Encoding utf8

$ZipLeaf = if ($Variant -eq "gpu") { "YMB-P-Cut-Portable-windows-x64-gpu.zip" } else { "YMB-P-Cut-Portable-windows-x64.zip" }
$Zip = Join-Path (Split-Path -Parent $Output) $ZipLeaf
if (Test-Path -LiteralPath $Zip) { Remove-Item -LiteralPath $Zip -Force }
# The Windows runner's tar.exe does not support zip output or --force-local.
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $Output,
    $Zip,
    [System.IO.Compression.CompressionLevel]::Fastest,
    $true)
if (-not (Test-Path -LiteralPath $Zip)) { throw "Failed to zip the portable folder." }
$zipSize = (Get-Item -LiteralPath $Zip).Length
Write-Host "Portable folder: $Output"
Write-Host ("Portable zip: {0} ({1:N0} bytes)" -f $Zip, $zipSize)
