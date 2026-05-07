#!/bin/bash
# ════════════════════════════════════════════════
# WSL2 + CUDA + Python 環境セットアップスクリプト
# Ubuntu 22.04 上で実行すること
# ════════════════════════════════════════════════
set -e

echo "================================================"
echo " WSL2 CUDA 環境セットアップ"
echo "================================================"

# ─── 1. システム更新 ───
echo -e "\n[1/6] システムパッケージを更新中..."
sudo apt update && sudo apt upgrade -y

# ─── 2. 必要ツールのインストール ───
echo -e "\n[2/6] 依存パッケージをインストール中..."
sudo apt install -y \
    python3.11 python3.11-venv python3.11-dev \
    build-essential cmake git curl wget \
    libgl1-mesa-glx libglib2.0-0   # OpenCV の依存

# ─── 3. CUDA Toolkit 12.3 のインストール ───
echo -e "\n[3/6] CUDA Toolkit 12.3 をインストール中..."
# CUDA Toolkit（nvidia-smi は Windows ドライバが提供するので不要）
wget -q https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2204/x86_64/cuda-keyring_1.1-1_all.deb
sudo dpkg -i cuda-keyring_1.1-1_all.deb
sudo apt update
sudo apt install -y cuda-toolkit-12-3
rm cuda-keyring_1.1-1_all.deb

# 環境変数をシェル設定に追加
if ! grep -q "cuda" ~/.bashrc; then
    echo '' >> ~/.bashrc
    echo '# CUDA' >> ~/.bashrc
    echo 'export PATH=/usr/local/cuda/bin:$PATH' >> ~/.bashrc
    echo 'export LD_LIBRARY_PATH=/usr/local/cuda/lib64:$LD_LIBRARY_PATH' >> ~/.bashrc
fi
export PATH=/usr/local/cuda/bin:$PATH
export LD_LIBRARY_PATH=/usr/local/cuda/lib64:$LD_LIBRARY_PATH

echo "  CUDA バージョン確認:"
nvcc --version | grep release || echo "  ※ nvcc は次回シェル起動から利用可能"

# ─── 4. Python 仮想環境の作成 ───
echo -e "\n[4/6] Python 仮想環境をセットアップ中..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$SCRIPT_DIR/backend"

python3.11 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip

# ─── 5. GPU 版パッケージのインストール ───
echo -e "\n[5/6] GPU 版パッケージをインストール中（時間がかかります）..."
pip install -r requirements-gpu.txt

# ─── 6. GPU 動作確認 ───
echo -e "\n[6/6] GPU 動作確認..."
python gpu_check.py

echo -e "\n================================================"
echo " セットアップ完了！"
echo "================================================"
echo ""
echo "起動方法:"
echo "  cd $(dirname $SCRIPT_DIR)"
echo "  bash start_wsl.sh"
