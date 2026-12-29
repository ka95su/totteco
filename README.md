# Totteco — NAS向けダウンロードマネージャー
<img width="1040" height="844" alt="image" src="https://github.com/user-attachments/assets/4df5d4a9-4d51-4c98-bd35-2afd9d269730" />


UGREEN NAS 上で Docker Compose により動作する **Totteco** — yt-dlp ベースのダウンロードジョブ管理 Web アプリです。

個人の NAS / 自宅サーバ向けのツールです。商用の技術的回避ツールとしての提供ではありません。

## 機能

- URL からダウンロードジョブを登録（YouTube 以外の yt-dlp 対応サイトも可）
- **URL 入力時に利用可能なフォーマットを自動取得**（推奨プリセット + 詳細一覧）
- キュー管理と最大同時実行数の制御
- リアルタイム進捗・速度・ETA 表示（SSE）
- キャンセル・再試行・完了ファイルの削除
- **生放送の最初から録画**（`--live-from-start`、配信中のみ有効）
- 保存先ディレクトリの選択
- **日本語 UI**（サイドバー付き：ホーム / 履歴 / ログ / Swagger / 設定）
- **起動時 yt-dlp 自動更新**（`pip install -U yt-dlp`）

## 構成

Docker Compose で frontend / backend を起動し、ブラウザから VPN 経由でアクセスする構成です。ジョブは SQLite に保存され、Worker が yt-dlp でダウンロードします。

### ディレクトリ構成

```text
Totteco/
├── docker-compose.yml
├── .env.example
├── README.md
├── LICENSE
├── frontend/                 # Vue 3 + TypeScript + Vite + nginx
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── package.json
│   └── src/
│       ├── api/              # API クライアント
│       ├── components/       # DownloadForm, JobCard, JobList 等
│       ├── composables/      # useDownloads（一覧 + SSE）
│       ├── layouts/
│       ├── router/
│       ├── views/            # Home / History / Logs / Swagger / Settings
│       └── utils/
├── backend/                  # FastAPI + Worker + SQLite
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── db/               # models, session
│       ├── schemas/
│       ├── api/              # downloads, preview, events, logs, settings, media
│       ├── services/         # downloader, settings_service, log_buffer 等
│       └── worker/manager.py # asyncio Worker + EventBroadcaster
├── data/                     # SQLite（volume）
│   └── .gitkeep
└── downloads/                # ローカル開発用（gitignore）
```

### アーキテクチャ

```mermaid
flowchart TB
  Browser["Browser_PC_Smartphone"]
  Tailscale["Tailscale_VPN"]
  Frontend["Frontend_Vue3_nginx"]
  Backend["Backend_FastAPI"]
  Worker["WorkerManager_asyncio"]
  SQLite["SQLite_jobs.db"]
  YtDlp["yt-dlp_subprocess"]
  FFmpeg["FFmpeg"]
  Downloads["downloads_NAS_volume"]

  Browser --> Tailscale --> Frontend
  Frontend -->|"REST_and_SSE"| Backend
  Backend --> SQLite
  Backend --> Worker
  Worker -->|"Semaphore_N"| YtDlp
  YtDlp --> FFmpeg
  YtDlp --> Downloads
  Worker -->|"progress_update"| SQLite
  Backend -->|"SSE_broadcast"| Frontend
```

### ジョブの流れ

```mermaid
sequenceDiagram
  participant UI as Browser
  participant API as FastAPI
  participant Q as Queue_SQLite
  participant W as Worker_yt-dlp
  UI->>API: POST_/api/downloads
  API->>Q: status_QUEUED
  API-->>UI: SSE_job_updated
  W->>Q: claim_DOWNLOADING
  W-->>UI: SSE_progress
  W->>Q: COMPLETED_or_FAILED
  W-->>UI: SSE_job_updated
```

スタック: Vue 3 + nginx / FastAPI + Worker / SQLite / yt-dlp / FFmpeg

## 画面構成

| 画面 | 内容 |
|---|---|
| ホーム | URL 入力・フォーマット選択・進行中のジョブ（ダウンロード中 / キュー / 最近のダウンロード） |
| 履歴 | 完了・失敗・キャンセル済みの一覧（検索・フィルタ付き） |
| ログ | アプリログ / ジョブ別 yt-dlp 出力 |
| Swagger | OpenAPI（FastAPI `/docs`） |
| 設定 | 同時実行数・fragment 並列数・デフォルト保存先 |

## フォーマット選択

URL を入力すると、yt-dlp が利用可能なフォーマットを取得し、以下から選択できます。

**推奨プリセット:**
- 1080p以下 最高画質（推奨） — `bv*[height<=1080]+ba/b`
- 720p以下 最高画質
- 最高画質（制限なし）
- 一体型ベスト
- 音声のみ MP3

**詳細一覧:** yt-dlp `-F` 相当の映像+音声 / 映像のみ / 音声のみフォーマット

> 1080p 以上は YouTube 等で映像と音声が別ストリーム（DASH）になるため、推奨プリセットは自動的に映像+音声を結合します。ffmpeg が必要です。

## 生放送

配信中の URL を入力すると「生放送を最初から録画」チェックボックスが表示されます（デフォルト ON）。  
`yt-dlp --live-from-start` 相当の動作です。配信終了後のアーカイブ URL では無視されます。

## 必要条件

- Docker & Docker Compose
- UGREEN NAS（UGOS Pro）または任意の Linux ホスト
- 推奨: [Tailscale](https://tailscale.com/) によるリモートアクセス

## クイックスタート

```bash
git clone https://github.com/<your-account>/Totteco.git
cd Totteco
cp .env.example .env
# .env を編集（NAS では DOWNLOADS_PATH=/volume1/downloads 等）

mkdir -p downloads/music downloads/videos data
docker compose up -d --build
```

ブラウザで `http://<host>:3000` を開きます。

## UGREEN NAS へのデプロイ

1. NAS の Docker ディレクトリに clone（例: `/volume1/docker/Totteco`）
2. `.env` を編集:

   ```env
   DOWNLOADS_PATH=/volume1/downloads
   FRONTEND_PORT=3000
   MAX_CONCURRENT_JOBS=2
   FRAGMENT_CONCURRENCY=1
   YTDLP_UPDATE_ON_START=true
   ```

3. 保存先サブディレクトリを作成:

   ```bash
   mkdir -p /volume1/downloads/music /volume1/downloads/videos
   ```

4. 起動:

   ```bash
   docker compose up -d --build
   ```

5. **Tailscale** を NAS にインストールし、`http://<nas-tailscale-ip>:3000` からアクセス

## 開発

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt yt-dlp
mkdir -p ../data ../downloads
DATABASE_URL=sqlite:///../data/jobs.db DOWNLOADS_DIR=../downloads \
  YTDLP_UPDATE_ON_START=false \
  uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Vite dev server は `/api`・`/docs`・`/openapi.json` を `localhost:8000` にプロキシします。

## API / Swagger

認証なしの REST API です。GUI と同じホストの `/api/*` から呼べます。

| 経路 | URL 例 |
|---|---|
| フロント経由 | `http://<host>:3000/api/...` |
| バックエンド直 | `http://<host>:8000/api/...` |

ダウンロード開始の例:

```bash
curl -X POST http://localhost:3000/api/downloads \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://www.youtube.com/watch?v=VIDEO_ID","format":"bv*[height<=1080]+ba/b"}'
```

Swagger UI:

- サイドバーの **Swagger**（`/swagger`）
- または直接 `http://<host>:3000/docs`（OpenAPI: `/openapi.json`）

## 設定

| 環境変数 | デフォルト | 説明 |
|---|---|---|
| `MAX_CONCURRENT_JOBS` | 2 | 同時ダウンロードジョブ数 |
| `FRAGMENT_CONCURRENCY` | 1 | yt-dlp `-N`（fragment 並列数） |
| `ALLOWED_OUTPUT_PATHS` | `/downloads,...` | 保存先候補（カンマ区切り） |
| `DEFAULT_OUTPUT_PATH` | `/downloads` | デフォルト保存先 |
| `YTDLP_UPDATE_ON_START` | `true` | 起動時に yt-dlp を最新版に更新 |

UI の設定画面からも `max_concurrent_jobs` と `fragment_concurrency` を変更できます。

## NAS 再起動時の挙動

起動時に `DOWNLOADING` / `CANCEL_REQUESTED` 状態のジョブは自動的に `QUEUED` に戻り、再実行されます。

## yt-dlp の更新

起動時に自動更新されます（`YTDLP_UPDATE_ON_START=true`）。手動で更新する場合:

```bash
docker compose build --no-cache backend
docker compose up -d backend
```

## YouTube cookies（bot 判定対策）

YouTube が `Sign in to confirm you're not a bot` を返す場合、設定画面から Netscape 形式の `cookies.txt` をアップロードします。ファイルは `/data/youtube.cookies.txt` に保存され、既存の `data` ボリュームと同じ場所に残ります。

1. PC の Chrome で **ダウンロード専用の Google アカウント** で YouTube にログインする
2. [Exporting YouTube cookies](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies) に従い Netscape `cookies.txt` を保存する
3. Totteco の **設定** でアップロードする
4. 同じエラーが再発したら cookies が失効しているので、再エクスポートして上書きする

cookies は Google セッションを含むため、メインアカウントではなく専用アカウントを推奨します。Totteco は認証のない LAN 利用を前提としています。

## セキュリティ

- Web UI / API に **認証はありません**。信頼できるネットワーク内での利用を前提としています
- **インターネットへポートを直接公開しないでください**（例: `3000` / `8000` のポートフォワード）
- リモートアクセスは [Tailscale](https://tailscale.com/) や UGREENlink など VPN 経由を推奨します

## 法令・利用規約の遵守

利用者は、本ソフトウェアを使う前に次を理解し、遵守する責任があります。

- 著作権法および、利用者が居住・利用する国・地域の関連法令
- 各動画・配信プラットフォーム（YouTube 等）の **利用規約**
- 権利者の許諾がないコンテンツのダウンロード、複製、再配布、公開を行わないこと

本プロジェクトは、DRM の回避や、各サービスの利用規約で禁止されている取得を推奨・助長するものではありません。サイト名・機能の説明は識別・説明目的であり、各商標の所有者との提携・公認を意味しません。

## 免責事項

本ソフトウェアは **現状有姿（AS IS）** で提供され、商品性、特定目的への適合性、権利非侵害を含むいかなる保証も行いません。

利用者は **自己の責任とリスク** において本ソフトウェアを使用するものとします。本ソフトウェアの利用、利用不能、または利用に関連して生じた次のような不利益について、作者は一切の責任を負いません。

- アカウント停止・制限、利用規約違反に関する措置
- 法的紛争、損害賠償請求、行政上の措置
- データの損失・破損、機器・ネットワーク障害
- その他の直接・間接・付随的・結果的損害

Issue や Pull Request への対応はベストエフォートであり、サポート義務を負うものではありません。

## ライセンス

本リポジトリのソースコードは [MIT License](LICENSE) です。

主要依存ライブラリ（[yt-dlp](https://github.com/yt-dlp/yt-dlp)、[FastAPI](https://github.com/fastapi/fastapi)、[Vue](https://github.com/vuejs/core) など）の著作権・ライセンスは、それぞれのプロジェクトに帰属します。
