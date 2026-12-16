@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set "OUT=YMB-P-Cut-Portable-windows-x64-gpu.zip"
set "LIST="
for /f "delims=" %%F in ('dir /b /a-d /on "%OUT%.*"') do (
  if not defined LIST (
    set "LIST=%%F"
  ) else (
    set "LIST=!LIST!+%%F"
  )
)
if not defined LIST (
  echo No split parts found for %OUT%
  exit /b 1
)
if exist "%OUT%" del /f /q "%OUT%"
echo Joining !LIST!
copy /b !LIST! "%OUT%" /b
if errorlevel 1 (
  echo copy /b failed
  exit /b 1
)
echo Joined %OUT%
echo The SHA256 must match the line for %OUT% in SHA256SUMS.txt
exit /b 0
