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
        for var in ("YOMIAGE_TAGVOICE_URL", "YOMIAGE_TAGVOICE_TOKEN"):
            old = os.environ.pop(var, None)
            if old is not None:
                self.addCleanup(os.environ.__setitem__, var, old)
        self.addCleanup(setattr, speak, "CONFIG_PATH", speak.CONFIG_PATH)
        speak.CONFIG_PATH = os.path.join(self.tmp.name, "no-such-config.json")
        self.addCleanup(setattr, speak, "OLD_CONFIG_PATH", speak.OLD_CONFIG_PATH)
        speak.OLD_CONFIG_PATH = os.path.join(self.tmp.name, "no-such-old-config.json")
        for var in ("AI_VOICE_SPEAKER_URL", "AI_VOICE_SPEAKER_TOKEN"):  # 前の名前の変数も、試験の間は外す
            old = os.environ.pop(var, None)
            if old is not None:
                self.addCleanup(os.environ.__setitem__, var, old)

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

    def test_settings_under_the_old_app_name_still_work(self):
        os.environ["AI_VOICE_SPEAKER_URL"] = self.url
        os.environ["AI_VOICE_SPEAKER_TOKEN"] = self.ws.token
        self.addCleanup(os.environ.pop, "AI_VOICE_SPEAKER_URL", None)
        self.addCleanup(os.environ.pop, "AI_VOICE_SPEAKER_TOKEN", None)
        self.assertEqual(self.run_speak("前の名前の環境変数")[0], 0)
        os.environ.pop("AI_VOICE_SPEAKER_URL")
        os.environ.pop("AI_VOICE_SPEAKER_TOKEN")
        with open(speak.OLD_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"url": self.url, "token": self.ws.token}, f)
        self.assertEqual(self.run_speak("前の名前の設定ファイル")[0], 0)
        self.assertEqual(len(self.queued()), 2)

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

    def test_quiet_never_fails_and_prints_nothing(self):
        for argv in (("-q", "a"), ("-q", "--url", "http://127.0.0.1:9", "--token", "t", "--timeout", "1", "a"),
                     ("-q", "--url", self.url, "--token", self.ws.token, "届く")):
            self.assertEqual(self.run_speak(*argv), (0, "", ""))
        self.assertEqual(len(self.queued()), 1)


if __name__ == "__main__":
    unittest.main()
