"""
顔認識エンジン実装（Python / DeepFace + GPU対応版）
dlib 不要。Windows（WSL2）・Mac・Linux + NVIDIA GPU で動作。
"""

import io
import os
import logging
import numpy as np
from PIL import Image
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# TensorFlow GPU 初期化（モジュールロード時に1回）
# ─────────────────────────────────────────────

def _init_gpu() -> str:
    """
    TensorFlow の GPU を設定して、使用デバイス名を返す。
    GPU が利用可能なら '/GPU:0'、なければ '/CPU:0'。
    """
    try:
        import tensorflow as tf

        gpus = tf.config.list_physical_devices("GPU")
        if gpus:
            # GPUメモリを必要な分だけ確保（OOM防止）
            for gpu in gpus:
                tf.config.experimental.set_memory_growth(gpu, True)

            gpu_names = [g.name for g in gpus]
            logger.info(f"[face_engine] GPU 検出: {gpu_names}")
            print(f"[face_engine] ✅ GPU モード: {gpu_names[0]}")
            return "/GPU:0"
        else:
            logger.warning("[face_engine] GPU が見つかりません。CPU モードで動作します。")
            print("[face_engine] ⚠️  CPU モード（GPU なし）")
            return "/CPU:0"

    except ImportError:
        print("[face_engine] ⚠️  TensorFlow 未インストール → CPU モード")
        return "/CPU:0"
    except Exception as e:
        print(f"[face_engine] GPU 初期化エラー: {e} → CPU モードで続行")
        return "/CPU:0"


# モジュール読み込み時に1回だけ実行
ACTIVE_DEVICE: str = _init_gpu()

# DeepFace の設定
MODEL_NAME    = "Facenet512"   # 512次元・精度と速度のバランスが最良
DETECTOR      = "opencv"       # 軽量高速。より高精度なら "retinaface"


# ─────────────────────────────────────────────
# カメラフレームからの検出・特徴量抽出
# ─────────────────────────────────────────────

def detect_faces(frame: np.ndarray) -> list:
    """
    BGR フレームから顔の位置座標リストを返す。
    戻り値: [(top, right, bottom, left), ...]
    画面描画は行わない。GPU が利用可能なら自動的に GPU で処理する。
    """
    try:
        from deepface import DeepFace
        results = DeepFace.extract_faces(
            img_path          = frame,
            detector_backend  = DETECTOR,
            enforce_detection = False,
            align             = True,
        )
        locations = []
        for r in results:
            if r.get("confidence", 0) < 0.5:
                continue
            fa = r["facial_area"]
            x, y, w, h = fa["x"], fa["y"], fa["w"], fa["h"]
            locations.append((y, x + w, y + h, x))   # (top, right, bottom, left)
        return locations
    except Exception as e:
        logger.debug(f"detect_faces エラー: {e}")
        return []


def extract_embeddings(
    frame:          np.ndarray,
    face_locations: list,
) -> list[list[float]]:
    """
    フレームから全顔の 512 次元特徴量ベクトルリストを返す。
    GPU が利用可能な場合、TF が自動的に GPU を使う。
    """
    try:
        from deepface import DeepFace
        results = DeepFace.represent(
            img_path          = frame,
            model_name        = MODEL_NAME,
            detector_backend  = DETECTOR,
            enforce_detection = False,
            align             = True,
        )
        return [r["embedding"] for r in results]
    except Exception as e:
        logger.debug(f"extract_embeddings エラー: {e}")
        return []


# ─────────────────────────────────────────────
# 登録 API 用：画像バイトからの抽出
# ─────────────────────────────────────────────

def extract_single_embedding(image_bytes: bytes) -> Optional[list[float]]:
    """
    JPEG/PNG バイト列から単一の顔特徴量ベクトルを抽出する。
    顔が見つからない場合は None を返す。
    """
    try:
        from deepface import DeepFace
        img   = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        frame = np.array(img)

        results = DeepFace.represent(
            img_path          = frame,
            model_name        = MODEL_NAME,
            detector_backend  = DETECTOR,
            enforce_detection = True,
            align             = True,
        )
        if not results:
            return None
        return results[0]["embedding"]
    except Exception:
        return None


def average_embeddings(embeddings: list[list[float]]) -> list[float]:
    """複数フレームの特徴量を平均化して精度を上げる。"""
    arr = np.array(embeddings)
    return np.mean(arr, axis=0).tolist()


def get_active_device() -> str:
    """現在推論に使用しているデバイスを返す（ログ・ヘルスチェック用）"""
    return ACTIVE_DEVICE
