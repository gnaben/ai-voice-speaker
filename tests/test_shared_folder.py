"""共有フォルダの見張り（shared_folder.py）のテスト。一時フォルダだけを使い、音は出ない。"""
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import engine as eng  # noqa: E402
import shared_folder as sf  # noqa: E402


class SharedFolderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = os.path.join(self.tmp.name, "app")
        self.folder = os.path.join(self.tmp.name, "drive")
        os.makedirs(self.base)
        os.makedirs(self.folder)
        self.spoken = []
        self.used = []
        self.engine = self.make_engine()
        self.engine.update_settings(shared_enabled=True, shared_dir=self.folder)
        self.shared = sf.SharedFolder(self.engine)

    def make_engine(self):
        def tts(text, out_path, model, voice):
            self.spoken.append(text)
            self.used.append((model, voice))
            with open(out_path, "wb") as f:
                f.write(b"fake")

        return eng.Engine(base=self.base, tts=tts, player=lambda *a: "played")

    def put(self, name, text="こんにちは", age=0, raw=None, **fields):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps({"text": text, **fields}))
        if age:
            t = time.time() - age
            os.utime(path, (t, t))
        return path

    def run_all(self):
        """フォルダを1回確かめて、キューに入ったものを全部処理する。"""
        n = self.shared.scan(self.folder)
        while self.engine._step():
            pass
        return n

    def log_text(self):
        try:
            with open(os.path.join(self.base, "logs", "app.log"), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    # ---- 取り込み ----
    def test_json_file_is_queued_spoken_and_left_in_place(self):
        self.put("20260115-091000-aaaa.json", "デプロイが終わりました", id="aaaa", category="report")
        self.assertEqual(self.shared.scan(self.folder), 1)
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 1)  # 再生キューに入った
        while self.engine._step():
            pass
        self.assertEqual(self.spoken, ["デプロイが終わりました"])
        h = self.engine.history[-1]
        self.assertEqual((h["source"], h["category"], h["status"], h["ip"]),
                         ("shared", "report", "played", None))
        # 共有フォルダのファイルは、読んだだけでは消さない・動かさない
        self.assertEqual(os.listdir(self.folder), ["20260115-091000-aaaa.json"])

    def test_sender_id_is_kept_with_the_queued_message(self):
        self.put("a.json", id="3f2b8c1e-0000-4000-8000-123456789abc")
        self.run_all()
        (name,) = os.listdir(self.engine.done_dir)
        with open(os.path.join(self.engine.done_dir, name), encoding="utf-8") as f:
            done = json.load(f)
        self.assertEqual(done["msg_id"], "3f2b8c1e-0000-4000-8000-123456789abc")
        self.assertEqual(done["source"], "shared")

    def test_partial_and_other_files_are_ignored(self):
        for name in ("a.json.part", "b.json.tmp", "c.tmp", "d.txt", ".hidden.json", "~lock.json"):
            self.put(name)
        os.makedirs(os.path.join(self.folder, "sub.json"))
        self.put(os.path.join("sub.json", "inner.json"))
        self.assertEqual(self.run_all(), 0)
        self.assertEqual(self.spoken, [])

    # ---- 重複 ----
    def test_same_file_is_not_spoken_twice(self):
        self.put("a.json", id="one")
        self.run_all()
        self.run_all()
        self.assertEqual(len(self.spoken), 1)

    def test_same_id_in_another_file_is_not_spoken_twice(self):
        self.put("a.json", id="one")
        self.run_all()
        self.put("a (1).json", id="one")  # 同期の競合でできる写しなど
        self.assertEqual(self.run_all(), 0)
        self.assertEqual(len(self.spoken), 1)
        self.assertIn("already handled", self.log_text())

    def test_not_spoken_again_after_restart_or_when_the_file_is_touched(self):
        path = self.put("a.json", id="one")
        self.put("noid.json", "id なし")
        self.run_all()
        self.assertEqual(len(self.spoken), 2)
        self.shared = sf.SharedFolder(self.make_engine())  # アプリを起動し直した
        self.assertEqual(self.run_all(), 0)
        os.utime(path, None)  # 同期し直しで更新時刻だけ変わった
        os.utime(os.path.join(self.folder, "noid.json"), None)
        self.assertEqual(self.run_all(), 0)
        self.assertEqual(len(self.spoken), 2)

    def test_file_without_id_uses_its_name(self):
        self.put("a.json", "一つ目")
        self.put("b.json", "二つ目")  # id が無くても、名前が違えば別の発話
        self.put("c.json", "三つ目", id="bad id with spaces")  # 使えない id も、名前で見分ける
        self.assertEqual(self.run_all(), 3)
        self.assertEqual(sorted(self.shared.seen), ["file:a.json", "file:b.json", "file:c.json"])

    def test_numeric_id_is_accepted(self):
        self.put("a.json", id=42)
        self.run_all()
        self.assertIn("id:42", self.shared.seen)

    def test_seen_record_drops_old_entries(self):
        now = time.time()
        self.shared.seen = {"id:old": now - sf.SEEN_KEEP_SEC - 1, "id:new": now - 10}
        self.put("a.json", id="x")
        self.run_all()
        with open(self.shared.seen_path, encoding="utf-8") as f:
            self.assertEqual(sorted(json.load(f)["seen"]), ["id:new", "id:x"])

    def test_broken_seen_file_is_treated_as_empty(self):
        with open(self.shared.seen_path, "w", encoding="utf-8") as f:
            f.write("[1, 2")
        self.assertEqual(sf.SharedFolder(self.engine).seen, {})

    # ---- 期限・順番 ----
    def test_expired_file_is_not_spoken(self):
        self.put("old.json", age=16 * 60)
        self.put("new.json", "まだ新しい", age=14 * 60)
        self.assertEqual(self.shared.scan(self.folder), 1)
        self.assertIn("expired", self.log_text())
        self.assertEqual(self.shared.scan(self.folder), 0)
        self.assertEqual(self.log_text().count("expired"), 1)  # 毎回は書かない

    def test_age_is_counted_from_when_the_file_was_written(self):
        self.put("a.json", age=14 * 60)
        self.shared.scan(self.folder)
        (name,) = os.listdir(self.engine.queue_dir)
        age = time.time() - os.path.getmtime(os.path.join(self.engine.queue_dir, name))
        self.assertGreater(age, 13 * 60)  # キューの中でも、残りは1分ほど

    def test_order_is_by_time_then_by_name(self):
        self.put("z.json", "一番目", age=30)
        t = time.time() - 20
        for name, text in (("c.json", "四番目"), ("a.json", "二番目"), ("b.json", "三番目")):
            os.utime(self.put(name, text), (t, t))  # 同じ時刻なら名前の順
        self.put("0.json", "五番目", age=5)
        self.run_all()
        self.assertEqual(self.spoken, ["一番目", "二番目", "三番目", "四番目", "五番目"])

    # ---- 壊れたファイル・検査 ----
    def test_broken_json_is_retried_then_given_up_without_crashing(self):
        self.put("bad.json", raw='{"text": "途中まで')
        self.put("good.json", "ちゃんと読める")
        for _ in range(sf.READ_RETRIES + 3):
            self.run_all()
        self.assertEqual(self.spoken, ["ちゃんと読める"])
        log = self.log_text()
        self.assertEqual(log.count("gave up: bad.json"), 1)
        self.assertEqual(os.listdir(self.engine.queue_dir), [])
        self.assertTrue(os.path.exists(os.path.join(self.folder, "bad.json")))  # 触らない

    def test_file_that_finishes_syncing_later_is_spoken(self):
        self.put("a.json", raw="")  # 同期の途中: 空のファイル
        self.assertEqual(self.run_all(), 0)
        self.assertEqual(self.run_all(), 0)
        self.put("a.json", "同期が終わった")
        self.assertEqual(self.run_all(), 1)
        self.assertEqual(self.spoken, ["同期が終わった"])

    def test_file_fixed_after_giving_up_is_spoken(self):
        self.put("a.json", raw="{", age=60)
        for _ in range(sf.READ_RETRIES + 1):
            self.run_all()
        self.put("a.json", "直した")
        self.assertEqual(self.run_all(), 1)

    def test_schema_and_size_limits(self):
        self.put("list.json", raw='["text"]')
        self.put("notext.json", raw='{"category": "report"}')
        self.put("blank.json", raw='{"text": "   "}')
        self.put("number.json", raw='{"text": 123}')
        self.put("badcat.json", raw='{"text": "x", "category": 5}')
        self.put("badmodel.json", raw='{"text": "x", "model": ["a"]}')
        self.put("badts.json", raw='{"text": "x", "ts": {"a": 1}}')
        self.put("long.json", "あ" * (sf.MAX_TEXT_CHARS + 1))
        self.put("huge.json", raw=json.dumps({"text": "x", "pad": "y" * sf.MAX_FILE_BYTES}))
        self.put("notutf8.json", raw="x")
        with open(os.path.join(self.folder, "notutf8.json"), "wb") as f:
            f.write(b'{"text": "\xff\xfe"}')
        self.put("ok.json", "あ" * sf.MAX_TEXT_CHARS)
        for _ in range(sf.READ_RETRIES):
            self.shared.scan(self.folder)
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 1)
        log = self.log_text()
        for name in ("list", "notext", "blank", "number", "badcat", "badmodel", "badts", "long"):
            self.assertIn(f"rejected {name}.json", log)
        self.assertIn("too large", log)
        self.assertIn("gave up: notutf8.json", log)

    def test_bom_and_unknown_fields_are_accepted(self):
        with open(os.path.join(self.folder, "a.json"), "w", encoding="utf-8-sig") as f:
            json.dump({"text": "BOM つき", "extra": {"x": 1}, "source": "app"}, f)
        self.run_all()
        self.assertEqual(self.spoken, ["BOM つき"])
        self.assertEqual(self.engine.history[-1]["source"], "shared")  # 経路は名乗れない

    # ---- 既存の処理に乗ること ----
    def test_tag_filter_speech_off_and_per_message_model_apply(self):
        self.engine.update_settings(categories={"chat": False})
        self.put("1.json", "雑談", age=3, category="chat")
        self.put("2.json", "指定つき", age=2, category="report", model="s3-pro", voice="voice-x")
        self.put("3.json", "知らないタグ", age=1, category="no-such-tag")
        self.run_all()
        self.assertEqual(self.spoken, ["指定つき", "知らないタグ"])
        self.assertEqual(self.used[0], ("s3-pro", "voice-x"))
        self.assertEqual(self.used[1], (self.engine.settings["tts_model"],
                                        self.engine.settings["tts_reference_id"]))
        self.assertEqual([h["status"] for h in self.engine.history], ["filtered", "played", "played"])
        self.assertEqual(self.engine.history[-1]["category"], "other")
        self.engine.update_settings(enabled=False)  # アプリ全体の発話 OFF
        self.put("4.json", "OFF の間")
        self.run_all()
        self.assertEqual(self.engine.history[-1]["status"], "discarded_off")
        self.assertEqual(len(self.spoken), 2)

    # ---- ON/OFF・フォルダ・間隔 ----
    def test_on_off_and_interval_changes_take_effect_at_once(self):
        t0 = time.time()
        self.put("a.json", "一件目")
        self.assertTrue(self.shared.step(t0))  # 最初はすぐ確かめる
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 1)
        self.assertEqual(self.shared.status, "watching")
        self.put("b.json", "二件目")
        self.assertFalse(self.shared.step(t0 + 2.9))  # 既定は3秒おき
        self.assertTrue(self.shared.step(t0 + 3))
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 2)

        self.engine.update_settings(shared_interval=10)
        self.assertFalse(self.shared.step(t0 + 12.9))
        self.assertTrue(self.shared.step(t0 + 13))
        self.engine.update_settings(shared_interval=1)  # 短くしたら、次からすぐ効く
        self.assertTrue(self.shared.step(t0 + 14))

        self.engine.update_settings(shared_enabled=False)
        self.put("c.json", "OFF の間に置かれた")
        self.assertFalse(self.shared.step(t0 + 100))
        self.assertEqual(self.shared.status, "off")
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 2)
        self.engine.update_settings(shared_enabled=True)  # ON に戻したら、待たずに確かめる
        self.assertTrue(self.shared.step(t0 + 100.1))
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 3)

    def test_folder_unset_missing_and_changed(self):
        self.engine.update_settings(shared_dir="")
        self.assertFalse(self.shared.step())
        self.assertEqual(self.shared.status, "unset")
        self.engine.update_settings(shared_dir=os.path.join(self.tmp.name, "nowhere"))
        self.assertTrue(self.shared.step())  # 確かめに行くが、落ちない
        self.assertEqual(self.shared.status, "missing")
        other = os.path.join(self.tmp.name, "drive2")
        os.makedirs(other)
        with open(os.path.join(other, "x.json"), "w", encoding="utf-8") as f:
            json.dump({"text": "別のフォルダ"}, f)
        self.engine.update_settings(shared_dir=other)
        self.assertTrue(self.shared.step())  # フォルダを変えたら、すぐ確かめる
        self.assertEqual(self.shared.status, "watching")
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 1)

    def test_status_changes_are_reported_to_the_window(self):
        while not self.engine.events.empty():
            self.engine.events.get_nowait()
        self.shared.step()
        self.shared.step()
        self.engine.update_settings(shared_enabled=False)
        self.shared.step()
        events = []
        while not self.engine.events.empty():
            events.append(self.engine.events.get_nowait())
        self.assertEqual([e for e in events if e[0] == "shared"],
                         [("shared", "watching"), ("shared", "off")])

    def test_background_thread_picks_up_files_and_setting_changes(self):
        self.engine.update_settings(shared_interval=60)
        self.put("a.json", "起動してすぐ")
        self.shared.start()
        self.addCleanup(self.shared.stop)

        def wait_for(n, timeout=5):
            end = time.time() + timeout
            while time.time() < end:
                if len(os.listdir(self.engine.queue_dir)) >= n:
                    return True
                time.sleep(0.05)
            return False

        self.assertTrue(wait_for(1))
        time.sleep(0.4)  # 起動直後の1回が済んでから置く
        self.put("b.json", "60秒おきなので、まだ拾わない")
        time.sleep(0.8)
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 1)
        self.engine.update_settings(shared_interval=1)  # 動かしたまま間隔を縮める
        self.assertTrue(wait_for(2))
        self.engine.update_settings(shared_enabled=False)
        time.sleep(0.6)
        self.put("c.json", "OFF")
        time.sleep(1.3)
        self.assertEqual(len(os.listdir(self.engine.queue_dir)), 2)

    # ---- 設定 ----
    def test_settings_defaults_persistence_and_bad_values(self):
        fresh = eng.Engine(base=os.path.join(self.tmp.name, "fresh"), tts=None, player=None)
        s = fresh.settings
        self.assertEqual((s["shared_enabled"], s["shared_dir"], s["shared_interval"], s["shared_cleanup"]),
                         (False, "", 3, True))
        self.engine.update_settings(shared_interval=7, shared_cleanup=False)
        s = self.make_engine().settings  # 起動し直しても残る
        self.assertEqual((s["shared_enabled"], s["shared_dir"], s["shared_interval"], s["shared_cleanup"]),
                         (True, self.folder, 7, False))
        for bad, expected in ((0, 1), (999, 60), ("fast", 3), (True, 3), (2.9, 2)):
            with open(self.engine.settings_path, "w", encoding="utf-8") as f:
                json.dump({"shared_interval": bad, "shared_enabled": "yes", "shared_dir": 5}, f)
            s = self.make_engine().settings
            self.assertEqual((s["shared_interval"], s["shared_enabled"], s["shared_dir"]),
                             (expected, False, ""), bad)

    def test_settings_file_from_an_older_version_gets_the_new_keys(self):
        with open(self.engine.settings_path, "w", encoding="utf-8") as f:
            json.dump({"volume": 35, "ws_token": "keepme", "tts_model": "s3-pro"}, f)
        self.make_engine()
        with open(self.engine.settings_path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual((saved["shared_enabled"], saved["shared_interval"]), (False, 3))
        self.assertEqual((saved["volume"], saved["ws_token"], saved["tts_model"]), (35, "keepme", "s3-pro"))

    # ---- 片付け ----
    def test_old_message_files_are_removed_but_other_files_are_not(self):
        old = sf.CLEANUP_AFTER_SEC + 60
        self.put("spoken.json", "さっき読んだ", id="s1")
        self.run_all()
        t = time.time() - old
        os.utime(os.path.join(self.folder, "spoken.json"), (t, t))
        self.put("never-seen.json", "アプリが止まっていた間のもの", age=old)
        self.put("recent.json", "期限切れだが、まだ1時間たっていない", age=20 * 60)
        self.put("package.json", raw='{"name": "someone-elses-file"}', age=old)
        self.put("broken.json", raw="{", age=old)
        self.put("notes.txt", raw="memo", age=old)
        self.run_all()
        self.run_all()
        self.assertEqual(sorted(os.listdir(self.folder)),
                         ["broken.json", "notes.txt", "package.json", "recent.json"])
        self.assertEqual(self.spoken, ["さっき読んだ"])

    def test_cleanup_can_be_switched_off(self):
        self.engine.update_settings(shared_cleanup=False)
        self.put("old.json", age=sf.CLEANUP_AFTER_SEC + 60)
        self.run_all()
        self.assertEqual(os.listdir(self.folder), ["old.json"])


if __name__ == "__main__":
    unittest.main()
