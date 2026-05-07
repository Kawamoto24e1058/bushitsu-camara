"""
メンバー登録 API サーバー（FastAPI）
SvelteKit フロントエンドから呼び出される REST API。
Mojo デーモンとは独立したプロセスとして起動する。
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../python_bridge"))

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import uvicorn

import face_engine as fe
import firebase_client_impl as fb

app = FastAPI(title="部室監視システム - 登録API", version="1.0.0")

# CORS（SvelteKit dev server: localhost:5173 を許可）
app.add_middleware(
    CORSMiddleware,
    allow_origins     = [
        "http://localhost:5173",
        "http://localhost:4173",
        os.environ.get("FRONTEND_ORIGIN", ""),
    ],
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)


# ─────────────────────────────────────────────
# スキーマ
# ─────────────────────────────────────────────

class RegisterResponse(BaseModel):
    success:   bool
    member_id: Optional[str] = None
    message:   str


class MemberResponse(BaseModel):
    id:        str
    name:      str
    status:    bool
    last_seen: Optional[str] = None


# ─────────────────────────────────────────────
# エンドポイント
# ─────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/api/register", response_model=RegisterResponse)
async def register_member(
    name:   str         = Form(...),
    images: list[UploadFile] = File(...),
):
    """
    メンバー登録エンドポイント。
    - name: メンバーの名前
    - images: 顔画像（複数枚）

    複数フレームから特徴量を抽出・平均化してFirestoreに保存する。
    """
    if not name.strip():
        raise HTTPException(status_code=400, detail="名前を入力してください")
    if not images:
        raise HTTPException(status_code=400, detail="画像を1枚以上アップロードしてください")

    embeddings = []
    for img_file in images:
        img_bytes = await img_file.read()
        emb = fe.extract_single_embedding(img_bytes)
        if emb is not None:
            embeddings.append(emb)

    if not embeddings:
        raise HTTPException(
            status_code=422,
            detail="アップロードされた画像から顔を検出できませんでした。正面からの顔写真を使用してください。"
        )

    # 複数フレームを平均化して精度向上
    final_embedding = fe.average_embeddings(embeddings) if len(embeddings) > 1 else embeddings[0]

    member_id = fb.save_member(name.strip(), final_embedding)

    return RegisterResponse(
        success   = True,
        member_id = member_id,
        message   = f"「{name}」を登録しました（{len(embeddings)}フレームから特徴量を抽出）",
    )


@app.get("/api/members", response_model=list[MemberResponse])
def get_members():
    """登録済みメンバー一覧を返す"""
    members = fb.load_members()
    return [
        MemberResponse(
            id        = m["id"],
            name      = m["name"],
            status    = m.get("status", False),
            last_seen = str(m.get("last_seen", "")) if m.get("last_seen") else None,
        )
        for m in members
    ]


@app.get("/api/members/{member_id}", response_model=MemberResponse)
def get_member(member_id: str):
    """指定 ID のメンバー情報を返す"""
    try:
        m = fb.get_member(member_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return MemberResponse(
        id        = m["id"],
        name      = m["name"],
        status    = m.get("status", False),
        last_seen = str(m.get("last_seen", "")) if m.get("last_seen") else None,
    )


@app.post("/api/extract-embedding")
async def extract_embedding(image: UploadFile = File(...)):
    """
    画像から特徴量ベクトルを抽出してそのまま返す。
    SvelteKit 側でリアルタイムプレビューに使用する。
    """
    img_bytes = await image.read()
    emb = fe.extract_single_embedding(img_bytes)
    if emb is None:
        raise HTTPException(status_code=422, detail="顔を検出できませんでした")
    return {"embedding": emb, "dimensions": len(emb)}


if __name__ == "__main__":
    port = int(os.environ.get("API_PORT", "8000"))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=False)
