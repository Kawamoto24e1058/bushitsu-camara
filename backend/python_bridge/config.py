"""
設定ファイル（環境変数から読み込む）
"""
import os

# ─── カメラ ───
CAMERA_INDEX: int = int(os.environ.get("CAMERA_INDEX", "0"))

# ─── 判定閾値 ───
PRESENCE_THRESHOLD_SEC: float = float(os.environ.get("PRESENCE_THRESHOLD_SEC", "30"))
ABSENCE_THRESHOLD_SEC:  float = float(os.environ.get("ABSENCE_THRESHOLD_SEC",  "600"))
CONFIDENCE_THRESHOLD:   float = float(os.environ.get("CONFIDENCE_THRESHOLD",   "0.80"))

# ─── Firebase ───
FIREBASE_CREDENTIALS_PATH: str = os.environ.get(
    "FIREBASE_CREDENTIALS_PATH", "serviceAccountKey.json"
)

# ─── Discord ───
DISCORD_WEBHOOK_URL: str = os.environ.get("DISCORD_WEBHOOK_URL", "")

# ─── API サーバー ───
API_HOST: str = os.environ.get("API_HOST", "0.0.0.0")
API_PORT: int = int(os.environ.get("API_PORT", "8000"))
