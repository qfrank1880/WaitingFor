@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
    exit /b
)
if defined VIRTUAL_ENV if exist "%VIRTUAL_ENV%\Scripts\pythonw.exe" (
    start "" "%VIRTUAL_ENV%\Scripts\pythonw.exe" "%~dp0main.py"
    exit /b
)
echo 请先按 README.md 的步骤准备 Python 环境。
pause
exit /b 1
