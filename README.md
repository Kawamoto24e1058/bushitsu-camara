# 部室監視システム

Mac のインカメラで部室の入退室を自動判定し、Discord へテキスト通知するシステムです。

## アーキテクチャ概要

```
┌──────────────────────────────────────────────────────┐
│  SvelteKit フロントエンド (localhost:5173)            │
│  ・メンバー登録画面 /register                         │
│  ・在室ダッシュボード / と /dashboard                 │
└──────────────┬───────────────────────────────────────┘
               │ REST API (multipart/form-data)
               ▼
┌──────────────────────────────────────────────────────┐
│  FastAPI 登録 API (localhost:8000)                    │
│  ・顔特徴量抽出 (face_recognition)                   │
│  ・Firestore へ保存                                   │
└──────────────┬───────────────────────────────────────┘
               │ firebase-admin SDK
               ▼
┌──────────────────────────────────────────────────────┐
│  Firebase Firestore                                   │
│  Collection: members                                 │
│  { id, name, embedding[], status, last_seen }        │
└──────────────┬───────────────────────────────────────┘
               │ firebase-admin SDK
               ▼
┌──────────────────────────────────────────────────────┐
│  Mojo 監視デーモン（バックグラウンドプロセス）        │
│  ・OpenCV でカメラ映像取得（描画なし）               │
│  ・遅延判定：30秒継続検知 → 入室確定                 │
│  ・退室判定：10分間未検知 → 退室                     │
│  ・Discord Webhook へ通知                            │
└──────────────────────────────────────────────────────┘
```

## ディレクトリ構成

```
部室入室/
├── .env.example                  # 環境変数テンプレート
├── backend/
│   ├── requirements.txt          # Python 依存パッケージ
│   ├── daemon/                   # Mojo 監視デーモン
│   │   ├── main.mojo             # エントリーポイント
│   │   ├── face_engine.mojo      # 顔検出・特徴量抽出
│   │   ├── presence_tracker.mojo # 遅延判定ロジック
│   │   ├── firebase_client.mojo  # Firestore ラッパー
│   │   └── discord_notifier.mojo # Discord 通知ラッパー
│   ├── api/
│   │   └── server.py             # FastAPI 登録 API サーバー
│   └── python_bridge/            # Mojo から呼ばれる Python 実装
│       ├── config.py
│       ├── camera_bridge.py      # OpenCV カメラアクセス
│       ├── face_engine.py        # face_recognition ラッパー
│       ├── firebase_client_impl.py
│       ├── discord_notifier_impl.py
│       └── presence_tracker_impl.py
└── frontend/                     # SvelteKit アプリ
    ├── package.json
    ├── svelte.config.js
    ├── tailwind.config.js
    ├── vite.config.ts
    └── src/
        ├── app.html
        ├── app.css
        ├── lib/
        │   ├── api.ts            # バックエンド API クライアント
        │   └── firebase.ts       # Firestore リアルタイムリスナー
        └── routes/
            ├── +layout.svelte    # 共通ナビゲーション
            ├── +page.svelte      # ダッシュボード（トップ）
            ├── register/
            │   └── +page.svelte  # メンバー登録画面
            └── dashboard/
                └── +page.svelte  # 詳細在室一覧
```

## セットアップ

### 前提条件
- **Windows 10/11** または macOS / Linux（ゲーミングPCはWindowsで動作確認）
- Python 3.11+
- Node.js 20+
- Firebase プロジェクト
- Discord サーバー（Webhook URL）

> **Mojoについて**: デーモンは `backend/daemon.py`（Python版）を使います。
> Mojo は Windows 未対応のため、`.mojo` ファイルは参照用として残しています。

### 1. 環境変数の設定

**Windows:**
```powershell
copy .env.example .env
# メモ帳などで .env を編集して各キーを設定
notepad .env
```

**Mac/Linux:**
```bash
cp .env.example .env
```

### 2. バックエンドのセットアップ

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements.txt

# Firebase サービスアカウントキーを配置
copy %USERPROFILE%\Downloads\serviceAccountKey.json .

# 登録 API の起動
python api/server.py
```

**Mac/Linux:**
```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ~/Downloads/serviceAccountKey.json .
python api/server.py
```

### 3. 監視デーモンの起動（別ターミナルで）

**Windows:**
```powershell
cd backend
.venv\Scripts\Activate.ps1
python daemon.py
```

**Mac/Linux:**
```bash
cd backend
source .venv/bin/activate
python daemon.py
```

### 4. フロントエンドのセットアップ
```bash
cd frontend
npm install
npm run dev
```

## 主要パラメータ

| 変数名 | デフォルト | 説明 |
|--------|-----------|------|
| `PRESENCE_THRESHOLD_SEC` | 30 | 入室確定までの継続検知秒数 |
| `ABSENCE_THRESHOLD_SEC`  | 600 | 退室判定までの未検知秒数（10分）|
| `CONFIDENCE_THRESHOLD`   | 0.80 | 顔照合の信頼度閾値（80%）|
| `CAMERA_INDEX`           | 0 | カメラデバイス番号 |

## Firestore データ構造

```json
// Collection: members / Document: {auto-id}
{
  "name":      "田中 太郎",
  "embedding": [0.012, -0.034, ...],  // 128次元ベクトル
  "status":    true,                   // true = 在室
  "last_seen": Timestamp
}
```
