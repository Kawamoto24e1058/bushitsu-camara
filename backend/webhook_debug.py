"""Webhook 疎通確認スクリプト"""
import os, json, urllib.request, urllib.error
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
print(f"URL 長さ  : {len(url)}")
print(f"URL 先頭  : {url[:80]}")
print(f"URL 末尾  : [{url[-5:]}]")   # スペース・改行が混入していないか確認
print()

payload = json.dumps({"content": "テスト"}).encode("utf-8")
req = urllib.request.Request(url, data=payload,
      headers={"Content-Type": "application/json",
               "User-Agent": "DiscordBot (https://discord.com, 10)"}, method="POST")
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        print(f"✅ 成功: HTTP {r.status}")
except urllib.error.HTTPError as e:
    body = e.read().decode("utf-8", errors="replace")
    print(f"❌ HTTP {e.code} {e.reason}")
    print(f"レスポンス本文: {body}")
except Exception as e:
    print(f"❌ エラー: {e}")
