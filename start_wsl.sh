#!/bin/bash
# WSL2 / Linux / Mac 向け起動スクリプト

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "================================================"
echo " 部室監視システム 起動"
echo "================================================"

# 仮想環境の有効化
if [ -f "backend/.venv/bin/activate" ]; then
    source backend/.venv/bin/activate
    echo "[venv] 仮想環境を有効化しました"
else
    echo "[警告] .venv が見つかりません"
    echo "  cd backend && python3 -m venv .venv && pip install -r requirements-gpu.txt"
    exit 1
fi

# GPU チェック付きで起動
python backend/run_all.py --gpu-check
