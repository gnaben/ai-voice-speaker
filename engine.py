"""yomiage-tagvoice の中身（GUI なし）。

queue\\ の JSON を監視し、Fish Audio で音声を作って PC スピーカーで鳴らす。
GUI からは Engine のメソッドを呼び、Engine.events（queue.Queue）で変化を受け取る。
"""
import ctypes
import ipaddress
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime

import i18n
from commands import READ_ONLY, TYPE_COMMAND, describe, message_type

BASE = os.path.dirname(os.path.abspath(__file__))

# ==== ここから: この置き場所ごとに変えてよい値 ====
# アプリの名前とバージョン。バージョンはここだけで管理する（ウィンドウのタイトルとログに出る）。
APP_NAME = "yomiage-tagvoice"
VERSION = "0.8.0"
# 二重起動を見つけるための名前（Windows）、MP3 の既定ファイル名の頭、再生に使う内部の名前（Windows）
MUTEX_NAME = "Local\\YomiageTagvoice"
EXPORT_PREFIX = "voice"
MCI_ALIAS = "yomiagetagvoice"
# Fish Audio の API キーの置き場所。環境変数 FISH_API_KEY があればそちらを優先する。
FISH_ENV = os.path.join(BASE, "fish.env")
# 既定の声（Fish Audio の reference_id）。空なら reference_id を送らず、Fish 側の既定の声になる。
DEFAULT_VOICE = ""
# 画面の言語の既定（"ja" か "en"）。画面の Language で切り替えられ、settings.json に保存される。
DEFAULT_LANGUAGE = "en"
# 待ち受けアドレスの既定。この PC の中だけ。ほかの機械から送るなら VPN のアドレスか 0.0.0.0 にする
DEFAULT_WS_HOST = "127.0.0.1"
# 既定のタグに足す、この置き場所だけのタグ {キー: 表示名}。"other" の前に入る。
EXTRA_CATEGORY_LABELS = {}
# ==== ここまで ====

APP_TITLE = f"{APP_NAME} v{VERSION}"
FISH_URL = "https://api.fish.audio/v1/tts"
TTS_MODEL = "drama-3"

# 表示名が言語で切り替わる、組み込みのタグ。表示名は i18n の cat.<キー>。
BUILTIN_CATEGORIES = ["report", "chat", "question", "alert", "other"]
# メッセージの category が無い・知らない値のときの受け皿。このタグだけは消せない。
FALLBACK_CATEGORY = "other"
CATEGORY_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


def default_category_labels(lang=None):
    """タグ（カテゴリ）の既定 {キー: 表示名}。順番は画面に出す順番。

    GUI の「タグを編集」で足したり消したり名前を変えたりでき、結果は settings.json の
    category_labels に入る。
    """
    lang = lang or DEFAULT_LANGUAGE
    labels = {k: i18n.STRINGS["cat." + k][lang] for k in BUILTIN_CATEGORIES if k != FALLBACK_CATEGORY}
    labels.update(EXTRA_CATEGORY_LABELS)
    labels[FALLBACK_CATEGORY] = i18n.STRINGS["cat." + FALLBACK_CATEGORY][lang]
    return labels


DEFAULT_CATEGORY_LABELS = default_category_labels()
# どの入り口から来たか。キューに置く時点で JSON の "source" に書く。
# 無い・知らない値はフォルダに直接置かれたものとして "folder" 扱い。
# "shared" は共有フォルダ（Google Drive などの同期フォルダ）から拾ったもの（shared_folder.py）。
# このほかに "app"（アプリの画面で書いた文章）があるが、外から送られてくるメッセージでは名乗れない。
SOURCES = ["ws", "http", "folder", "shared"]
# 履歴の「状態」。history.json にはこの英字のまま入り、画面では i18n の status.<値> で表示する。
STATUSES = ["waiting", "generating", "playing", "played", "stopped", "failed",
            "filtered", "discarded_off", "no_text",
            # コマンド（commands.py）の行。実行したもの / 共有フォルダの許可が無くて断ったもの
            # command_no_reply: 返事で答えるコマンド（get_status）が、返事を返せない入り口から届いた
            "command_done", "command_refused", "command_no_reply"]
# 言語切替の前の history.json には、日本語の文字列がそのまま入っている。読み込むときに直す。
LEGACY_STATUSES = {i18n.STRINGS["status." + code]["ja"]: code for code in STATUSES}
EXPIRE_SEC = 15 * 60
# 共有フォルダを確かめる間隔（秒）の既定と範囲
SHARED_INTERVAL_DEFAULT = 3
SHARED_INTERVAL_MIN, SHARED_INTERVAL_MAX = 1, 60


def clean_ip(value):
    """IP アドレスとして読める文字列ならそれを、だめなら None を返す。"""
    try:
        return str(ipaddress.ip_address(str(value).strip()))
    except ValueError:
        return None
HISTORY_MAX = 200
CACHE_MAX = 50
DONE_KEEP_SEC = 7 * 24 * 3600

DEFAULT_SETTINGS = {
    "enabled": True,
    "keep_when_off": False,
    "category_labels": dict(DEFAULT_CATEGORY_LABELS),
    "categories": {c: True for c in DEFAULT_CATEGORY_LABELS},  # フィルタの ON/OFF
    "volume": 80,
    "language": DEFAULT_LANGUAGE,
    "tts_model": TTS_MODEL,  # Fish Audio の model ヘッダ。履歴の「モデル」列に出る
    "tts_reference_id": DEFAULT_VOICE,  # Fish Audio の声（reference_id）
    "export_dir": "",  # MP3 を最後に書き出したフォルダ（次回の保存ダイアログの初期位置）
    "ws_enabled": True,
    "ws_host": DEFAULT_WS_HOST,
    "ws_port": 8765,
    "ws_token": "",  # 空なら初回起動時に生成して保存する
    # 共有フォルダ（Google Drive などの同期フォルダ）に置かれた JSON を読む（shared_folder.py）
    "shared_enabled": False,
    "shared_dir": "",  # 見張るフォルダ。空なら未設定
    "shared_interval": SHARED_INTERVAL_DEFAULT,  # 確かめる間隔（秒）
    "shared_cleanup": True,  # 1時間たった発話ファイルを共有フォルダから消す
    # 共有フォルダに置かれたコマンド（発話 ON/OFF・音量など）を実行する。既定は断る。
    # フォルダに書ける人なら誰でもミュートを解除できるようになるので、画面でチェックしたときだけ。
    "shared_commands": False,
}


def valid_category_key(value):
    return isinstance(value, str) and bool(CATEGORY_KEY_RE.match(value))


def clean_category_labels(labels):
    """タグの一覧 {キー: 表示名} を検査して整える。だめなら ValueError。"""
    if not isinstance(labels, dict):
        raise ValueError(i18n.t("err.tag_shape"))
    out = {}
    for key, label in labels.items():
        if not valid_category_key(key):
            raise ValueError(i18n.t("err.tag_key", key=repr(key)))
        label = label.strip() if isinstance(label, str) else ""
        out[key] = label[:40] or key
    out.setdefault(FALLBACK_CATEGORY, DEFAULT_CATEGORY_LABELS[FALLBACK_CATEGORY])
    return out


def optional_name(value):
    """メッセージの model / voice 用。中身のある短い文字列ならそれを、違えば None を返す。"""
    if isinstance(value, str) and value.strip() and len(value.strip()) <= 100:
        return value.strip()
    return None


def normalize_message(msg):
    """受け取った {text, category, ts} を検査して整える。だめなら ValueError。"""
    if message_type(msg) == TYPE_COMMAND:  # コマンドは発話のキューには入れない
        raise ValueError("a command cannot be queued as speech")
    if not isinstance(msg.get("text"), str) or not msg["text"].strip():
        raise ValueError("text is required")  # 送り手に返る。言語は切り替えない
    category = msg.get("category")
    out = {
        "text": msg["text"],
        # ここでは形だけ見る。登録済みのタグかどうかは、処理するときの設定で決める
        "category": category if valid_category_key(category) else FALLBACK_CATEGORY,
        "ts": str(msg.get("ts") or time.strftime("%Y-%m-%dT%H:%M:%S%z")),
    }
    # 任意: この1件だけ使うモデルと声。指定があれば設定より優先する
    for key in ("model", "voice"):
        if optional_name(msg.get(key)):
            out[key] = optional_name(msg[key])
    return out

_log_lock = threading.Lock()


def log(base, *args):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(a) for a in args)
    path = os.path.join(base, "logs", "app.log")
    with _log_lock:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def fish_key():
    env = os.environ.get("FISH_API_KEY", "").strip()
    if env:
        return env
    try:
        with open(FISH_ENV, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("FISH_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"') or None
    except OSError:
        pass
    return None


def clean_for_speech(text):
    """読み上げに向かないものを落とす。

    [明るく] のような演技タグ、<whisper>…</whisper> や <|phoneme_start|> のような
    山括弧のタグは Fish への指示なので、1文字も削らない。
    落とすのは URL、絵文字、Markdown の飾り（* と `、行頭の # と >）だけ。
    """
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️]", "", text)
    text = re.sub(r"(?m)^[ \t]*(#{1,6}|>+)[ \t]+", "", text)  # 行頭の見出し・引用の記号
    text = re.sub(r"[*`]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def build_tts_request(text, model, reference_id, key):
    """Fish Audio への TTS リクエストを組み立てる。キーはヘッダにだけ入る。"""
    body = {"text": text, "format": "opus", "latency": "low"}
    if reference_id:
        body["reference_id"] = reference_id
    return urllib.request.Request(
        FISH_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "model": model,
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )


def fish_tts(text, out_path, model=TTS_MODEL, reference_id=DEFAULT_VOICE):
    """Fish Audio で opus を作って out_path に保存する。失敗は例外。"""
    key = fish_key()
    if not key:
        raise RuntimeError("FISH_API_KEY is not set (put it in fish.env or the environment)")
    req = build_tts_request(text, model, reference_id, key)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            audio = resp.read()
    except urllib.error.HTTPError as e:
        # 例外の文字列にリクエストヘッダ（キー）は含まれないが、念のため自前の文にする
        raise RuntimeError(f"Fish Audio HTTP {e.code}") from None
    if not audio:
        raise RuntimeError("Fish Audio returned an empty response")
    with open(out_path, "wb") as f:
        f.write(audio)


# ---- 再生（OS ごとに分かれる。Windows は MCI、macOS は afplay） ----
IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
# 子プロセスを起こすとき、Windows では黒い窓を出さない
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
# macOS の再生コマンド（OS に最初から入っている）
AFPLAY = ["afplay"]
# macOS では、ログイン時の自動起動（LaunchAgent）から動かすと PATH に Homebrew が入らないので、ここも探す
FFMPEG_EXTRA_DIRS = ["/opt/homebrew/bin", "/usr/local/bin"] if IS_MAC else []


def ffmpeg_path():
    """ffmpeg の場所。PATH に無ければ、macOS では Homebrew の置き場所も探す。"""
    found = shutil.which("ffmpeg")
    if found:
        return found
    for folder in FFMPEG_EXTRA_DIRS:
        candidate = os.path.join(folder, "ffmpeg")
        if os.path.exists(candidate):
            return candidate
    return "ffmpeg"  # 無ければ、呼んだところで「見つからない」の例外になる


def to_wav(opus_path, wav):
    subprocess.run(
        [ffmpeg_path(), "-y", "-loglevel", "error", "-i", opus_path, "-ar", "48000", "-ac", "2", wav],
        check=True,
        capture_output=True,
        **NO_WINDOW,
    )


def _mci(cmd):
    buf = ctypes.create_unicode_buffer(256)
    err = ctypes.windll.winmm.mciSendStringW(cmd, buf, 255, None)
    if err:
        raise RuntimeError(f"MCI error {err}: {cmd.split(' ')[0]}")
    return buf.value


def _play_mci(wav, get_volume, stop_event):
    """Windows: MCI で鳴らす。再生中も音量変更と停止が効く。

    MCI は開いたスレッドからしか操作できないので、全部この関数の中で済ませる。
    """
    alias = MCI_ALIAS
    _mci(f'open "{wav}" type mpegvideo alias {alias}')
    try:
        vol = None
        _mci(f"play {alias}")
        while True:
            v = max(0, min(100, int(get_volume())))
            if v != vol:
                vol = v
                _mci(f"setaudio {alias} volume to {vol * 10}")
            if stop_event.is_set():
                _mci(f"stop {alias}")
                return "stopped"
            if _mci(f"status {alias} mode") != "playing":
                return "played"
            time.sleep(0.05)
    finally:
        try:
            _mci(f"close {alias}")
        except RuntimeError:
            pass


def _play_afplay(wav, get_volume, stop_event):
    """macOS: afplay で鳴らす。停止は効く。音量は鳴らし始めの値で、再生中の変更は次の1件から効く。"""
    volume = max(0, min(100, int(get_volume()))) / 100
    proc = subprocess.Popen(AFPLAY + ["-v", f"{volume:.2f}", wav],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while True:
            if stop_event.is_set():
                return "stopped"
            code = proc.poll()
            if code is not None:
                if code != 0:
                    raise RuntimeError(f"afplay exited with code {code}")
                return "played"
            time.sleep(0.05)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()


def play_audio(opus_path, get_volume, stop_event):
    """opus を wav に直して、その OS のやり方で鳴らす。

    get_volume() は 0〜100。戻り値は "played" か "stopped"。
    """
    if IS_WINDOWS:
        play = _play_mci
    elif IS_MAC:
        play = _play_afplay
    else:
        raise RuntimeError(f"playback is not supported on this platform: {sys.platform}")
    wav = os.path.splitext(opus_path)[0] + ".wav"
    to_wav(opus_path, wav)
    try:
        return play(wav, get_volume, stop_event)
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass


class Engine:
    def __init__(self, base=BASE, tts=fish_tts, player=play_audio):
        self.base = base
        self.queue_dir = os.path.join(base, "queue")
        self.done_dir = os.path.join(base, "done")
        self.cache_dir = os.path.join(base, "cache")
        self.settings_path = os.path.join(base, "settings.json")
        self.history_path = os.path.join(base, "history.json")
        for d in (self.queue_dir, self.done_dir, self.cache_dir):
            os.makedirs(d, exist_ok=True)
        self.tts = tts
        self.player = player
        self.events = queue.Queue()  # ("state", state, pending) / ("history",)
        self.lock = threading.Lock()
        self.settings = self._load_settings()
        self._settings_mtime = self._mtime(self.settings_path)
        saved = self._load_json(self.settings_path, None)
        if isinstance(saved, dict) and (
            set(self.settings) - set(saved)
            or set(self.settings["categories"]) - set(saved.get("categories") or {})
        ):
            # 新しく増えた項目（声のID、新しいカテゴリなど）を、手で書き換えられるようにファイルへ書き出す
            self.update_settings()
        self.history = self._load_json(self.history_path, [])
        for h in self.history:  # 言語切替の前の履歴は、状態が日本語の文字列で入っている
            h["status"] = LEGACY_STATUSES.get(h.get("status"), h.get("status"))
        self.state = "idle"
        self.pending = 0
        self._replays = queue.Queue()
        self._stop_play = threading.Event()
        self._quit = threading.Event()
        self._thread = None
        self._seq = 0

    # ---- 設定 ----
    @staticmethod
    def _load_json(path, default):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def _save_json(self, path, data):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    def _load_settings(self):
        s = json.loads(json.dumps(DEFAULT_SETTINGS))
        saved = self._load_json(self.settings_path, {})
        if isinstance(saved, dict):
            for k in ("enabled", "keep_when_off", "ws_enabled", "shared_enabled", "shared_cleanup",
                      "shared_commands"):
                if isinstance(saved.get(k), bool):
                    s[k] = saved[k]
            for k in ("ws_host", "ws_token", "tts_model", "tts_reference_id", "export_dir"):
                if isinstance(saved.get(k), str) and saved[k].strip():
                    s[k] = saved[k].strip()
            if saved.get("language") in i18n.LANGUAGES:
                s["language"] = saved["language"]
            if isinstance(saved.get("ws_port"), int) and 0 < saved["ws_port"] < 65536:
                s["ws_port"] = saved["ws_port"]
            if isinstance(saved.get("shared_dir"), str):  # 空（未設定）に戻せる
                s["shared_dir"] = saved["shared_dir"].strip()
            interval = saved.get("shared_interval")
            if isinstance(interval, (int, float)) and not isinstance(interval, bool):
                s["shared_interval"] = max(SHARED_INTERVAL_MIN, min(SHARED_INTERVAL_MAX, int(interval)))
            if isinstance(saved.get("volume"), (int, float)):
                s["volume"] = max(0, min(100, int(saved["volume"])))
            try:  # タグの一覧。壊れていたら既定に戻す
                s["category_labels"] = clean_category_labels(saved["category_labels"])
            except (KeyError, ValueError):
                pass
            on = saved.get("categories") if isinstance(saved.get("categories"), dict) else {}
            s["categories"] = {
                c: on[c] if isinstance(on.get(c), bool) else True for c in s["category_labels"]
            }
        i18n.set_language(s["language"])
        return s

    def category_keys(self):
        return list(self.settings["category_labels"])

    def category_label(self, key):
        """タグの表示名。消されたタグ（古い履歴に残っているもの）はキーをそのまま返す。

        組み込みのタグで、表示名を既定から変えていないものは、今の言語の名前で返す。
        """
        label = self.settings["category_labels"].get(key, key)
        if key in BUILTIN_CATEGORIES and label in i18n.every("cat." + key):
            return i18n.t("cat." + key)
        return label

    def category_labels(self):
        """画面に出す {キー: 表示名}（今の言語で）。"""
        return {k: self.category_label(k) for k in self.settings["category_labels"]}

    def set_category_labels(self, labels):
        """タグの一覧を入れ替える（追加・削除・表示名の変更・並べ替え）。だめなら ValueError。

        残るタグのフィルタ ON/OFF は保ち、新しいタグは ON で始める。
        """
        labels = clean_category_labels(labels)
        with self.lock:
            on = self.settings["categories"]
            self.settings["category_labels"] = labels
            self.settings["categories"] = {c: on.get(c, True) for c in labels}
            self._save_json(self.settings_path, self.settings)
            self._settings_mtime = self._mtime(self.settings_path)
        log(self.base, f"categories updated: {', '.join(labels)}")
        self.events.put(("settings",))

    def update_settings(self, **changes):
        with self.lock:
            for k, v in changes.items():
                if k == "categories":
                    self.settings["categories"].update(v)
                else:
                    self.settings[k] = v
            i18n.set_language(self.settings["language"])
            self._save_json(self.settings_path, self.settings)
            self._settings_mtime = self._mtime(self.settings_path)

    @staticmethod
    def _mtime(path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return None

    def reload_settings_if_changed(self):
        """settings.json が外から書き換えられていたら読み直す。読み直したら True。

        起動中に手で書き換えても、再起動なしで次の処理から効くようにするため。
        書きかけなどで読めないときは今の設定のまま続ける。
        """
        with self.lock:
            mtime = self._mtime(self.settings_path)
            if mtime is None or mtime == self._settings_mtime:
                return False
            self._settings_mtime = mtime
            if not isinstance(self._load_json(self.settings_path, None), dict):
                log(self.base, "settings.json changed but is not readable; keeping current settings")
                return False
            self.settings = self._load_settings()
        log(self.base, "settings.json changed on disk; reloaded")
        self.events.put(("settings",))
        return True

    # ---- GUI から呼ぶ操作 ----
    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def shutdown(self):
        self._quit.set()
        self._stop_play.set()
        if self._thread:
            self._thread.join(timeout=3)

    def stop_playback(self):
        """いま生成中・再生中の1件を止める。"""
        if self.state != "idle":
            self._stop_play.set()

    def clear_queue(self):
        """待っているもの（フォルダ内と再再生待ち）を全部捨てる。"""
        n = 0
        for path in self._pending_files():
            try:
                os.remove(path)
                n += 1
            except OSError:
                pass
        while True:
            try:
                self._replays.get_nowait()
                n += 1
            except queue.Empty:
                break
        log(self.base, f"queue cleared: {n} item(s)")
        return n

    def run_command(self, cmd, source, ip=None):
        """検査済みのコマンド（commands.check_command の結果）を実行する。送り手に返す dict を返す。

        どのスレッドから呼んでもよい。設定は鍵の中で書き換えて保存し、画面には ("command",) で
        知らせる（画面の部品は、Tk のスレッドが poll() の中で合わせる）。
        実行したものは履歴に1行残る（いつ・どの経路から・何を）。
        """
        name = cmd["command"]
        reply = {"ok": True, "command": name}
        if name in READ_ONLY:
            # 何も変えないので、履歴には残さず（定期的に聞かれると履歴が埋まる）、ログにだけ残す
            reply.update(self.status())
            log(self.base, f"command done via {source} from {clean_ip(ip) or 'unknown'}: {describe(cmd)}")
            return reply
        if name == "set_enabled":
            self.update_settings(enabled=cmd["value"])
            reply["value"] = cmd["value"]
        elif name == "set_tag":
            tag = cmd["tag"]
            with self.lock:
                known = tag in self.settings["categories"]
            if not known:  # 無いタグは何もしない。記録だけ残す
                log(self.base, f"command ignored via {source} from {clean_ip(ip) or 'unknown'}:"
                               f" {describe(cmd)} (unknown tag)")
                return {"ok": False, "command": name, "error": "unknown tag: %.40s" % tag}
            self.update_settings(categories={tag: cmd["value"]})
            reply.update(tag=tag, value=cmd["value"])
        elif name == "set_volume":
            self.update_settings(volume=cmd["value"])
            reply["value"] = cmd["value"]
        elif name == "stop":
            reply["stopped"] = self.state != "idle"
            self.stop_playback()
        elif name == "clear_queue":
            reply["cleared"] = self.clear_queue()
        else:  # check_command を通っていれば来ない
            return {"ok": False, "command": name, "error": "unknown command"}
        self._add_history(describe(cmd), "", "command_done", source, clean_ip(ip), kind="command")
        log(self.base, f"command done via {source} from {clean_ip(ip) or 'unknown'}: {describe(cmd)}")
        self.events.put(("command",))
        return reply

    def status(self):
        """get_status の返事に入れる、今の状態。秘密は入れない。

        入れないもの: トークン、声の ID、API キー、フォルダの場所、履歴の中身、送信元のアドレス。
        """
        with self.lock:
            s = self.settings
            out = {
                "enabled": s["enabled"],  # 発話全体の ON/OFF
                "keep_when_off": s["keep_when_off"],  # OFF の間のメッセージを溜めるか
                "tags": dict(s["categories"]),  # {タグのキー: ON/OFF}
                "volume": s["volume"],
                "shared_folder": {"enabled": s["shared_enabled"], "commands": s["shared_commands"]},
            }
        out["tag_labels"] = self.category_labels()  # {タグのキー: 画面に出している名前}
        out["state"] = self.state  # "idle" / "generating" / "playing"
        out["queue"] = len(self._pending_files()) + self._replays.qsize()  # 待っている件数
        out["version"] = VERSION
        return out

    def refuse_command(self, cmd, source, ip=None, reason="not_allowed"):
        """実行しなかったコマンドを、履歴とログに残す（後から気づけるように）。

        reason: "not_allowed" は許可が無い。"no_reply" は返事を返せない入り口に、返事で答えるコマンドが来た。
        """
        status, why = {
            "not_allowed": ("command_refused", "commands from this route are not allowed"),
            "no_reply": ("command_no_reply", "this route cannot send a reply"),
        }[reason]
        self._add_history(describe(cmd), "", status, source, clean_ip(ip), kind="command")
        log(self.base, f"command refused via {source} from {clean_ip(ip) or 'unknown'}: {describe(cmd)} ({why})")

    def replay(self, entry_id):
        self._replays.put(entry_id)

    def compose(self, text, category=None, model=None):
        """アプリの画面で書いた文章を生成して再生する。履歴の id を返す。だめなら ValueError。

        自分で押して鳴らすものなので、発話 OFF やフィルタには関係なく鳴らす。
        履歴とキャッシュには、外から届いたものと同じように残る。
        """
        if not isinstance(text, str) or not text.strip():
            raise ValueError(i18n.t("err.empty_text"))
        if category not in self.settings["category_labels"]:
            category = FALLBACK_CATEGORY
        entry = self._add_history(
            text.strip(), category, "waiting", "app", req_model=optional_name(model)
        )
        log(self.base, f"composed [{category}] {entry['text'][:40]!r}")
        self._replays.put(entry["id"])
        return entry["id"]

    def replay_with_model(self, entry_id, model):
        """履歴の1件を、モデルを変えて再生する。

        同じテキスト・声・モデルの音声が残っていればそれを鳴らす（履歴は増えない）。
        無ければ新しく生成し、「再生成」として履歴に1件足す。
        """
        self._replays.put((entry_id, model))

    def audio_path(self, entry_id):
        """履歴の1件の音声キャッシュ（opus）の場所。残っていなければ None。"""
        entry = next((h for h in self.history if h["id"] == entry_id), None)
        if entry and entry.get("audio"):
            path = os.path.join(self.cache_dir, entry["audio"])
            if os.path.exists(path):
                return path
        return None

    def default_export_name(self, entry_id):
        """MP3 書き出しの既定のファイル名: <EXPORT_PREFIX>_日付-時刻_カテゴリ_モデル.mp3"""
        entry = next((h for h in self.history if h["id"] == entry_id), None)
        if not entry:
            return EXPORT_PREFIX + ".mp3"
        stamp = re.sub(r"[^0-9 ]", "", entry["time"]).replace(" ", "-")  # 20261212-041503
        parts = [EXPORT_PREFIX, stamp, entry["category"], entry.get("model") or ""]
        name = "_".join(p for p in parts if p)
        return re.sub(r'[\\/:*?"<>|\s]', "-", name) + ".mp3"

    def export_mp3(self, entry_id, dest):
        """履歴の1件の音声キャッシュを MP3 に変換して dest に保存する。失敗は例外。"""
        src = self.audio_path(entry_id)
        if not src:
            raise FileNotFoundError(i18n.t("err.no_audio"))
        tmp = dest + ".part"  # 途中で失敗しても、書きかけの MP3 を残さない
        try:
            subprocess.run(
                [ffmpeg_path(), "-y", "-loglevel", "error", "-i", src,
                 "-codec:a", "libmp3lame", "-q:a", "2", "-f", "mp3", tmp],
                check=True,
                capture_output=True,
                **NO_WINDOW,
            )
            os.replace(tmp, dest)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        log(self.base, f"exported mp3: {os.path.basename(dest)} ({os.path.getsize(dest)} bytes)")

    def ensure_ws_token(self):
        """WebSocket 用の共有トークン。無ければ作って settings.json に保存する。"""
        if not self.settings["ws_token"]:
            self.update_settings(ws_token=secrets.token_urlsafe(32))
            log(self.base, "ws token generated and saved to settings.json")
        return self.settings["ws_token"]

    def enqueue(self, msg, ip=None, source="ws", mtime=None, msg_id=None):
        """メッセージを queue\\ に原子的に置く（WebSocket / HTTP / 共有フォルダ用）。ファイル名を返す。

        mtime を渡すと、置いたファイルの更新時刻をその値にする。共有フォルダから拾ったものの
        順番と15分の期限を、元のファイルが書かれた時刻で数えるため。
        """
        out = normalize_message(msg)
        # 送り手が何を書いてきても、経路と送信元はここで付け直す
        out["source"] = source
        out["source_ip"] = clean_ip(ip)
        if msg_id:
            out["msg_id"] = msg_id  # 送り手が付けた id（done\\ に残るので、後から追える）
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.json"
        part = os.path.join(self.queue_dir, name + ".part")
        with open(part, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
        if mtime is not None:
            os.utime(part, (mtime, mtime))
        os.replace(part, os.path.join(self.queue_dir, name))
        return name

    # ---- 内部 ----
    def _pending_files(self):
        try:
            names = [n for n in os.listdir(self.queue_dir) if n.lower().endswith(".json")]
        except OSError:
            return []
        paths = [os.path.join(self.queue_dir, n) for n in names]

        def mtime(p):
            try:
                return os.path.getmtime(p)
            except OSError:
                return 0

        return sorted(paths, key=lambda p: (mtime(p), p))

    def _set_state(self, state):
        self.state = state
        self.pending = len(self._pending_files()) + self._replays.qsize()
        self.events.put(("state", state, self.pending))

    def _add_history(self, text, category, status, source, ip=None, audio=None,
                     req_model=None, req_voice=None, kind=None):
        with self.lock:  # 画面のスレッドからも呼ばれるので、番号は鍵の中で進める
            self._seq += 1
            seq = self._seq
        entry = {
            "id": f"{int(time.time() * 1000)}-{seq}",
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "category": category,
            "source": source,
            "ip": ip,  # 分からないときは None（画面では「不明」）
            # 音声を生成するときに入る。生成していなければ None
            "model": None,
            "reference_id": None,
            # 送り手がメッセージで指定してきたモデルと声（無ければ None で、設定の値を使う）
            "req_model": req_model,
            "req_voice": req_voice,
            "text": text,
            "status": status,
            "audio": audio,
        }
        if kind:  # "command": 発話ではなくコマンドの行。再生はできない
            entry["kind"] = kind
        with self.lock:
            self.history.append(entry)
            del self.history[:-HISTORY_MAX]
        self._save_history()
        return entry

    def _save_history(self):
        with self.lock:
            self._save_json(self.history_path, self.history)
        self.events.put(("history",))

    def _set_status(self, entry, status):
        entry["status"] = status
        self._save_history()

    def _run(self):
        last_prune = 0
        while not self._quit.is_set():
            try:
                self.reload_settings_if_changed()
                if time.time() - last_prune > 3600:
                    last_prune = time.time()
                    self._prune()
                if not self._step():
                    self._set_state("idle")
                    self._quit.wait(0.5)
            except Exception as e:  # 監視スレッドは落とさない
                log(self.base, f"worker error: {type(e).__name__}: {e}")
                self._quit.wait(2)

    def _step(self):
        """1件処理したら True。やることが無ければ False。"""
        try:
            entry_id = self._replays.get_nowait()
        except queue.Empty:
            pass
        else:
            if isinstance(entry_id, tuple):
                self._regenerate(*entry_id)
                return True
            entry = next((h for h in self.history if h["id"] == entry_id), None)
            if entry and entry.get("kind") != "command":  # コマンドの行は読み上げない
                if entry["status"] != "waiting":  # waiting は画面で書いたばかりの文章（compose）
                    log(self.base, f"replay [{entry['category']}] {entry['text'][:40]!r}")
                self._speak(entry)
            return True

        for path in self._pending_files():
            name = os.path.basename(path)
            try:
                age = time.time() - os.path.getmtime(path)
            except OSError:
                continue
            if age > EXPIRE_SEC:
                self._discard(path)
                log(self.base, f"expired (>{EXPIRE_SEC // 60}min), discarded: {name}")
                continue
            with self.lock:
                enabled = self.settings["enabled"]
                keep = self.settings["keep_when_off"]
                cats = dict(self.settings["categories"])
            if not enabled and keep:
                continue  # 溜めておく（15分で期限切れ）
            try:
                with open(path, encoding="utf-8-sig") as f:
                    msg = json.load(f)
                if message_type(msg) == TYPE_COMMAND:
                    # queue\\ はコマンドの入り口にしない。ここは同期や共有で外から書ける場所に
                    # されていることがあり、共有フォルダの許可チェックの抜け道になるため。
                    # それに、ここは前の発話が終わってから読むので、stop が間に合わない。
                    raise ValueError("commands are not accepted through the queue folder")
                text = str(msg["text"]).strip()
                if not text:
                    raise ValueError("empty text")
                category = msg.get("category")
                if category not in self.settings["category_labels"]:
                    category = FALLBACK_CATEGORY
                source = msg.get("source")
                if source not in SOURCES:
                    source = "folder"
                ip = clean_ip(msg.get("source_ip"))
                via = f"via {source} from {ip or 'unknown'}"
                req = {
                    "req_model": optional_name(msg.get("model")),
                    "req_voice": optional_name(msg.get("voice")),
                }
            except (OSError, ValueError, KeyError, TypeError) as e:
                log(self.base, f"bad queue file {name}: {type(e).__name__}: {e}")
                self._move_done(path, suffix=".bad")
                continue
            self._move_done(path)
            if not enabled:
                self._add_history(text, category, "discarded_off", source, ip, **req)
                log(self.base, f"discarded (speech OFF) [{category}] {via} {text[:40]!r}")
                continue
            if not cats.get(category, True):
                self._add_history(text, category, "filtered", source, ip, **req)
                log(self.base, f"filtered out [{category}] {via} {text[:40]!r}")
                continue
            log(self.base, f"accepted [{category}] {via} {text[:40]!r}")
            self._speak(self._add_history(text, category, "waiting", source, ip, **req))
            return True
        return False

    def _regenerate(self, entry_id, model):
        src = next((h for h in self.history if h["id"] == entry_id), None)
        model = optional_name(model)
        if not src or not model or src.get("kind") == "command":
            return
        # 声は元の発話のものを引き継ぐ（まだ生成していなければ、指定か今の設定）
        voice = src.get("reference_id") or src.get("req_voice") or self.settings["tts_reference_id"]
        with self.lock:
            candidates = list(reversed(self.history))
        for h in candidates:  # 同じテキスト・声・モデルの音声が残っていれば使い回す
            if (h["text"] == src["text"] and h.get("model") == model
                    and h.get("reference_id") == voice and h.get("audio")
                    and os.path.exists(os.path.join(self.cache_dir, h["audio"]))):
                log(self.base, f"replay with model {model}: cache hit {src['text'][:40]!r}")
                self._speak(h)
                return
        log(self.base, f"replay with model {model}: regenerating {src['text'][:40]!r}")
        entry = self._add_history(
            src["text"], src["category"], "waiting", src.get("source"), src.get("ip"),
            req_model=model, req_voice=voice,
        )
        entry["regen_of"] = src["id"]  # 履歴で元の発話と区別するための印
        self._speak(entry)

    def _speak(self, entry):
        self._stop_play.clear()
        audio = entry.get("audio")
        path = os.path.join(self.cache_dir, audio) if audio else None
        try:
            if not path or not os.path.exists(path):
                self._set_state("generating")
                self._set_status(entry, "generating")
                spoken = clean_for_speech(entry["text"])
                if not spoken:
                    self._set_status(entry, "no_text")
                    return
                audio = entry["id"] + ".opus"
                path = os.path.join(self.cache_dir, audio)
                t0 = time.time()
                with self.lock:  # 生成のたびに今の設定を読むので、変更は次の生成から効く
                    # メッセージで指定があればそれを、無ければ設定の値を使う
                    model = entry.get("req_model") or self.settings["tts_model"]
                    voice = entry.get("req_voice") or self.settings["tts_reference_id"]
                # 失敗しても、どのモデルと声で試したかは残す
                entry["model"] = model
                entry["reference_id"] = voice
                self.tts(spoken, path, model, voice)  # voice が空なら Fish 側の既定の声
                entry["audio"] = audio
                log(
                    self.base,
                    f"tts generated {os.path.getsize(path)} bytes in {time.time() - t0:.1f}s"
                    f" (model {model}{' [requested]' if entry.get('req_model') else ''},"
                    f" voice {voice or 'default'}{' [requested]' if entry.get('req_voice') else ''})",
                )
            if self._stop_play.is_set():
                self._set_status(entry, "stopped")
                log(self.base, "stopped before playback")
                return
            self._set_state("playing")
            self._set_status(entry, "playing")
            t0 = time.time()
            result = self.player(path, lambda: self.settings["volume"], self._stop_play)
            dur = time.time() - t0
            if result == "stopped":
                self._set_status(entry, "stopped")
                log(self.base, f"playback stopped by user after {dur:.1f}s")
            else:
                self._set_status(entry, "played")
                log(self.base, f"playback finished: {dur:.1f}s at volume {self.settings['volume']}")
        except Exception as e:
            self._set_status(entry, "failed")
            log(self.base, f"speak failed: {type(e).__name__}: {e}")

    def _discard(self, path):
        try:
            os.remove(path)
        except OSError:
            pass

    def _move_done(self, path, suffix=""):
        name = os.path.basename(path) + suffix
        dest = os.path.join(self.done_dir, name)
        if os.path.exists(dest):
            dest = os.path.join(self.done_dir, f"{int(time.time() * 1000)}-{name}")
        try:
            os.replace(path, dest)
        except OSError as e:
            log(self.base, f"move to done failed {name}: {e}")
            self._discard(path)

    def _prune(self):
        """done\\ の古いファイルと、履歴から外れた音声キャッシュを片付ける。"""
        now = time.time()
        for n in os.listdir(self.done_dir):
            p = os.path.join(self.done_dir, n)
            try:
                if now - os.path.getmtime(p) > DONE_KEEP_SEC:
                    os.remove(p)
            except OSError:
                pass
        with self.lock:
            keep = {h["audio"] for h in self.history[-CACHE_MAX:] if h.get("audio")}
        for n in os.listdir(self.cache_dir):
            if n not in keep:
                try:
                    os.remove(os.path.join(self.cache_dir, n))
                except OSError:
                    pass
