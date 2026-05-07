"""
部室監視システム 統合起動スクリプト
APIサーバー と 監視デーモン を1コマンドで起動する。

使い方:
  python run_all.py            # 通常起動
  python run_all.py --gpu-check # GPU確認後に起動
"""

import sys
import os
import subprocess
import signal
import time
import argparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON   = sys.executable   # 現在の venv の python を使う


def run_gpu_check():
    print("=" * 50)
    print(" GPU 確認中...")
    print("=" * 50)
    result = subprocess.run(
        [PYTHON, os.path.join(BASE_DIR, "gpu_check.py")]
    )
    if result.returncode != 0:
        ans = input("\nGPU が検出されませんでした。CPU モードで続行しますか？ [y/N]: ")
        if ans.strip().lower() != "y":
            sys.exit(1)
    print()


def main():
    parser = argparse.ArgumentParser(description="部室監視システム 統合起動")
    parser.add_argument("--gpu-check", action="store_true", help="起動前にGPU確認を行う")
    args = parser.parse_args()

    if args.gpu_check:
        run_gpu_check()

    print("=" * 50)
    print(" 部室監視システム 起動")
    print("=" * 50)

    processes = []

    # ── 1. 登録 API サーバー を起動 ──
    api_proc = subprocess.Popen(
        [PYTHON, os.path.join(BASE_DIR, "api", "server.py")],
        cwd = BASE_DIR,
    )
    processes.append(("APIサーバー", api_proc))
    print(f"[起動] APIサーバー  (PID: {api_proc.pid})  → http://localhost:8000")
    time.sleep(2)   # API が立ち上がるまで少し待つ

    # ── 2. 監視デーモン を起動 ──
    daemon_proc = subprocess.Popen(
        [PYTHON, os.path.join(BASE_DIR, "daemon.py")],
        cwd = BASE_DIR,
    )
    processes.append(("監視デーモン", daemon_proc))
    print(f"[起動] 監視デーモン (PID: {daemon_proc.pid})")

    print("\nすべてのプロセスが起動しました。Ctrl+C で終了します。\n")

    # ── シグナルハンドラ（Ctrl+C で全プロセスをまとめて停止）──
    def shutdown(sig, frame):
        print("\n[停止] シャットダウン中...")
        for name, proc in processes:
            proc.terminate()
            print(f"  {name} を停止しました")
        sys.exit(0)

    signal.signal(signal.SIGINT,  shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # プロセスが落ちていないか監視
    while True:
        for name, proc in processes:
            ret = proc.poll()
            if ret is not None:
                print(f"\n[警告] {name} が終了しました (exit code: {ret})")
                print("  3秒後に再起動します...")
                time.sleep(3)
                # 再起動
                if name == "APIサーバー":
                    new_proc = subprocess.Popen(
                        [PYTHON, os.path.join(BASE_DIR, "api", "server.py")],
                        cwd=BASE_DIR,
                    )
                else:
                    new_proc = subprocess.Popen(
                        [PYTHON, os.path.join(BASE_DIR, "daemon.py")],
                        cwd=BASE_DIR,
                    )
                processes = [(n, p if n != name else new_proc) for n, p in processes]
                print(f"  {name} を再起動しました (PID: {new_proc.pid})")
        time.sleep(5)


if __name__ == "__main__":
    main()
