"""Engine の単体テスト（Fish と再生は偽物に差し替える。音は出ない）。

実行: python -m unittest discover tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import engine as eng  # noqa: E402
import i18n  # noqa: E402


TEST_TAGS = {
    "report": "Report", "chat": "Chat", "question": "Question", "alert": "Alert",
    "room-a": "#room-a", "room-b": "#room-b", "other": "Other",
}


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        self.spoken = []
        self.models = []
        self.voices = []
        self.played = []
        self.engine = self.make()
        self.engine.set_category_labels(TEST_TAGS)  # 既定のタグに頼らない

    def tearDown(self):
        self.tmp.cleanup()

    def make(self):
        def tts(text, out_path, model, voice):
            self.spoken.append(text)
            self.models.append(model)
            self.voices.append(voice)
            with open(out_path, "wb") as f:
                f.write(b"fake")

        def player(path, get_volume, stop_event):
            self.played.append((os.path.basename(path), get_volume()))
            return "stopped" if stop_event.is_set() else "played"

        return eng.Engine(base=self.base, tts=tts, player=player)

    def put(self, name, text="こんにちは", category="report", age=0, raw=None):
        path = os.path.join(self.engine.queue_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps({"text": text, "category": category}))
        if age:
            t = time.time() - age
            os.utime(path, (t, t))
        return path

    def drain(self):
        while self.engine._step():
            pass

    def test_speaks_and_moves_to_done(self):
        self.put("a.json", "[明るく]おつかれさま")
        self.drain()
        self.assertEqual(self.spoken, ["[明るく]おつかれさま"])
        self.assertEqual(len(self.played), 1)
        self.assertEqual(os.listdir(self.engine.queue_dir), [])
        self.assertEqual(os.listdir(self.engine.done_dir), ["a.json"])
        self.assertEqual(self.engine.history[-1]["status"], "played")

    def test_part_files_are_ignored(self):
        self.put("a.json.part")
        self.drain()
        self.assertEqual(self.spoken, [])
        self.assertEqual(os.listdir(self.engine.queue_dir), ["a.json.part"])

    def test_expired_is_discarded(self):
        self.put("old.json", age=16 * 60)
        self.drain()
        self.assertEqual(self.spoken, [])
        self.assertEqual(os.listdir(self.engine.queue_dir), [])
        self.assertEqual(self.engine.history, [])

    def test_processed_in_arrival_order(self):
        self.put("z.json", "一番目", age=20)
        self.put("a.json", "二番目", age=10)
        self.drain()
        self.assertEqual(self.spoken, ["一番目", "二番目"])

    def test_category_filter(self):
        self.engine.update_settings(categories={"chat": False})
        self.put("a.json", "雑談", "chat")
        self.put("b.json", "質問", "question")
        self.drain()
        self.assertEqual(self.spoken, ["質問"])
        self.assertEqual(
            [h["status"] for h in self.engine.history], ["filtered", "played"]
        )

    def test_unknown_category_becomes_other(self):
        self.engine.update_settings(categories={"other": False})
        self.put("a.json", "なにか", "weird")
        self.drain()
        self.assertEqual(self.spoken, [])
        self.assertEqual(self.engine.history[-1]["category"], "other")

    def test_off_discards_by_default(self):
        self.engine.update_settings(enabled=False)
        self.put("a.json")
        self.drain()
        self.assertEqual(self.spoken, [])
        self.assertEqual(os.listdir(self.engine.queue_dir), [])
        self.assertEqual(self.engine.history[-1]["status"], "discarded_off")

    def test_off_with_keep_holds_then_speaks(self):
        self.engine.update_settings(enabled=False, keep_when_off=True)
        self.put("a.json")
        self.drain()
        self.assertEqual(self.spoken, [])
        self.assertEqual(os.listdir(self.engine.queue_dir), ["a.json"])
        self.engine.update_settings(enabled=True)
        self.drain()
        self.assertEqual(len(self.spoken), 1)

    def test_bad_json_is_set_aside(self):
        self.put("bad.json", raw="{not json")
        self.put("empty.json", raw='{"text": "  "}')
        self.drain()
        self.assertEqual(self.spoken, [])
        self.assertEqual(sorted(os.listdir(self.engine.done_dir)), ["bad.json.bad", "empty.json.bad"])

    def test_replay_uses_cached_audio(self):
        self.put("a.json")
        self.drain()
        self.engine.replay(self.engine.history[-1]["id"])
        self.drain()
        self.assertEqual(len(self.spoken), 1)  # 生成は1回だけ
        self.assertEqual(len(self.played), 2)

    def test_replay_of_filtered_item_generates(self):
        self.engine.update_settings(categories={"chat": False})
        self.put("a.json", "雑談", "chat")
        self.drain()
        self.engine.replay(self.engine.history[-1]["id"])
        self.drain()
        self.assertEqual(self.spoken, ["雑談"])
        self.assertEqual(self.engine.history[-1]["status"], "played")

    def test_clear_queue(self):
        self.put("a.json")
        self.put("b.json")
        self.assertEqual(self.engine.clear_queue(), 2)
        self.drain()
        self.assertEqual(self.spoken, [])

    def test_tts_failure_is_recorded_and_next_item_still_plays(self):
        def failing(text, out_path, model, voice):
            raise RuntimeError("Fish Audio HTTP 500")

        self.engine.tts = failing
        self.put("a.json")
        self.drain()
        self.assertEqual(self.engine.history[-1]["status"], "failed")
        self.assertEqual(self.engine.history[-1]["model"], "drama-3")
        self.assertEqual(os.listdir(self.engine.queue_dir), [])

    def test_settings_and_history_persist(self):
        self.engine.update_settings(enabled=False, volume=35, categories={"alert": False})
        self.engine.update_settings(enabled=True)
        self.put("a.json", "残る")
        self.drain()
        again = self.make()
        self.assertEqual(again.settings["volume"], 35)
        self.assertFalse(again.settings["categories"]["alert"])
        self.assertTrue(again.settings["categories"]["report"])
        self.assertEqual(again.history[-1]["text"], "残る")

    def test_broken_settings_file_falls_back_to_defaults(self):
        with open(self.engine.settings_path, "w") as f:
            f.write("{broken")
        self.assertEqual(self.make().settings, eng.DEFAULT_SETTINGS)

    def test_volume_passed_to_player(self):
        self.engine.update_settings(volume=20)
        self.put("a.json")
        self.drain()
        self.assertEqual(self.played[0][1], 20)

    def test_source_defaults_to_folder(self):
        self.put("a.json")
        self.put("b.json", raw='{"text": "変な値", "source": "telepathy"}')
        self.drain()
        self.assertEqual([h["source"] for h in self.engine.history], ["folder", "folder"])

    def test_source_ws_is_recorded_even_when_not_spoken(self):
        self.engine.update_settings(categories={"chat": False})
        self.engine.enqueue({"text": "鳴る", "category": "report"})
        self.engine.enqueue({"text": "鳴らない", "category": "chat"})
        self.drain()
        self.assertEqual([h["source"] for h in self.engine.history], ["ws", "ws"])

    def test_enqueue_overrides_source_from_sender(self):
        name = self.engine.enqueue({"text": "a", "source": "folder"})
        with open(os.path.join(self.engine.queue_dir, name), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["source"], "ws")

    def test_old_history_without_source_still_loads_and_replays(self):
        old = [{"id": "1-1", "time": "2026-12-12 03:28:32", "category": "report",
                "text": "昔の履歴", "status": "played", "audio": None}]
        with open(self.engine.history_path, "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False)
        again = self.make()
        self.assertNotIn("source", again.history[0])
        again.replay("1-1")
        while again._step():
            pass
        self.assertEqual(self.spoken, ["昔の履歴"])
        self.assertEqual(again.history[0]["status"], "played")

    def test_ip_from_ws_is_recorded(self):
        self.engine.enqueue({"text": "a", "source_ip": "9.9.9.9"}, "198.51.100.7")
        self.drain()
        self.assertEqual(self.engine.history[-1]["ip"], "198.51.100.7")

    def test_ip_from_folder_file_is_recorded_or_unknown(self):
        self.put("a.json", raw='{"text": "a", "source": "folder", "source_ip": "192.0.2.5"}', age=3)
        self.put("b.json", raw='{"text": "b"}', age=2)
        self.put("c.json", raw='{"text": "c", "source_ip": "not an ip"}', age=1)
        self.drain()
        self.assertEqual([h["ip"] for h in self.engine.history], ["192.0.2.5", None, None])

    def test_model_is_recorded_when_generated(self):
        self.put("a.json")
        self.drain()
        self.assertEqual(self.models, ["drama-3"])
        self.assertEqual(self.engine.history[-1]["model"], "drama-3")

    def test_model_is_empty_when_not_generated(self):
        self.engine.update_settings(categories={"chat": False})
        self.put("a.json", "雑談", "chat")
        self.drain()
        self.assertIsNone(self.engine.history[-1]["model"])

    def test_model_setting_is_used_and_replay_keeps_original(self):
        self.put("a.json")
        self.drain()
        self.engine.update_settings(tts_model="s1")
        self.engine.replay(self.engine.history[0]["id"])  # キャッシュから再生。作り直さない
        self.put("b.json", "二件目")
        self.drain()
        self.assertEqual(self.models, ["drama-3", "s1"])
        self.assertEqual([h["model"] for h in self.engine.history], ["drama-3", "s1"])
        self.assertEqual(self.make().settings["tts_model"], "s1")

    def test_default_voice_is_used_when_message_names_none(self):
        self.put("a.json")
        self.drain()
        self.assertEqual(self.voices, [eng.DEFAULT_VOICE])
        self.assertEqual(self.engine.history[-1]["reference_id"], eng.DEFAULT_VOICE)

    def test_voice_and_model_change_apply_to_next_generation(self):
        self.put("a.json", "一件目")
        self.drain()
        self.engine.update_settings(tts_model="s1", tts_reference_id="abc123")
        self.put("b.json", "二件目")
        self.drain()
        self.assertEqual(self.models, ["drama-3", "s1"])
        self.assertEqual(self.voices, [eng.DEFAULT_VOICE, "abc123"])
        self.assertEqual(
            [(h["model"], h["reference_id"]) for h in self.engine.history],
            [("drama-3", eng.DEFAULT_VOICE), ("s1", "abc123")],
        )
        again = self.make()
        self.assertEqual(again.settings["tts_reference_id"], "abc123")

    def edit_settings_file(self, **changes):
        with open(self.engine.settings_path, encoding="utf-8") as f:
            s = json.load(f)
        s.update(changes)
        with open(self.engine.settings_path, "w", encoding="utf-8") as f:
            json.dump(s, f)
        t = time.time() + 5  # 同じ秒のうちに書いても、変更として見えるようにする
        os.utime(self.engine.settings_path, (t, t))

    def test_settings_file_edit_is_picked_up_without_restart(self):
        self.engine.update_settings(volume=50)
        self.assertFalse(self.engine.reload_settings_if_changed())  # 自分で保存した分は読み直さない
        self.edit_settings_file(tts_model="s1", tts_reference_id=" abc123 ", volume=10)
        self.assertTrue(self.engine.reload_settings_if_changed())
        self.put("a.json")
        self.drain()
        self.assertEqual((self.models, self.voices), (["s1"], ["abc123"]))
        self.assertEqual(self.engine.settings["volume"], 10)
        self.assertIn(("settings",), list(self.engine.events.queue))

    def test_unreadable_or_empty_values_in_settings_file_are_ignored(self):
        self.engine.update_settings(tts_model="s1")
        with open(self.engine.settings_path, "w") as f:
            f.write("{half written")
        t = time.time() + 5
        os.utime(self.engine.settings_path, (t, t))
        self.assertFalse(self.engine.reload_settings_if_changed())
        self.assertEqual(self.engine.settings["tts_model"], "s1")
        self.engine.update_settings(volume=40)  # 書き直して元に戻る
        self.edit_settings_file(tts_model="", tts_reference_id="   ")
        self.assertTrue(self.engine.reload_settings_if_changed())
        self.assertEqual(self.engine.settings["tts_model"], "drama-3")
        self.assertEqual(self.engine.settings["tts_reference_id"], eng.DEFAULT_VOICE)

    def test_new_setting_keys_are_written_to_existing_file(self):
        with open(self.engine.settings_path, "w", encoding="utf-8") as f:
            json.dump({"volume": 35, "ws_token": "keepme"}, f)
        self.make()
        with open(self.engine.settings_path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(saved["tts_reference_id"], eng.DEFAULT_VOICE)
        self.assertEqual(saved["tts_model"], "drama-3")
        self.assertEqual((saved["volume"], saved["ws_token"]), (35, "keepme"))

    def test_message_model_and_voice_override_settings(self):
        self.engine.update_settings(tts_model="s3-pro-free")
        self.put("a.json", raw='{"text": "感情あり", "model": "drama-3", "voice": "v9"}', age=3)
        self.put("b.json", raw='{"text": "通常"}', age=2)
        self.put("c.json", raw='{"text": "モデルだけ", "model": " s3-pro "}', age=1)
        self.drain()
        self.assertEqual(self.models, ["drama-3", "s3-pro-free", "s3-pro"])
        self.assertEqual(self.voices, ["v9", eng.DEFAULT_VOICE, eng.DEFAULT_VOICE])
        h = self.engine.history
        self.assertEqual([e["model"] for e in h], ["drama-3", "s3-pro-free", "s3-pro"])
        self.assertEqual([e["reference_id"] for e in h], ["v9", eng.DEFAULT_VOICE, eng.DEFAULT_VOICE])
        self.assertEqual([e["req_model"] for e in h], ["drama-3", None, "s3-pro"])
        self.assertEqual(self.engine.settings["tts_model"], "s3-pro-free")  # 設定は変わらない

    def test_bad_model_and_voice_fields_are_ignored(self):
        self.put("a.json", raw='{"text": "a", "model": "", "voice": 123}', age=2)
        self.put("b.json", raw=json.dumps({"text": "b", "model": "x" * 101}), age=1)
        self.drain()
        self.assertEqual(self.models, ["drama-3", "drama-3"])
        self.assertEqual(self.voices, [eng.DEFAULT_VOICE] * 2)

    def test_ws_message_carries_model_and_voice(self):
        self.engine.enqueue({"text": "a", "model": "s3-pro", "voice": "v9"}, "192.0.2.5")
        self.drain()
        self.assertEqual((self.models, self.voices), (["s3-pro"], ["v9"]))

    def test_requested_model_is_kept_for_filtered_item_replayed_later(self):
        self.engine.update_settings(categories={"chat": False})
        self.put("a.json", raw='{"text": "雑談", "category": "chat", "model": "s3-pro"}')
        self.drain()
        self.assertIsNone(self.engine.history[-1]["model"])
        self.engine.replay(self.engine.history[-1]["id"])
        self.drain()
        self.assertEqual(self.engine.history[-1]["model"], "s3-pro")

    def test_added_tag_is_spoken_and_filterable(self):
        self.put("a.json", "その一", "room-a")
        self.drain()
        self.assertEqual(self.engine.history[-1]["category"], "room-a")
        self.assertEqual(self.engine.history[-1]["status"], "played")
        self.engine.update_settings(categories={"room-a": False})
        self.put("b.json", "その二", "room-a")
        self.put("c.json", "その三", "room-b")
        self.drain()
        self.assertEqual(self.spoken, ["その一", "その三"])
        self.assertEqual([h["status"] for h in self.engine.history][1:], ["filtered", "played"])

    def test_set_category_labels_add_rename_delete(self):
        self.engine.update_settings(categories={"chat": False})
        labels = dict(self.engine.settings["category_labels"])
        labels["news"] = "ニュース"
        labels["chat"] = "おしゃべり"
        del labels["room-b"]
        self.engine.set_category_labels(labels)
        s = self.engine.settings
        self.assertEqual(list(s["category_labels"]), ["report", "chat", "question", "alert", "room-a", "other", "news"])
        self.assertEqual(self.engine.category_label("chat"), "おしゃべり")
        self.assertFalse(s["categories"]["chat"])  # 残るタグの ON/OFF は保つ
        self.assertTrue(s["categories"]["news"])   # 新しいタグは ON
        self.assertNotIn("room-b", s["categories"])
        again = self.make()  # 保存されている
        self.assertEqual(again.settings["category_labels"], s["category_labels"])
        self.assertEqual(again.settings["categories"], s["categories"])

    def test_message_for_deleted_or_unknown_tag_goes_to_fallback(self):
        labels = dict(self.engine.settings["category_labels"])
        del labels["room-b"]
        self.engine.set_category_labels(labels)
        self.put("a.json", "消したタグ宛て", "room-b", age=2)
        self.put("b.json", raw='{"text": "形がおかしい", "category": "Bad Key!"}', age=1)
        self.drain()
        self.assertEqual([h["category"] for h in self.engine.history], ["other", "other"])
        self.assertEqual(self.engine.category_label("room-b"), "room-b")  # 古い履歴用にキーを返す

    def test_tag_added_later_is_used_for_messages_already_waiting(self):
        self.engine.update_settings(enabled=False, keep_when_off=True)
        self.engine.enqueue({"text": "新しいタグ宛て", "category": "news"})
        self.drain()
        self.engine.set_category_labels({**self.engine.settings["category_labels"], "news": "ニュース"})
        self.engine.update_settings(enabled=True)
        self.drain()
        self.assertEqual(self.engine.history[-1]["category"], "news")

    def test_fallback_tag_cannot_be_removed_and_bad_keys_are_rejected(self):
        self.engine.set_category_labels({"report": "Report"})
        self.assertEqual(list(self.engine.settings["category_labels"]), ["report", "other"])
        before = dict(self.engine.settings["category_labels"])
        for bad in ("Has Space", "UPPER", "", "日本語", "x" * 33, "-lead"):
            with self.assertRaises(ValueError):
                self.engine.set_category_labels({**before, bad: "x"})
        self.assertEqual(self.engine.settings["category_labels"], before)
        self.engine.set_category_labels({**before, "empty-label": "  "})
        self.assertEqual(self.engine.category_label("empty-label"), "empty-label")

    def test_tags_can_be_edited_in_settings_file_while_running(self):
        self.edit_settings_file(category_labels={"a1": "エーワン", "other": "ほか"},
                                categories={"a1": False})
        self.assertTrue(self.engine.reload_settings_if_changed())
        self.assertEqual(self.engine.settings["category_labels"], {"a1": "エーワン", "other": "ほか"})
        self.assertEqual(self.engine.settings["categories"], {"a1": False, "other": True})
        self.edit_settings_file(category_labels={"Bad Key": "x"})
        self.engine._settings_mtime = None
        self.engine.reload_settings_if_changed()  # 壊れた一覧は既定に戻る
        self.assertEqual(self.engine.settings["category_labels"], eng.DEFAULT_CATEGORY_LABELS)

    def test_settings_saved_before_tags_existed_get_default_tags(self):
        old = {"volume": 35, "ws_token": "keepme", "categories": {"report": True, "chat": False}}
        with open(self.engine.settings_path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        again = self.make()
        self.assertEqual(again.settings["category_labels"], eng.DEFAULT_CATEGORY_LABELS)
        self.assertFalse(again.settings["categories"]["chat"])
        self.assertTrue(again.settings["categories"]["other"])
        with open(self.engine.settings_path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(saved["category_labels"], eng.DEFAULT_CATEGORY_LABELS)
        self.assertEqual(saved["ws_token"], "keepme")

    def test_replay_with_other_model_generates_new_history_entry(self):
        self.put("a.json", "こんにちは", "room-a")
        self.drain()
        first = self.engine.history[0]
        self.engine.replay_with_model(first["id"], "s3-pro-free")
        self.drain()
        self.assertEqual(self.models, ["drama-3", "s3-pro-free"])
        self.assertEqual(self.voices, [eng.DEFAULT_VOICE] * 2)
        self.assertEqual(len(self.engine.history), 2)
        new = self.engine.history[1]
        self.assertEqual(new["regen_of"], first["id"])
        self.assertEqual((new["text"], new["category"], new["source"]), ("こんにちは", "room-a", "folder"))
        self.assertEqual((new["model"], new["status"]), ("s3-pro-free", "played"))
        self.assertNotIn("regen_of", first)
        self.assertNotEqual(new["audio"], first["audio"])
        self.assertEqual(self.engine.settings["tts_model"], "drama-3")  # 設定は変わらない

    def test_replay_with_model_reuses_cache_without_new_entry(self):
        self.put("a.json")
        self.drain()
        first_id = self.engine.history[0]["id"]
        self.engine.replay_with_model(first_id, "s3-pro")   # 生成して履歴に1件足す
        self.engine.replay_with_model(first_id, "s3-pro")   # 2回目は使い回す
        self.engine.replay_with_model(first_id, "drama-3")  # 元と同じモデルも使い回す
        self.engine.replay_with_model(self.engine.history[0]["id"], " s3-pro ")
        self.drain()
        self.assertEqual(self.models, ["drama-3", "s3-pro"])
        self.assertEqual(len(self.engine.history), 2)
        self.assertEqual(len(self.played), 5)
        self.assertEqual(len(os.listdir(self.engine.cache_dir)), 2)

    def test_replay_with_model_regenerates_when_cache_file_is_gone(self):
        self.put("a.json")
        self.drain()
        first = self.engine.history[0]
        self.engine.replay_with_model(first["id"], "s3-pro")
        self.drain()
        os.remove(os.path.join(self.engine.cache_dir, self.engine.history[1]["audio"]))
        self.engine.replay_with_model(first["id"], "s3-pro")
        self.drain()
        self.assertEqual(self.models, ["drama-3", "s3-pro", "s3-pro"])
        self.assertEqual(len(self.engine.history), 3)

    def test_replay_with_model_keeps_the_voice_of_the_original(self):
        self.put("a.json", raw='{"text": "別の声", "voice": "v9"}')
        self.drain()
        self.engine.update_settings(tts_reference_id="other-voice")
        self.engine.replay_with_model(self.engine.history[0]["id"], "s3-pro")
        self.drain()
        self.assertEqual(self.voices, ["v9", "v9"])
        self.assertEqual(self.engine.history[1]["reference_id"], "v9")

    def test_replay_with_model_ignores_unknown_entry_or_empty_model(self):
        self.put("a.json")
        self.drain()
        self.engine.replay_with_model("no-such-id", "s3-pro")
        self.engine.replay_with_model(self.engine.history[0]["id"], "  ")
        self.drain()
        self.assertEqual(len(self.engine.history), 1)
        self.assertEqual(len(self.played), 1)

    def test_replay_with_model_works_on_old_history_entry(self):
        old = [{"id": "1-1", "time": "2026-01-02 03:04:05", "category": "report",
                "text": "昔の履歴", "status": "played", "audio": None}]
        with open(self.engine.history_path, "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False)
        again = self.make()
        again.replay_with_model("1-1", "s3-pro")
        while again._step():
            pass
        self.assertEqual((self.models, self.voices), (["s3-pro"], [eng.DEFAULT_VOICE]))
        self.assertEqual(again.history[1]["regen_of"], "1-1")

    def test_default_export_name(self):
        self.put("a.json", "こんにちは", "room-a")
        self.drain()
        h = self.engine.history[0]
        h["time"] = "2026-01-02 03:04:05"
        name = self.engine.default_export_name(h["id"])
        self.assertTrue(name.endswith("_20260102-030405_room-a_drama-3.mp3"), name)
        h["model"] = 'we/ird:mo del'
        name = self.engine.default_export_name(h["id"])
        self.assertTrue(name.endswith("_20260102-030405_room-a_we-ird-mo-del.mp3"), name)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg が要る")
    def test_export_mp3_converts_cached_audio(self):
        self.put("a.json")
        self.drain()
        h = self.engine.history[0]
        subprocess.run(  # 偽物の音声を、本物の短い opus に差し替える
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.3",
             "-c:a", "libopus", "-f", "opus", os.path.join(self.engine.cache_dir, h["audio"])],
            check=True, capture_output=True,
        )
        dest = os.path.join(self.base, "出力 テスト.mp3")
        self.engine.export_mp3(h["id"], dest)
        with open(dest, "rb") as f:
            head = f.read(3)
        self.assertTrue(head == b"ID3" or head[0] == 0xFF)
        self.assertFalse(os.path.exists(dest + ".part"))
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", dest],
            capture_output=True, text=True,
        )
        self.assertEqual(probe.stdout.strip(), "mp3")

    def test_export_mp3_without_cached_audio_fails_cleanly(self):
        self.engine.update_settings(categories={"chat": False})
        self.put("a.json", "雑談", "chat")  # フィルタ除外なので音声が無い
        self.drain()
        h = self.engine.history[0]
        dest = os.path.join(self.base, "out.mp3")
        self.assertIsNone(self.engine.audio_path(h["id"]))
        with self.assertRaises(FileNotFoundError):
            self.engine.export_mp3(h["id"], dest)
        self.assertFalse(os.path.exists(dest))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg が要る")
    def test_export_mp3_of_broken_audio_leaves_no_file(self):
        self.put("a.json")
        self.drain()  # 偽物の音声（中身は b"fake"）なので ffmpeg が失敗する
        dest = os.path.join(self.base, "out.mp3")
        with self.assertRaises(subprocess.CalledProcessError):
            self.engine.export_mp3(self.engine.history[0]["id"], dest)
        self.assertEqual([n for n in os.listdir(self.base) if n.startswith("out.mp3")], [])

    def test_angle_bracket_tags_reach_tts_untouched(self):
        text = ("[くすくす笑って] <soft>隠してたことがあるんだ。</soft> <slow>その名前は……"
                "<|phoneme_start|>mio<|phoneme_end|>。</slow> <break time=\"1s\"/> <whisper>ないしょ</whisper>")
        self.assertEqual(eng.clean_for_speech(text), text)
        self.put("a.json", text)
        self.drain()
        self.assertEqual(self.spoken, [text])
        self.assertEqual(self.engine.history[0]["text"], text)

    def test_markdown_decoration_is_still_removed(self):
        self.assertEqual(
            eng.clean_for_speech("# 見出し\n> 引用です\n**太字** と `code` と a_b と 3 > 2 と x|y"),
            "見出し 引用です 太字 と code と a_b と 3 > 2 と x|y",
        )

    def test_tts_request_carries_key_only_in_header_and_omits_empty_voice(self):
        req = eng.build_tts_request("こんにちは", "drama-3", "", "SECRET")
        body = json.loads(req.data)
        self.assertEqual(body, {"text": "こんにちは", "format": "opus", "latency": "low"})
        self.assertEqual(req.get_header("Model"), "drama-3")
        self.assertEqual(req.get_header("Authorization"), "Bearer SECRET")
        self.assertNotIn(b"SECRET", req.data)
        req = eng.build_tts_request("a", "s1", "voice123", "SECRET")
        self.assertEqual(json.loads(req.data)["reference_id"], "voice123")

    def test_api_key_comes_from_env_var_or_fish_env_file(self):
        old_env, old_path = os.environ.pop("FISH_API_KEY", None), eng.FISH_ENV
        try:
            eng.FISH_ENV = os.path.join(self.base, "fish.env")
            self.assertIsNone(eng.fish_key())
            with open(eng.FISH_ENV, "w") as f:
                f.write('# comment\nFISH_API_KEY="from-file"\n')
            self.assertEqual(eng.fish_key(), "from-file")
            os.environ["FISH_API_KEY"] = "from-env"
            self.assertEqual(eng.fish_key(), "from-env")
        finally:
            os.environ.pop("FISH_API_KEY", None)
            if old_env is not None:
                os.environ["FISH_API_KEY"] = old_env
            eng.FISH_ENV = old_path

    def test_compose_generates_plays_and_is_kept_in_history_and_cache(self):
        entry_id = self.engine.compose("  [明るく] 自分で書いた文。\n二行目。  ", "chat")
        self.drain()
        h = self.engine.history[-1]
        self.assertEqual(h["id"], entry_id)
        self.assertEqual(self.spoken, ["[明るく] 自分で書いた文。 二行目。"])
        self.assertEqual(h["text"], "[明るく] 自分で書いた文。\n二行目。")  # 履歴は原文（改行も）
        self.assertEqual((h["category"], h["source"], h["ip"], h["status"]), ("chat", "app", None, "played"))
        self.assertEqual((h["model"], h["req_model"]), ("drama-3", None))
        self.assertTrue(os.path.exists(os.path.join(self.engine.cache_dir, h["audio"])))
        self.engine.replay(entry_id)  # 履歴からの再生はキャッシュを使う
        self.drain()
        self.assertEqual((len(self.spoken), len(self.played)), (1, 2))

    def test_compose_plays_even_when_speech_is_off_or_tag_is_filtered(self):
        self.engine.update_settings(enabled=False, categories={"chat": False})
        self.engine.compose("OFF でも鳴らす", "chat")
        self.drain()
        self.assertEqual(self.spoken, ["OFF でも鳴らす"])
        self.assertEqual(self.engine.history[-1]["status"], "played")

    def test_compose_with_model_and_unknown_category(self):
        self.engine.compose("モデルを選ぶ", "no-such-tag", " s3-pro ")
        self.drain()
        h = self.engine.history[-1]
        self.assertEqual((h["category"], h["model"], h["req_model"]), ("other", "s3-pro", "s3-pro"))
        self.assertEqual(self.engine.settings["tts_model"], "drama-3")

    def test_compose_rejects_empty_text(self):
        for bad in ("", "  \n ", None):
            with self.assertRaises(ValueError):
                self.engine.compose(bad)
        self.assertEqual(self.engine.history, [])

    def test_sender_cannot_claim_to_be_the_app(self):
        self.put("a.json", raw='{"text": "なりすまし", "source": "app"}', age=5)
        self.engine.enqueue({"text": "なりすまし2", "source": "app"}, "198.51.100.7")
        self.drain()
        self.assertEqual([h["source"] for h in self.engine.history], ["folder", "ws"])

    def test_every_string_has_both_languages_with_the_same_holes(self):
        import string
        holes = lambda text: sorted(f[1] for f in string.Formatter().parse(text) if f[1])
        for name, texts in i18n.STRINGS.items():
            self.assertEqual(set(texts), set(i18n.LANGUAGES), name)
            self.assertTrue(all(texts.values()), name)
            self.assertEqual(holes(texts["ja"]), holes(texts["en"]), name)
        self.assertEqual(set(i18n.ACTING_TAGS), set(i18n.LANGUAGES))
        for code in eng.STATUSES:
            self.assertIn("status." + code, i18n.STRINGS)
        for source in eng.SOURCES + ["app"]:
            self.assertIn("source." + source, i18n.STRINGS)

    def test_language_defaults_and_switches_without_restart_and_is_saved(self):
        self.assertEqual(self.engine.settings["language"], eng.DEFAULT_LANGUAGE)
        self.assertEqual(i18n.language(), eng.DEFAULT_LANGUAGE)
        self.engine.update_settings(language="ja")
        self.assertEqual(i18n.t("stop"), "停止")
        self.engine.update_settings(language="en")
        self.assertEqual(i18n.t("stop"), "Stop")
        with open(self.engine.settings_path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["language"], "en")
        again = self.make()
        self.assertEqual(again.settings["language"], "en")

    def test_language_can_be_changed_in_settings_file_while_running(self):
        self.engine.update_settings(language="en")
        with open(self.engine.settings_path, encoding="utf-8") as f:
            saved = json.load(f)
        saved["language"] = "ja"
        with open(self.engine.settings_path, "w", encoding="utf-8") as f:
            json.dump(saved, f)
        os.utime(self.engine.settings_path, (time.time() + 5, time.time() + 5))
        self.engine.reload_settings_if_changed()
        self.assertEqual(self.engine.settings["language"], "ja")
        self.assertEqual(i18n.language(), "ja")
        saved["language"] = "xx"  # 知らない言語は、既定の言語として扱う
        with open(self.engine.settings_path, "w", encoding="utf-8") as f:
            json.dump(saved, f)
        os.utime(self.engine.settings_path, (time.time() + 9, time.time() + 9))
        self.engine.reload_settings_if_changed()
        self.assertEqual(i18n.language(), eng.DEFAULT_LANGUAGE)

    def test_builtin_tag_names_follow_the_language_unless_renamed(self):
        self.engine.set_category_labels(eng.default_category_labels("ja"))
        self.engine.update_settings(language="en")
        self.assertEqual(self.engine.category_label("chat"), "Chat")
        self.engine.update_settings(language="ja")
        self.assertEqual(self.engine.category_label("chat"), "雑談")
        labels = dict(self.engine.settings["category_labels"], chat="おしゃべり", memo="メモ")
        self.engine.set_category_labels(labels)
        self.engine.update_settings(language="en")
        self.assertEqual(self.engine.category_label("chat"), "おしゃべり")  # 自分で付けた名前はそのまま
        self.assertEqual(self.engine.category_label("memo"), "メモ")
        self.assertEqual(self.engine.category_label("other"), "Other")
        self.assertEqual(self.engine.category_labels()["report"], "Report")

    def test_history_saved_before_language_support_still_shows_its_status(self):
        old = [{"id": "a", "time": "t", "category": "chat", "text": "x", "status": "再生済み", "audio": None},
               {"id": "b", "time": "t", "category": "chat", "text": "y", "status": "フィルタ除外", "audio": None}]
        with open(os.path.join(self.base, "history.json"), "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False)
        again = self.make()
        self.assertEqual([h["status"] for h in again.history], ["played", "filtered"])

    def test_error_messages_follow_the_language(self):
        for lang, expected in (("ja", "文章が空です"), ("en", "The text is empty")):
            self.engine.update_settings(language=lang)
            with self.assertRaises(ValueError) as ctx:
                self.engine.compose("  ")
            self.assertEqual(str(ctx.exception), expected)

    def mac_player(self, seconds):
        """macOS の再生の代わりに、引数を書き留めて指定の秒数だけ待つ Python を afplay として使う。"""
        script = os.path.join(self.base, "fake_afplay.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write("import json, sys, time\n"
                    f"open({os.path.join(self.base, 'afplay_args.json')!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
                    f"time.sleep({seconds})\n")
        opus = os.path.join(self.base, "a.opus")
        open(opus, "wb").close()
        saved = (eng.IS_WINDOWS, eng.IS_MAC, eng.AFPLAY, eng.to_wav)
        self.addCleanup(lambda: setattr(eng, "IS_WINDOWS", saved[0]) or setattr(eng, "IS_MAC", saved[1])
                        or setattr(eng, "AFPLAY", saved[2]) or setattr(eng, "to_wav", saved[3]))
        eng.IS_WINDOWS, eng.IS_MAC = False, True
        eng.AFPLAY = [sys.executable, script]
        eng.to_wav = lambda src, wav: open(wav, "wb").close()
        return opus

    def test_mac_playback_runs_afplay_with_the_volume_and_cleans_up(self):
        import threading
        opus = self.mac_player(0.2)
        self.assertEqual(eng.play_audio(opus, lambda: 35, threading.Event()), "played")
        with open(os.path.join(self.base, "afplay_args.json")) as f:
            self.assertEqual(json.load(f), ["-v", "0.35", os.path.join(self.base, "a.wav")])
        self.assertFalse(os.path.exists(os.path.join(self.base, "a.wav")))

    def test_mac_playback_can_be_stopped_in_the_middle(self):
        import threading
        opus = self.mac_player(30)
        stop = threading.Event()
        threading.Timer(0.5, stop.set).start()
        started = time.time()
        self.assertEqual(eng.play_audio(opus, lambda: 80, stop), "stopped")
        self.assertLess(time.time() - started, 5)  # 30秒待たずに、子プロセスを止めて戻る
        self.assertFalse(os.path.exists(os.path.join(self.base, "a.wav")))

    def test_mac_playback_failure_is_an_error(self):
        import threading
        opus = self.mac_player(0)
        with open(eng.AFPLAY[1], "a") as f:
            f.write("sys.exit(3)\n")
        with self.assertRaises(RuntimeError):
            eng.play_audio(opus, lambda: 80, threading.Event())

    def test_playback_on_other_platforms_is_refused(self):
        import threading
        opus = self.mac_player(0)
        eng.IS_MAC = False
        with self.assertRaises(RuntimeError):
            eng.play_audio(opus, lambda: 80, threading.Event())

    def test_ffmpeg_is_also_looked_for_in_homebrew_folders(self):
        import shutil as sh
        saved = (sh.which, eng.FFMPEG_EXTRA_DIRS)
        self.addCleanup(lambda: setattr(sh, "which", saved[0]) or setattr(eng, "FFMPEG_EXTRA_DIRS", saved[1]))
        sh.which = lambda name: None
        eng.FFMPEG_EXTRA_DIRS = [os.path.join(self.base, "nothing"), self.base]
        self.assertEqual(eng.ffmpeg_path(), "ffmpeg")
        open(os.path.join(self.base, "ffmpeg"), "w").close()
        self.assertEqual(eng.ffmpeg_path(), os.path.join(self.base, "ffmpeg"))

    def test_version_is_defined_in_one_place(self):
        self.assertRegex(eng.VERSION, r"^\d+\.\d+\.\d+$")
        self.assertEqual(eng.APP_TITLE, f"{eng.APP_NAME} v{eng.VERSION}")

    def test_clean_for_speech(self):
        self.assertEqual(
            eng.clean_for_speech("[明るく] **完了**です https://example.com/x 🎉"),
            "[明るく] 完了です",
        )


class RecvTextTest(unittest.TestCase):
    def run_recv(self, payload, **extra_env):
        # recv_text.py は自分の隣の queue\ に書くので、一時フォルダへコピーして動かす
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        script = os.path.join(tmp.name, "recv_text.py")
        with open(os.path.join(ROOT, "recv_text.py"), "rb") as src, open(script, "wb") as dst:
            dst.write(src.read())
        env = {k: v for k, v in os.environ.items() if k not in ("SSH_CONNECTION", "SSH_CLIENT")}
        env.update(extra_env)
        r = subprocess.run([sys.executable, script], input=payload, capture_output=True, env=env)
        qdir = os.path.join(tmp.name, "queue")
        return r, (os.listdir(qdir) if os.path.isdir(qdir) else []), qdir

    def test_places_json_atomically(self):
        r, files, qdir = self.run_recv('{"text": "テスト", "category": "question"}'.encode("utf-8"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].endswith(".json"))
        with open(os.path.join(qdir, files[0]), encoding="utf-8") as f:
            msg = json.load(f)
        self.assertEqual((msg["text"], msg["category"]), ("テスト", "question"))
        self.assertEqual(msg["source"], "folder")
        self.assertIsNone(msg["source_ip"])
        self.assertTrue(msg["ts"])

    def test_records_ssh_client_ip(self):
        r, files, qdir = self.run_recv(
            b'{"text": "a"}', SSH_CONNECTION="198.51.100.7 50022 198.51.100.1 22"
        )
        with open(os.path.join(qdir, files[0]), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["source_ip"], "198.51.100.7")

    def test_passes_any_category_string_through(self):
        for c in ("room-a", "anything-else"):
            r, files, qdir = self.run_recv(json.dumps({"text": "a", "category": c}).encode())
            with open(os.path.join(qdir, files[0]), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["category"], c)
        r, files, qdir = self.run_recv(b'{"text": "a", "category": 5}')
        with open(os.path.join(qdir, files[0]), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["category"], "other")

    def test_passes_model_and_voice_through(self):
        r, files, qdir = self.run_recv(b'{"text": "a", "model": "drama-3", "voice": " v9 "}')
        with open(os.path.join(qdir, files[0]), encoding="utf-8") as f:
            msg = json.load(f)
        self.assertEqual((msg["model"], msg["voice"]), ("drama-3", "v9"))
        r, files, qdir = self.run_recv(b'{"text": "a", "model": ""}')
        with open(os.path.join(qdir, files[0]), encoding="utf-8") as f:
            self.assertNotIn("model", json.load(f))

    def test_rejects_invalid_input(self):
        r, files, _ = self.run_recv(b"not json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(files, [])


if __name__ == "__main__":
    unittest.main()
