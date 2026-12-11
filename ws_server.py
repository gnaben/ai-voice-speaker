"""WebSocket / HTTP の受け口。ほかの機械やプロセスから {text, category, ts} を受け取り、
queue\\ に置いてフォルダ監視と同じ処理に流す。

接続先: ws://<host>:8765/  （/ws でも同じ）
認証:   ヘッダ `Authorization: Bearer <token>` か、クエリ `?token=<token>`
HTTP:   POST http://<host>:8765/speak に同じ JSON を送っても受け取る（認証は同じ）
応答:   1メッセージごとに {"ok": true, "id": "<ファイル名>"} か {"ok": false, "error": "..."}

依存は aiohttp だけ（pip install -r requirements.txt）。
"""
import asyncio
import hmac
import json
import threading

from aiohttp import WSMsgType, web

from engine import log

MAX_MSG = 64 * 1024


class WsServer:
    def __init__(self, engine):
        self.engine = engine
        self.token = engine.ensure_ws_token()
        self.host = engine.settings["ws_host"]
        self.port = engine.settings["ws_port"]
        self.clients = 0
        self.ready = threading.Event()  # 待ち受け開始（または失敗）で立つ
        self.error = None
        self._loop = None
        self._stop = None
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        if self._loop and self._stop and not self._loop.is_closed():
            try:
                self._loop.call_soon_threadsafe(self._stop.set)
            except RuntimeError:  # ちょうど閉じたところ
                pass
        if self._thread:
            self._thread.join(timeout=3)

    def _notify(self):
        if self.error:
            text = f"WS: 起動失敗（{self.error}）"
        else:
            text = f"WS: 待受中 :{self.port}　接続 {self.clients}"
        self.engine.events.put(("ws", text))

    def _run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._serve())
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            log(self.engine.base, f"ws server failed: {self.error}")
            self._notify()
        finally:
            self.ready.set()
            self._loop.close()

    async def _serve(self):
        self._stop = asyncio.Event()
        app = web.Application(client_max_size=MAX_MSG)
        app.router.add_get("/", self._handle)
        app.router.add_get("/ws", self._handle)
        app.router.add_post("/speak", self._handle_post)
        # access_log は切る（クエリのトークンをログに残さないため）
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            site = web.TCPSite(runner, self.host, self.port)
            await site.start()
            self.port = runner.addresses[0][1]
            log(self.engine.base, f"ws listening on {self.host}:{self.port}")
            self._notify()
            self.ready.set()
            await self._stop.wait()
        finally:
            await runner.cleanup()

    def _authorized(self, request):
        given = request.query.get("token", "")
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            given = auth[7:].strip()
        return hmac.compare_digest(given.encode(), self.token.encode())

    async def _handle_post(self, request):
        """HTTP で1件受け取る。WebSocket を話せない送り手（curl など）のための入り口。"""
        peer = request.remote
        if not self._authorized(request):
            log(self.engine.base, f"http rejected (bad token) from {peer}")
            return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
        try:
            name = self.engine.enqueue(json.loads(await request.text()), peer, source="http")
        except (ValueError, OSError) as e:
            log(self.engine.base, f"http bad message from {peer}: {type(e).__name__}")
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        return web.json_response({"ok": True, "id": name})

    async def _handle(self, request):
        peer = request.remote
        if not self._authorized(request):
            log(self.engine.base, f"ws rejected (bad token) from {peer}")
            return web.Response(status=401, text="unauthorized")
        ws = web.WebSocketResponse(heartbeat=30, max_msg_size=MAX_MSG)
        await ws.prepare(request)
        self.clients += 1
        log(self.engine.base, f"ws connected from {peer}")
        self._notify()
        try:
            async for m in ws:
                if m.type != WSMsgType.TEXT:
                    continue
                try:
                    name = self.engine.enqueue(json.loads(m.data), peer)
                    await ws.send_json({"ok": True, "id": name})
                except (ValueError, OSError) as e:
                    log(self.engine.base, f"ws bad message from {peer}: {type(e).__name__}")
                    await ws.send_json({"ok": False, "error": str(e)})
        finally:
            self.clients -= 1
            log(self.engine.base, f"ws disconnected from {peer}")
            self._notify()
        return ws
