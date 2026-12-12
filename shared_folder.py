"""共有フォルダの見張り。

Google Drive などで同期されるフォルダに、送り手が「1発話 = 1 JSON ファイル」を置く。
このアプリはそのフォルダを数秒おきに見て、新しいファイルを queue\\ に移し替える。
そこから先（タグのフィルタ、発話 ON/OFF、履歴、モデルと声の優先順位、15分の期限）は
WebSocket や HTTP で届いたものと同じ処理になる。

ネットワークは使わない。見るのは手元のフォルダだけで、同期は Drive などのアプリに任せる。

コマンド（"type": "command"。発話 ON/OFF・音量など。commands.py）のファイルは、設定の
shared_commands が True のときだけ実行する（画面の「共有フォルダからのコマンドを許可」）。
既定では断って、履歴に「拒否」と残す。期限・重複の見分け・片付けは発話と同じ。

queue\\ の監視との違い:
- queue\\ はこのアプリの中の置き場。置かれたファイルはすぐ読んで done\\ に移す。
- 共有フォルダはほかの端末とも同期される場所。読むときは何も変えない（消さない・動かさない）。
  同じファイルを二度読まないために、処理した id をこのアプリのフォルダの shared_seen.json に
  記録する。古くなった発話ファイルだけ、後から片付ける（設定で止められる）。
"""
import json
import os
import re
import threading
import time

from commands import READ_ONLY, check_command, is_command
from engine import EXPIRE_SEC, log, normalize_message

# 1ファイルの大きさと、読み上げる文章の長さの上限
MAX_FILE_BYTES = 64 * 1024
MAX_TEXT_CHARS = 2000
# 読めない・JSON として壊れているファイルを、何回まで読み直すか（同期の途中かもしれないので）
READ_RETRIES = 5
# 処理済みの記録を残す期間と件数
SEEN_KEEP_SEC = 7 * 24 * 3600
SEEN_MAX = 5000
# 発話ファイルを共有フォルダから消すまでの時間。期限（15分）を十分に過ぎてからにする
CLEANUP_AFTER_SEC = 3600
# メッセージの id に使える形（UUID など）
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def read_message_file(path):
    """JSON ファイルを読む。読めない・壊れているときは OSError か ValueError。"""
    with open(path, "rb") as f:
        raw = f.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("file is too large")
    return json.loads(raw.decode("utf-8-sig"))


def check_message(msg, name):
    """共有フォルダの1ファイルの中身を検査する。(整えたメッセージ, 重複を見分ける鍵, id) を返す。

    だめなら ValueError。id が無い・使えない形のときは、ファイル名を鍵にする。
    """
    if not isinstance(msg, dict):
        raise ValueError("not a JSON object")
    text = msg.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text is required")
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError(f"text is longer than {MAX_TEXT_CHARS} characters")
    for field in ("category", "model", "voice"):
        if msg.get(field) is not None and not isinstance(msg[field], str):
            raise ValueError(f"{field} must be a string")
    ts = msg.get("ts")
    if ts is not None and (isinstance(ts, bool) or not isinstance(ts, (str, int, float))):
        raise ValueError("ts must be a string or a number")
    key, msg_id = message_key(msg, name)
    return normalize_message(msg), key, msg_id


def message_key(msg, name):
    """重複を見分ける鍵と id。id が無い・使えない形のときは、ファイル名を鍵にする。"""
    msg_id = msg.get("id")
    if isinstance(msg_id, int) and not isinstance(msg_id, bool):
        msg_id = str(msg_id)
    if isinstance(msg_id, str) and ID_RE.match(msg_id.strip()):
        msg_id = msg_id.strip()
        return "id:" + msg_id, msg_id
    return "file:" + name, None


def check_file(msg, name):
    """発話でもコマンドでも検査する。(種類, 整えた中身, 鍵, id) を返す。だめなら ValueError。

    種類は "command" か "speak"。
    """
    if is_command(msg):
        cmd = check_command(msg)
        return ("command", cmd) + message_key(msg, name)
    out, key, msg_id = check_message(msg, name)
    return "speak", out, key, msg_id


class SharedFolder:
    def __init__(self, engine, clock=time.time):
        self.engine = engine
        self.clock = clock
        self.seen_path = os.path.join(engine.base, "shared_seen.json")
        self.seen = self._load_seen()  # {鍵: 処理した時刻}
        self.status = None  # "off" / "unset" / "missing" / "watching"
        self._files = {}  # いまフォルダにあるファイルごとの覚え書き {名前: {...}}
        self._folder = None
        self._last_scan = None
        self._last_mtime = 0.0
        self._quit = threading.Event()
        self._thread = None

    # ---- 起動と停止 ----
    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._quit.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self):
        while not self._quit.is_set():
            try:
                self.step()
            except Exception as e:  # 見張りのスレッドは落とさない
                log(self.engine.base, f"shared folder error: {type(e).__name__}: {e}")
            # 短い間隔で設定を見直すので、ON/OFF・フォルダ・間隔の変更はすぐ効く
            self._quit.wait(0.25)

    # ---- 見張り ----
    def step(self, now=None):
        """いまの設定を見て、時間が来ていればフォルダを1回確かめる。確かめたら True。"""
        now = self.clock() if now is None else now
        with self.engine.lock:
            s = self.engine.settings
            enabled, folder, interval = s["shared_enabled"], s["shared_dir"], s["shared_interval"]
        if not enabled or not folder:
            self._set_status("off" if not enabled else "unset")
            self._last_scan = None  # 次に ON にしたら、すぐ確かめる
            return False
        if folder != self._folder:  # フォルダが変わった: 覚え書きは前のフォルダのもの
            self._folder = folder
            self._files = {}
            self._last_scan = None
        if self._last_scan is not None and 0 <= now - self._last_scan < interval:
            return False
        self._last_scan = now
        self.scan(folder, now)
        return True

    def scan(self, folder, now=None):
        """フォルダを1回確かめて、新しいメッセージを queue\\ に置く。置いた件数を返す。"""
        now = self.clock() if now is None else now
        items = []
        try:
            with os.scandir(folder) as entries:
                for e in entries:
                    # .part / .tmp などの書きかけ、隠しファイル、サブフォルダは見ない
                    if not e.name.lower().endswith(".json") or e.name.startswith((".", "~")):
                        continue
                    try:
                        if e.is_file():
                            st = e.stat()
                            items.append((st.st_mtime, e.name, e.path, st.st_size))
                    except OSError:
                        continue
        except OSError as e:
            if self._set_status("missing"):
                log(self.engine.base, f"shared folder cannot be opened: {type(e).__name__}")
            return 0
        self._set_status("watching")
        items.sort()  # 書かれた時刻の順。同じ時刻ならファイル名の順
        names = {item[1] for item in items}
        for name in [n for n in self._files if n not in names]:
            del self._files[name]
        with self.engine.lock:
            cleanup = self.engine.settings["shared_cleanup"]
        queued = 0
        for mtime, name, path, size in items:
            sig = (mtime, size)
            rec = self._files.get(name)
            if rec is None or rec["sig"] != sig:  # 初めて見た、または書き換わった
                rec = self._files[name] = {"sig": sig, "done": False, "tries": 0,
                                           "ours": None, "keep": False}
            if not rec["done"] and self._take(rec, name, path, size, now - mtime, mtime, now):
                queued += 1
            if cleanup and rec["done"] and not rec["keep"] and now - mtime > CLEANUP_AFTER_SEC:
                self._clean_up(rec, name, path, size)
        return queued

    def _take(self, rec, name, path, size, age, mtime, now):
        """1ファイルを読んで queue\\ に置く。置いたら True。rec["done"] は、もう読まなくてよい印。"""
        base = self.engine.base
        if age > EXPIRE_SEC:
            rec["done"] = True
            log(base, f"shared: expired (>{EXPIRE_SEC // 60}min), skipped: {name}")
            return False
        if size > MAX_FILE_BYTES:
            rec["done"], rec["ours"] = True, False
            log(base, f"shared: too large ({size} bytes), skipped: {name}")
            return False
        try:
            msg = read_message_file(path)
        except (OSError, ValueError) as e:  # 同期の途中かもしれない。次の回にもう一度読む
            rec["tries"] += 1
            if rec["tries"] >= READ_RETRIES:
                rec["done"], rec["ours"] = True, False
                log(base, f"shared: unreadable after {rec['tries']} tries, gave up: {name}"
                          f" ({type(e).__name__})")
            return False
        try:
            kind, out, key, msg_id = check_file(msg, name)
        except ValueError as e:
            rec["done"], rec["ours"] = True, False
            log(base, f"shared: rejected {name}: {e}")
            return False
        rec["ours"] = True
        if key in self.seen:
            rec["done"] = True
            log(base, f"shared: already handled, skipped: {name}")
            return False
        if kind == "command":
            self._command(out, name, key)
            rec["done"] = True
            self.seen[key] = now  # 断ったものも記録する。後で許可しても、さかのぼっては実行しない
            self._save_seen(now)
            return False
        # queue\ の中でも元の順番になるように、更新時刻を必ず前の1件より後にする
        stamp = min(mtime, now)
        if stamp <= self._last_mtime:
            stamp = self._last_mtime + 0.001
        try:
            self.engine.enqueue(out, None, source="shared", mtime=stamp, msg_id=msg_id)
        except OSError as e:  # こちらのディスクの問題。次の回にやり直す
            log(base, f"shared: could not queue {name}: {type(e).__name__}")
            return False
        self._last_mtime = stamp
        rec["done"] = True
        self.seen[key] = now
        self._save_seen(now)
        log(base, f"shared: queued {name} ({key})")
        return True

    def _command(self, cmd, name, key):
        """コマンドのファイル1つ。画面で許可してあるときだけ実行する。"""
        if cmd["command"] in READ_ONLY:
            # 返事で答えるコマンド（get_status）。ここからは返事を返せないので、許可があっても実行しない
            self.engine.refuse_command(cmd, "shared", reason="no_reply")
            log(self.engine.base, f"shared: command refused (no reply on this route): {name} ({key})")
            return
        with self.engine.lock:
            allowed = self.engine.settings["shared_commands"]
        if not allowed:
            self.engine.refuse_command(cmd, "shared")
            log(self.engine.base, f"shared: command refused (not allowed in the app): {name} ({key})")
            return
        reply = self.engine.run_command(cmd, "shared")
        log(self.engine.base, f"shared: command {'done' if reply['ok'] else 'not done'}: {name} ({key})")

    def _clean_up(self, rec, name, path, size):
        """古くなった発話ファイルを共有フォルダから消す。発話ファイルと確かめられたものだけ。"""
        if rec["ours"] is None:  # 期限切れで中身を見ていないもの。ここで確かめる
            try:
                check_file(read_message_file(path), name)
                rec["ours"] = True
            except (OSError, ValueError):
                rec["ours"] = False
        if not rec["ours"]:
            rec["keep"] = True  # 発話ファイルではないものには触らない
            return
        try:
            os.remove(path)
            log(self.engine.base, f"shared: removed old file {name}")
        except OSError as e:  # 読み取り専用の共有など。あきらめて残す
            rec["keep"] = True
            log(self.engine.base, f"shared: could not remove {name}: {type(e).__name__}")

    def _set_status(self, status):
        """状態が変わったら画面に知らせる。変わったら True。"""
        if status == self.status:
            return False
        self.status = status
        self.engine.events.put(("shared", status))
        return True

    # ---- 処理済みの記録 ----
    def _load_seen(self):
        try:
            with open(self.seen_path, encoding="utf-8") as f:
                seen = json.load(f)["seen"]
            return {str(k): float(v) for k, v in seen.items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def _save_seen(self, now):
        fresh = {k: v for k, v in self.seen.items() if now - v < SEEN_KEEP_SEC}
        if len(fresh) > SEEN_MAX:
            fresh = dict(sorted(fresh.items(), key=lambda kv: kv[1])[-SEEN_MAX:])
        self.seen = fresh
        tmp = self.seen_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "seen": fresh}, f)
            os.replace(tmp, self.seen_path)
        except OSError as e:
            log(self.engine.base, f"shared: could not save shared_seen.json: {type(e).__name__}")
