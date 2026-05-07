@echo off
chcp 65001 > nul
echo ========================================
echo   部室監視システム — 初回セットアップ
echo ========================================
echo.

cd /d "%~dp0\backend"

:: venv 作成（なければ）
if not exist ".venv" (
    echo [1/4] 仮想環境を作成中...
    python -m venv .venv
)

:: 依存ライブラリのインストール
echo [2/4] Python パッケージをインストール中...
.venv\Scripts\pip install --quiet --upgrade pip
.venv\Scripts\pip install --quiet -r requirements.txt
.venv\Scripts\pip install --quiet pystray Pillow

:: フロントエンドのビルド
echo [3/4] フロントエンドをビルド中...
cd ..\frontend
call npm install --silent
call npm run build
cd ..\backend

echo [4/4] セットアップ完了！
echo.
echo  「起動.bat」をダブルクリックすると起動します。
echo  タスクバーのトレイアイコンから操作できます。
echo.
pause
