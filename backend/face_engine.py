"""
顔認識エンジン — insightface (RetinaFace + ArcFace)
====================================================
DeepFace の代わりに insightface を使う。
- 検出器: RetinaFace（距離・小顔でも高精度）
- 認識:   ArcFace buffalo_l（業務レベルの精度）
- 類似度: コサイン類似度（正規化済み embedding 同士）

ArcFace の目安:
  同一人物: cosine similarity > 0.35
  別人物 : cosine similarity < 0.25
"""

import logging
import numpy as np
from typing import Optional

log = logging.getLogger(__name__)

_engine_instance = None   # シングルトン


class FaceEngine:
    def __init__(self):
        log.info("insightface モデルを初期化中 (buffalo_l)...")
        from insightface.app import FaceAnalysis
        import onnxruntime as ort

        available = ort.get_available_providers()
        log.info(f"ONNX Runtime プロバイダ: {available}")

        use_gpu = "CUDAExecutionProvider" in available
        providers = (
            ["CUDAExecutionProvider", "CPUExecutionProvider"]
            if use_gpu else
            ["CPUExecutionProvider"]
        )
        ctx_id = 0 if use_gpu else -1

        self._app = FaceAnalysis(name="buffalo_l", providers=providers)
        self._app.prepare(ctx_id=ctx_id, det_size=(640, 640))

        log.info(f"insightface 初期化完了 ({'GPU' if use_gpu else 'CPU'} モード)")

    # ── 検出 ──────────────────────────────────────
    def get_faces(self, frame: np.ndarray) -> list:
        """RetinaFace で全顔オブジェクトを返す。"""
        try:
            return self._app.get(frame)
        except Exception as e:
            log.debug(f"顔取得エラー: {e}")
            return []

    def detect_count(self, frame: np.ndarray) -> int:
        """フレーム内の顔の数を返す。"""
        return len(self.get_faces(frame))

    def get_embeddings(self, frame: np.ndarray) -> list[list[float]]:
        """512 次元 ArcFace embedding のリストを返す。"""
        faces = self.get_faces(frame)
        embs = []
        for face in faces:
            if face.embedding is not None:
                embs.append(face.normed_embedding.tolist())  # L2 正規化済み
        return embs

    def get_faces_with_info(self, frame: np.ndarray) -> list[dict]:
        """
        顔ごとに {"bbox": [x1,y1,x2,y2], "embedding": [...]} を返す。
        ゾーン判定・複数人追跡で使用する。
        embedding が取れなかった顔はスキップ。
        """
        faces = self.get_faces(frame)
        result = []
        for face in faces:
            if face.normed_embedding is None:
                continue
            result.append({
                "bbox":      face.bbox.tolist(),          # [x1, y1, x2, y2]
                "embedding": face.normed_embedding.tolist(),
                "score":     float(face.det_score) if hasattr(face, "det_score") else 1.0,
            })
        return result

    # ── 照合 ──────────────────────────────────────
    @staticmethod
    def cosine_sim(a: list[float], b: list[float]) -> float:
        va = np.array(a, dtype=np.float32)
        vb = np.array(b, dtype=np.float32)
        # normed_embedding は既に正規化済みなので内積がそのままコサイン類似度
        return float(np.dot(va, vb))

    def find_best_match(
        self,
        embedding: list[float],
        members: list[dict],
        threshold: float = 0.35,
    ) -> Optional[dict]:
        """
        登録メンバーの中から最も類似度が高い人物を返す。
        threshold を下回る場合は None（未登録の人物）。
        """
        if not members or not embedding:
            return None

        best_sim    = -1.0
        best_member = None

        for member in members:
            emb = member.get("embedding")
            if not emb:
                continue
            sim = self.cosine_sim(embedding, emb)
            log.debug(f"  {member['name']}: similarity={sim:.4f}")
            if sim > best_sim:
                best_sim    = sim
                best_member = member

        if best_member and best_sim >= threshold:
            return {
                "id":         best_member["id"],
                "name":       best_member["name"],
                "similarity": round(best_sim, 4),
            }
        log.info(f"照合なし (最高類似度={best_sim:.4f} < 閾値={threshold})")
        return None

    # ── 平均 embedding（複数枚登録用）──────────────
    @staticmethod
    def average_embeddings(embeddings: list[list[float]]) -> list[float]:
        """複数の embedding を平均して正規化して返す。"""
        arr = np.array(embeddings, dtype=np.float32)
        avg = arr.mean(axis=0)
        avg /= (np.linalg.norm(avg) + 1e-8)
        return avg.tolist()


def get_engine() -> FaceEngine:
    """シングルトンで FaceEngine を返す。"""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = FaceEngine()
    return _engine_instance
