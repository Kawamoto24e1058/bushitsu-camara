"""
Discord Webhook 通知モジュール (Step 2)
========================================
入退室イベントを Discord の指定チャンネルに通知する。
"""

import os
import json
import logging
import urllib.request
import urllib.error
from datetime import datetime

log = logging.getLogger(__name__)

def _get_webhook_url() -> str:
    """毎回 os.getenv から読む（実行中に .env を更新しても反映される）。"""
    return os.getenv("DISCORD_WEBHOOK_URL", "")


def _is_configured() -> bool:
    url = _get_webhook_url()
    if not url or url.startswith("https://discord.com/api/webhooks/YOUR"):
        log.warning("DISCORD_WEBHOOK_URL が設定されていません。.env を確認してください。")
        return False
    return True


def _post(payload: dict) -> bool:
    """Discord Webhook に JSON を POST する。成功なら True を返す。"""
    if not _is_configured():
        return False
    url = _get_webhook_url()
    try:
        data = json.dumps(payload).encode("utf-8")
        req  = urllib.request.Request(
            url,
            data    = data,
            headers = {
                "Content-Type": "application/json",
                "User-Agent":   "DiscordBot (https://discord.com, 10)",
            },
            method  = "POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            ok = resp.status in (200, 204)
            if not ok:
                log.warning(f"Discord Webhook レスポンス: {resp.status}")
            return ok
    except urllib.error.URLError as e:
        log.warning(f"Discord Webhook 送信失敗: {e}")
        return False


# ──────────────────────────────────────────────
# 通知メソッド
# ──────────────────────────────────────────────

def notify_entry(name: str = "不明な人物") -> bool:
    """
    入室通知を送信する。
    Step 2: name="不明な人物"
    Step 3: name=認識したメンバー名
    """
    now  = datetime.now().strftime("%H:%M")
    text = f"🟢 **{name}** が入室しました　`{now}`"
    log.info(f"Discord 通知送信: {text}")
    return _post({"content": text})


def notify_departure(name: str = "不明な人物") -> bool:
    """
    退室通知を送信する。
    """
    now  = datetime.now().strftime("%H:%M")
    text = f"🔴 **{name}** が退室しました　`{now}`"
    log.info(f"Discord 通知送信: {text}")
    return _post({"content": text})


def notify_test() -> bool:
    """
    動作確認用のテスト通知を送信する。
    実行方法: python discord_notifier.py
    """
    now  = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = f"✅ 部室監視システム — 接続テスト成功　`{now}`"
    return _post({"content": text})


# ──────────────────────────────────────────────
# 単体テスト用エントリーポイント
# ──────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    log.info(f"Webhook URL: {_get_webhook_url()[:60]}...")

    print("Discord Webhook テスト送信中...")
    ok = notify_test()
    if ok:
        print("✅ 送信成功！Discord を確認してください。")
        sys.exit(0)
    else:
        print("❌ 送信失敗。.env の DISCORD_WEBHOOK_URL を確認してください。")
        sys.exit(1)
