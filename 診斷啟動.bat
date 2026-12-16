@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0portable_env.bat"
if not exist "%~dp0python\python.exe" (
  echo 找不到隨附的 Python：%~dp0python\python.exe
  echo 請使用完整解壓縮後的免安裝資料夾，不要只複製這個 bat。
  pause
  exit /b 1
)
echo YMB P-Cut 診斷啟動
echo Python: %~dp0python\python.exe
"%~dp0python\python.exe" "%~dp0preflight_tk.py"
if errorlevel 1 (
  echo.
  echo 啟動前檢查失敗。若視窗提到缺少 DLL，請把上面的文字交給維護人員。
  echo 紀錄：%~dp0user-data\logs\preflight.txt
  pause
  exit /b 1
)
"%~dp0python\python.exe" "%~dp0windows_launcher.py"
echo.
echo 程式結束，代碼 %ERRORLEVEL%。若視窗沒有出現，請把 user-data\logs\startup.log 交給維護人員。
pause
exit /b %ERRORLEVEL%
