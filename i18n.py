"""画面に出す文字列（日本語／英語）。

t("キー") で今の言語の文字列を返す。言語は set_language() で切り替える。
文字列を足すときは、STRINGS に日本語と英語の両方を書く（tests が両方あることを確かめる）。
"""

LANGUAGES = {"ja": "日本語", "en": "English"}
_language = "en"

STRINGS = {
    # ---- メイン画面 ----
    "status.line": {"ja": "状態: {state}　キュー: {n}", "en": "Status: {state}   Queue: {n}"},
    "state.idle": {"ja": "待機中", "en": "Idle"},
    "state.generating": {"ja": "生成中", "en": "Generating"},
    "state.playing": {"ja": "再生中", "en": "Playing"},
    "speech_on": {"ja": "発話 ON", "en": "Speech on"},
    "keep_when_off": {"ja": "OFF の間は溜める（15分まで）", "en": "Hold messages while off (up to 15 min)"},
    "language": {"ja": "言語", "en": "Language"},
    "filter.title": {"ja": "カテゴリフィルタ", "en": "Tag filter"},
    "edit_tags": {"ja": "タグを編集…", "en": "Edit tags…"},
    "preset.all": {"ja": "全部", "en": "All"},
    "preset.only": {"ja": "{label}だけ", "en": "{label} only"},
    "preset.except": {"ja": "{label}以外", "en": "All but {label}"},
    "preset.none": {"ja": "なし（全部ミュート）", "en": "None (mute all)"},
    "preset.custom": {"ja": "カスタム", "en": "Custom"},
    "preset.join": {"ja": "＋", "en": " + "},
    "voice.title": {"ja": "音声（次の生成から有効）", "en": "Voice (applies from the next message)"},
    "model": {"ja": "モデル", "en": "Model"},
    "voice_id": {"ja": "声 (reference_id、空なら Fish の既定)", "en": "Voice (reference_id, empty = Fish default)"},
    "apply": {"ja": "適用", "en": "Apply"},
    "reset_default": {"ja": "既定に戻す", "en": "Reset to defaults"},
    "note.applied": {"ja": "適用しました", "en": "Applied"},
    "note.unapplied": {"ja": "未適用", "en": "Not applied yet"},
    "note.model_empty": {"ja": "モデルは空にできません", "en": "Model cannot be empty"},
    "model_note.default": {"ja": "既定・演技指示対応", "en": "default, follows acting directions"},
    "model_note.free": {"ja": "無料", "en": "free"},
    "model_note.format": {"ja": "{name}（{note}）", "en": "{name} ({note})"},
    "volume": {"ja": "音量", "en": "Volume"},
    "clear_queue": {"ja": "キュー全クリア", "en": "Clear queue"},
    "stop": {"ja": "停止", "en": "Stop"},
    "replay_selected": {"ja": "選んだ履歴を再生", "en": "Replay selected"},
    "compose_open": {"ja": "文章を作って再生…", "en": "Write and speak…"},
    "regen.label": {"ja": "選んだ履歴を、モデルを変えて再生", "en": "Replay selected with another model"},
    "regen.button": {"ja": "このモデルで再生", "en": "Play with this model"},
    "note.select_row": {"ja": "履歴の行を選んでください", "en": "Select a history row first"},
    "note.model_required": {"ja": "モデル名を入れてください", "en": "Enter a model name"},
    "note.copied": {"ja": "テキストをコピーしました", "en": "Text copied"},
    "copy_token": {"ja": "トークンをコピー", "en": "Copy token"},
    # ---- 履歴 ----
    "col.time": {"ja": "時刻", "en": "Time"},
    "col.category": {"ja": "カテゴリ", "en": "Tag"},
    "col.source": {"ja": "経路", "en": "Route"},
    "col.ip": {"ja": "送信元IP", "en": "Sender IP"},
    "col.model": {"ja": "モデル", "en": "Model"},
    "col.status": {"ja": "状態", "en": "Status"},
    "col.text": {"ja": "テキスト", "en": "Text"},
    "source.ws": {"ja": "WebSocket", "en": "WebSocket"},
    "source.http": {"ja": "HTTP", "en": "HTTP"},
    "source.folder": {"ja": "フォルダ(SSH)", "en": "Folder (SSH)"},
    "source.shared": {"ja": "共有フォルダ", "en": "Shared folder"},
    "source.app": {"ja": "アプリ内", "en": "In app"},
    "unknown_ip": {"ja": "不明", "en": "Unknown"},
    "dash": {"ja": "—", "en": "—"},
    "model.regen": {"ja": "{model}（再生成）", "en": "{model} (regenerated)"},
    "model.requested": {"ja": "{model}（指定）", "en": "{model} (requested)"},
    "status.waiting": {"ja": "待ち", "en": "Waiting"},
    "status.generating": {"ja": "生成中", "en": "Generating"},
    "status.playing": {"ja": "再生中", "en": "Playing"},
    "status.played": {"ja": "再生済み", "en": "Played"},
    "status.stopped": {"ja": "停止", "en": "Stopped"},
    "status.failed": {"ja": "失敗", "en": "Failed"},
    "status.filtered": {"ja": "フィルタ除外", "en": "Filtered out"},
    "status.discarded_off": {"ja": "OFF中で破棄", "en": "Discarded (speech off)"},
    "status.no_text": {"ja": "読む文字なし", "en": "Nothing to read"},
    "status.command_done": {"ja": "実行", "en": "Done"},
    "status.command_refused": {"ja": "拒否（許可なし）", "en": "Refused (not allowed)"},
    "status.command_no_reply": {"ja": "拒否（返事を返せない）", "en": "Refused (no reply here)"},
    "command.label": {"ja": "コマンド", "en": "Command"},
    "menu.replay": {"ja": "再生", "en": "Replay"},
    "menu.regen": {"ja": "モデルを変えて再生", "en": "Replay with another model"},
    "menu.copy": {"ja": "テキストをコピー", "en": "Copy text"},
    "menu.export": {"ja": "MP3に書き出す…", "en": "Export as MP3…"},
    "export.title": {"ja": "MP3に書き出す", "en": "Export as MP3"},
    "export.no_audio": {
        "ja": "この履歴の音声は残っていません。\n一度再生して音声を作ってから、書き出してください。",
        "en": "The audio for this entry is no longer cached.\nReplay it once to create the audio, then export.",
    },
    "export.working": {"ja": "MP3に書き出し中…", "en": "Exporting MP3…"},
    "export.done": {"ja": "書き出しました: {path}", "en": "Exported: {path}"},
    "export.failed": {"ja": "書き出しに失敗しました。\n{error}", "en": "Export failed.\n{error}"},
    # ---- サーバーの状態 ----
    "ws.disabled": {"ja": "サーバー: 無効", "en": "Server: off"},
    "ws.starting": {"ja": "サーバー: 起動中…", "en": "Server: starting…"},
    "ws.listening": {
        "ja": "サーバー: 待受中 :{port}　接続 {n}",
        "en": "Server: listening on :{port}   connections {n}",
    },
    "ws.failed": {"ja": "サーバー: 起動失敗（{error}）", "en": "Server: failed to start ({error})"},
    # ---- 共有フォルダ ----
    "shared.title": {
        "ja": "共有フォルダ（Google Drive などに置かれた JSON を読む）",
        "en": "Shared folder (reads JSON files dropped into a synced folder such as Google Drive)",
    },
    "shared.enable": {"ja": "見張る", "en": "Watch"},
    "shared.choose": {"ja": "フォルダを選ぶ…", "en": "Choose folder…"},
    "shared.choose_title": {"ja": "見張るフォルダを選ぶ", "en": "Choose the folder to watch"},
    "shared.no_folder": {"ja": "（フォルダ未設定）", "en": "(no folder chosen)"},
    "shared.interval": {"ja": "確認の間隔", "en": "Check every"},
    "shared.seconds": {"ja": "秒", "en": "s"},
    "shared.cleanup": {
        "ja": "1時間たった発話ファイルをフォルダから消す",
        "en": "Delete message files older than 1 hour from the folder",
    },
    "shared.commands": {
        "ja": "共有フォルダからのコマンドを許可（発話 ON/OFF・タグ・音量・停止・キューを空に）",
        "en": "Allow commands from the shared folder (speech on/off, tags, volume, stop, clear queue)",
    },
    "shared.status.off": {"ja": "停止中", "en": "Off"},
    "shared.status.unset": {"ja": "フォルダを選んでください", "en": "Choose a folder"},
    "shared.status.missing": {"ja": "フォルダを開けません", "en": "Cannot open the folder"},
    "shared.status.watching": {"ja": "見張り中", "en": "Watching"},
    "shared.warning": {
        "ja": "注意: このフォルダに書き込める人は、誰でもこの PC に喋らせることができます。",
        "en": "Note: anyone who can write to this folder can make this PC speak.",
    },
    # ---- 文章を作って再生 ----
    "composer.title": {"ja": "文章を作って再生", "en": "Write and speak"},
    "category": {"ja": "カテゴリ", "en": "Tag"},
    "composer.speak": {"ja": "生成して再生", "en": "Generate and play"},
    "clear": {"ja": "クリア", "en": "Clear"},
    "composer.hint": {"ja": "Ctrl+Enter でも再生できます", "en": "Ctrl+Enter also plays"},
    "composer.acting": {"ja": "演技タグ:", "en": "Acting tags:"},
    "composer.wrap": {"ja": "囲む:", "en": "Wrap:"},
    "composer.sent": {
        "ja": "送りました。進み具合は本体の画面の履歴に出ます",
        "en": "Sent. Progress appears in the history of the main window",
    },
    # ---- タグを編集 ----
    "tags.title": {"ja": "タグを編集", "en": "Edit tags"},
    "tags.col_key": {"ja": "キー（category に書く値）", "en": "Key (value for \"category\")"},
    "tags.col_label": {"ja": "表示名", "en": "Display name"},
    "tags.key": {"ja": "キー", "en": "Key"},
    "tags.label": {"ja": "表示名", "en": "Display name"},
    "tags.add": {"ja": "追加", "en": "Add"},
    "tags.rename": {"ja": "表示名を変更", "en": "Rename"},
    "tags.delete": {"ja": "削除", "en": "Delete"},
    "close": {"ja": "閉じる", "en": "Close"},
    "tags.help": {
        "ja": "キーは英小文字・数字・- _ 。消したタグや知らないキー宛てのメッセージは"
              "「{label}」（{key}）として扱います。{key} は消せません。",
        "en": "Keys use lower-case letters, digits, - and _. Messages for a deleted or unknown key "
              "are filed under \"{label}\" ({key}). {key} cannot be deleted.",
    },
    "tags.exists": {
        "ja": "キー {key} は既にあります。表示名を変えるなら「表示名を変更」を使ってください",
        "en": "Key {key} already exists. Use Rename to change its display name.",
    },
    "tags.select": {"ja": "一覧からタグを選んでください", "en": "Select a tag in the list first"},
    "tags.label_required": {"ja": "表示名を入れてください", "en": "Enter a display name"},
    "tags.fallback": {
        "ja": "{key} は受け皿なので消せません（表示名は変えられます）",
        "en": "{key} is the catch-all and cannot be deleted (it can be renamed).",
    },
    # ---- マウスを載せたときの説明（ツールチップ） ----
    "tip.status": {
        "ja": "いまの動き。「生成中」は Fish Audio で音声を作っているところ、「再生中」は鳴らしているところです。"
              "「キュー」は、順番を待っているメッセージの数です。",
        "en": "What the app is doing now. Generating: Fish Audio is making the audio. Playing: it is being played. "
              "Queue is the number of messages waiting their turn.",
    },
    "tip.speech_on": {
        "ja": "外すと、届いたメッセージを読み上げません。届いたものは捨てますが、履歴には「OFF中で破棄」と残り、"
              "あとから再生できます。「文章を作って再生」は、OFF でも鳴ります。",
        "en": "Untick to stop speaking incoming messages. They are discarded, but stay in the history as "
              "'Discarded (speech off)' and can be played later. 'Write and speak' still plays while this is off.",
    },
    "tip.keep_when_off": {
        "ja": "発話 OFF の間に届いたメッセージを捨てずに溜めておき、ON に戻したときに読み上げます。"
              "届いてから15分たったものは、読み上げずに捨てます。",
        "en": "Keep messages that arrive while speech is off, and speak them when it is switched back on. "
              "A message that has waited more than 15 minutes is dropped unspoken.",
    },
    "tip.language": {
        "ja": "画面の言語を切り替えます。すぐに切り替わり、次に起動したときも同じ言語です。読み上げる声や文章は変わりません。",
        "en": "Language of this window. It changes at once and is remembered. "
              "It does not change the voice or the text that is spoken.",
    },
    "tip.preset": {
        "ja": "タグのチェックの組み合わせを、まとめて切り替えます。チェックを1つずつ変えると「カスタム」になります。",
        "en": "Switch a whole combination of tag checkboxes at once. Changing a single checkbox makes this 'Custom'.",
    },
    "tip.cat": {
        "ja": "チェックを外すと、このタグのメッセージを読み上げません。履歴には「フィルタ除外」と残り、あとから再生できます。"
              "送り手が category に書く値: {key}",
        "en": "Untick to stop speaking messages with this tag. They stay in the history as 'Filtered out' and can be "
              "played later. Value the sender writes in category: {key}",
    },
    "tip.edit_tags": {
        "ja": "タグの追加・表示名の変更・削除・並べ替えをする窓を開きます。変更はすぐ保存されます。",
        "en": "Open the window for adding, renaming, deleting and reordering tags. Changes are saved at once.",
    },
    "tip.model": {
        "ja": "Fish Audio の生成モデル。一覧から選ぶとすぐ適用され、次の生成から使います。一覧に無い名前も書けます"
              "（書いたら「適用」）。モデルによって、料金と、[明るく] のような演技タグが効くかどうかが変わります。",
        "en": "Fish Audio model. Picking one from the list applies it at once, from the next message on. You can also "
              "type a name that is not listed (then press Apply). Price, and whether acting tags such as [cheerfully] "
              "have an effect, depend on the model.",
    },
    "tip.voice_id": {
        "ja": "Fish Audio の声の ID（reference_id）。空にすると Fish Audio の既定の声になります。"
              "書き換えただけでは変わりません。「適用」か Enter で反映されます。",
        "en": "Fish Audio voice ID (reference_id). Leave it empty for Fish Audio's default voice. "
              "Typing here changes nothing until you press Apply or Enter.",
    },
    "tip.apply": {
        "ja": "欄に書いたモデルと声を保存し、次の生成から使います。すでに作った音声は変わりません。",
        "en": "Save the model and voice typed in the fields and use them from the next message on. "
              "Audio already made is not changed.",
    },
    "tip.reset_default": {
        "ja": "モデルと声を、このアプリの既定値に戻して、すぐ適用します。いまの値は消えます。",
        "en": "Put the model and voice back to this app's defaults and apply them at once. The current values are lost.",
    },
    "tip.shared.enable": {
        "ja": "チェックすると、選んだフォルダに置かれた JSON ファイル（1ファイルが1発話）を読み上げます。"
              "フォルダが未設定なら、先にフォルダを選ぶ窓が開きます。外している間に置かれたファイルは、"
              "チェックし直したときに、15分以内のものだけ読み上げます。",
        "en": "Tick to speak JSON files dropped into the chosen folder (one file per message). If no folder is chosen "
              "yet, the folder dialog opens first. Files that arrive while this is unticked are spoken when you tick "
              "it again, but only those less than 15 minutes old.",
    },
    "tip.shared.choose": {
        "ja": "見張るフォルダを選びます。Google Drive などで同期される、手元のフォルダを選んでください。"
              "アプリ自身の queue フォルダは選ばないでください。",
        "en": "Choose the folder to watch. Pick the local copy of a folder synced by Google Drive or a similar service. "
              "Do not pick the app's own queue folder.",
    },
    "tip.shared.dir": {
        "ja": "いま見張っているフォルダ。変えるには「フォルダを選ぶ…」を押します。",
        "en": "The folder being watched. Press 'Choose folder…' to change it.",
    },
    "tip.shared.interval": {
        "ja": "フォルダを確かめる間隔（1〜60秒）。変えるとすぐ効きます。既定は3秒。短くしても通信は増えませんが"
              "（見るのは手元のフォルダだけ）、1秒にしても体感はほとんど変わりません。",
        "en": "How often the folder is checked (1 to 60 seconds). A change takes effect at once. The default is 3. "
              "A shorter interval causes no network traffic (only the local folder is read), but 1 second gains "
              "almost nothing.",
    },
    "tip.shared.cleanup": {
        "ja": "書かれてから1時間たった発話ファイルを、共有フォルダから消します。消したことは、同期先のほかの端末にも伝わります。"
              "発話ファイルと確かめられたものだけを消し、ほかのファイルには触りません。外すと、ファイルは全部残ります。",
        "en": "Delete message files from the shared folder one hour after they were written. The deletion is synced "
              "to the other devices. Only files recognized as messages are deleted; nothing else is touched. "
              "Untick to keep every file.",
    },
    "tip.shared.commands": {
        "ja": "チェックすると、共有フォルダに置かれたコマンドの JSON も実行します。できるのは、発話の ON/OFF、"
              "タグごとの ON/OFF、音量、再生の停止、キューを空にすること、だけです。声・モデル・トークンなどは変えられません。"
              "注意: フォルダに書き込める人なら誰でも、ミュートの解除や音量を最大にすることができるようになります。"
              "外している間に届いたコマンドは実行せず、履歴に「拒否」と残します。後からチェックしても、さかのぼって実行はしません。"
              "WebSocket / HTTP から届くコマンドは、トークンで確かめているので、このチェックに関係なく実行します。",
        "en": "Tick to also run command files dropped into the shared folder. The only commands are: speech on/off, "
              "a tag on/off, volume, stop playback, and clear the queue. Voice, model, token and the like cannot be changed. "
              "Caution: anyone who can write to the folder will then be able to unmute this PC or turn the volume to maximum. "
              "Commands that arrive while this is unticked are not run and are listed in the history as 'Refused'; "
              "ticking it later does not run them. Commands over WebSocket / HTTP are checked by the token and run "
              "whether this is ticked or not.",
    },
    "tip.shared.status": {
        "ja": "共有フォルダの見張りの状態。「フォルダを開けません」は、フォルダが無い、または同期のアプリが動いていないときに出ます。",
        "en": "State of the shared folder watcher. 'Cannot open the folder' means the folder is missing "
              "or the sync app is not running.",
    },
    "tip.shared.warning": {
        "ja": "この入り口にはトークンがありません。フォルダに書き込める人なら誰でも、この PC に好きな文を読み上げさせ、"
              "Fish Audio のクレジットを使わせることができます。共有する相手は最小限にしてください。",
        "en": "This route has no token. Anyone who can write to the folder can make this PC speak any text and spend "
              "your Fish Audio credits. Share the folder with as few accounts as possible.",
    },
    "tip.volume": {
        "ja": "音量（0〜100）。再生中の音にもすぐ効きます（macOS では次の1件から）。",
        "en": "Volume, 0 to 100. It also changes audio that is playing now (on macOS, from the next message).",
    },
    "tip.clear_queue": {
        "ja": "順番を待っているメッセージを全部捨てます。捨てたものは履歴に残らず、元に戻せません。"
              "いま鳴っている1件は止まりません。",
        "en": "Discard every message that is waiting. They do not appear in the history and cannot be brought back. "
              "The message playing now is not stopped.",
    },
    "tip.stop": {
        "ja": "いま生成中・再生中の1件だけを止めます。待っているメッセージは、続けて読み上げます。",
        "en": "Stop only the message being generated or played now. Waiting messages are spoken next.",
    },
    "tip.replay_selected": {
        "ja": "履歴で選んだ行を、もう一度鳴らします。音声が残っていればそれを使い、無ければ Fish Audio で作り直します。"
              "発話 OFF やフィルタに関係なく鳴ります。",
        "en": "Play the selected history row again. Cached audio is reused; if it is gone, it is generated again with "
              "Fish Audio. This plays even when speech is off or the tag is filtered out.",
    },
    "tip.compose_open": {
        "ja": "好きな文章を書いて、その場で読み上げさせる窓を開きます。",
        "en": "Open the window for writing any text and having it spoken on the spot.",
    },
    "tip.regen_model": {
        "ja": "選んだ履歴を鳴らし直すときに使うモデル。この再生だけに使い、上の「音声」の設定は変わりません。",
        "en": "Model for replaying the selected row. Used for that replay only; the Voice settings above are not changed.",
    },
    "tip.regen_button": {
        "ja": "選んだ履歴を、左のモデルで鳴らします。同じテキスト・声・モデルの音声が残っていればそれを鳴らし、"
              "無ければ Fish Audio で新しく作って、履歴に「（再生成）」の行を足します。",
        "en": "Play the selected row with the model on the left. Cached audio for the same text, voice and model is "
              "reused; otherwise it is generated with Fish Audio and a row marked '(regenerated)' is added.",
    },
    "tip.col.time": {"ja": "メッセージを受け取った時刻。", "en": "When the message was received."},
    "tip.col.category": {
        "ja": "メッセージのタグ。登録されていないタグ宛てのものは、受け皿のタグ（other）になります。",
        "en": "The message's tag. A message for a tag that is not registered is filed under the catch-all tag (other).",
    },
    "tip.col.source": {
        "ja": "どの入り口から届いたか。WebSocket／HTTP／フォルダ(SSH)（queue フォルダ）／共有フォルダ／"
              "アプリ内（この画面で書いた文章）。",
        "en": "Which way the message came in: WebSocket, HTTP, Folder (SSH) (the queue folder), Shared folder, "
              "or In app (text written in this window).",
    },
    "tip.col.ip": {
        "ja": "送り手のアドレス。フォルダ経由で分からないものは「不明」、共有フォルダとアプリ内は「—」です。",
        "en": "The sender's address. 'Unknown' when a folder message does not carry one; "
              "'—' for the shared folder and for text written in the app.",
    },
    "tip.col.model": {
        "ja": "音声を作るのに実際に使ったモデル。「（指定）」は送り手がメッセージで指定したもの、"
              "「（再生成）」はモデルを変えて作り直したもの、「—」は音声を作っていないものです。",
        "en": "The model actually used. '(requested)': the sender asked for it in the message. "
              "'(regenerated)': made by replaying with another model. '—': no audio was generated.",
    },
    "tip.col.status": {
        "ja": "結果。「フィルタ除外」「OFF中で破棄」は読み上げなかったもの（あとから再生できます）。"
              "「失敗」は Fish Audio か再生のエラーで、理由は logs/app.log にあります。",
        "en": "Outcome. 'Filtered out' and 'Discarded (speech off)' were not spoken (you can play them later). "
              "'Failed' is a Fish Audio or playback error; the reason is in logs/app.log.",
    },
    "tip.col.text": {
        "ja": "届いた原文（演技タグもそのまま）。読み上げる前に、URL・絵文字・Markdown の記号は取り除きます。",
        "en": "The original text, acting tags included. URLs, emoji and Markdown decoration are removed before speaking.",
    },
    "tip.row": {
        "ja": "ダブルクリックで再生。右クリックで、再生／モデルを変えて再生／テキストをコピー／MP3に書き出す。",
        "en": "Double-click to replay. Right-click for Replay, Replay with another model, Copy text and Export as MP3.",
    },
    "tip.detail": {
        "ja": "履歴で選んだ行の原文を、タグも改行もそのまま全文で表示します。",
        "en": "The full original text of the selected history row, with its tags and line breaks.",
    },
    "tip.ws_status": {
        "ja": "HTTP と WebSocket の受け口の状態。待ち受けるアドレスとポートは settings.json の ws_host / ws_port で"
              "変えます（変えたら再起動が必要です）。",
        "en": "State of the HTTP and WebSocket server. The address and port are set by ws_host / ws_port in "
              "settings.json (a restart is needed after changing them).",
    },
    "tip.copy_token": {
        "ja": "送り手に渡す共有トークンを、クリップボードに入れます。トークンを知っている人は誰でもこの PC に喋らせられます。"
              "チャットや画面共有、リポジトリに貼らないでください。",
        "en": "Copy the shared token for senders to the clipboard. Anyone who has it can make this PC speak. "
              "Do not paste it into chats, shared screens or repositories.",
    },
    "tip.composer.category": {
        "ja": "この文章に付けるタグ。履歴に残ります。この窓からの再生は、フィルタで外したタグでも鳴ります。",
        "en": "Tag for this text; it is recorded in the history. "
              "Text sent from this window plays even if the tag is filtered out.",
    },
    "tip.composer.model": {
        "ja": "この1件だけに使うモデル。本体の「音声」の設定は変わりません。",
        "en": "Model for this one message only. The Voice settings in the main window are not changed.",
    },
    "tip.composer.speak": {
        "ja": "書いた文章を Fish Audio で音声にして鳴らします。発話 OFF やフィルタに関係なく鳴り、履歴に残ります。",
        "en": "Turn the text into audio with Fish Audio and play it. It plays even when speech is off or the tag is "
              "filtered out, and is added to the history.",
    },
    "tip.composer.clear": {
        "ja": "入力欄を空にします。元に戻すには Ctrl+Z を使います。",
        "en": "Empty the text box. Use Ctrl+Z to bring the text back.",
    },
    "tip.composer.acting": {
        "ja": "カーソルの位置に演技タグを入れます。効くかどうかはモデルによります（drama-3 は対応しています）。",
        "en": "Insert this acting tag at the cursor. Whether it has an effect depends on the model (drama-3 follows them).",
    },
    "tip.composer.wrap": {
        "ja": "選んだ範囲をこのタグで囲みます。何も選んでいなければ、空の対を入れて、間にカーソルを置きます。",
        "en": "Wrap the selected text in this tag. With nothing selected, an empty pair is inserted "
              "and the cursor is put inside it.",
    },
    "tip.tags.key": {
        "ja": "送り手が category に書く値。英小文字・数字・- _ で32文字まで。追加したあとは変えられません。",
        "en": "The value senders write in category: lower-case letters, digits, - and _, up to 32 characters. "
              "It cannot be changed after the tag is added.",
    },
    "tip.tags.label": {
        "ja": "画面に出す名前。いつでも変えられます。",
        "en": "The name shown in the window. It can be changed at any time.",
    },
    "tip.tags.add": {
        "ja": "欄に書いたキーと表示名で、新しいタグを足します。新しいタグは、読み上げる（チェックあり）で始まります。",
        "en": "Add a new tag with the key and display name in the fields. A new tag starts ticked (spoken).",
    },
    "tip.tags.rename": {
        "ja": "一覧で選んだタグの表示名を、欄に書いた名前に変えます。キーは変わりません。",
        "en": "Change the display name of the selected tag to the name in the field. The key stays the same.",
    },
    "tip.tags.delete": {
        "ja": "一覧で選んだタグを消します。消したタグ宛てのメッセージは、受け皿のタグ（other）として扱います。"
              "古い履歴の行には、キーがそのまま出ます。",
        "en": "Delete the selected tag. Messages for a deleted tag are filed under the catch-all tag (other). "
              "Old history rows show the bare key.",
    },
    "tip.tags.move": {
        "ja": "一覧で選んだタグの並び順を変えます。フィルタのチェックボックスの並びも同じ順になります。",
        "en": "Move the selected tag up or down. The filter checkboxes follow the same order.",
    },
    # ---- エラー ----
    "err.tag_shape": {"ja": "タグの一覧の形が違います", "en": "The tag list has the wrong shape"},
    "err.tag_key": {
        "ja": "タグのキーに使えない文字があります: {key}（英小文字・数字・- _ で32文字まで）",
        "en": "Invalid tag key: {key} (lower-case letters, digits, - and _, up to 32 characters)",
    },
    "err.empty_text": {"ja": "文章が空です", "en": "The text is empty"},
    "err.no_audio": {"ja": "この履歴の音声は残っていません", "en": "The audio for this entry is no longer cached"},
    # ---- 既定のタグの表示名 ----
    "cat.report": {"ja": "定期報告", "en": "Report"},
    "cat.chat": {"ja": "雑談", "en": "Chat"},
    "cat.question": {"ja": "質問・確認", "en": "Question"},
    "cat.alert": {"ja": "警告", "en": "Alert"},
    "cat.other": {"ja": "その他", "en": "Other"},
}

# 「文章を作って再生」の挿入ボタン。読み上げの指示なので、言語ごとに別の一覧を持つ。
ACTING_TAGS = {
    "ja": ["[明るく]", "[嬉しそうに]", "[優しく]", "[真剣に]", "[驚いて]", "[悲しそうに]",
           "[怒って]", "[ささやいて]", "[くすくす笑って]", "[ため息をついて]"],
    "en": ["[cheerfully]", "[happily]", "[gently]", "[seriously]", "[surprised]", "[sadly]",
           "[angrily]", "[whispering]", "[giggling]", "[sighing]"],
}


def set_language(lang):
    """言語を切り替える。知らない値なら何もしない。"""
    global _language
    if lang in LANGUAGES:
        _language = lang


def language():
    return _language


def t(name, /, **kw):
    """今の言語の文字列。{name} の形の穴は kw で埋める。"""
    text = STRINGS[name][_language]
    return text.format(**kw) if kw else text


def every(name):
    """そのキーの、全部の言語の文字列（「どの言語の既定値とも同じか」を調べるのに使う）。"""
    return set(STRINGS[name].values())


def acting_tags():
    return ACTING_TAGS[_language]
