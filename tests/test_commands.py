"""コマンド JSON（commands.py）のテスト。一時フォルダだけを使い、音は出ない。

検査、実行（Engine.run_command）、WebSocket / HTTP、共有フォルダ（許可のチェック）、
queue\\ では受け付けないこと、画面が追随すること。
"""
import asyncio
import json
import os
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest

import aiohttp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import app as appmod  # noqa: E402
import commands  # noqa: E402
import engine as eng  # noqa: E402
import i18n  # noqa: E402
import shared_folder as sf  # noqa: E402
from ws_server import WsServer  # noqa: E402


def cmd(name, **fields):
    return {"type": "command", "command": name, **fields}


class CheckCommandTest(unittest.TestCase):
    def test_allow_list_is_exactly_these_commands(self):
        self.assertEqual(set(commands.COMMANDS),
                         {"set_enabled", "set_tag", "set_volume", "stop", "clear_queue", "get_status"})
        self.assertEqual(commands.READ_ONLY, ("get_status",))
        self.assertEqual(commands.check_command(cmd("get_status", value=1, tag="x")), {"command": "get_status"})
        self.assertEqual(commands.describe({"command": "get_status"}), "get_status")

    def test_valid_commands_are_normalized(self):
        check = commands.check_command
        self.assertEqual(check(cmd("set_enabled", value=False, id="x", extra=1)),
                         {"command": "set_enabled", "value": False})
        self.assertEqual(check(cmd("set_tag", tag=" lab ", value=True)),
                         {"command": "set_tag", "tag": "lab", "value": True})
        self.assertEqual(check(cmd("stop", value="ignored")), {"command": "stop"})
        self.assertEqual(check(cmd("clear_queue")), {"command": "clear_queue"})

    def test_volume_is_clamped_and_rounded(self):
        for given, want in ((40, 40), (-5, 0), (250, 100), (59.6, 60), (1e12, 100)):
            self.assertEqual(commands.check_command(cmd("set_volume", value=given))["value"], want)

    def test_unknown_commands_and_settings_are_rejected(self):
        for name in ("set_voice", "set_model", "set_language", "set_token", "set_shared_dir",
                     "shutdown", "", None, 5, ["stop"], "STOP"):
            with self.assertRaises(ValueError, msg=repr(name)):
                commands.check_command(cmd(name, value=True))

    def test_wrong_value_types_are_rejected(self):
        bad = [
            cmd("set_enabled"), cmd("set_enabled", value="false"), cmd("set_enabled", value=0),
            cmd("set_enabled", value=None), cmd("set_tag", tag="chat", value="on"),
            cmd("set_tag", value=True), cmd("set_tag", tag=5, value=True), cmd("set_tag", tag=" ", value=True),
            cmd("set_tag", tag="x" * 65, value=True),
            cmd("set_volume"), cmd("set_volume", value="50"), cmd("set_volume", value=True),
            cmd("set_volume", value=float("nan")), cmd("set_volume", value=float("inf")),
            cmd("set_volume", value=[50]),
        ]
        for m in bad:
            with self.assertRaises(ValueError, msg=repr(m)):
                commands.check_command(m)

    def test_message_type(self):
        self.assertEqual(commands.message_type({"text": "a"}), "speak")  # 省略は発話（今までどおり）
        self.assertEqual(commands.message_type({"type": "speak", "text": "a"}), "speak")
        self.assertEqual(commands.message_type({"type": "command"}), "command")
        for m in ({"type": "other"}, {"type": 1}, {"type": ""}, [], "x"):
            with self.assertRaises(ValueError):
                commands.message_type(m)

    def test_describe(self):
        self.assertEqual(commands.describe({"command": "set_tag", "tag": "lab", "value": False}),
                         "set_tag lab = off")
        self.assertEqual(commands.describe({"command": "set_volume", "value": 40}), "set_volume = 40")
        self.assertEqual(commands.describe({"command": "stop"}), "stop")


class EngineCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = os.path.join(self.tmp.name, "app")
        os.makedirs(self.base)
        self.spoken = []
        self.engine = self.make_engine()
        self.engine.update_settings()  # settings.json を書き出しておく

    def make_engine(self, player=None):
        def tts(text, out_path, model, voice):
            self.spoken.append(text)
            with open(out_path, "wb") as f:
                f.write(b"fake")

        return eng.Engine(base=self.base, tts=tts, player=player or (lambda *a: "played"))

    def run_cmd(self, name, source="ws", ip="192.0.2.7", **fields):
        return self.engine.run_command(commands.check_command(cmd(name, **fields)), source, ip)

    def saved(self):
        with open(os.path.join(self.base, "settings.json"), encoding="utf-8") as f:
            return json.load(f)

    def log_text(self):
        try:
            with open(os.path.join(self.base, "logs", "app.log"), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def events(self):
        out = []
        while not self.engine.events.empty():
            out.append(self.engine.events.get())
        return out


class RunCommandTest(EngineCase):
    def test_set_enabled_is_applied_saved_and_announced(self):
        self.events()
        self.assertEqual(self.run_cmd("set_enabled", value=False),
                         {"ok": True, "command": "set_enabled", "value": False})
        self.assertFalse(self.engine.settings["enabled"])
        self.assertFalse(self.saved()["enabled"])
        self.assertIn(("command",), self.events())
        self.assertTrue(self.run_cmd("set_enabled", value=True)["ok"])
        self.assertTrue(self.saved()["enabled"])

    def test_set_tag_changes_only_that_tag(self):
        before = dict(self.engine.settings["categories"])
        self.assertEqual(self.run_cmd("set_tag", tag="chat", value=False),
                         {"ok": True, "command": "set_tag", "tag": "chat", "value": False})
        after = self.saved()["categories"]
        self.assertFalse(after["chat"])
        self.assertEqual({k: v for k, v in after.items() if k != "chat"},
                         {k: v for k, v in before.items() if k != "chat"})
        # 止めたタグの発話は、いつものフィルタで除外される
        self.engine.enqueue({"text": "雑談", "category": "chat"})
        self.engine.enqueue({"text": "報告", "category": "report"})
        while self.engine._step():
            pass
        self.assertEqual(self.spoken, ["報告"])

    def test_unknown_tag_is_ignored_and_logged(self):
        before = self.saved()
        n = len(self.engine.history)
        reply = self.run_cmd("set_tag", tag="nosuch", value=False)
        self.assertEqual((reply["ok"], reply["error"]), (False, "unknown tag: nosuch"))
        self.assertEqual(self.saved(), before)
        self.assertNotIn("nosuch", self.engine.settings["categories"])
        self.assertEqual(len(self.engine.history), n)
        self.assertIn("command ignored via ws from 192.0.2.7: set_tag nosuch = off (unknown tag)",
                      self.log_text())

    def test_set_volume(self):
        self.assertEqual(self.run_cmd("set_volume", value=250),
                         {"ok": True, "command": "set_volume", "value": 100})
        self.assertEqual(self.saved()["volume"], 100)
        self.run_cmd("set_volume", value=35)
        self.assertEqual(self.engine.settings["volume"], 35)

    def test_stop_stops_what_is_playing(self):
        started, results = threading.Event(), []

        def player(path, get_volume, stop_event):
            started.set()
            results.append("stopped" if stop_event.wait(5) else "played")
            return results[-1]

        self.engine = self.make_engine(player)
        self.engine.enqueue({"text": "長い話"})
        worker = threading.Thread(target=self.engine._step)
        worker.start()
        self.assertTrue(started.wait(5))
        self.assertEqual(self.run_cmd("stop"), {"ok": True, "command": "stop", "stopped": True})
        worker.join(5)
        self.assertEqual(results, ["stopped"])
        self.assertEqual(self.engine.history[0]["status"], "stopped")
        self.engine._set_state("idle")
        self.assertEqual(self.run_cmd("stop")["stopped"], False)  # 何も鳴っていなくても失敗ではない

    def test_clear_queue(self):
        for i in range(3):
            self.engine.enqueue({"text": f"待ち{i}"})
        self.assertEqual(self.run_cmd("clear_queue"), {"ok": True, "command": "clear_queue", "cleared": 3})
        self.assertEqual(os.listdir(self.engine.queue_dir), [])
        self.assertFalse(self.engine._step())
        self.assertEqual(self.spoken, [])

    def test_done_commands_are_recorded_with_time_route_and_what(self):
        self.run_cmd("set_volume", source="http", ip="192.0.2.9", value=40)
        h = self.engine.history[-1]
        self.assertEqual((h["kind"], h["status"], h["source"], h["ip"], h["text"]),
                         ("command", "command_done", "http", "192.0.2.9", "set_volume = 40"))
        self.assertRegex(h["time"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        self.assertIn("command done via http from 192.0.2.9: set_volume = 40", self.log_text())
        again = self.make_engine()  # 起動し直しても履歴に残っている
        self.assertEqual(again.history[-1]["text"], "set_volume = 40")

    def test_command_rows_are_never_spoken(self):
        self.run_cmd("set_volume", value=40)
        row = self.engine.history[-1]["id"]
        self.engine.replay(row)
        self.engine.replay_with_model(row, "s1")
        while self.engine._step():
            pass
        self.assertEqual(self.spoken, [])
        self.assertEqual(len(self.engine.history), 1)

    def test_other_settings_cannot_be_reached(self):
        self.engine.update_settings(tts_reference_id="voice-a", tts_model="model-a")
        keep = {k: v for k, v in self.saved().items() if k not in ("enabled", "categories", "volume")}
        self.run_cmd("set_enabled", value=False)
        self.run_cmd("set_tag", tag="chat", value=False)
        self.run_cmd("set_volume", value=5)
        self.run_cmd("stop")
        self.run_cmd("clear_queue")
        self.assertEqual({k: v for k, v in self.saved().items() if k not in ("enabled", "categories", "volume")},
                         keep)

    def test_new_setting_defaults_to_off_and_keeps_existing_settings(self):
        self.assertIs(eng.DEFAULT_SETTINGS["shared_commands"], False)
        path = os.path.join(self.base, "settings.json")
        old = self.saved()
        del old["shared_commands"]  # 0.6.0 までの settings.json
        old.update(volume=33, tts_reference_id="voice-a", tts_model="model-a")
        old["categories"]["chat"] = False
        with open(path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        again = self.make_engine()
        self.assertIs(again.settings["shared_commands"], False)
        new = self.saved()
        self.assertIs(new.pop("shared_commands"), False)
        self.assertEqual(new, old)
        for junk in ("yes", 1, None):  # bool 以外は ON にならない
            with open(path, "w", encoding="utf-8") as f:
                json.dump(dict(old, shared_commands=junk), f)
            self.assertIs(self.make_engine().settings["shared_commands"], False)

    def test_queue_folder_does_not_accept_commands(self):
        with open(os.path.join(self.engine.queue_dir, "a.json"), "w", encoding="utf-8") as f:
            json.dump(cmd("set_enabled", value=False), f)
        with open(os.path.join(self.engine.queue_dir, "b.json"), "w", encoding="utf-8") as f:
            json.dump(cmd("set_volume", value=1, text="読まれてはいけない"), f)
        self.assertFalse(self.engine._step())
        self.assertTrue(self.engine.settings["enabled"])
        self.assertEqual(self.engine.settings["volume"], 80)
        self.assertEqual((self.spoken, self.engine.history), ([], []))
        self.assertEqual(sorted(os.listdir(self.engine.done_dir)), ["a.json.bad", "b.json.bad"])
        self.assertIn("commands are not accepted through the queue folder", self.log_text())

    def test_a_command_is_never_queued_as_speech(self):
        with self.assertRaises(ValueError):
            self.engine.enqueue(cmd("stop", text="読まれてはいけない"))
        with self.assertRaises(ValueError):
            self.engine.enqueue({"type": "something", "text": "a"})
        self.engine.enqueue({"type": "speak", "text": "a"})
        self.engine.enqueue({"text": "b"})  # type 無しは今までどおり
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 2)


class GetStatusTest(EngineCase):
    SECRETS = {"ws_token": "tok-SECRET-0123456789", "tts_reference_id": "voice-SECRET-abcdef",
               "shared_dir": r"C:\\Users\\someone\\SECRET Drive", "export_dir": r"D:\\SECRET-exports",
               "ws_host": "192.0.2.77", "ws_port": 54321, "tts_model": "model-SECRET"}

    def test_reply_describes_the_current_state(self):
        self.engine.update_settings(enabled=False, volume=35, keep_when_off=True,
                                    categories={"chat": False}, shared_enabled=True, shared_commands=True)
        self.engine.enqueue({"text": "待ち1"})
        self.engine.enqueue({"text": "待ち2"})
        reply = self.run_cmd("get_status")
        self.assertEqual(set(reply), {"ok", "command", "enabled", "keep_when_off", "tags", "tag_labels", "volume",
                                      "state", "queue", "shared_folder", "version"})
        self.assertEqual((reply["ok"], reply["command"]), (True, "get_status"))
        self.assertEqual((reply["enabled"], reply["keep_when_off"], reply["volume"]), (False, True, 35))
        self.assertEqual(reply["tags"], dict(self.engine.settings["categories"]))
        self.assertIs(reply["tags"]["chat"], False)
        self.assertIs(reply["tags"]["report"], True)
        self.assertEqual(list(reply["tag_labels"]), list(reply["tags"]))  # 同じキー、同じ順番
        self.assertEqual(reply["tag_labels"]["chat"], self.engine.category_label("chat"))
        self.assertEqual((reply["state"], reply["queue"]), ("idle", 2))
        self.assertEqual(reply["shared_folder"], {"enabled": True, "commands": True})
        self.assertEqual(reply["version"], eng.VERSION)
        json.dumps(reply)  # そのまま JSON にできる

    def test_state_says_playing_while_something_plays(self):
        started, release = threading.Event(), threading.Event()

        def player(path, get_volume, stop_event):
            started.set()
            release.wait(5)
            return "played"

        self.engine = self.make_engine(player)
        self.engine.enqueue({"text": "長い話"})
        self.engine.enqueue({"text": "次の話"})
        worker = threading.Thread(target=self.engine._step)
        worker.start()
        self.assertTrue(started.wait(5))
        reply = self.run_cmd("get_status")
        self.assertEqual((reply["state"], reply["queue"]), ("playing", 1))
        release.set()
        worker.join(5)

    def test_reply_holds_no_secret(self):
        self.engine.update_settings(**self.SECRETS)
        self.engine.enqueue({"text": "SECRET な発話の中身"}, "192.0.2.88")
        while self.engine._step():
            pass
        self.engine.enqueue({"text": "SECRET な待ち"}, "192.0.2.89")
        text = json.dumps(self.run_cmd("get_status"), ensure_ascii=False)
        for value in list(self.SECRETS.values()) + ["SECRET", "192.0.2.", "token", "reference", "model", "dir",
                                                    "path", "host", "54321"]:
            self.assertNotIn(str(value), text)

    def test_changes_nothing_and_leaves_no_history_row(self):
        self.engine.enqueue({"text": "待ち"})
        before, queued = self.saved(), os.listdir(self.engine.queue_dir)
        mtime = os.path.getmtime(os.path.join(self.base, "settings.json"))
        self.events()
        for _ in range(5):
            self.run_cmd("get_status", source="http", ip="192.0.2.9")
        self.assertEqual(self.saved(), before)
        self.assertEqual(os.path.getmtime(os.path.join(self.base, "settings.json")), mtime)
        self.assertEqual(os.listdir(self.engine.queue_dir), queued)
        self.assertEqual(self.engine.history, [])  # 何度聞かれても、履歴は埋まらない
        self.assertNotIn(("command",), self.events())
        self.assertIn("command done via http from 192.0.2.9: get_status", self.log_text())

    def test_through_the_shared_folder_it_is_not_run_whatever_the_permission(self):
        folder = os.path.join(self.tmp.name, "drive")
        os.makedirs(folder)
        self.engine.update_settings(shared_enabled=True, shared_dir=folder)
        shared = sf.SharedFolder(self.engine)
        calls = []
        self.engine.status = lambda: calls.append(1) or {}
        for i, allowed in enumerate((False, True)):
            self.engine.update_settings(shared_commands=allowed)
            with open(os.path.join(folder, f"{i}.json"), "w", encoding="utf-8") as f:
                json.dump(cmd("get_status", id=f"g-{i}"), f)
            self.assertEqual(shared.scan(folder), 0)
        self.assertEqual(calls, [])
        self.assertEqual([(h["kind"], h["status"], h["source"], h["text"]) for h in self.engine.history],
                         [("command", "command_no_reply", "shared", "get_status")] * 2)
        self.assertIn("command refused via shared from unknown: get_status (this route cannot send a reply)",
                      self.log_text())
        self.assertEqual(sf.SharedFolder(self.engine).scan(folder), 0)  # 処理済みとして記録されている
        self.assertEqual(len(self.engine.history), 2)
        for lang in i18n.LANGUAGES:
            self.assertTrue(i18n.STRINGS["status.command_no_reply"][lang])

    def test_queue_folder_does_not_run_it(self):
        with open(os.path.join(self.engine.queue_dir, "a.json"), "w", encoding="utf-8") as f:
            json.dump(cmd("get_status"), f)
        self.assertFalse(self.engine._step())
        self.assertEqual(os.listdir(self.engine.done_dir), ["a.json.bad"])


class SharedFolderCommandTest(EngineCase):
    def setUp(self):
        super().setUp()
        self.folder = os.path.join(self.tmp.name, "drive")
        os.makedirs(self.folder)
        self.engine.update_settings(shared_enabled=True, shared_dir=self.folder)
        self.shared = sf.SharedFolder(self.engine)

    def put(self, name, message=None, age=0, raw=None):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps(message))
        if age:
            t = time.time() - age
            os.utime(path, (t, t))
        return path

    def allow(self, on=True):
        self.engine.update_settings(shared_commands=on)

    def test_refused_while_the_permission_is_off(self):
        self.put("a.json", cmd("set_enabled", value=False, id="c-1"))
        self.put("b.json", cmd("set_volume", value=100, id="c-2"))
        self.put("c.json", cmd("clear_queue", id="c-3"))
        self.engine.enqueue({"text": "待っている"})
        self.assertEqual(self.shared.scan(self.folder), 0)
        self.assertTrue(self.engine.settings["enabled"])
        self.assertEqual(self.engine.settings["volume"], 80)
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 1)
        rows = [(h["status"], h["source"], h["text"]) for h in self.engine.history]
        self.assertEqual(rows, [("command_refused", "shared", "set_enabled = off"),
                                ("command_refused", "shared", "set_volume = 100"),
                                ("command_refused", "shared", "clear_queue")])
        self.assertIn("command refused via shared", self.log_text())

    def test_refused_command_does_not_run_after_permission_is_given(self):
        self.put("a.json", cmd("set_enabled", value=False, id="c-1"))
        self.shared.scan(self.folder)
        self.allow()
        self.shared.scan(self.folder)
        self.assertEqual(sf.SharedFolder(self.engine).scan(self.folder), 0)  # 起動し直した後も
        self.assertTrue(self.engine.settings["enabled"])
        self.assertEqual(len(self.engine.history), 1)

    def test_runs_when_allowed(self):
        self.allow()
        now = time.time()
        for i, m in enumerate([cmd("set_enabled", value=False, id="c-1"),
                               cmd("set_tag", tag="chat", value=False, id="c-2"),
                               cmd("set_volume", value=12, id="c-3")]):
            path = self.put(f"{i}.json", m)
            os.utime(path, (now - 10 + i, now - 10 + i))
        self.assertEqual(self.shared.scan(self.folder), 0)  # 発話のキューには入らない
        s = self.engine.settings
        self.assertEqual((s["enabled"], s["categories"]["chat"], s["volume"]), (False, False, 12))
        self.assertEqual([(h["status"], h["source"], h["ip"], h["text"]) for h in self.engine.history],
                         [("command_done", "shared", None, "set_enabled = off"),
                          ("command_done", "shared", None, "set_tag chat = off"),
                          ("command_done", "shared", None, "set_volume = 12")])
        self.assertEqual(os.listdir(self.engine.queue_dir), [])

    def test_permission_change_takes_effect_at_once(self):
        self.allow()
        self.put("a.json", cmd("set_volume", value=10, id="c-1"))
        self.shared.scan(self.folder)
        self.allow(False)
        self.put("b.json", cmd("set_volume", value=20, id="c-2"))
        self.shared.scan(self.folder)
        self.assertEqual(self.engine.settings["volume"], 10)

    def test_duplicates_run_once_even_after_restart(self):
        self.allow()
        self.put("a.json", cmd("set_volume", value=10, id="same"))
        self.shared.scan(self.folder)
        self.engine.update_settings(volume=70)
        self.put("a (1).json", cmd("set_volume", value=10, id="same"))  # 同期の競合の写し
        self.shared.scan(self.folder)
        self.shared.scan(self.folder)
        self.assertEqual(sf.SharedFolder(self.engine).scan(self.folder), 0)
        self.assertEqual(self.engine.settings["volume"], 70)
        self.assertEqual(len(self.engine.history), 1)
        self.assertIn("already handled", self.log_text())

    def test_a_command_and_speech_cannot_share_an_id(self):
        self.allow()
        self.put("a.json", cmd("set_volume", value=10, id="same"))
        self.shared.scan(self.folder)
        self.put("b.json", {"text": "同じ id", "id": "same"})
        self.assertEqual(self.shared.scan(self.folder), 0)

    def test_command_without_id_is_told_apart_by_file_name(self):
        self.allow()
        self.put("a.json", cmd("set_volume", value=10))
        self.shared.scan(self.folder)
        self.engine.update_settings(volume=70)
        self.shared.scan(self.folder)
        self.assertEqual(sf.SharedFolder(self.engine).scan(self.folder), 0)
        self.assertEqual(self.engine.settings["volume"], 70)

    def test_expired_command_is_discarded(self):
        self.allow()
        self.put("old.json", cmd("set_enabled", value=False, id="c-old"), age=eng.EXPIRE_SEC + 5)
        self.put("new.json", cmd("set_volume", value=33, id="c-new"), age=eng.EXPIRE_SEC - 60)
        self.shared.scan(self.folder)
        self.assertTrue(self.engine.settings["enabled"])
        self.assertEqual(self.engine.settings["volume"], 33)
        self.assertIn("expired", self.log_text())

    def test_unknown_and_malformed_commands_are_logged_and_not_run(self):
        self.allow()
        before = self.saved()
        self.put("a.json", cmd("set_voice", value="someone", id="c-1"))
        self.put("b.json", cmd("set_enabled", value="false", id="c-2"))
        self.put("c.json", cmd("set_volume", value="loud", id="c-3"))
        self.put("d.json", {"type": "mystery", "text": "読まれてはいけない"})
        self.put("e.json", cmd("set_tag", tag="nosuch", value=False, id="c-5"))
        self.assertEqual(self.shared.scan(self.folder), 0)
        self.assertEqual(self.saved(), before)
        self.assertEqual(self.engine.history, [])
        text = self.log_text()
        for part in ("rejected a.json: unknown command", "rejected b.json: value must be true or false",
                     "rejected c.json: value must be a number", "rejected d.json: unknown type",
                     "unknown tag"):
            self.assertIn(part, text)
        self.assertEqual(self.shared.scan(self.folder), 0)  # 何度見ても同じ。落ちない

    def test_broken_command_file_is_retried_then_given_up(self):
        self.allow()
        self.put("a.json", raw='{"type": "command", "command": "set_vol')
        for _ in range(sf.READ_RETRIES + 2):
            self.shared.scan(self.folder)
        self.assertIn("gave up: a.json", self.log_text())
        self.put("a.json", cmd("set_volume", value=44, id="c-1"))  # 同期が終わって読めるようになった
        self.shared.scan(self.folder)
        self.assertEqual(self.engine.settings["volume"], 44)

    def test_too_large_command_file_is_skipped(self):
        self.allow()
        self.put("a.json", cmd("set_volume", value=1, id="c-1", pad="x" * sf.MAX_FILE_BYTES))
        self.shared.scan(self.folder)
        self.assertEqual(self.engine.settings["volume"], 80)
        self.assertIn("too large", self.log_text())

    def test_order_with_speech_and_clear_queue(self):
        self.allow()
        now = time.time()
        for i, m in enumerate([{"text": "消される", "id": "s-1"}, cmd("clear_queue", id="c-1"),
                               {"text": "残る", "id": "s-2"}]):
            path = self.put(f"{i}.json", m)
            os.utime(path, (now - 10 + i, now - 10 + i))
        self.assertEqual(self.shared.scan(self.folder), 2)
        while self.engine._step():
            pass
        self.assertEqual(self.spoken, ["残る"])

    def test_old_command_files_are_cleaned_up_like_messages(self):
        path = self.put("a.json", cmd("stop", id="c-1"), age=sf.CLEANUP_AFTER_SEC + 60)
        other = self.put("notes.json", {"something": "else"}, age=sf.CLEANUP_AFTER_SEC + 60)
        self.shared.scan(self.folder)
        self.assertFalse(os.path.exists(path))
        self.assertTrue(os.path.exists(other))


class ServerCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = eng.Engine(base=self.tmp.name, tts=None, player=None)
        self.engine.settings.update(ws_host="127.0.0.1", ws_port=0)
        self.ws = WsServer(self.engine)
        self.ws.start()
        self.addCleanup(self.ws.stop)
        self.assertTrue(self.ws.ready.wait(5))
        self.url = f"http://127.0.0.1:{self.ws.port}/"
        self.auth = {"headers": {"Authorization": f"Bearer {self.ws.token}"}}

    def talk(self, messages, **connect):
        async def go():
            async with aiohttp.ClientSession() as s:
                async with s.ws_connect(self.url, **connect) as ws:
                    replies = []
                    for m in messages:
                        await ws.send_str(json.dumps(m))
                        replies.append(await ws.receive_json(timeout=5))
                    return replies

        return asyncio.run(go())

    def post(self, message, **kw):
        async def go():
            async with aiohttp.ClientSession() as s:
                async with s.post(self.url + "speak", data=json.dumps(message).encode(), **kw) as r:
                    is_json = r.content_type == "application/json"
                    return r.status, (await r.json() if is_json else None)

        return asyncio.run(go())

    def test_websocket_runs_commands_and_replies_with_the_result(self):
        self.assertIs(self.engine.settings["shared_commands"], False)  # 許可のチェックとは関係ない
        replies = self.talk([
            cmd("set_enabled", value=False, id="1"),
            cmd("set_tag", tag="chat", value=False, id="2"),
            cmd("set_volume", value=500, id="3"),
            cmd("stop", id="4"),
            cmd("clear_queue", id="5"),
            {"text": "発話も同じ接続で送れる"},
        ], **self.auth)
        self.assertEqual(replies[:5], [
            {"ok": True, "command": "set_enabled", "value": False},
            {"ok": True, "command": "set_tag", "tag": "chat", "value": False},
            {"ok": True, "command": "set_volume", "value": 100},
            {"ok": True, "command": "stop", "stopped": False},
            {"ok": True, "command": "clear_queue", "cleared": 0},
        ])
        self.assertTrue(replies[5]["ok"] and replies[5]["id"].endswith(".json"))
        s = self.engine.settings
        self.assertEqual((s["enabled"], s["categories"]["chat"], s["volume"]), (False, False, 100))
        self.assertEqual([(h["source"], h["ip"]) for h in self.engine.history], [("ws", "127.0.0.1")] * 5)
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 1)

    def test_websocket_reports_errors_and_keeps_the_connection(self):
        replies = self.talk([
            cmd("set_voice", value="x"),
            cmd("set_enabled", value="false"),
            cmd("set_tag", tag="nosuch", value=True),
            {"type": "mystery", "text": "a"},
            cmd("set_volume", value=20),
        ], **self.auth)
        self.assertEqual([r["ok"] for r in replies], [False, False, False, False, True])
        self.assertIn("unknown command", replies[0]["error"])
        self.assertIn("true or false", replies[1]["error"])
        self.assertEqual(replies[2]["error"], "unknown tag: nosuch")
        self.assertIn("unknown type", replies[3]["error"])
        self.assertTrue(self.engine.settings["enabled"])
        self.assertEqual(os.listdir(self.engine.queue_dir), [])
        with open(os.path.join(self.tmp.name, "logs", "app.log"), encoding="utf-8") as f:
            self.assertIn("command rejected via ws from 127.0.0.1: unknown command", f.read())

    def test_http_runs_commands(self):
        self.assertEqual(self.post(cmd("set_volume", value=15), **self.auth),
                         (200, {"ok": True, "command": "set_volume", "value": 15}))
        self.assertEqual(self.engine.history[-1]["source"], "http")
        status, reply = self.post(cmd("set_tag", tag="nosuch", value=True), **self.auth)
        self.assertEqual((status, reply["ok"]), (400, False))
        self.assertEqual(self.post(cmd("format_disk"), **self.auth)[0], 400)

    def test_get_status_over_websocket_and_http(self):
        self.engine.update_settings(volume=42, categories={"chat": False})
        ws_reply = self.talk([cmd("get_status")], **self.auth)[0]
        status, http_reply = self.post(cmd("get_status"), **self.auth)
        self.assertEqual(status, 200)
        self.assertEqual(ws_reply, http_reply)
        self.assertEqual((ws_reply["ok"], ws_reply["volume"], ws_reply["tags"]["chat"], ws_reply["enabled"]),
                         (True, 42, False, True))
        self.assertNotIn(self.ws.token, json.dumps(ws_reply))
        self.assertEqual(self.engine.history, [])
        self.assertEqual(self.post(cmd("get_status"))[0], 401)  # トークンが無ければ、状態も教えない

    def test_commands_need_the_token(self):
        self.assertEqual(self.post(cmd("set_enabled", value=False))[0], 401)
        self.assertEqual(self.post(cmd("set_enabled", value=False), params={"token": "wrong"})[0], 401)
        self.assertTrue(self.engine.settings["enabled"])


class GuiCommandTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(f"no display: {e}")
        self.addCleanup(self.destroy_root)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = eng.Engine(base=self.tmp.name, tts=None, player=None)
        self.addCleanup(i18n.set_language, i18n.language())
        self.app = appmod.App(self.root, self.engine, None, None)
        self.addCleanup(lambda: self.root.after_cancel(self.app._poll_job))
        self.root.update()

    def destroy_root(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run_from_another_thread(self, *messages):
        def work():
            for m in messages:
                self.engine.run_command(commands.check_command(m), "ws", "192.0.2.7")

        thread = threading.Thread(target=work)
        thread.start()
        thread.join(5)
        self.root.after_cancel(self.app._poll_job)
        self.app.poll()  # Tk のスレッドで、通知を受け取って部品を合わせる
        self.root.update()

    def test_widgets_follow_commands(self):
        app = self.app
        app.voice.set("typed-but-not-applied")
        self.assertEqual((app.enabled.get(), app.cats["chat"].get(), app.volume.get()), (True, True, 80))
        all_on = app.preset.get()
        self.run_from_another_thread(cmd("set_enabled", value=False), cmd("set_tag", tag="chat", value=False),
                                     cmd("set_volume", value=25))
        self.assertEqual((app.enabled.get(), app.cats["chat"].get(), app.volume.get()), (False, False, 25))
        self.assertEqual(app.vol_label.cget("text"), "25")
        self.assertNotEqual(app.preset.get(), all_on)  # プリセットの表示も、今のチェックに合う
        self.assertEqual(app.voice.get(), "typed-but-not-applied")  # 書きかけの欄は消さない
        self.run_from_another_thread(cmd("set_enabled", value=True), cmd("set_tag", tag="chat", value=True))
        self.assertEqual((app.enabled.get(), app.cats["chat"].get()), (True, True))
        self.assertEqual(app.preset.get(), all_on)

    def test_history_shows_command_rows(self):
        self.run_from_another_thread(cmd("set_volume", value=25))
        self.engine.refuse_command({"command": "stop"}, "shared")
        self.app.refresh_history()
        rows = [self.app.tree.item(i, "values") for i in self.app.tree.get_children()]
        self.assertEqual([(r[1], r[2], r[3], r[5], r[6]) for r in rows], [
            (i18n.t("command.label"), i18n.t("source.shared"), i18n.t("dash"),
             i18n.t("status.command_refused"), "stop"),
            (i18n.t("command.label"), i18n.t("source.ws"), "192.0.2.7",
             i18n.t("status.command_done"), "set_volume = 25"),
        ])

    def test_permission_checkbox_is_off_by_default_saved_and_has_a_tip(self):
        app = self.app
        self.assertIs(app.shared_commands.get(), False)
        box = next(tip.widget for tip in app.tips
                   if tip.current_text() == i18n.t("tip.shared.commands"))
        box.invoke()
        self.assertIs(self.engine.settings["shared_commands"], True)
        with open(os.path.join(self.tmp.name, "settings.json"), encoding="utf-8") as f:
            self.assertIs(json.load(f)["shared_commands"], True)
        for lang in i18n.LANGUAGES:  # 言語を変えても値は残り、両方の言語に文がある
            self.engine.update_settings(language=lang)
            self.app.rebuild()
            self.assertIs(self.app.shared_commands.get(), True)
            self.assertIn(i18n.t("tip.shared.commands"), [tip.current_text() for tip in self.app.tips])
        self.assertNotEqual(i18n.STRINGS["tip.shared.commands"]["ja"], i18n.STRINGS["tip.shared.commands"]["en"])
        self.engine.update_settings(shared_commands=False)  # settings.json を外から書き換えたときと同じ道
        self.app.load_settings_into_widgets()
        self.assertIs(self.app.shared_commands.get(), False)


if __name__ == "__main__":
    unittest.main()
