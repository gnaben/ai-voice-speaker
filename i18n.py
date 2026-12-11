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
