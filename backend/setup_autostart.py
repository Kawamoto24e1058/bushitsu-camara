"""
Windows スタートアップへの自動起動登録 / 解除
=============================================
このスクリプトを実行すると、PC 起動時に自動でトレイアプリが起動するようになる。

実行方法:
  python setup_autostart.py          # 登録
  python setup_autostart.py --remove # 解除
"""

import sys
import os
from pathlib import Path

STARTUP_KEY  = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
APP_NAME     = "部室監視システム"


def _get_launch_command() -> str:
    backend_dir = Path(__file__).parent
    root_dir    = backend_dir.parent
    pythonw     = backend_dir / ".venv" / "Scripts" / "pythonw.exe"

    if not pythonw.exists():
        pythonw = Path(sys.executable).parent / "pythonw.exe"
    if not pythonw.exists():
        pythonw = sys.executable

    tray_script = backend_dir / "tray_app.py"
    return f'"{pythonw}" "{tray_script}"'


def register():
    try:
        import winreg
        cmd = _get_launch_command()
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
        winreg.CloseKey(key)
        print(f"✅ スタートアップに登録しました。")
        print(f"   コマンド: {cmd}")
    except Exception as e:
        print(f"❌ 登録に失敗しました: {e}")


def unregister():
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, APP_NAME)
        winreg.CloseKey(key)
        print("✅ スタートアップから解除しました。")
    except FileNotFoundError:
        print("（登録されていませんでした）")
    except Exception as e:
        print(f"❌ 解除に失敗しました: {e}")


if __name__ == "__main__":
    if "--remove" in sys.argv:
        unregister()
    else:
        register()
    input("\nEnter キーで閉じます...")
