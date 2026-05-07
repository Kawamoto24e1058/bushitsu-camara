"""
Firebase Firestore + Storage クライアント
==========================================
daemon.py / register_api.py の両方から使う共通モジュール。

[対応内容]
  - Firestore: メンバー管理、入退室ログ、在室状態、ゾーン設定
  - Storage : 不明人物の顔写真
  - 認証    : ファイルパス OR 環境変数 JSON（Railway 対応）
"""

import os
import json
import logging
from datetime import datetime
from typing import Optional

log = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# Firebase 初期化
# ──────────────────────────────────────────────
_db     = None   # Firestore クライアント
_bucket = None   # Storage バケット


def _init() -> Optional[object]:
    """Firebase Admin SDK を初期化して Firestore クライアントを返す。"""
    global _db, _bucket
    if _db is not None:
        return _db

    try:
        import firebase_admin
        from firebase_admin import credentials, firestore, storage

        if not firebase_admin._apps:
            # Railway: FIREBASE_CREDENTIALS_JSON に JSON 文字列を丸ごと入れる
            cred_json_str = os.getenv("FIREBASE_CREDENTIALS_JSON")
            if cred_json_str:
                cred = credentials.Certificate(json.loads(cred_json_str))
                log.info("Firebase 認証: 環境変数 JSON を使用")
            else:
                # ローカル: ファイルパス
                cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "serviceAccountKey.json")
                if not os.path.isabs(cred_path):
                    cred_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), cred_path)
                if not os.path.exists(cred_path):
                    log.error(f"Firebase 認証ファイルが見つかりません: {cred_path}")
                    return None
                cred = credentials.Certificate(cred_path)
                log.info(f"Firebase 認証: ファイル {cred_path} を使用")

            bucket_name = os.getenv("FIREBASE_STORAGE_BUCKET", "")
            firebase_admin.initialize_app(
                cred,
                {"storageBucket": bucket_name} if bucket_name else {},
            )

        _db = firestore.client()
        try:
            _bucket = storage.bucket()
            log.info("Firebase Firestore + Storage 接続完了")
        except Exception:
            log.info("Firebase Firestore 接続完了（Storage は未設定）")

        return _db

    except ImportError:
        log.error("firebase-admin がインストールされていません: pip install firebase-admin")
        return None
    except Exception as e:
        log.error(f"Firebase 初期化失敗: {e}")
        return None


def _get_bucket():
    _init()
    return _bucket


def is_available() -> bool:
    return _init() is not None


# ──────────────────────────────────────────────
# presence_log コレクション
# ──────────────────────────────────────────────

def log_entry(label: str = "unknown") -> None:
    db = _init()
    if db is None:
        return
    try:
        from firebase_admin import firestore as fs
        db.collection("presence_log").add({
            "event":     "entry",
            "label":     label,
            "timestamp": fs.SERVER_TIMESTAMP,
        })
    except Exception as e:
        log.warning(f"Firestore 書き込み失敗 (入室ログ): {e}")


def log_departure(label: str = "unknown") -> None:
    db = _init()
    if db is None:
        return
    try:
        from firebase_admin import firestore as fs
        db.collection("presence_log").add({
            "event":     "departure",
            "label":     label,
            "timestamp": fs.SERVER_TIMESTAMP,
        })
    except Exception as e:
        log.warning(f"Firestore 書き込み失敗 (退室ログ): {e}")


# ──────────────────────────────────────────────
# 在室状態（system/presence）
# ──────────────────────────────────────────────

def write_runtime_presence(present_members: dict, unknown_present: bool) -> None:
    """daemon.py から呼ぶ。在室状態を Firestore に書く。"""
    db = _init()
    if db is None:
        return
    try:
        db.collection("system").document("presence").set({
            "present_member_ids": list(present_members.keys()),
            "unknown_present":    unknown_present,
            "updated_at":         datetime.now().isoformat(),
        })
    except Exception as e:
        log.debug(f"Firestore presence 書き込み失敗: {e}")


def read_runtime_presence() -> dict:
    """register_api.py から呼ぶ。在室状態を Firestore から読む。"""
    db = _init()
    if db is None:
        return {"present_member_ids": [], "unknown_present": False}
    try:
        doc = db.collection("system").document("presence").get()
        if doc.exists:
            return doc.to_dict()
    except Exception as e:
        log.debug(f"Firestore presence 読み込み失敗: {e}")
    return {"present_member_ids": [], "unknown_present": False}


# ──────────────────────────────────────────────
# ゾーン設定（system/zone）
# ──────────────────────────────────────────────

def get_zone_config() -> Optional[dict]:
    """ゾーン設定を Firestore から返す。未設定なら None。"""
    db = _init()
    if db is None:
        return None
    try:
        doc = db.collection("system").document("zone").get()
        if doc.exists:
            return doc.to_dict()
    except Exception as e:
        log.debug(f"Firestore zone 読み込み失敗: {e}")
    return None


def save_zone_config(data: dict) -> None:
    db = _init()
    if db is None:
        return
    try:
        db.collection("system").document("zone").set(data)
    except Exception as e:
        log.warning(f"Firestore zone 保存失敗: {e}")


def delete_zone_config() -> None:
    db = _init()
    if db is None:
        return
    try:
        db.collection("system").document("zone").delete()
    except Exception as e:
        log.warning(f"Firestore zone 削除失敗: {e}")


# ──────────────────────────────────────────────
# 不明人物（Storage + Firestore）
# ──────────────────────────────────────────────

def upload_unknown_face(stem: str, jpeg_bytes: bytes) -> bool:
    """JPEG を Firebase Storage の unknown_faces/{stem}.jpg にアップロード。"""
    bucket = _get_bucket()
    if bucket is None:
        log.warning("Storage バケット未設定。FIREBASE_STORAGE_BUCKET を確認してください。")
        return False
    try:
        blob = bucket.blob(f"unknown_faces/{stem}.jpg")
        blob.upload_from_string(jpeg_bytes, content_type="image/jpeg")
        log.info(f"  📷 Storage にアップロード: unknown_faces/{stem}.jpg")
        return True
    except Exception as e:
        log.warning(f"Storage アップロード失敗: {e}")
        return False


def save_unknown_face_meta(stem: str, meta: dict) -> None:
    """不明人物のメタデータを Firestore unknown_faces/{stem} に保存。"""
    db = _init()
    if db is None:
        return
    try:
        db.collection("unknown_faces").document(stem).set(meta)
    except Exception as e:
        log.warning(f"Firestore unknown_faces 保存失敗: {e}")


def list_unknown_faces() -> list[dict]:
    """Firestore から不明人物一覧を取得。"""
    db = _init()
    if db is None:
        return []
    try:
        docs = (
            db.collection("unknown_faces")
            .order_by("timestamp", direction="DESCENDING")
            .stream()
        )
        return [doc.to_dict() for doc in docs]
    except Exception as e:
        log.warning(f"Firestore unknown_faces 一覧取得失敗: {e}")
        return []


def get_unknown_face_image(stem: str) -> Optional[bytes]:
    """Storage から不明人物の JPEG バイト列を返す。"""
    bucket = _get_bucket()
    if bucket is None:
        return None
    try:
        blob = bucket.blob(f"unknown_faces/{stem}.jpg")
        if not blob.exists():
            return None
        return blob.download_as_bytes()
    except Exception as e:
        log.warning(f"Storage ダウンロード失敗 ({stem}): {e}")
        return None


def delete_unknown_face(stem: str) -> None:
    """Storage と Firestore から不明人物を削除。"""
    bucket = _get_bucket()
    if bucket:
        try:
            bucket.blob(f"unknown_faces/{stem}.jpg").delete()
        except Exception:
            pass

    db = _init()
    if db:
        try:
            db.collection("unknown_faces").document(stem).delete()
        except Exception:
            pass


# ──────────────────────────────────────────────
# members コレクション
# ──────────────────────────────────────────────

def load_members() -> list[dict]:
    db = _init()
    if db is None:
        return []
    try:
        docs = db.collection("members").stream()
        members = []
        for doc in docs:
            data = doc.to_dict()
            data["id"] = doc.id
            if not data.get("embedding"):
                continue
            members.append(data)
        log.info(f"メンバー {len(members)} 件を Firestore から取得")
        return members
    except Exception as e:
        log.warning(f"メンバー取得失敗: {e}")
        return []


def update_member_presence(member_id: str, is_present: bool) -> None:
    db = _init()
    if db is None:
        return
    try:
        from firebase_admin import firestore as fs
        db.collection("members").document(member_id).update({
            "is_present": is_present,
            "last_seen":  fs.SERVER_TIMESTAMP,
        })
    except Exception as e:
        log.warning(f"メンバーステータス更新失敗: {e}")


def find_best_match(
    unknown_embedding: list,
    members: list[dict],
    threshold: float = 0.9,
) -> Optional[dict]:
    if not members or not unknown_embedding:
        return None
    import numpy as np
    unknown_vec = np.array(unknown_embedding)
    best_dist   = float("inf")
    best_member = None
    for member in members:
        emb = member.get("embedding")
        if not emb:
            continue
        dist = float(np.linalg.norm(unknown_vec - np.array(emb)))
        if dist < best_dist:
            best_dist   = dist
            best_member = member
    if best_member and best_dist <= threshold:
        return {"id": best_member["id"], "name": best_member["name"], "distance": round(best_dist, 4)}
    return None
