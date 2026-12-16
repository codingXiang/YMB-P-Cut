@echo off
REM Shared environment for the portable folder. %%~dp0 is this file's directory.
set "YMB_PCUT_PORTABLE=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "KMP_DUPLICATE_LIB_OK=TRUE"
set "NUMBA_CACHE_DIR=%~dp0user-data\cache\numba"
set "PATH=%~dp0python;%~dp0bin;%SystemRoot%\System32;%SystemRoot%"
if exist "%~dp0python\tcl\tcl8.6" set "TCL_LIBRARY=%~dp0python\tcl\tcl8.6"
if exist "%~dp0python\tcl\tk8.6" set "TK_LIBRARY=%~dp0python\tcl\tk8.6"
