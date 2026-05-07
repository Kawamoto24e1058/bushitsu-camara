#!/bin/bash
# ============================================
# 部室監視システム — Mac 用ランチャー
# このファイルをダブルクリックで起動
# ============================================
cd "$(dirname "$0")"

echo "========================================"
echo "  部室監視システム 起動中..."
echo "========================================"

# フロントエンドをビルド（変更があれば）
echo "[1/2] フロントエンドをビルド中..."
cd frontend
npm install --silent
npm run build
cd ..

# Python 仮想環境を起動してサーバー開始
echo "[2/2] サーバーを起動中..."
cd backend
source .venv/bin/activate

# ブラウザを自動で開く（2秒後）
sleep 2 && open http://localhost:8000 &

echo ""
echo "  → http://localhost:8000 でアクセスできます"
echo "  → 終了するには Ctrl+C を押してください"
echo ""

python register_api.py
