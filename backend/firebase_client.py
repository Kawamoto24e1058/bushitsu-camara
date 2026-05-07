"""
Firebase Firestore クライアント (Step 2)
========================================
Firestore の読み書きを担当するモジュール。

[Step 2 でやること]
  - Firebase Admin SDK の初期化
  - presence_log コレクションへの入退室記録
  - members コレクションの読み込み（Step 3 の照合用に先に準備）

[Step 3 で追加すること]
  - members の is_present / last_seen 更新
"""

import os
import logging
from datetime import datetime, timezone
from typing import Optional

log = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# Firebase 初期化（モジュールロード時に1回だけ）
# ──────────────────────────────────────────────
_db = None   # Firestore クライアントのシングルトン

def _init() -> Optional[object]:
    """Firebase Admin SDK を初期化して Firestore クライアントを返す。"""
    global _db
    if _db is not None:
        return _db

    try:
        import firebase_admin
        from firebase_admin import credentials, firestore

        cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "serviceAccountKey.json")

        # 絶対パスに変換（daemon.py と同じディレクトリにある前提）
        if not os.path.isabs(cred_path):
            base_dir = os.path.dirname(os.path.abspath(__file__))
            cred_path = os.path.join(base_dir, cred_path)

        if not os.path.exists(cred_path):
            log.error(f"Firebase 認証ファイルが見つかりません: {cred_path}")
            log.error("  → Firebase Console からサービスアカウントキーをダウンロードして")
            log.error(f"    {cred_path} に配置してください")
            return None

        if not firebase_admin._apps:
            cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred)

        _db = firestore.client()
        log.info("Firebase Firestore 接続完了")
        return _db

    except ImportError:
        log.error("firebase-admin がインストールされていません: pip install firebase-admin")
        return None
    except Exception as e:
        log.error(f"Firebase 初期化失敗: {e}")
        return None


def is_available() -> bool:
    """Firebase が使えるかどうかを返す。"""
    return _init() is not None


# ──────────────────────────────────────────────
# presence_log コレクション（Step 2 用）
# ──────────────────────────────────────────────

def log_entry(label: str = "unknown") -> None:
    """
    入室イベントを presence_log に記録する。
    label: Step 2 では "unknown"、Step 3 では メンバー名
    """
    db = _init()
    if db is None:
        return
    try:
        from firebase_admin import firestore as fs
        db.collection("presence_log").add({
            "event":      "entry",
            "label":      label,
            "timestamp":  fs.SERVER_TIMESTAMP,
        })
        log.debug(f"Firestore に入室ログを記録: {label}")
    except Exception as e:
        log.warning(f"Firestore 書き込み失敗 (入室): {e}")


def log_departure(label: str = "unknown") -> None:
    """
    退室イベントを presence_log に記録する。
    """
    db = _init()
    if db is None:
        return
    try:
        from firebase_admin import firestore as fs
        db.collection("presence_log").add({
            "event":      "departure",
            "label":      label,
            "timestamp":  fs.SERVER_TIMESTAMP,
        })
        log.debug(f"Firestore に退室ログを記録: {label}")
    except Exception as e:
        log.warning(f"Firestore 書き込み失敗 (退室): {e}")


# ──────────────────────────────────────────────
# members コレクション（Step 3 で本格利用）
# ──────────────────────────────────────────────

def load_members() -> list[dict]:
    """
    members コレクションを全件取得して返す。
    embedding フィールドがあるメンバーのみ照合対象とする。
    戻り値: [{"id", "name", "embedding", "is_present"}, ...]
    """
    db = _init()
    if db is None:
        return []
    try:
        docs = db.collection("members").stream()
        members = []
        for doc in docs:
            data = doc.to_dict()
            data["id"] = doc.id
            # embedding がないメンバーはスキップ
            if not data.get("embedding"):
                log.warning(f"embedding なしのメンバーをスキップ: {data.get('name')}")
                continue
            members.append(data)
        log.info(f"メンバー {len(members)} 件を Firestore から取得（照合対象）")
        return members
    except Exception as e:
        log.warning(f"メンバー取得失敗: {e}")
        return []


def find_best_match(
    unknown_embedding: list[float],
    members: list[dict],
    threshold: float = 0.9,    # Facenet512 正規化L2距離の閾値（0.9が実用的）
) -> Optional[dict]:
    """
    未知の特徴量ベクトルと登録メンバーを照合して最も近い人物を返す。
    閾値以内に一致するメンバーがいなければ None を返す。

    戻り値: {"id": str, "name": str, "distance": float} or None
    """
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
        known_vec = np.array(emb)
        # L2 距離で比較（Facenet512 は L2 距離が標準）
        dist = float(np.linalg.norm(unknown_vec - known_vec))
        if dist < best_dist:
            best_dist   = dist
            best_member = member

    if best_member and best_dist <= threshold:
        return {
            "id":       best_member["id"],
            "name":     best_member["name"],
            "distance": round(best_dist, 4),
        }
    return None


def update_member_presence(member_id: str, is_present: bool) -> None:
    """
    メンバーの is_present と last_seen を更新する。
    Step 3 で呼び出す。
    """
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
