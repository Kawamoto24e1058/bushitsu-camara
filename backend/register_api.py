"""
部室監視システム — メインサーバー
==================================
FastAPI が以下を一括で担う:
  - REST API (/register, /members, /daemon/*)
  - ビルド済み SvelteKit フロントエンドの静的配信
  - デーモン起動・停止・ログ取得

起動方法:
  python register_api.py
  → http://localhost:8000 でフロントエンドにアクセス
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

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
import uvicorn
import numpy as np
from PIL import Image

log = logging.getLogger(__name__)
logging.basicConfig(
    level   = logging.INFO,
    format  = "%(asctime)s [%(levelname)s] %(message)s",
    handlers= [logging.StreamHandler(sys.stdout)],
)

app = FastAPI(title="部室監視システム", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_BUILD   = Path(__file__).parent.parent / "frontend" / "build"
UNKNOWN_FACES_DIR = Path(__file__).parent / "unknown_faces"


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
    """画像バイト列から全顔の embedding リストを返す。"""
    img   = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    frame = np.array(img)
    return get_engine().get_embeddings(frame)


# ══════════════════════════════════════════════
# Firebase クライアント
# ══════════════════════════════════════════════
def get_db():
    import firebase_admin
    from firebase_admin import credentials, firestore

    cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "serviceAccountKey.json")
    if not os.path.isabs(cred_path):
        cred_path = str(Path(__file__).parent / cred_path)

    if not firebase_admin._apps:
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)

    return firestore.client()


# ══════════════════════════════════════════════
# レスポンスモデル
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


# ══════════════════════════════════════════════
# メンバー API
# ══════════════════════════════════════════════
@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/register", response_model=RegisterResponse)
async def register_member(
    name:   str               = Form(...),
    images: list[UploadFile]  = File(...),   # 複数枚受け付ける
):
    """
    メンバーを登録する。
    複数枚の顔写真を受け取り、embedding を平均して保存。
    """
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
    log.info(f"embedding 取得: {len(all_embeddings)} 枚の平均を使用")

    try:
        from firebase_admin import firestore as fs
        db  = get_db()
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


def _read_runtime_presence() -> dict:
    """daemon.py が書き出す runtime_presence.json を読む。"""
    try:
        if RUNTIME_PRESENCE_PATH.exists():
            return json.loads(RUNTIME_PRESENCE_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"present_member_ids": [], "unknown_present": False}


@app.get("/members", response_model=list[MemberOut])
def get_members():
    try:
        db      = get_db()
        docs    = db.collection("members").stream()
        runtime = _read_runtime_presence()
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

        # 不明人物が在室中なら末尾に追加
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
        get_db().collection("members").document(member_id).delete()
        return {"success": True}
    except Exception as e:
        raise HTTPException(500, str(e))


import asyncio
from fastapi import Request

# ══════════════════════════════════════════════
# カメラ MJPEG ストリーム
# ══════════════════════════════════════════════
CURRENT_FRAME_PATH    = Path(__file__).parent / "current_frame.jpg"
ZONE_CONFIG_PATH      = Path(__file__).parent / "zone_config.json"
RUNTIME_PRESENCE_PATH = Path(__file__).parent / "runtime_presence.json"

def _offline_frame() -> bytes:
    """daemon 未起動時に返すプレースホルダーフレーム。"""
    try:
        import cv2, numpy as np
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(frame, "Daemon offline", (120, 220),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4, (80, 80, 80), 2, cv2.LINE_AA)
        cv2.putText(frame, "Go to [System Control] and start daemon",
                    (30, 270), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (60, 60, 60), 1, cv2.LINE_AA)
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return buf.tobytes()
    except Exception:
        return b""

@app.get("/stream")
async def mjpeg_stream():
    """
    daemon が書き出す current_frame.jpg を MJPEG ストリームとして配信する。
    daemon 未起動時はオフライン画面を返す。
    """
    _offline = _offline_frame()

    async def generate():
        while True:
            if CURRENT_FRAME_PATH.exists():
                try:
                    data = CURRENT_FRAME_PATH.read_bytes()
                except Exception:
                    data = _offline
            else:
                data = _offline

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + data + b"\r\n"
            )
            await asyncio.sleep(0.067)   # 約15fps

    return StreamingResponse(
        generate(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ══════════════════════════════════════════════
# ゾーン設定 API
# ══════════════════════════════════════════════

@app.get("/setup/doorzone")
def get_doorzone():
    """現在のドアゾーン設定を返す。未設定なら {"zone": null}。"""
    if ZONE_CONFIG_PATH.exists():
        try:
            return json.loads(ZONE_CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"zone": None}


@app.post("/setup/doorzone")
async def save_doorzone(request: Request):
    """ドアゾーン設定を保存する。{"zone": {x,y,w,h,img_w,img_h}} を受け取る。"""
    data = await request.json()
    ZONE_CONFIG_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.info(f"ドアゾーン設定を保存: {data.get('zone')}")
    return {"success": True}


@app.delete("/setup/doorzone")
def delete_doorzone():
    """ドアゾーン設定を削除（リセット）する。"""
    ZONE_CONFIG_PATH.unlink(missing_ok=True)
    return {"success": True}


@app.get("/setup/snapshot")
def get_snapshot():
    """
    現在のカメラフレームを 1 枚 JPEG で返す。
    ドアゾーン設定 UI のスナップショット取得に使う。
    """
    if CURRENT_FRAME_PATH.exists():
        return FileResponse(str(CURRENT_FRAME_PATH), media_type="image/jpeg")

    # daemon 未起動時はオフラインフレームを返す
    try:
        import cv2, numpy as np
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(frame, "Camera offline", (140, 240),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.2, (80, 80, 80), 2, cv2.LINE_AA)
        _, buf = cv2.imencode(".jpg", frame)
        from fastapi.responses import Response
        return Response(content=buf.tobytes(), media_type="image/jpeg")
    except Exception:
        raise HTTPException(503, "カメラが利用できません")


# ══════════════════════════════════════════════
# 未登録者 API
# ══════════════════════════════════════════════
@app.get("/unknown-faces")
def list_unknown_faces():
    """不明人物の写真一覧を返す。"""
    if not UNKNOWN_FACES_DIR.exists():
        return []
    result = []
    for json_path in sorted(UNKNOWN_FACES_DIR.glob("*.json"), reverse=True):
        try:
            meta = json.loads(json_path.read_text(encoding="utf-8"))
            jpg  = UNKNOWN_FACES_DIR / meta["image"]
            if jpg.exists():
                result.append({
                    "id":        meta["id"],
                    "timestamp": meta["timestamp"],
                    "image_url": f"/unknown-faces/images/{meta['image']}",
                    "stem":      json_path.stem,
                })
        except Exception:
            pass
    return result


@app.get("/unknown-faces/images/{filename}")
def serve_unknown_image(filename: str):
    """不明人物の顔写真を返す。"""
    path = UNKNOWN_FACES_DIR / filename
    if not path.exists() or not path.suffix.lower() == ".jpg":
        raise HTTPException(404, "画像が見つかりません")
    return FileResponse(str(path))


@app.post("/unknown-faces/{stem}/register")
async def register_unknown_face(stem: str, name: str = Form(...)):
    """
    不明人物の保存写真から embedding を抽出してメンバー登録する。
    """
    jpg_path = UNKNOWN_FACES_DIR / f"{stem}.jpg"
    if not jpg_path.exists():
        raise HTTPException(404, "写真が見つかりません")

    img_bytes = jpg_path.read_bytes()
    embs = extract_embeddings_from_bytes(img_bytes)
    if not embs:
        raise HTTPException(422, "顔を検出できませんでした。別の写真を試してください。")

    from face_engine import FaceEngine
    avg_emb = FaceEngine.average_embeddings(embs)

    try:
        from firebase_admin import firestore as fs
        db  = get_db()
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

    # 登録済みなので unknown_faces から削除
    jpg_path.unlink(missing_ok=True)
    json_path = UNKNOWN_FACES_DIR / f"{stem}.json"
    json_path.unlink(missing_ok=True)

    log.info(f"不明人物を登録: {name} (ID: {member_id})")
    return {"success": True, "member_id": member_id, "name": name}


@app.delete("/unknown-faces/{stem}")
def delete_unknown_face(stem: str):
    """不明人物の写真を削除する。"""
    for ext in [".jpg", ".json"]:
        p = UNKNOWN_FACES_DIR / f"{stem}{ext}"
        p.unlink(missing_ok=True)
    return {"success": True}


# ══════════════════════════════════════════════
# Daemon 制御
# ══════════════════════════════════════════════
_daemon_proc: Optional[subprocess.Popen] = None
_log_buffer: deque = deque(maxlen=500)   # 直近500行を保持


def _read_daemon_output(proc: subprocess.Popen):
    """daemon の stdout/stderr を読んで _log_buffer に積む。"""
    try:
        for line in iter(proc.stdout.readline, b""):
            text = line.decode("utf-8", errors="replace").rstrip()
            _log_buffer.append(text)
    except Exception:
        pass


@app.get("/daemon/status")
def daemon_status():
    running = _daemon_proc is not None and _daemon_proc.poll() is None
    return {"running": running, "pid": _daemon_proc.pid if running else None}


@app.post("/daemon/start")
def daemon_start():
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
    # 別スレッドで出力を読む
    threading.Thread(
        target=_read_daemon_output, args=(_daemon_proc,), daemon=True
    ).start()

    log.info(f"daemon 起動: PID {_daemon_proc.pid}")
    return {"status": "started", "pid": _daemon_proc.pid}


@app.post("/daemon/stop")
def daemon_stop():
    global _daemon_proc
    if _daemon_proc is None or _daemon_proc.poll() is not None:
        return {"status": "not_running"}
    _daemon_proc.terminate()
    try:
        _daemon_proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        _daemon_proc.kill()
    log.info("daemon 停止")
    return {"status": "stopped"}


@app.get("/daemon/logs")
def daemon_logs(offset: int = 0):
    """
    daemon のログ行を返す。
    offset: すでに受け取った行数。差分だけ返す。
    """
    lines = list(_log_buffer)
    return {
        "lines":  lines[offset:],
        "total":  len(lines),
    }


# ══════════════════════════════════════════════
# フロントエンド静的ファイル配信（最後に追加）
# ══════════════════════════════════════════════
if FRONTEND_BUILD.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_BUILD), html=True),
        name="frontend",
    )
    log.info(f"フロントエンド配信: {FRONTEND_BUILD}")
else:
    log.warning(f"フロントエンドビルドが見つかりません: {FRONTEND_BUILD}")
    log.warning("  → frontend/ で npm run build を実行してください")


# ══════════════════════════════════════════════
if __name__ == "__main__":
    host = os.getenv("API_HOST", "0.0.0.0")
    port = int(os.getenv("API_PORT", "8000"))
    log.info("=" * 50)
    log.info(f"  部室監視システム サーバー起動")
    log.info(f"  http://localhost:{port}")
    log.info("=" * 50)
    uvicorn.run("register_api:app", host=host, port=port, reload=False)
