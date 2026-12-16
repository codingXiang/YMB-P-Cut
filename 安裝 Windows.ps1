$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false
Set-Location -LiteralPath $PSScriptRoot

function Find-Python311 {
    try {
        $value = & py.exe -3.11 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath $value)) { return $value }
    } catch {}
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:ProgramFiles\Python311\python.exe"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

$python = Find-Python311
if (-not $python) {
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        throw "找不到 Python 3.11，也找不到 winget。請改用免安裝版，或先安裝 Python 3.11（含 Tcl/Tk）。"
    }
    Write-Host "正在安裝 Python 3.11（含 Tk 視窗元件）..."
    & winget.exe install --exact --id Python.Python.3.11 --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "Python 3.11 安裝失敗。" }
    $python = Find-Python311
    if (-not $python) { throw "Python 已安裝但尚未找到。請重新開機後再執行安裝。" }
}

Write-Host "正在把 FFmpeg 放到程式目錄的 bin，不依賴系統 PATH..."
& (Join-Path $PSScriptRoot "packaging\fetch_ffmpeg.ps1") -Destination (Join-Path $PSScriptRoot "bin")

Write-Host "正在建立本程式專用的 Python 環境；不會動到專案資料..."
& $python -m venv --clear .venv
if ($LASTEXITCODE -ne 0) { throw "無法建立 .venv。" }
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r requirements-windows.lock.txt
if ($LASTEXITCODE -ne 0) { throw "Python 套件安裝失敗。" }

New-Item -ItemType Directory -Force -Path models | Out-Null
Write-Host "正在下載本機 small 轉錄模型。下載模型不會上傳公司影片..."
& $venvPython -c "import whisper; whisper._download(whisper._MODELS['small'], 'models', False)"
if ($LASTEXITCODE -ne 0) { throw "small 轉錄模型下載失敗。" }

& $venvPython doctor.py
if ($LASTEXITCODE -ne 0) {
    throw "環境檢查未通過。請保留上方訊息；FFmpeg 應已在程式目錄的 bin，不需要另外安裝到系統。"
}

$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "YMB P-Cut.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $PSScriptRoot ".venv\Scripts\pythonw.exe"
$shortcut.Arguments = '"' + (Join-Path $PSScriptRoot "windows_launcher.py") + '"'
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.IconLocation = Join-Path $PSScriptRoot ".venv\Scripts\pythonw.exe"
$shortcut.Description = "YMB P-Cut 公司短影音工廠"
$shortcut.Save()
Write-Host "已建立桌面捷徑：YMB P-Cut"

