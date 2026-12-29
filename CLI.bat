@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "BASE=%~dp0"
if exist "%BASE%CLI.exe" (
    "%BASE%CLI.exe" %*
) else (
    python "%BASE%cli_entry.py" %*
)
set "CODE=%ERRORLEVEL%"
endlocal & exit /b %CODE%
