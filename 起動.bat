@echo off
chcp 65001 > nul

:: すでに起動中なら無視
tasklist /fi "imagename eq pythonw.exe" 2>nul | find /i "pythonw.exe" > nul
if not errorlevel 1 (
    echo すでに起動中です。ブラウザで http://localhost:8000 を開いてください。
    start "" "http://localhost:8000"
    timeout /t 2 > nul
    exit /b
)

cd /d "%~dp0"

:: venv の pythonw で起動（コンソールウィンドウなし）
if exist "backend\.venv\Scripts\pythonw.exe" (
    start "" "backend\.venv\Scripts\pythonw.exe" "backend\tray_app.py"
) else (
    :: venv がなければ通常の python で起動
    start "" pythonw "backend\tray_app.py"
)
