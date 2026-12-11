# ai-voice-speaker から yomiage-tagvoice への移行

English: [MIGRATION.md](MIGRATION.md)

アプリの名前はバージョン 0.4.0 で変わり、0.5.0 からは前の名前の設定を一切読みません。名前が変わる前にアプリや送り手をセットアップした場合は、下の手順を一度だけ行ってください。これから始める場合は、何も要りません。

変わったもの:

| | 前 | 今 |
|---|---|---|
| リポジトリ | `gnaben/ai-voice-speaker` | `gnaben/yomiage-tagvoice`（前のアドレスは転送されます） |
| 送り手の環境変数 | `AI_VOICE_SPEAKER_URL`、`AI_VOICE_SPEAKER_TOKEN` | `YOMIAGE_TAGVOICE_URL`、`YOMIAGE_TAGVOICE_TOKEN` |
| 送り手の設定ファイル | `~/.config/ai-voice-speaker/config.json` | `~/.config/yomiage-tagvoice/config.json` |
| Windows の自動起動タスク | `AiVoiceSpeaker` | `YomiageTagvoice` |
| macOS の LaunchAgent | `com.ai-voice-speaker.app` | `com.yomiage-tagvoice.app` |

**変わっていないもの**: `settings.json`（トークンを含む）、`fish.env`、履歴、ポート、HTTP と WebSocket のアドレス、メッセージの形式。`speak.py` も上の環境変数も使わず、JSON を自分で送っている送り手は、何も変える必要がありません。

## アプリを動かしているマシン

### macOS

```sh
cd /path/to/your/clone                       # app.py のあるフォルダ

# 1. 前の LaunchAgent を登録していたら、消す
launchctl unload ~/Library/LaunchAgents/com.ai-voice-speaker.app.plist 2>/dev/null
rm -f ~/Library/LaunchAgents/com.ai-voice-speaker.app.plist

# 2. 取得元を新しいアドレスにして、更新する
git remote set-url origin https://github.com/gnaben/yomiage-tagvoice.git
git pull

# 3. アプリが動いていたら終了し、起動し直す
.venv/bin/python3 app.py
#    ログイン時に新しい名前で起動するなら、こちら:
sh install_launchagent.sh
```

フォルダの名前を変えるかどうかは自由です。変えた場合は、そのあとでもう一度 `sh install_launchagent.sh` を実行してください。LaunchAgent はフォルダのパスを覚えているためです。

### Windows

```powershell
cd C:\path\to\your\clone                     # app.py のあるフォルダ

# 1. 前のタスクを登録していたら、消す
Unregister-ScheduledTask -TaskName AiVoiceSpeaker -Confirm:$false -ErrorAction SilentlyContinue

# 2. 取得元を新しいアドレスにして、更新する
git remote set-url origin https://github.com/gnaben/yomiage-tagvoice.git
git pull

# 3. アプリのウィンドウを閉じてから、新しい名前で登録して起動する
powershell -ExecutionPolicy Bypass -File .\install_task.ps1
Start-ScheduledTask -TaskName YomiageTagvoice
```

## `speak.py` で送っているマシン全部

送り手（エージェントのマシン）ごとに行います。macOS と Linux:

```sh
# 1. 設定ファイルを新しいフォルダへ移す
if [ -f ~/.config/ai-voice-speaker/config.json ]; then
    mkdir -p ~/.config/yomiage-tagvoice
    mv ~/.config/ai-voice-speaker/config.json ~/.config/yomiage-tagvoice/config.json
    chmod 600 ~/.config/yomiage-tagvoice/config.json
    rmdir ~/.config/ai-voice-speaker 2>/dev/null
fi

# 2. 環境変数: 前の名前を設定している場所を探して…
grep -n "AI_VOICE_SPEAKER" ~/.zshrc ~/.zprofile ~/.bashrc ~/.bash_profile ~/.profile 2>/dev/null
#    …そのファイルの中で名前を変える: AI_VOICE_SPEAKER_ → YOMIAGE_TAGVOICE_

# 3. speak.py を、このリポジトリの今のものに置き換える
#    （~/ai-voice-speaker/ に置いているなら、~/yomiage-tagvoice/ へ移す）

# 4. エージェントの指示文: 貼ってあるブロックの中のパスと名前を直す
grep -rn "ai-voice-speaker\|AI_VOICE_SPEAKER" ~/.claude/CLAUDE.md ./CLAUDE.md ./AGENTS.md ./GEMINI.md 2>/dev/null
```

Windows の送り手:

```powershell
$old = "$env:USERPROFILE\.config\ai-voice-speaker\config.json"
if (Test-Path $old) {
    New-Item -ItemType Directory -Force "$env:USERPROFILE\.config\yomiage-tagvoice" | Out-Null
    Move-Item $old "$env:USERPROFILE\.config\yomiage-tagvoice\config.json"
}
foreach ($n in 'URL', 'TOKEN') {             # ユーザーの環境変数
    $v = [Environment]::GetEnvironmentVariable("AI_VOICE_SPEAKER_$n", 'User')
    if ($v) {
        [Environment]::SetEnvironmentVariable("YOMIAGE_TAGVOICE_$n", $v, 'User')
        [Environment]::SetEnvironmentVariable("AI_VOICE_SPEAKER_$n", $null, 'User')
    }
}
```

## 読み上げが壊れていないことを確かめる

送り手ごとに1件送ります。エラーが見えるよう、`-q` は付けません。

```sh
python3 ~/yomiage-tagvoice/speak.py -c chat "新しい名前への移行が終わったよ。"
```

読み上げられて、`queued ...` と出れば成功です。`set YOMIAGE_TAGVOICE_URL and YOMIAGE_TAGVOICE_TOKEN, or create ...` と出たら、その送り手はまだ前の名前で設定されています。上の送り手の手順をやり直してください。
