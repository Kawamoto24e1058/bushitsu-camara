"""
部室監視システム — システムトレイアプリ
=========================================
ダブルクリックで起動。タスクバーのトレイに常駐する。
ターミナルウィンドウは一切表示されない。

使い方:
  起動.bat をダブルクリック（または pythonw tray_app.py）

トレイアイコンの色:
  🟢 緑  = サーバー稼働中
  🔴 赤  = サーバー停止中 / エラー
  🟡 黄  = 起動中...
"""

import os
import sys
import time
import subprocess
import threading
import webbrowser
from pathlib import Path

# ── pystray / PIL の有無を確認 ──
try:
    import pystray
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    # インストールされていなければここで案内して終了
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "ライブラリ不足",
        "pystray と Pillow が必要です。\n"
        "以下のコマンドを実行してください:\n\n"
        "pip install pystray Pillow",
    )
    sys.exit(1)

# ── パス設定 ──
BACKEND_DIR  = Path(__file__).parent
VENV_PYTHON  = BACKEND_DIR / ".venv" / "Scripts" / "pythonw.exe"  # Windows venv
if not VENV_PYTHON.exists():
    VENV_PYTHON = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
if not VENV_PYTHON.exists():
    VENV_PYTHON = Path(sys.executable)   # フォールバック

SERVER_SCRIPT = BACKEND_DIR / "register_api.py"
SERVER_URL    = "http://localhost:8000"
HEALTH_URL    = f"{SERVER_URL}/health"

# ── グローバル状態 ──
_server_proc: subprocess.Popen | None = None
_tray_icon:   pystray.Icon | None     = None


# ──────────────────────────────────────────────
# アイコン生成（PIL で描画）
# ──────────────────────────────────────────────
def _make_icon(status: str) -> Image.Image:
    """
    status: "running" | "starting" | "stopped"
    """
    size  = 64
    img   = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw  = ImageDraw.Draw(img)

    bg = {"running": "#22c55e", "starting": "#eab308", "stopped": "#ef4444"}[status]

    # 外円
    draw.ellipse([2, 2, size - 2, size - 2], fill=bg)

    # 小さいカメラアイコン（〇）
    cx, cy = size // 2, size // 2
    r = 10
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill="white")
    draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=bg)

    return img


# ──────────────────────────────────────────────
# サーバー管理
# ──────────────────────────────────────────────
def _is_server_alive() -> bool:
    try:
        import urllib.request
        with urllib.request.urlopen(HEALTH_URL, timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def _start_server():
    global _server_proc
    if _server_proc is not None and _server_proc.poll() is None:
        return  # 既に起動中

    _server_proc = subprocess.Popen(
        [str(VENV_PYTHON), str(SERVER_SCRIPT)],
        cwd            = str(BACKEND_DIR),
        stdout         = subprocess.DEVNULL,
        stderr         = subprocess.DEVNULL,
        creationflags  = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
    )


def _stop_server():
    global _server_proc
    if _server_proc is None:
        return
    try:
        _server_proc.terminate()
        _server_proc.wait(timeout=5)
    except Exception:
        try: _server_proc.kill()
        except Exception: pass
    _server_proc = None


# ──────────────────────────────────────────────
# トレイ状態の自動更新
# ──────────────────────────────────────────────
def _monitor_loop():
    """バックグラウンドスレッド: 3秒ごとにサーバー状態を確認してアイコンを更新。"""
    while True:
        if _tray_icon is None:
            time.sleep(1)
            continue

        if _server_proc is None or _server_proc.poll() is not None:
            status = "stopped"
        elif _is_server_alive():
            status = "running"
        else:
            status = "starting"

        _tray_icon.icon  = _make_icon(status)
        _tray_icon.title = {
            "running":  "部室監視システム — 稼働中",
            "starting": "部室監視システム — 起動中...",
            "stopped":  "部室監視システム — 停止中",
        }[status]

        time.sleep(3)


# ──────────────────────────────────────────────
# メニューアクション
# ──────────────────────────────────────────────
def _open_browser(icon=None, item=None):
    webbrowser.open(SERVER_URL)


def _open_camera(icon=None, item=None):
    webbrowser.open(f"{SERVER_URL}/camera")


def _restart_server(icon=None, item=None):
    _stop_server()
    time.sleep(1)
    _start_server()


def _quit_app(icon, item):
    _stop_server()
    icon.stop()


# ──────────────────────────────────────────────
# メイン
# ──────────────────────────────────────────────
def main():
    global _tray_icon

    # サーバー起動
    _start_server()

    # 監視スレッド
    threading.Thread(target=_monitor_loop, daemon=True).start()

    # ブラウザを少し待ってから自動オープン
    def _delayed_open():
        for _ in range(20):   # 最大 10 秒待つ
            if _is_server_alive():
                _open_browser()
                return
            time.sleep(0.5)

    threading.Thread(target=_delayed_open, daemon=True).start()

    # トレイアイコン作成
    menu = pystray.Menu(
        pystray.MenuItem("🌐  ダッシュボードを開く",    _open_browser, default=True),
        pystray.MenuItem("📷  カメラ映像を開く",        _open_camera),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("🔄  サーバーを再起動",        _restart_server),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("✖   終了",                   _quit_app),
    )

    _tray_icon = pystray.Icon(
        name  = "部室監視システム",
        icon  = _make_icon("starting"),
        title = "部室監視システム — 起動中...",
        menu  = menu,
    )

    _tray_icon.run()   # ここでブロック（トレイに常駐）


if __name__ == "__main__":
    main()
