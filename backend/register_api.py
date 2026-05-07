"""
部室監視システム — メインサーバー
==================================
FastAPI が以下を担う:
  - REST API (/register, /members, /daemon/*)
  - 状態管理: Firestore / Firebase Storage
  - カメラストリーム（部室PC 起動時のみ）
  - ビルド済みフロントエンドの静的配信（ローカル用）

クラウドデプロイ（Railway）時は環境変数 RAILWAY_ENVIRONMENT が自動でセットされる。
"""

import os
import sys
import io
import json
import logging
import subprocess
import threading
from pathlib import Path
from collections import deque
from typing import Optional

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse, Response
from pydantic import BaseModel
import uvicorn
import numpy as np
from PIL import Image

import firebase_client

log = logging.getLogger(__name__)
logging.basicConfig(
    level   = logging.INFO,
    format  = "%(asctime)s [%(levelname)s] %(message)s",
    handlers= [logging.StreamHandler(sys.stdout)],
)

# Railway 上で動いているか
IS_CLOUD = bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RENDER") or os.getenv("FLY_APP_NAME"))

app = FastAPI(title="部室監視システム", version="3.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_BUILD    = Path(__file__).parent.parent / "frontend" / "build"
CURRENT_FRAME_PATH = Path(__file__).parent / "current_frame.jpg"
ZONE_CONFIG_PATH   = Path(__file__).parent / "zone_config.json"   # ローカル用フォールバック


# ══════════════════════════════════════════════
# insightface エンジン（遅延初期化）
# ══════════════════════════════════════════════
_face_engine = None

def get_engine():
    global _face_engine
    if _face_engine is None:
        from face_engine import FaceEngine
        _face_engine = FaceEngine()
    return _face_engine


def extract_embeddings_from_bytes(image_bytes: bytes) -> list[list[float]]:
    img   = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    frame = np.array(img)
    return get_engine().get_embeddings(frame)


# ══════════════════════════════════════════════
# ヘルスチェック
# ══════════════════════════════════════════════
@app.get("/health")
def health():
    return {"status": "ok", "cloud": IS_CLOUD}


# ══════════════════════════════════════════════
# メンバー API
# ══════════════════════════════════════════════
class RegisterResponse(BaseModel):
    success:   bool
    member_id: str
    name:      str
    message:   str

class MemberOut(BaseModel):
    id:         str
    name:       str
    is_present: bool
    last_seen:  Optional[str] = None
    photo_url:  Optional[str] = None


@app.post("/register", response_model=RegisterResponse)
async def register_member(
    name:   str              = Form(...),
    images: list[UploadFile] = File(...),
):
    if not name.strip():
        raise HTTPException(400, "名前を入力してください")

    all_embeddings: list[list[float]] = []
    for img_file in images:
        img_bytes = await img_file.read()
        if not img_bytes:
            continue
        try:
            embs = extract_embeddings_from_bytes(img_bytes)
            all_embeddings.extend(embs)
        except Exception as e:
            log.warning(f"embedding 抽出スキップ: {e}")

    if not all_embeddings:
        raise HTTPException(422, "顔を検出できませんでした。正面を向いて撮影してください。")

    from face_engine import FaceEngine
    avg_embedding = FaceEngine.average_embeddings(all_embeddings)

    try:
        from firebase_admin import firestore as fs
        db  = firebase_client._init()
        ref = db.collection("members").add({
            "name":       name.strip(),
            "embedding":  avg_embedding,
            "photo_url":  "",
            "is_present": False,
            "last_seen":  fs.SERVER_TIMESTAMP,
        })
        member_id = ref[1].id
    except Exception as e:
        log.error(f"Firestore 保存失敗: {e}")
        raise HTTPException(500, f"データベースへの保存に失敗しました: {e}")

    log.info(f"メンバー登録完了: {name} (ID: {member_id}), {len(all_embeddings)} 枚")
    return RegisterResponse(
        success   = True,
        member_id = member_id,
        name      = name.strip(),
        message   = f"「{name}」を登録しました（{len(all_embeddings)} 枚の顔写真から生成）",
    )


@app.get("/members", response_model=list[MemberOut])
def get_members():
    try:
        db      = firebase_client._init()
        docs    = db.collection("members").stream()
        runtime = firebase_client.read_runtime_presence()
        members = [
            MemberOut(
                id         = doc.id,
                name       = (d := doc.to_dict()).get("name", ""),
                is_present = d.get("is_present", False),
                last_seen  = str(d.get("last_seen", "")),
                photo_url  = d.get("photo_url", ""),
            )
            for doc in docs
        ]

        if runtime.get("unknown_present"):
            members.append(MemberOut(
                id         = "_unknown",
                name       = "不明な人物",
                is_present = True,
                last_seen  = runtime.get("updated_at", ""),
                photo_url  = "",
            ))

        return members
    except Exception as e:
        raise HTTPException(500, str(e))


@app.delete("/members/{member_id}")
def delete_member(member_id: str):
    try:
        firebase_client._init().collection("members").document(member_id).delete()
        return {"success": True}
    except Exception as e:
        raise HTTPException(500, str(e))


# ══════════════════════════════════════════════
# カメラ MJPEG ストリーム（部室PC のみ）
# ══════════════════════════════════════════════
import asyncio

def _offline_frame() -> bytes:
    try:
        import cv2
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        msg = "Daemon offline" if not IS_CLOUD else "Camera not available (cloud mode)"
        cv2.putText(frame, msg, (80, 220),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (80, 80, 80), 2, cv2.LINE_AA)
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return buf.tobytes()
    except Exception:
        return b""

@app.get("/stream")
async def mjpeg_stream():
    _offline = _offline_frame()

    async def generate():
        while True:
            if not IS_CLOUD and CURRENT_FRAME_PATH.exists():
                try:
                    data = CURRENT_FRAME_PATH.read_bytes()
                except Exception:
                    data = _offline
            else:
                data = _offline
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + data + b"\r\n"
            await asyncio.sleep(0.067)

    return StreamingResponse(
        generate(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ══════════════════════════════════════════════
# ゾーン設定 API（Firestore + ローカルフォールバック）
# ══════════════════════════════════════════════

@app.get("/setup/doorzone")
def get_doorzone():
    # Firestore から取得
    data = firebase_client.get_zone_config()
    if data:
        return data
    # ローカルファイルのフォールバック（旧環境）
    if ZONE_CONFIG_PATH.exists():
        try:
            return json.loads(ZONE_CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"zone": None}


@app.post("/setup/doorzone")
async def save_doorzone(request: Request):
    data = await request.json()
    firebase_client.save_zone_config(data)
    # ローカルにも保存（daemon.py がローカルファイルを読む場合のため）
    try:
        ZONE_CONFIG_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass
    return {"success": True}


@app.delete("/setup/doorzone")
def delete_doorzone():
    firebase_client.delete_zone_config()
    try:
        ZONE_CONFIG_PATH.unlink(missing_ok=True)
    except Exception:
        pass
    return {"success": True}


@app.get("/setup/snapshot")
def get_snapshot():
    if not IS_CLOUD and CURRENT_FRAME_PATH.exists():
        return FileResponse(str(CURRENT_FRAME_PATH), media_type="image/jpeg")
    try:
        import cv2
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        msg = "Camera offline" if not IS_CLOUD else "Camera not available in cloud mode"
        cv2.putText(frame, msg, (100, 240),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (80, 80, 80), 2, cv2.LINE_AA)
        _, buf = cv2.imencode(".jpg", frame)
        return Response(content=buf.tobytes(), media_type="image/jpeg")
    except Exception:
        raise HTTPException(503, "カメラが利用できません")


# ══════════════════════════════════════════════
# 未登録者 API（Firebase Storage + Firestore）
# ══════════════════════════════════════════════

@app.get("/unknown-faces")
def list_unknown_faces():
    return firebase_client.list_unknown_faces()


@app.get("/unknown-faces/images/{stem}.jpg")
def serve_unknown_image(stem: str):
    """Storage から画像を取得してそのまま返す。"""
    data = firebase_client.get_unknown_face_image(stem)
    if data is None:
        raise HTTPException(404, "画像が見つかりません")
    return Response(content=data, media_type="image/jpeg")


@app.post("/unknown-faces/{stem}/register")
async def register_unknown_face(stem: str, name: str = Form(...)):
    img_bytes = firebase_client.get_unknown_face_image(stem)
    if img_bytes is None:
        raise HTTPException(404, "写真が見つかりません")

    embs = extract_embeddings_from_bytes(img_bytes)
    if not embs:
        raise HTTPException(422, "顔を検出できませんでした。別の写真を試してください。")

    from face_engine import FaceEngine
    avg_emb = FaceEngine.average_embeddings(embs)

    try:
        from firebase_admin import firestore as fs
        db  = firebase_client._init()
        ref = db.collection("members").add({
            "name":       name.strip(),
            "embedding":  avg_emb,
            "photo_url":  "",
            "is_present": False,
            "last_seen":  fs.SERVER_TIMESTAMP,
        })
        member_id = ref[1].id
    except Exception as e:
        raise HTTPException(500, f"保存失敗: {e}")

    firebase_client.delete_unknown_face(stem)
    log.info(f"不明人物を登録: {name} (ID: {member_id})")
    return {"success": True, "member_id": member_id, "name": name}


@app.delete("/unknown-faces/{stem}")
def delete_unknown_face(stem: str):
    firebase_client.delete_unknown_face(stem)
    return {"success": True}


# ══════════════════════════════════════════════
# Daemon 制御（ローカル専用）
# ══════════════════════════════════════════════
_daemon_proc: Optional[subprocess.Popen] = None
_log_buffer: deque = deque(maxlen=500)


def _read_daemon_output(proc: subprocess.Popen):
    try:
        for line in iter(proc.stdout.readline, b""):
            _log_buffer.append(line.decode("utf-8", errors="replace").rstrip())
    except Exception:
        pass


@app.get("/daemon/status")
def daemon_status():
    if IS_CLOUD:
        return {"running": False, "pid": None, "cloud": True}
    running = _daemon_proc is not None and _daemon_proc.poll() is None
    return {"running": running, "pid": _daemon_proc.pid if running else None}


@app.post("/daemon/start")
def daemon_start():
    if IS_CLOUD:
        raise HTTPException(400, "クラウドモードではデーモンを起動できません")
    global _daemon_proc
    if _daemon_proc is not None and _daemon_proc.poll() is None:
        return {"status": "already_running", "pid": _daemon_proc.pid}
    daemon_path = Path(__file__).parent / "daemon.py"
    _daemon_proc = subprocess.Popen(
        [sys.executable, str(daemon_path)],
        cwd    = str(Path(__file__).parent),
        stdout = subprocess.PIPE,
        stderr = subprocess.STDOUT,
    )
    threading.Thread(target=_read_daemon_output, args=(_daemon_proc,), daemon=True).start()
    return {"status": "started", "pid": _daemon_proc.pid}


@app.post("/daemon/stop")
def daemon_stop():
    if IS_CLOUD:
        raise HTTPException(400, "クラウドモードではデーモンを停止できません")
    global _daemon_proc
    if _daemon_proc is None or _daemon_proc.poll() is not None:
        return {"status": "not_running"}
    _daemon_proc.terminate()
    try:
        _daemon_proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        _daemon_proc.kill()
    return {"status": "stopped"}


@app.get("/daemon/logs")
def daemon_logs(offset: int = 0):
    lines = list(_log_buffer)
    return {"lines": lines[offset:], "total": len(lines)}


# ══════════════════════════════════════════════
# フロントエンド静的ファイル（ローカル用）
# ══════════════════════════════════════════════
if not IS_CLOUD and FRONTEND_BUILD.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_BUILD), html=True), name="frontend")
    log.info(f"フロントエンド配信: {FRONTEND_BUILD}")


# ══════════════════════════════════════════════
if __name__ == "__main__":
    host = os.getenv("API_HOST", "0.0.0.0")
    port = int(os.getenv("PORT", os.getenv("API_PORT", "8000")))
    log.info("=" * 50)
    log.info(f"  部室監視システム サーバー起動  ({'クラウド' if IS_CLOUD else 'ローカル'}モード)")
    log.info(f"  http://localhost:{port}")
    log.info("=" * 50)
    uvicorn.run("register_api:app", host=host, port=port, reload=False)
