"""client/speak.py のテスト（127.0.0.1 の空きポートで実際に受け口を立てて送る）。"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "client"))
import engine as eng  # noqa: E402
import speak  # noqa: E402
from ws_server import WsServer  # noqa: E402


class SpeakClientTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = eng.Engine(base=self.tmp.name, tts=None, player=None)
        self.engine.settings.update(ws_host="127.0.0.1", ws_port=0)
        self.ws = WsServer(self.engine)
        self.ws.start()
        self.addCleanup(self.ws.stop)
        self.assertTrue(self.ws.ready.wait(5))
        self.url = f"http://127.0.0.1:{self.ws.port}"
        for var in ("YOMIAGE_TAGVOICE_URL", "YOMIAGE_TAGVOICE_TOKEN", "YOMIAGE_TAGVOICE_FOLDER"):
            old = os.environ.pop(var, None)
            if old is not None:
                self.addCleanup(os.environ.__setitem__, var, old)
        self.addCleanup(setattr, speak, "CONFIG_PATH", speak.CONFIG_PATH)
        speak.CONFIG_PATH = os.path.join(self.tmp.name, "no-such-config.json")

    def run_speak(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = speak.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def queued(self):
        out = []
        for n in sorted(os.listdir(self.engine.queue_dir)):
            with open(os.path.join(self.engine.queue_dir, n), encoding="utf-8") as f:
                out.append(json.load(f))
        return out

    def test_sends_text_with_options(self):
        code, out, err = self.run_speak(
            "--url", self.url, "--token", self.ws.token,
            "-c", "question", "-m", "drama-3", "-v", "v9", "[明るく]", "進めていい？",
        )
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith("queued "))
        q = self.queued()[0]
        self.assertEqual(
            (q["text"], q["category"], q["model"], q["voice"], q["source"]),
            ("[明るく] 進めていい？", "question", "drama-3", "v9", "http"),
        )

    def test_settings_under_the_old_app_name_are_not_read(self):
        os.environ["AI_VOICE_SPEAKER_URL"] = self.url
        os.environ["AI_VOICE_SPEAKER_TOKEN"] = self.ws.token
        self.addCleanup(os.environ.pop, "AI_VOICE_SPEAKER_URL", None)
        self.addCleanup(os.environ.pop, "AI_VOICE_SPEAKER_TOKEN", None)
        self.assertEqual(self.run_speak("前の名前の環境変数")[0], 1)
        self.assertEqual(self.queued(), [])

    def test_reads_url_and_token_from_environment(self):
        os.environ["YOMIAGE_TAGVOICE_URL"] = self.url + "/"
        os.environ["YOMIAGE_TAGVOICE_TOKEN"] = self.ws.token
        self.addCleanup(os.environ.pop, "YOMIAGE_TAGVOICE_URL", None)
        self.addCleanup(os.environ.pop, "YOMIAGE_TAGVOICE_TOKEN", None)
        self.assertEqual(self.run_speak("環境変数から")[0], 0)
        self.assertEqual(self.queued()[0]["category"], "other")

    def test_reads_url_and_token_from_config_file(self):
        speak.CONFIG_PATH = os.path.join(self.tmp.name, "config.json")
        with open(speak.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"url": self.url, "token": self.ws.token}, f)
        self.assertEqual(self.run_speak("設定ファイルから")[0], 0)
        self.assertEqual(len(self.queued()), 1)

    def test_wrong_token_fails_without_printing_it(self):
        code, out, err = self.run_speak("--url", self.url, "--token", "wrong-token", "a")
        self.assertEqual(code, 1)
        self.assertIn("unauthorized", err)
        self.assertNotIn("wrong-token", out + err)
        self.assertEqual(self.queued(), [])

    def test_missing_settings_empty_text_and_unreachable_app(self):
        self.assertEqual(self.run_speak("a")[0], 1)
        self.assertEqual(self.run_speak("--url", self.url, "--token", self.ws.token, "  ")[0], 1)
        code, out, err = self.run_speak(
            "--url", "http://127.0.0.1:9", "--token", "t", "--timeout", "1", "a"
        )
        self.assertEqual(code, 1)
        self.assertIn("could not reach", err)

    def test_folder_mode_writes_one_json_file_that_the_app_picks_up(self):
        import shared_folder as sf
        folder = os.path.join(self.tmp.name, "drive")
        os.makedirs(folder)
        code, out, err = self.run_speak("--folder", folder, "-c", "report", "-m", "drama-3", "フォルダ", "経由")
        self.assertEqual((code, err), (0, ""))
        (name,) = os.listdir(folder)  # .part は残らない
        self.assertEqual(out.strip(), "written " + name)
        self.assertRegex(name, r"^\d{8}-\d{6}-[0-9a-f]{8}\.json$")
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            written = json.load(f)
        self.assertEqual((written["text"], written["category"], written["model"]),
                         ("フォルダ 経由", "report", "drama-3"))
        self.assertTrue(name.endswith(written["id"][:8] + ".json"))
        self.assertEqual(self.run_speak("--folder", folder, "二件目")[0], 0)
        self.assertEqual(len(os.listdir(folder)), 2)  # 1発話 = 1ファイル
        self.assertEqual(sf.SharedFolder(self.engine).scan(folder), 2)
        self.assertEqual([q["source"] for q in self.queued()], ["shared", "shared"])

    def test_folder_from_environment_or_config_and_url_option_wins(self):
        folder = os.path.join(self.tmp.name, "drive")
        os.makedirs(folder)
        os.environ["YOMIAGE_TAGVOICE_FOLDER"] = folder
        self.addCleanup(os.environ.pop, "YOMIAGE_TAGVOICE_FOLDER", None)
        self.assertEqual(self.run_speak("環境変数のフォルダ")[0], 0)  # アドレスもトークンも要らない
        self.assertEqual(len(os.listdir(folder)), 1)
        del os.environ["YOMIAGE_TAGVOICE_FOLDER"]
        speak.CONFIG_PATH = os.path.join(self.tmp.name, "config.json")
        with open(speak.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"folder": folder}, f)
        self.assertEqual(self.run_speak("設定ファイルのフォルダ")[0], 0)
        self.assertEqual(len(os.listdir(folder)), 2)
        self.assertEqual(self.run_speak("--url", self.url, "--token", self.ws.token, "HTTP で")[0], 0)
        self.assertEqual(len(os.listdir(folder)), 2)
        self.assertEqual([q["source"] for q in self.queued()], ["http"])

    def test_folder_that_cannot_be_written_fails_cleanly(self):
        missing = os.path.join(self.tmp.name, "no-such-folder")
        code, out, err = self.run_speak("--folder", missing, "a")
        self.assertEqual(code, 1)
        self.assertIn("could not write to the shared folder", err)
        self.assertEqual(self.run_speak("-q", "--folder", missing, "a"), (0, "", ""))

    def test_command_over_http_is_run_and_the_result_is_printed(self):
        args = ("--url", self.url, "--token", self.ws.token)
        self.assertEqual(self.run_speak(*args, "--command", "set_enabled", "--value", "false"),
                         (0, "done set_enabled value=false\n", ""))
        self.assertFalse(self.engine.settings["enabled"])
        self.assertEqual(self.run_speak(*args, "--command", "set_enabled", "--value", "on")[0], 0)
        self.assertTrue(self.engine.settings["enabled"])
        self.assertEqual(self.run_speak(*args, "--command", "set_tag", "--tag", "chat", "--value", "off")[1],
                         'done set_tag tag="chat" value=false\n')
        self.assertFalse(self.engine.settings["categories"]["chat"])
        self.assertEqual(self.run_speak(*args, "--command", "set_volume", "--value", "250")[1],
                         "done set_volume value=100\n")
        self.assertEqual(self.engine.settings["volume"], 100)
        self.assertEqual(self.run_speak(*args, "--command", "stop")[1], "done stop stopped=false\n")
        self.engine.enqueue({"text": "待ち"})
        self.assertEqual(self.run_speak(*args, "--command", "clear_queue")[1], "done clear_queue cleared=1\n")
        self.assertEqual(self.queued(), [])
        self.assertEqual([h["source"] for h in self.engine.history], ["http"] * 6)

    def test_get_status_prints_the_state_as_json(self):
        self.engine.update_settings(volume=37, categories={"chat": False})
        code, out, err = self.run_speak("--url", self.url, "--token", self.ws.token, "--command", "get_status")
        self.assertEqual((code, err), (0, ""))
        state = json.loads(out)
        self.assertEqual((state["volume"], state["enabled"], state["tags"]["chat"], state["state"]),
                         (37, True, False, "idle"))
        self.assertNotIn("ok", state)
        self.assertNotIn(self.ws.token, out)
        self.assertEqual(self.engine.history, [])
        folder = os.path.join(self.tmp.name, "drive")
        os.makedirs(folder)
        code, out, err = self.run_speak("--folder", folder, "--command", "get_status")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("shared folder cannot give one", err)
        self.assertEqual(os.listdir(folder), [])  # 返事の来ないファイルは書かない

    def test_command_errors_are_reported(self):
        args = ("--url", self.url, "--token", self.ws.token)
        code, out, err = self.run_speak(*args, "--command", "set_tag", "--tag", "nosuch", "--value", "true")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("unknown tag: nosuch", err)
        for argv, part in ((("--command", "set_enabled"), "--value true or --value false"),
                           (("--command", "set_enabled", "--value", "maybe"), "--value true or --value false"),
                           (("--command", "set_tag", "--value", "true"), "--tag"),
                           (("--command", "set_volume", "--value", "loud"), "0 to 100"),
                           (("--command", "stop", "余計な文"), "not both")):
            code, out, err = self.run_speak(*args, *argv)
            self.assertEqual((code, out), (1, ""), argv)
            self.assertIn(part, err)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            speak.main([*args, "--command", "set_voice", "--value", "x"])  # 許可リストに無い
        self.assertEqual(self.engine.history, [])
        self.assertEqual(self.run_speak("-q", *args, "--command", "set_volume", "--value", "loud"), (0, "", ""))

    def test_command_through_the_shared_folder(self):
        import shared_folder as sf

        folder = os.path.join(self.tmp.name, "drive")
        os.makedirs(folder)
        code, out, err = self.run_speak("--folder", folder, "--command", "set_volume", "--value", "30")
        self.assertEqual((code, err), (0, ""))
        name = out.split()[1]
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            written = json.load(f)
        self.assertEqual({k: v for k, v in written.items() if k != "id"},
                         {"type": "command", "command": "set_volume", "value": 30})
        self.assertTrue(name.endswith(written["id"][:8] + ".json"))
        shared = sf.SharedFolder(self.engine)
        shared.scan(folder)  # 許可していない間は実行しない
        self.assertEqual(self.engine.settings["volume"], 80)
        self.engine.update_settings(shared_commands=True)
        self.run_speak("--folder", folder, "--command", "set_volume", "--value", "31")
        shared.scan(folder)
        self.assertEqual(self.engine.settings["volume"], 31)
        self.assertEqual([h["status"] for h in self.engine.history], ["command_refused", "command_done"])

    def test_quiet_never_fails_and_prints_nothing(self):
        for argv in (("-q", "a"), ("-q", "--url", "http://127.0.0.1:9", "--token", "t", "--timeout", "1", "a"),
                     ("-q", "--url", self.url, "--token", self.ws.token, "届く")):
            self.assertEqual(self.run_speak(*argv), (0, "", ""))
        self.assertEqual(len(self.queued()), 1)


if __name__ == "__main__":
    unittest.main()
