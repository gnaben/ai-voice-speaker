# AI Voice Speaker

English: [README.md](README.md)

AI アシスタントの発言を、PC のスピーカーで読み上げる Windows 用の小さなデスクトップアプリです。別のマシンや VM、コンテナで動いているアシスタントが短いテキストを送ると、アプリが [Fish Audio](https://fish.audio/) で音声にして、この PC で鳴らします。

- テキストは HTTP、WebSocket、フォルダ監視の3通りで受け取れます
- メッセージごとにタグ（定期報告、雑談、質問・確認、警告など）が付き、読み上げるタグを選べます
- 音量、停止、キューのクリア、履歴と再再生
- 声とモデルは、画面、`settings.json`、メッセージごとの指定のどれでも変えられます
- 過去の発話を別のモデルで鳴らし直す、MP3 に書き出す、原文をコピーする

画面は日本語のみです。

## 必要なもの

- Windows 10 か 11（再生、二重起動の防止、自動起動に Windows の API を使います）
- Python 3.10 以降（Tk 付き。python.org のインストーラーなら入っています）
- `PATH` の通った [ffmpeg](https://ffmpeg.org/)（`winget install Gyan.FFmpeg`）
- Fish Audio のアカウントと API キー。音声の生成には Fish Audio の料金がかかります

## セットアップ

```powershell
git clone <このリポジトリ> ai-voice-speaker
cd ai-voice-speaker
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy fish.env.example fish.env
notepad fish.env                    # FISH_API_KEY= のあとにキーを貼る
.venv\Scripts\pythonw.exe app.py
```

初回の起動で、`settings.json`（ランダムな共有トークンを含む）と、`queue\`・`done\`・`cache\`・`logs\` の各フォルダが作られます。どれも `.gitignore` に入っています。

同じ PC から1件送って試せます。

```powershell
$env:AI_VOICE_SPEAKER_URL = "http://127.0.0.1:8765"
$env:AI_VOICE_SPEAKER_TOKEN = "<トークン>"      # 画面の「トークンをコピー」で取れます
python client\speak.py -c chat "こんにちは。聞こえますか？"
```

### Fish Audio の API キーを取る

1. <https://fish.audio/> にサインインします。
2. API キーのページ（<https://fish.audio/app/api-keys/>）でキーを作ります。
3. `fish.env` に `FISH_API_KEY=...` と書きます。環境変数 `FISH_API_KEY` でも渡せます（両方あれば環境変数が優先です）。

キーは `api.fish.audio` への `Authorization` ヘッダにだけ入ります。ログにも `settings.json` にも書きません。

### 声とモデルを選ぶ

- **声**: Fish Audio の声には ID（`reference_id`）があります。声のページのアドレスに入っている、長い16進の文字列です。画面の「声 (reference_id)」に貼って「適用」を押します。空のままなら `reference_id` を送らず、Fish Audio の既定の声になります。
- **モデル**: 「モデル」のプルダウンから選ぶか、モデル名を直接書きます。候補は `drama-3`、`s3-pro`、`s2.1-pro`、`s3-pro-free`、`s2.1-pro-free` です。モデル名と料金は変わるので、使えるものは [Fish Audio のドキュメント](https://docs.fish.audio/)で確かめてください。候補を変えるときは `app.py` の `MODEL_PRESETS` を書き換えます。

どちらも再起動は要らず、次のメッセージから効きます。アプリは値の中身を確かめません。存在しないモデル名や声の ID を入れると Fish Audio がエラーを返し、その1件は履歴で「失敗」になります。

## テキストの送り方

メッセージは JSON です。必須なのは `text` だけです。

```json
{"text": "[明るく]テストが全部通ったよ！", "category": "report", "model": "drama-3"}
```

| フィールド | 意味 | 省略したとき |
|---|---|---|
| `text` | 読み上げる文 | （必須） |
| `category` | タグのキー。[タグ](#タグ)を参照 | `other` |
| `model` | この1件だけ使うモデル | アプリで設定したモデル |
| `voice` | この1件だけ使う声の `reference_id` | アプリで設定した声 |
| `ts` | 送り手側の時刻。形式は自由 | 受け取った時刻 |

`[明るく]` のような角括弧のタグも、`<whisper>...</whisper>` のような山括弧のタグも、1文字も削らずに Fish Audio に渡します。効くかどうかはモデルによります。読み上げ前に取り除くのは、URL、絵文字、Markdown の飾り（`*`、バッククォート、行頭の `#` と `>`）だけです。履歴には原文が残ります。

入り口は3つあり、どれも同じキューに入ります。

### 1. HTTP（いちばん簡単）

JSON を本文にして `POST /speak` に送ります。トークンは `Authorization` ヘッダに入れます。

```bash
curl -s http://HOST:8765/speak \
  -H "Authorization: Bearer $AI_VOICE_SPEAKER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"text": "デプロイが終わりました。", "category": "report"}'
```

応答は `{"ok": true, "id": "..."}` です。失敗のときは `{"ok": false, "error": "..."}` で、ステータスは 400（メッセージの形が違う）、401（トークンが違う）、413（64KB を超えた）のどれかです。

[`client/speak.py`](client/speak.py) は、これをコマンドにしたものです。Python の標準ライブラリだけで動くので、このファイル1つを送信側のマシンに置けば使えます。

```bash
python3 speak.py -c question "進めていい？"
echo "パイプから渡した文" | python3 speak.py -c report -m drama-3
```

送り先とトークンは、`--url` / `--token`、環境変数 `AI_VOICE_SPEAKER_URL` / `AI_VOICE_SPEAKER_TOKEN`、`~/.config/ai-voice-speaker/config.json` の順に探します。`-q` を付けると何も表示せず、終了コードは常に 0 になります。送信に失敗しても呼び出し側を止めません。

### 2. WebSocket

`ws://HOST:8765/`（`/ws` でも同じ）に、同じ `Authorization: Bearer <トークン>` ヘッダを付けてつなぎ、1メッセージを1つのテキストフレームで送ります。フレームごとに `{"ok": true, "id": "..."}` か `{"ok": false, "error": "..."}` が返ります。形の違うメッセージを送っても接続は切れません。接続を張りっぱなしにしたいときに使います。

### 3. フォルダ監視

`queue\` に置かれた `.json` ファイルを読みます。`.part` で終わる名前で書いてから、リネームしてください（`.part` は無視します）。`recv_text.py` は、標準入力の JSON をこの手順で置きます。SSH 越しに使えます。

```bash
echo '{"text": "こんにちは", "category": "chat"}' | ssh windows-pc 'python C:\path\to\ai-voice-speaker\recv_text.py'
```

### 届いたメッセージの扱い

- 届いた順に1件ずつ読み上げます。処理したファイルは `done\` に移り、7日で消えます。
- 15分以上待ったメッセージは、読み上げずに捨てます。
- 発話が OFF の間に届いたものは、既定では捨てます（履歴には残ります）。「OFF の間は溜める」にチェックすると溜めておき、ON に戻したときに読み上げます。15分の期限は同じです。
- フィルタで外したタグのメッセージは読み上げませんが、履歴には残り、あとから再生できます。

## タグ

メッセージには、`category` でタグが付きます。画面にはタグごとのチェックボックスがあり、チェックを外したタグは読み上げません。

既定のタグは `report`（定期報告）、`chat`（雑談）、`question`（質問・確認）、`alert`（警告）、`other`（その他）です。「タグを編集…」で、追加、削除、表示名の変更、並べ替えができます。タグにはキーと表示名があります。キーは送り手が `category` に書く値で、英小文字・数字・`-`・`_` の32文字までです。表示名は自由です。

`other` は受け皿です。`category` が無い、知らないキー、消されたタグ宛てのメッセージは `other` として扱います。表示名は変えられますが、消せません。

タグは `settings.json` の `category_labels` に、フィルタの ON/OFF は `categories` に入ります。

## 画面

| 部品 | 働き |
|---|---|
| 状態表示 | 待機中／生成中／再生中 と、待っている件数 |
| 発話 ON | 読み上げの ON/OFF |
| OFF の間は溜める | OFF の間に届いたものを捨てずに溜める |
| カテゴリフィルタ | プリセットのプルダウンと、タグごとのチェックボックス |
| タグを編集… | タグの追加・表示名の変更・削除・並べ替え |
| 音声 | モデルと声 (reference_id)。「適用」で反映、「既定に戻す」で既定値に戻す |
| 音量 | 0〜100。再生中の音にもすぐ効く |
| 停止 | 生成中・再生中の1件を止める |
| キュー全クリア | 待っているものを全部捨てる |
| 選んだ履歴を再生 | 履歴の行を再再生する（ダブルクリックでも同じ） |
| 選んだ履歴を、モデルを変えて再生 | 別のモデルで鳴らす。同じテキスト・声・モデルの音声が残っていれば使い回し、無ければ生成して「（再生成）」の行を足す |
| 履歴 | 時刻・カテゴリ・経路（WebSocket／HTTP／フォルダ）・送信元IP・実際に使ったモデル・状態・原文 |
| 履歴の下の欄 | 選んだ行の原文を、タグも改行もそのまま全文で表示 |
| 右クリックメニュー | 再生／モデルを変えて再生／テキストをコピー／MP3に書き出す |
| WS 表示 | 待ち受けポートと、WebSocket の接続数 |
| トークンをコピー | 共有トークンをクリップボードに入れる |

## 設定

`settings.json` はアプリが書き出します。全部のキーと既定値は [`settings.example.json`](settings.example.json) にあります。起動中に書き換えても構いません。約0.5秒で読み直し、画面も追従します。再起動が要るのは `ws_` で始まるキーだけです。

| キー | 意味 |
|---|---|
| `enabled`、`keep_when_off` | 読み上げの ON/OFF と、OFF の間に溜めるかどうか |
| `category_labels`、`categories` | タグ（キーと表示名）と、どれを読み上げるか |
| `volume` | 0〜100 |
| `tts_model`、`tts_reference_id` | 既定のモデルと声 |
| `export_dir` | MP3 を最後に書き出したフォルダ |
| `ws_enabled`、`ws_host`、`ws_port` | HTTP／WebSocket のサーバーを動かすかどうかと、待ち受ける場所 |
| `ws_token` | 共有トークン。初回起動で生成されます。`""` にして再起動すると作り直します |

履歴は直近200件を `history.json` に、音声は直近50件ぶんを `cache\` に残します。

## ログオン時に起動する

```powershell
powershell -ExecutionPolicy Bypass -File .\install_task.ps1
```

タスクスケジューラに `AiVoiceSpeaker` というタスクを登録し、ログオン時に最小化で起動します。2つ目のアプリはすぐ終了するので、二重に起動しても害はありません。ウィンドウを閉じるとアプリは終了します。動かし続けるなら最小化してください。

## AI アシスタントから使う（Muse など）

[docs/MUSE.ja.md](docs/MUSE.ja.md) に、`CLAUDE.md` に従って動き、シェルのコマンドを実行できるアシスタントをつなぐ手順をまとめています。`speak.py` の置き場所、トークンのしまい方、`CLAUDE.md` に貼る指示文があります。

## セキュリティ

ほかのマシンから送れるようにする前に読んでください。

- **既定では `127.0.0.1` だけで待ち受けます。** この PC の外からは届きません。ほかのマシンから受け取るには、`settings.json` の `ws_host` を、閉じたネットワークのアドレス（VPN や Tailscale のアドレスなど）か、全部のインターフェースを表す `0.0.0.0` にして再起動します。
- **`0.0.0.0` にすると、LAN 全体からポートに届きます。** PC に経路のあるほかの場所からも届きます。できるだけ VPN のアドレスに絞ってください。ルーターでこのポートを転送したり、インターネットに直接さらしたりしないでください。
- **通信は暗号化されません**（`http://` と `ws://`）。トークンもメッセージも平文で流れます。同じマシンの中か、WireGuard・Tailscale・SSH のポート転送のような暗号化された経路の中で使ってください。
- **守っているのはトークンだけです。** トークンを知っていれば、誰でもこの PC に好きな文を読み上げさせ、Fish Audio のクレジットを使わせることができます。チャットのログ、スクリーンショット、リポジトリに入れないでください。漏れたら `ws_token` を `""` にして再起動し、作り直します。
- **トークンは `Authorization` ヘッダで送ってください。** アドレスの `?token=` でも通りますが、アドレスはシェルの履歴やプロキシのログに残りがちです。
- **`settings.json` と `fish.env` には秘密が入っています。** `history.json`・`queue\`・`done\`・`cache\`・`logs\` には、読み上げた内容がすべて残ります。どれも `.gitignore` に入れてあります。外さないでください。
- **メッセージの本文は、第三者である Fish Audio に送られます。** Fish Audio に送りたくない内容は送らないでください。
- ローカル以外のアドレスで初めて待ち受けるとき、Windows が Python の通信を許可するか尋ねることがあります。許可するのはプライベートネットワークだけにしてください。

## ファイル

| ファイル | 役割 |
|---|---|
| `app.py` | 画面、タグの編集、二重起動の防止 |
| `engine.py` | キュー、Fish Audio への要求、再生、設定、履歴 |
| `ws_server.py` | HTTP と WebSocket のサーバー（aiohttp） |
| `recv_text.py` | 標準入力の JSON を `queue\` に置く |
| `client/speak.py` | 送信用のコマンド。標準ライブラリだけで動く |
| `install_task.ps1` | ログオン時起動のタスクを登録する |
| `settings.example.json`、`fish.env.example` | サンプル。本物のファイルは手元で作られ、コミットされません |
| `tests/` | 単体テスト |

再生は、音声を ffmpeg で WAV に直し、Windows の MCI で鳴らしています。再生中に音量を変えたり途中で止めたりできるのは、このためです。

## テスト

```powershell
.venv\Scripts\python -m unittest discover tests -v
```

テストでは Fish Audio と再生を偽物に差し替えるので、音は出ず、API も呼ばず、キーも要りません。サーバーとクライアントのテストは、`127.0.0.1` の空きポートで待ち受けます。MP3 のテストには ffmpeg が要り、無ければ飛ばします。

## 制限

- Windows 専用です。
- 画面は日本語のみです。
- 使える音声サービスは Fish Audio だけです。

## ライセンス

ライセンスは付けていません。すべての権利を留保します。コードを読むことはできますが、このリポジトリは複製・改変・再配布を許可するものではありません。
