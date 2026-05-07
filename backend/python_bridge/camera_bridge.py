"""
カメラブリッジ（Python）
OpenCV のカメラアクセスを Mojo から呼び出せる形にラップする。
映像のウィンドウ表示・描画は一切行わない。
"""

import cv2
import numpy as np
from typing import Optional


def open_camera(camera_index: int = 0) -> cv2.VideoCapture:
    """
    カメラを開いて VideoCapture オブジェクトを返す。
    フレームレートと解像度を最適値に設定する。
    """
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"カメラ {camera_index} を開けませんでした")

    # 解像度: 1280x720（顔認識に十分でCPU負荷を抑える）
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS,          15)   # バックグラウンド動作なので15fps

    return cap


def read_frame(cap: cv2.VideoCapture) -> Optional[np.ndarray]:
    """
    VideoCapture から1フレームを取得して numpy array で返す。
    取得失敗時は None を返す。
    画面には何も表示・描画しない。
    """
    ret, frame = cap.read()
    if not ret or frame is None:
        return None
    return frame


def release_camera(cap: cv2.VideoCapture) -> None:
    """カメラリソースを解放する"""
    cap.release()


def capture_registration_frames(
    camera_index: int = 0,
    num_frames:   int = 5,
    interval_sec: float = 0.5,
) -> list[np.ndarray]:
    """
    登録用に複数フレームをキャプチャして返す（バックグラウンド動作）。
    SvelteKit 登録画面からのリクエスト処理には使わず、
    CLI やサーバーサイド登録スクリプト用途。
    """
    import time
    cap = open_camera(camera_index)
    frames = []
    try:
        for _ in range(num_frames):
            frame = read_frame(cap)
            if frame is not None:
                frames.append(frame)
            time.sleep(interval_sec)
    finally:
        release_camera(cap)
    return frames
