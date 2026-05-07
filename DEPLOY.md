# デプロイ手順

このシステムは **フロントエンド（Vercel）** と **バックエンド（手元の Windows PC）** に分けてデプロイします。

```
ブラウザ  →  Vercel (SvelteKit 静的ビルド)
                 ↓ API リクエスト
         Cloudflare Tunnel  →  自宅 PC (FastAPI + カメラ)
```

---

## 1. 事前準備

### 環境変数ファイルの作成
```bash
cp .env.example .env
```
`.env` を開いて各値を設定してください（Firebase・Discord・カメラ番号など）。

> **重要**: `.env` と `backend/serviceAccountKey.json` は絶対に Git にコミットしないでください。  
> `.gitignore` で除外済みです。

---

## 2. バックエンドを公開する（Cloudflare Tunnel）

Vercel にデプロイしたフロントエンドが自宅 PC の API を叩けるよう、  
Cloudflare Tunnel で PC のポート 8000 を外部公開します。

### インストール（初回のみ）
```powershell
# Windows: winget でインストール
winget install --id Cloudflare.cloudflared
```

### トンネルを起動
```powershell
cloudflared tunnel --url http://localhost:8000
```

起動すると以下のような URL が発行されます：
```
https://xxxx-xxxx-xxxx.trycloudflare.com
```

この URL を控えておいてください（次のステップで使います）。

> **注意**: `trycloudflare.com` の URL は起動のたびに変わります。  
> 固定 URL が必要な場合は Cloudflare アカウントを作成して Named Tunnel を使ってください。

---

## 3. フロントエンドを Vercel にデプロイ

### 3-1. Vercel プロジェクトの設定

1. [vercel.com](https://vercel.com) で GitHub リポジトリを連携
2. **Framework Preset**: `SvelteKit` を選択
3. **Root Directory**: `frontend` を指定
4. **Build Command**: `npm run build`（デフォルトのまま）
5. **Output Directory**: `build`

### 3-2. 環境変数を Vercel に設定

Vercel ダッシュボード → プロジェクト → **Settings → Environment Variables** で以下を追加：

| キー | 値 |
|------|----|
| `VITE_API_BASE_URL` | `https://xxxx-xxxx-xxxx.trycloudflare.com`（手順 2 で発行された URL） |
| `VITE_FIREBASE_API_KEY` | Firebase の値 |
| `VITE_FIREBASE_AUTH_DOMAIN` | Firebase の値 |
| `VITE_FIREBASE_PROJECT_ID` | Firebase の値 |
| `VITE_FIREBASE_STORAGE_BUCKET` | Firebase の値 |
| `VITE_FIREBASE_MESSAGING_SENDER_ID` | Firebase の値 |
| `VITE_FIREBASE_APP_ID` | Firebase の値 |

### 3-3. デプロイ実行

```bash
# main ブランチに push すると Vercel が自動デプロイします
git push origin main
```

---

## 4. GitHub へのコミット手順

```bash
# 機密ファイルが含まれていないか確認
git status
git diff --name-only HEAD

# ステージング
git add .

# コミット前に除外されているか確認（以下が表示されなければ OK）
git ls-files --others --ignored --exclude-standard

# コミット & プッシュ
git commit -m "feat: deploy configuration"
git push origin main
```

> **コミット前チェックリスト**
> - [ ] `.env` がステージングに含まれていない
> - [ ] `backend/serviceAccountKey.json` がステージングに含まれていない
> - [ ] `backend/unknown_faces/` がステージングに含まれていない

---

## 5. 起動手順（デプロイ後の日常運用）

1. PC で Cloudflare Tunnel を起動
   ```powershell
   cloudflared tunnel --url http://localhost:8000
   ```
2. 発行された URL を Vercel の `VITE_API_BASE_URL` に更新して再デプロイ
   （Named Tunnel を使えばこの手順は不要）
3. `起動.bat` をダブルクリックしてシステムトレイアプリを起動
4. Vercel の URL をブラウザで開く

---

## 6. ローカル開発

```bash
# バックエンド起動
cd backend
python register_api.py &
python daemon.py

# フロントエンド起動（別ターミナル）
cd frontend
npm install
npm run dev
```

フロントエンドは `http://localhost:5173` で起動します。  
Vite のプロキシ設定により `/stream`, `/members` などは自動的に `localhost:8000` に転送されます。
