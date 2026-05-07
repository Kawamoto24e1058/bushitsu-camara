"""
部室監視デーモン — 複数人対応 + ドアゾーン退室判定
====================================================
[アーキテクチャ]
  1. _capture_loop     : カメラから 30fps でフレーム取得（専用スレッド）
  2. _stream_writer_loop: JPEG アトミック書き出し 15fps（専用スレッド）
  3. main loop         : 顔検出 → PersonTracker 更新 → 入退室イベント

[入退室判定]
  ドアゾーン設定あり:
    入室 = 室内ゾーンで顔を ENTRY_COUNT_NEEDED 回検知 → 入室確定
    退室 = 在室中に顔がドアゾーンへ → DOOR_EXIT_CONFIRM_SEC 秒以内に消える
    通り過ぎ = ドアゾーンのみ検知で室内に入らなければ無視

  ドアゾーン設定なし:
    入室 = どこでも顔を ENTRY_COUNT_NEEDED 回検知 → 入室確定
    退室 = 顔が ABSENCE_THRESHOLD_SEC 秒不在

[複数人]
  PersonTracker を人物ごとに生成（member_id をキーとする dict）
  不明人物は "_unknown" キーで 1 スロット管理
"""

import os
import sys
import time
import logging
import signal
import json
import uuid
import threading
from queue import Queue, Empty
from datetime import datetime
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

import firebase_client
import discord_notifier

# ──────────────────────────────────────────────
# ログ設定
# ──────────────────────────────────────────────
logging.basicConfig(
    level  = logging.INFO,
    format = "%(asctime)s [%(levelname)s] %(message)s",
    datefmt= "%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("daemon.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# 設定値
# ──────────────────────────────────────────────
CAMERA_INDEX              = int(os.getenv("CAMERA_INDEX",              "0"))

# ── 入室判定（カウントベース）──────────────────
# 顔を ENTRY_COUNT_NEEDED 回検知したら入室確定。
# タイマー方式と違い、検出が1〜2回空振りしても積み上がるため安定。
ENTRY_COUNT_NEEDED        = int(os.getenv("ENTRY_COUNT_NEEDED",        "4"))   # 入室確定に必要な検知回数
ENTRY_WINDOW_SEC          = int(os.getenv("ENTRY_WINDOW_SEC",          "30"))  # このウィンドウ内で N 回検知すれば入室
ABANDON_SEC               = int(os.getenv("ABANDON_SEC",               "25"))  # 入室確定前にこの秒数見えなければ廃棄

# ── 退室判定 ──────────────────────────────────
ABSENCE_THRESHOLD_SEC     = int(os.getenv("ABSENCE_THRESHOLD_SEC",     "60"))  # ゾーンなし退室確定秒数（1分）
DOOR_EXIT_CONFIRM_SEC     = int(os.getenv("DOOR_EXIT_CONFIRM_SEC",     "10"))  # ドアゾーン消失後の退室確定秒数

# ── 顔検出頻度 ────────────────────────────────
FACE_CHECK_INTERVAL       = float(os.getenv("FACE_CHECK_INTERVAL",     "1.0")) # 動体あり時の顔検出間隔（秒）
FACE_CHECK_INTERVAL_STILL = float(os.getenv("FACE_CHECK_INTERVAL_STILL","4.0"))# 静止時の顔検出間隔（秒）
MOTION_MIN_AREA           = int(os.getenv("MOTION_MIN_AREA",           "3000"))# 動体最小面積

CURRENT_FRAME_PATH    = Path(__file__).parent / "current_frame.jpg"
UNKNOWN_FACES_DIR     = Path(__file__).parent / "unknown_faces"
ZONE_CONFIG_PATH      = Path(__file__).parent / "zone_config.json"
RUNTIME_PRESENCE_PATH = Path(__file__).parent / "runtime_presence.json"


# ──────────────────────────────────────────────
# GPU セットアップ
# ──────────────────────────────────────────────
def setup_gpu() -> str:
    try:
        import tensorflow as tf
        gpus = tf.config.list_physical_devices("GPU")
        if gpus:
            for gpu in gpus:
                tf.config.experimental.set_memory_growth(gpu, True)
            log.info(f"GPU モード: {[g.name for g in gpus]}")
            return "/GPU:0"
        log.warning("GPU が検出されませんでした。CPU モードで動作します。")
        return "/CPU:0"
    except ImportError:
        return "/CPU:0"


# ──────────────────────────────────────────────
# ゾーン管理
# ──────────────────────────────────────────────
class ZoneManager:
    """
    zone_config.json からドアゾーン設定を読み込み、
    顔の位置がドアゾーンか室内かを判定する。
    """

    def __init__(self):
        self._zone: Optional[dict] = None
        self._load()

    def _load(self):
        # まず Firestore から取得
        try:
            data = firebase_client.get_zone_config()
            if data and data.get("zone"):
                self._zone = data["zone"]
                log.info(
                    f"ドアゾーン設定を Firestore から読み込みました: "
                    f"x={self._zone['x']:.0f} y={self._zone['y']:.0f} "
                    f"w={self._zone['w']:.0f} h={self._zone['h']:.0f}"
                )
                return
        except Exception as e:
            log.debug(f"Firestore zone 読み込み失敗、ローカルにフォールバック: {e}")

        # ローカルファイルのフォールバック
        if ZONE_CONFIG_PATH.exists():
            try:
                data = json.loads(ZONE_CONFIG_PATH.read_text(encoding="utf-8"))
                self._zone = data.get("zone")
                if self._zone:
                    log.info(
                        f"ドアゾーン設定をローカルファイルから読み込みました: "
                        f"x={self._zone['x']:.0f} y={self._zone['y']:.0f} "
                        f"w={self._zone['w']:.0f} h={self._zone['h']:.0f}"
                    )
                    return
            except Exception as e:
                log.warning(f"ゾーン設定の読み込み失敗: {e}")
        log.info("ドアゾーン未設定。全エリアで検知します（ゾーンなしモード）。")

    def reload(self):
        self._load()

    @property
    def has_zone(self) -> bool:
        return self._zone is not None

    def classify(self, bbox: list, frame_w: int, frame_h: int) -> str:
        """
        bbox [x1, y1, x2, y2] の中心がどのゾーンか返す。
        戻り値: "door" | "interior" | "any"（ゾーン未設定）
        """
        if self._zone is None:
            return "any"

        cx = (bbox[0] + bbox[2]) / 2
        cy = (bbox[1] + bbox[3]) / 2
        z  = self._zone

        # スナップショット解像度 → 現フレーム解像度にスケール
        sx = frame_w / z["img_w"]
        sy = frame_h / z["img_h"]
        zx1 = z["x"] * sx;  zy1 = z["y"] * sy
        zx2 = (z["x"] + z["w"]) * sx;  zy2 = (z["y"] + z["h"]) * sy

        if zx1 <= cx <= zx2 and zy1 <= cy <= zy2:
            return "door"
        return "interior"


# ──────────────────────────────────────────────
# 個人追跡器（1人 1インスタンス）
# ──────────────────────────────────────────────
class PersonTracker:
    """
    1人分の入退室状態機械（カウントベース入室判定）。

    【入室判定 — カウント方式】
      ENTRY_WINDOW_SEC 秒以内に顔を ENTRY_COUNT_NEEDED 回検知 → 入室確定。
      タイマー方式と違い、顔検出が1〜2回外れても積み上がるため安定。
      ドアゾーン設定時: ドアゾーン内の検知はカウントしない（通り過ぎ防止）。

    【退室判定】
      ゾーンあり: NEAR_DOOR 状態で顔が消えて DOOR_EXIT_CONFIRM_SEC 秒 → 退室
      ゾーンなし: ABSENCE_THRESHOLD_SEC 秒間 顔が見えなければ → 退室
    """

    ENTERING  = "entering"
    PRESENT   = "present"
    NEAR_DOOR = "near_door"

    def __init__(self, member_id: str, name: str):
        self.member_id       = member_id
        self.name            = name
        self.state           = self.ENTERING
        self.last_seen       = time.time()
        self._window_start   = time.time()   # 検知ウィンドウの開始時刻
        self._count          = 0             # 現ウィンドウ内の検知回数
        self._door_since: Optional[float] = None

    # ── 顔が検出された ──
    def seen(self, zone: str) -> dict:
        """
        zone: "door" | "interior" | "any"
        Returns: {"entered": bool, "departed": bool}
        """
        now = time.time()
        self.last_seen = now
        result = {"entered": False, "departed": False}

        if self.state == self.ENTERING:
            # ウィンドウをリセット（古すぎたら）
            if now - self._window_start > ENTRY_WINDOW_SEC:
                self._count        = 0
                self._window_start = now
                log.debug(f"[{self.name}] 入室ウィンドウをリセット")

            if zone in ("interior", "any"):
                self._count += 1
                log.info(
                    f"  [{self.name}] 入室カウント {self._count}/{ENTRY_COUNT_NEEDED}"
                    f"（zone={zone}）"
                )
                if self._count >= ENTRY_COUNT_NEEDED:
                    self.state = self.PRESENT
                    result["entered"] = True
            else:
                # door ゾーンはカウントしない（通り過ぎ防止）
                log.debug(f"[{self.name}] ドアゾーン検知 → カウントせず")

        elif self.state in (self.PRESENT, self.NEAR_DOOR):
            if zone == "door":
                if self._door_since is None:
                    self._door_since = now
                    self.state = self.NEAR_DOOR
                    log.info(f"  👀 [{self.name}] ドアゾーンへ移動 → 退室タイマー開始")
                elif now - self._door_since >= DOOR_EXIT_CONFIRM_SEC:
                    log.info(f"  🚪 [{self.name}] ドアゾーン {DOOR_EXIT_CONFIRM_SEC}秒 → 退室確定")
                    result["departed"] = True
            else:
                if self._door_since is not None:
                    log.info(f"  ↩️  [{self.name}] 室内に戻りました（退室キャンセル）")
                self._door_since = None
                self.state = self.PRESENT

        return result

    # ── 顔が検出されなかった（定期チェック）──
    def tick(self) -> dict:
        """
        Returns: {"departed": bool, "abandoned": bool}
        """
        now     = time.time()
        absence = now - self.last_seen
        result  = {"departed": False, "abandoned": False}

        if self.state == self.ENTERING:
            if absence >= ABANDON_SEC:
                log.debug(f"[{self.name}] {absence:.0f}秒 不在 → 入室前に廃棄（通り過ぎ）")
                result["abandoned"] = True

        elif self.state == self.NEAR_DOOR:
            if absence >= DOOR_EXIT_CONFIRM_SEC:
                log.info(f"  🚪 [{self.name}] ドアゾーンから消えて {absence:.0f}秒 → 退室確定")
                result["departed"] = True

        elif self.state == self.PRESENT:
            if absence >= ABSENCE_THRESHOLD_SEC:
                log.info(f"  🚪 [{self.name}] {absence:.0f}秒 不在 → 退室確定（タイムアウト）")
                result["departed"] = True

        return result

    @property
    def is_present(self) -> bool:
        return self.state in (self.PRESENT, self.NEAR_DOOR)


# ──────────────────────────────────────────────
# 顔検出器
# ──────────────────────────────────────────────
class FaceDetector:
    def __init__(self):
        from face_engine import get_engine
        self._engine = get_engine()

    def get_faces_with_info(self, frame: np.ndarray) -> list[dict]:
        """bbox + embedding のリストを返す。"""
        return self._engine.get_faces_with_info(frame)

    def detect_count(self, frame: np.ndarray) -> int:
        return self._engine.detect_count(frame)

    def find_match(self, embedding: list, members: list) -> Optional[dict]:
        return self._engine.find_best_match(embedding, members)


# ──────────────────────────────────────────────
# 動体検出器
# ──────────────────────────────────────────────
class MotionDetector:
    def __init__(self, min_area: int = MOTION_MIN_AREA):
        self._subtractor = cv2.createBackgroundSubtractorMOG2(
            history=500, varThreshold=50, detectShadows=False
        )
        self._min_area = min_area
        self._kernel   = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

    def detect(self, frame: np.ndarray) -> bool:
        fg = self._subtractor.apply(frame)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN,  self._kernel)
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, self._kernel)
        contours, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        return any(cv2.contourArea(c) > self._min_area for c in contours)


# ──────────────────────────────────────────────
# 人物検出器（HOG）— ゾーンなし時の補助
# ──────────────────────────────────────────────
class PersonDetector:
    def __init__(self):
        self._hog = cv2.HOGDescriptor()
        self._hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def detect(self, frame: np.ndarray) -> bool:
        h, w = frame.shape[:2]
        if w > 480:
            small = cv2.resize(frame, (480, int(h * 480 / w)))
        else:
            small = frame
        bgr3 = cv2.cvtColor(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        _, weights = self._hog.detectMultiScale(
            bgr3, winStride=(16, 16), scale=1.05, useMeanshiftGrouping=False
        )
        return len(weights) > 0 and any(float(w) >= 0.3 for w in weights)


# ──────────────────────────────────────────────
# スレッド共有キュー
# ──────────────────────────────────────────────
_capture_queue: Queue = Queue(maxsize=2)
_stream_queue:  Queue = Queue(maxsize=1)
_running = True


def _capture_loop(cap: cv2.VideoCapture) -> None:
    while _running:
        ret, frame = cap.read()
        if ret and frame is not None:
            if _capture_queue.full():
                try: _capture_queue.get_nowait()
                except Empty: pass
            _capture_queue.put(frame)
        else:
            time.sleep(0.05)


def _stream_writer_loop(frame_path: Path) -> None:
    tmp_path = frame_path.with_suffix(".tmp")
    while _running:
        try:
            frame = _stream_queue.get(timeout=0.2)
            _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 72])
            tmp_path.write_bytes(buf.tobytes())
            os.replace(str(tmp_path), str(frame_path))
        except Empty:
            pass
        except Exception as e:
            log.debug(f"stream write error: {e}")


# ──────────────────────────────────────────────
# 在室状態（Firestore + ローカルファイル）
# ──────────────────────────────────────────────
def _write_runtime_presence(present_members: dict, unknown_present: bool) -> None:
    """
    在室状態を Firestore に書く（クラウド API と共有）。
    同時にローカルファイルにも書いてフォールバックとする。
    """
    # Firestore へ書き込み（メイン）
    firebase_client.write_runtime_presence(present_members, unknown_present)

    # ローカルファイルにも書く（フォールバック）
    try:
        data = {
            "present_member_ids": list(present_members.keys()),
            "unknown_present":    unknown_present,
            "updated_at":         datetime.now().isoformat(),
        }
        tmp = RUNTIME_PRESENCE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(str(tmp), str(RUNTIME_PRESENCE_PATH))
    except Exception as e:
        log.debug(f"runtime_presence ローカル書き込み失敗: {e}")


# ──────────────────────────────────────────────
# 不明人物の写真保存（Storage + Firestore）
# ──────────────────────────────────────────────
def _save_unknown_face(frame: np.ndarray) -> None:
    try:
        uid  = uuid.uuid4().hex[:12]
        stem = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uid}"

        # JPEG にエンコード
        ok, buf = cv2.imencode(".jpg", frame.copy(), [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            log.warning("cv2.imencode 失敗")
            return
        jpeg_bytes = buf.tobytes()

        # Firebase Storage にアップロード
        uploaded = firebase_client.upload_unknown_face(stem, jpeg_bytes)

        # ローカルにも保存（フォールバック）
        try:
            UNKNOWN_FACES_DIR.mkdir(parents=True, exist_ok=True)
            (UNKNOWN_FACES_DIR / f"{stem}.jpg").write_bytes(jpeg_bytes)
        except Exception:
            pass

        # Firestore にメタデータ保存
        meta = {
            "id":        uid,
            "timestamp": datetime.now().isoformat(),
            "image_url": f"/unknown-faces/images/{stem}.jpg",
            "stem":      stem,
        }
        firebase_client.save_unknown_face_meta(stem, meta)

        log.info(f"  📷 不明人物の写真を保存: {stem} (Storage={'OK' if uploaded else 'NG'})")
    except Exception as e:
        log.warning(f"不明人物写真の保存失敗: {e}")


# ──────────────────────────────────────────────
# シグナルハンドラ
# ──────────────────────────────────────────────
def _on_stop(sig, frame):
    global _running
    log.info("停止シグナルを受信しました。終了します...")
    _running = False

signal.signal(signal.SIGINT,  _on_stop)
signal.signal(signal.SIGTERM, _on_stop)


# ──────────────────────────────────────────────
# 入退室イベントハンドラ
# ──────────────────────────────────────────────
def _handle_entry(
    member_id: str, name: str, frame: np.ndarray,
    present_members: dict, is_unknown: bool,
    unknown_present_ref: list,   # [bool] — 可変コンテナで渡す
) -> None:
    log.info("=" * 40)
    log.info(f"  ✅ 入室確定: {name}")
    if is_unknown:
        _save_unknown_face(frame)
        unknown_present_ref[0] = True
    else:
        present_members[member_id] = name
        firebase_client.update_member_presence(member_id, True)
    _write_runtime_presence(present_members, unknown_present_ref[0])
    discord_notifier.notify_entry(name)
    firebase_client.log_entry(name)
    log.info("=" * 40)


def _handle_departure(
    member_id: str, name: str, present_members: dict, is_unknown: bool,
    unknown_present_ref: list,
) -> None:
    log.info("─" * 40)
    log.info(f"  🚪 退室確定: {name}")
    if is_unknown:
        unknown_present_ref[0] = False
    elif member_id in present_members:
        del present_members[member_id]
        firebase_client.update_member_presence(member_id, False)
    _write_runtime_presence(present_members, unknown_present_ref[0])
    discord_notifier.notify_departure(name)
    firebase_client.log_departure(name if not is_unknown else "unknown")
    log.info("─" * 40)


# ──────────────────────────────────────────────
# メイン
# ──────────────────────────────────────────────
def main():
    log.info("=" * 50)
    log.info(" 部室監視デーモン 起動")
    log.info("=" * 50)
    log.info(f"  カメラ          : index={CAMERA_INDEX}")
    log.info(f"  入室確定        : {ENTRY_COUNT_NEEDED} 回検知 / {ENTRY_WINDOW_SEC} 秒以内")
    log.info(f"  入室前廃棄      : {ABANDON_SEC} 秒不在")
    log.info(f"  退室タイムアウト: {ABSENCE_THRESHOLD_SEC} 秒（ゾーンなし）")
    log.info(f"  ドア退室確定    : {DOOR_EXIT_CONFIRM_SEC} 秒")

    setup_gpu()

    # カメラ起動
    log.info(f"カメラ (index={CAMERA_INDEX}) を起動中...")
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        log.error(f"カメラ index={CAMERA_INDEX} を開けませんでした。")
        sys.exit(1)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)
    log.info("カメラ起動完了。")

    # キャプチャ・書き出しスレッド起動
    threading.Thread(target=_capture_loop,       args=(cap,),               daemon=True).start()
    threading.Thread(target=_stream_writer_loop,  args=(CURRENT_FRAME_PATH,), daemon=True).start()
    log.info("キャプチャ・書き出しスレッド起動完了。\n")

    # コンポーネント初期化
    motion_detector = MotionDetector()
    face_detector   = FaceDetector()
    person_detector = PersonDetector()
    zone_manager    = ZoneManager()

    log.info(f"ドアゾーン: {'設定あり' if zone_manager.has_zone else '未設定（全エリアモード）'}")

    # Firestore メンバーロード
    members = firebase_client.load_members()
    if not members:
        log.warning("登録済みメンバーがいません。register_api.py で登録してください。")

    # 状態変数
    present_members:     dict[str, str]          = {}  # member_id → name（Firestore 在室フラグ）
    member_trackers:     dict[str, PersonTracker] = {}  # member_id → tracker
    unknown_tracker:     Optional[PersonTracker]  = None  # 不明人物スロット（1人分）
    unknown_present_ref: list                     = [False]  # [bool] 不明人物在室フラグ

    # 起動時にランタイム状態を初期化
    _write_runtime_presence({}, False)

    last_face_check   = 0.0
    last_member_reload = time.time()
    MEMBER_RELOAD_SEC  = 300.0
    last_stream_push   = 0.0
    STREAM_FPS         = 1 / 15
    last_hog_check     = 0.0
    HOG_INTERVAL       = 1.0  # HOG は 1 秒ごと

    # ─── メインループ ───
    while _running:
        try:
            frame = _capture_queue.get(timeout=1.0)
        except Empty:
            log.warning("フレーム取得タイムアウト")
            continue

        now = time.time()
        h, w = frame.shape[:2]

        # メンバー定期リロード
        if now - last_member_reload >= MEMBER_RELOAD_SEC:
            members = firebase_client.load_members()
            zone_manager.reload()
            last_member_reload = now

        # ストリーム書き出し（15fps）
        if now - last_stream_push >= STREAM_FPS:
            if _stream_queue.full():
                try: _stream_queue.get_nowait()
                except Empty: pass
            _stream_queue.put(frame.copy())
            last_stream_push = now

        motion = motion_detector.detect(frame)

        # ── 顔検出タイミング ──
        elapsed_since_check = now - last_face_check
        should_check = (
            (motion     and elapsed_since_check >= FACE_CHECK_INTERVAL) or
            (not motion and elapsed_since_check >= FACE_CHECK_INTERVAL_STILL)
        )

        if not should_check:
            continue

        last_face_check = now
        faces = face_detector.get_faces_with_info(frame)

        # ── 検出された顔をマッチング ──
        seen_member_ids: set[str] = set()
        unknown_seen = False

        for face_info in faces:
            zone  = zone_manager.classify(face_info["bbox"], w, h)
            match = face_detector.find_match(face_info["embedding"], members)

            if match:
                mid   = match["id"]
                mname = match["name"]
                log.debug(f"照合: {mname} (sim={match['similarity']:.3f}) zone={zone}")

                seen_member_ids.add(mid)

                if mid not in member_trackers:
                    member_trackers[mid] = PersonTracker(mid, mname)
                    log.info(f"  新しいトラッカー作成: {mname}")

                events = member_trackers[mid].seen(zone)

                if events["entered"]:
                    _handle_entry(mid, mname, frame, present_members,
                                  is_unknown=False, unknown_present_ref=unknown_present_ref)
                if events["departed"]:
                    _handle_departure(mid, member_trackers[mid].name, present_members,
                                      is_unknown=False, unknown_present_ref=unknown_present_ref)
                    del member_trackers[mid]

            else:
                # 不明人物
                unknown_seen = True
                log.debug(f"不明人物 zone={zone}")

                if unknown_tracker is None:
                    unknown_tracker = PersonTracker("_unknown", "不明な人物")
                    log.info("  不明人物を検知。追跡開始。")

                events = unknown_tracker.seen(zone)

                if events["entered"]:
                    _handle_entry("_unknown", "不明な人物", frame, present_members,
                                  is_unknown=True, unknown_present_ref=unknown_present_ref)
                if events["departed"]:
                    _handle_departure("_unknown", "不明な人物", present_members,
                                      is_unknown=True, unknown_present_ref=unknown_present_ref)
                    unknown_tracker = None

        # ── 今回見えなかった既存トラッカーに tick ──
        for mid in list(member_trackers.keys()):
            if mid in seen_member_ids:
                continue
            events = member_trackers[mid].tick()
            if events["departed"]:
                _handle_departure(mid, member_trackers[mid].name, present_members,
                                  is_unknown=False, unknown_present_ref=unknown_present_ref)
                del member_trackers[mid]
            elif events["abandoned"]:
                log.debug(f"[{member_trackers[mid].name}] トラッカー廃棄（通り過ぎ）")
                del member_trackers[mid]

        if not unknown_seen and unknown_tracker is not None:
            events = unknown_tracker.tick()
            if events["departed"]:
                _handle_departure("_unknown", "不明な人物", present_members,
                                  is_unknown=True, unknown_present_ref=unknown_present_ref)
                unknown_tracker = None
            elif events["abandoned"]:
                log.debug("不明人物トラッカー廃棄（通り過ぎ）")
                unknown_tracker = None

        # ── HOG 補助（ゾーンなし + 在室確定者がいるとき）──
        # 顔が見えないが身体は見える場合、last_seen を「最大でも ABSENCE_THRESHOLD_SEC/2 前まで」
        # に留める。完全リセットは避け、真の不在は正しく検出できるようにする。
        if (not zone_manager.has_zone
                and now - last_hog_check >= HOG_INTERVAL):
            last_hog_check = now
            has_confirmed = any(t.is_present for t in member_trackers.values())
            has_confirmed = has_confirmed or (
                unknown_tracker is not None and unknown_tracker.is_present
            )

            if has_confirmed and not faces:
                if person_detector.detect(frame):
                    # 退室タイマーを半分だけ延命（完全リセットはしない）
                    grace = ABSENCE_THRESHOLD_SEC / 2
                    for t in member_trackers.values():
                        if t.is_present:
                            t.last_seen = max(t.last_seen, now - grace)
                    if unknown_tracker and unknown_tracker.is_present:
                        unknown_tracker.last_seen = max(
                            unknown_tracker.last_seen, now - grace
                        )
                    log.debug("HOG: 身体検知 → 退室タイマー延命（grace）")

    # 終了処理
    cap.release()
    _write_runtime_presence({}, False)   # 在室状態をリセット
    log.info("カメラを解放しました。デーモン終了。")


if __name__ == "__main__":
    main()
