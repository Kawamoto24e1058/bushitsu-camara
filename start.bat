@echo off
chcp 65001 > nul
echo ========================================
echo   起動中...
echo ========================================

cd /d "%~dp0"

echo [1/2] フロントエンドをビルド中...
cd frontend
call npm install --silent
call npm run build
cd ..

echo [2/2] サーバーを起動中...
cd backend
start "" "http://localhost:8000"
echo.
echo   http://localhost:8000 でアクセスできます
echo.
call .venv\Scripts\activate.bat
python register_api.py
pause
