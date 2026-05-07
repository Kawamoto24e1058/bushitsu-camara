"""
Discord 通知実装（Python）
Webhook URL に JSON を POST してテキスト通知を送る。
"""

import os
import json
import urllib.request
import urllib.error
from datetime import datetime


WEBHOOK_URL: str = os.environ.get("DISCORD_WEBHOOK_URL", "")


def _build_embed(
    title:       str,
    description: str,
    color:       int,
    footer:      str = "",
) -> dict:
    """Discord Embed オブジェクトを生成する"""
    embed: dict = {
        "title":       title,
        "description": description,
        "color":       color,
        "timestamp":   datetime.utcnow().isoformat(),
    }
    if footer:
        embed["footer"] = {"text": footer}
    return embed


def post_webhook(payload: dict) -> None:
    """Discord Webhook に JSON をPOSTする"""
    if not WEBHOOK_URL:
        print("[WARNING] DISCORD_WEBHOOK_URL が設定されていません")
        return

    data = json.dumps(payload).encode("utf-8")
    req  = urllib.request.Request(
        WEBHOOK_URL,
        data    = data,
        headers = {"Content-Type": "application/json"},
        method  = "POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status not in (200, 204):
                print(f"[ERROR] Discord Webhook レスポンス: {resp.status}")
    except urllib.error.URLError as e:
        print(f"[ERROR] Discord Webhook 送信失敗: {e}")


# ─────────────────────────────────────────────
# 通知メソッド
# ─────────────────────────────────────────────

def notify_entry(name: str, confidence: float) -> None:
    """
    入室通知を送信する。
    Embed カラー: 緑 (0x2ECC71)
    """
    conf_pct = round(confidence * 100, 1)
    embed    = _build_embed(
        title       = f"🟢 入室通知",
        description = f"**{name}** が入室しました",
        color       = 0x2ECC71,
        footer      = f"信頼度: {conf_pct}%",
    )
    post_webhook({"embeds": [embed]})


def notify_departure(name: str) -> None:
    """
    退室通知を送信する。
    Embed カラー: 赤 (0xE74C3C)
    """
    embed = _build_embed(
        title       = f"🔴 退室通知",
        description = f"**{name}** が退室しました",
        color       = 0xE74C3C,
    )
    post_webhook({"embeds": [embed]})


def notify_unknown_face(confidence: float) -> None:
    """
    未登録人物が長時間滞在している場合の警告通知。
    Embed カラー: 黄 (0xF39C12)
    """
    conf_pct = round(confidence * 100, 1)
    embed    = _build_embed(
        title       = "⚠️ 未登録人物を検知",
        description = "登録されていない人物が長時間滞在しています。",
        color       = 0xF39C12,
        footer      = f"最大類似度: {conf_pct}%",
    )
    post_webhook({"embeds": [embed]})
