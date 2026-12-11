"""WebSocket 受け口のテスト（127.0.0.1 の空きポートで実際に待ち受けて繋ぐ）。"""
import asyncio
import json
import os
import sys
import tempfile
import unittest

import aiohttp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import engine as eng  # noqa: E402
from ws_server import WsServer  # noqa: E402


class WsServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = eng.Engine(base=self.tmp.name, tts=None, player=None)
        self.engine.settings.update(ws_host="127.0.0.1", ws_port=0)
        self.ws = WsServer(self.engine)
        self.ws.start()
        self.addCleanup(self.ws.stop)
        self.assertTrue(self.ws.ready.wait(5))
        self.assertIsNone(self.ws.error)
        self.url = f"http://127.0.0.1:{self.ws.port}/"

    def queued(self):
        out = []
        for n in sorted(os.listdir(self.engine.queue_dir)):
            with open(os.path.join(self.engine.queue_dir, n), encoding="utf-8") as f:
                out.append(json.load(f))
        return out

    def talk(self, messages, **connect):
        async def go():
            async with aiohttp.ClientSession() as s:
                async with s.ws_connect(self.url, **connect) as ws:
                    replies = []
                    for m in messages:
                        await ws.send_str(m)
                        replies.append(await ws.receive_json(timeout=5))
                    return replies

        return asyncio.run(go())

    def test_token_is_generated_and_persisted(self):
        self.assertGreaterEqual(len(self.ws.token), 32)
        again = eng.Engine(base=self.tmp.name, tts=None, player=None)
        self.assertEqual(again.settings["ws_token"], self.ws.token)

    def test_header_token_message_lands_in_queue(self):
        replies = self.talk(
            [json.dumps({"text": "[明るく]やっほー", "category": "chat", "ts": "t1"})],
            headers={"Authorization": f"Bearer {self.ws.token}"},
        )
        self.assertTrue(replies[0]["ok"])
        self.assertEqual(
            self.queued(),
            [{"text": "[明るく]やっほー", "category": "chat", "ts": "t1", "source": "ws", "source_ip": "127.0.0.1"}],
        )
        self.assertEqual(os.listdir(self.engine.queue_dir), [replies[0]["id"]])

    def test_query_token_works(self):
        replies = self.talk(['{"text": "クエリで認証"}'], params={"token": self.ws.token})
        self.assertTrue(replies[0]["ok"])
        self.assertEqual(self.queued()[0]["category"], "other")

    def test_wrong_or_missing_token_is_rejected(self):
        for connect in ({}, {"params": {"token": "wrong"}},
                        {"headers": {"Authorization": "Bearer wrong"}}):
            with self.assertRaises(aiohttp.WSServerHandshakeError) as cm:
                self.talk([], **connect)
            self.assertEqual(cm.exception.status, 401)
        self.assertEqual(self.queued(), [])

    def test_bad_messages_get_error_and_connection_survives(self):
        replies = self.talk(
            ["not json", '{"text": ""}', '{"text": "これは通る"}'],
            params={"token": self.ws.token},
        )
        self.assertEqual([r["ok"] for r in replies], [False, False, True])
        self.assertEqual(len(self.queued()), 1)

    def post(self, body, **kw):
        async def go():
            async with aiohttp.ClientSession() as s:
                async with s.post(self.url + "speak", data=body, **kw) as r:
                    is_json = r.content_type == "application/json"
                    return r.status, (await r.json() if is_json else None)

        return asyncio.run(go())

    def test_http_post_lands_in_queue_with_source_http(self):
        status, reply = self.post(
            json.dumps({"text": "HTTP で送る", "category": "chat", "model": "s3-pro"}).encode(),
            headers={"Authorization": f"Bearer {self.ws.token}"},
        )
        self.assertEqual((status, reply["ok"]), (200, True))
        q = self.queued()[0]
        self.assertEqual((q["text"], q["category"], q["model"]), ("HTTP で送る", "chat", "s3-pro"))
        self.assertEqual((q["source"], q["source_ip"]), ("http", "127.0.0.1"))

    def test_http_post_rejects_bad_token_and_bad_body(self):
        self.assertEqual(self.post(b'{"text": "a"}')[0], 401)
        self.assertEqual(self.post(b'{"text": "a"}', params={"token": "wrong"})[0], 401)
        ok = {"params": {"token": self.ws.token}}
        self.assertEqual(self.post(b"not json", **ok)[0], 400)
        self.assertEqual(self.post(b'{"text": ""}', **ok)[0], 400)
        self.assertEqual(self.post(b'{"text": "' + b"x" * 70000 + b'"}', **ok)[0], 413)
        self.assertEqual(self.queued(), [])

    def test_connection_count_is_reported(self):
        self.talk(['{"text": "a"}'], params={"token": self.ws.token})
        self.ws.stop()
        counts = []
        while not self.engine.events.empty():
            ev = self.engine.events.get()
            if ev[0] == "ws":  # ("ws", ポート, 接続数, エラー)
                self.assertEqual(ev[1], self.ws.port)
                self.assertIsNone(ev[3])
                counts.append(ev[2])
        self.assertIn(1, counts)
        self.assertEqual(counts[-1], 0)

    def test_token_never_appears_in_log(self):
        self.talk(['{"text": "a"}'], params={"token": self.ws.token})
        with open(os.path.join(self.tmp.name, "logs", "app.log"), encoding="utf-8") as f:
            self.assertNotIn(self.ws.token, f.read())


if __name__ == "__main__":
    unittest.main()
