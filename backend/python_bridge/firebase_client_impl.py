"""
Firebase Firestore クライアント実装（Python）
firebase-admin SDK のラッパー。Mojo / FastAPI 両方から呼び出される。
"""

import os
import time
from typing import Optional
import numpy as np

import firebase_admin
from firebase_admin import credentials, firestore

# ─────────────────────────────────────────────
# 初期化（モジュールロード時に1回だけ実行）
# ─────────────────────────────────────────────
_db: Optional[firestore.Client] = None

def _init_firebase() -> firestore.Client:
    global _db
    if _db is not None:
        return _db

    cred_path = os.environ.get("FIREBASE_CREDENTIALS_PATH", "serviceAccountKey.json")
    if not firebase_admin._apps:
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)

    _db = firestore.client()
    return _db


def get_client() -> firestore.Client:
    return _init_firebase()


# ─────────────────────────────────────────────
# メンバー操作
# ─────────────────────────────────────────────
COLLECTION = "members"


def load_members() -> list[dict]:
    """members コレクションを全件取得する"""
    db   = _init_firebase()
    docs = db.collection(COLLECTION).stream()
    result = []
    for doc in docs:
        data = doc.to_dict()
        data["id"] = doc.id
        result.append(data)
    return result


def get_member(member_id: str) -> dict:
    db  = _init_firebase()
    doc = db.collection(COLLECTION).document(member_id).get()
    if not doc.exists:
        raise ValueError(f"メンバーが見つかりません: {member_id}")
    data = doc.to_dict()
    data["id"] = doc.id
    return data


def get_status(member_id: str) -> bool:
    """現在の在室ステータスを返す"""
    member = get_member(member_id)
    return bool(member.get("status", False))


def update_status(member_id: str, is_present: bool) -> None:
    """在室ステータスと last_seen を更新する"""
    db = _init_firebase()
    db.collection(COLLECTION).document(member_id).update({
        "status":    is_present,
        "last_seen": firestore.SERVER_TIMESTAMP,
    })


def save_member(name: str, embedding: list[float]) -> str:
    """新規メンバーを登録して ドキュメントID を返す"""
    db  = _init_firebase()
    ref = db.collection(COLLECTION).add({
        "name":      name,
        "embedding": embedding,
        "status":    False,
        "last_seen": firestore.SERVER_TIMESTAMP,
    })
    # add() は (update_time, DocumentReference) のタプルを返す
    return ref[1].id


# ─────────────────────────────────────────────
# 顔照合
# ─────────────────────────────────────────────
def find_best_match(
    embedding: list[float],
    members:   list[dict],
    threshold: float = 0.80,
) -> Optional[dict]:
    """
    登録済みメンバーから最も類似した人物を探す。
    信頼度が threshold 以上なら {"id", "name", "confidence"} を返す。
    """
    if not members:
        return None

    unknown_vec = np.array(embedding)
    best_conf   = 0.0
    best_member = None

    for member in members:
        stored_emb = member.get("embedding")
        if not stored_emb:
            continue

        known_vec = np.array(stored_emb)
        distance  = np.linalg.norm(unknown_vec - known_vec)

        # L2距離 → 信頼度 (distance=0→1.0, distance=0.6→0.0)
        confidence = max(0.0, 1.0 - distance / 0.6)

        if confidence > best_conf:
            best_conf   = confidence
            best_member = member

    if best_conf >= threshold and best_member is not None:
        return {
            "id":         best_member["id"],
            "name":       best_member["name"],
            "confidence": round(best_conf, 4),
        }

    return None
