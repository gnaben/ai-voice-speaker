"""WebSocket / HTTP の受け口。ほかの機械やプロセスから {text, category, ts} を受け取り、
queue\\ に置いてフォルダ監視と同じ処理に流す。

接続先: ws://<host>:8765/  （/ws でも同じ）
認証:   ヘッダ `Authorization: Bearer <token>` か、クエリ `?token=<token>`
HTTP:   POST http://<host>:8765/speak に同じ JSON を送っても受け取る（認証は同じ）
応答:   1メッセージごとに {"ok": true, "id": "<ファイル名>"} か {"ok": false, "error": "..."}
コマンド: {"type": "command", "command": "set_volume", "value": 40} のような JSON（commands.py）は、
        キューに置かずにその場で実行し、結果を {"ok": true, "command": "...", ...} で返す。
        トークンで認証済みの入り口なので、いつでも受け付ける。
        {"type": "command", "command": "get_status"} は何も変えず、今の状態を返す。

依存は aiohttp だけ（pip install -r requirements.txt）。
"""
import asyncio
import hmac
import json
import threading

from aiohttp import WSMsgType, web

from commands import check_command, is_command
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
        """画面に、待ち受けポート・接続数・（失敗していれば）理由を知らせる。"""
        self.engine.events.put(("ws", self.port, self.clients, self.error))

    def _accept(self, msg, peer, source):
        """1メッセージを受け取る。発話はキューに置き、コマンドはその場で実行する。応答の dict を返す。

        形がだめなら ValueError。
        """
        if is_command(msg):
            try:
                cmd = check_command(msg)
            except ValueError as e:
                log(self.engine.base, f"command rejected via {source} from {peer}: {e}")
                raise
            return self.engine.run_command(cmd, source, peer)
        return {"ok": True, "id": self.engine.enqueue(msg, peer, source=source)}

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
            reply = self._accept(json.loads(await request.text()), peer, "http")
        except (ValueError, OSError) as e:
            log(self.engine.base, f"http bad message from {peer}: {type(e).__name__}")
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        # 実行しなかったコマンド（無いタグなど）は ok: false。HTTP の状態でも分かるようにする
        return web.json_response(reply, status=200 if reply["ok"] else 400)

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
                    await ws.send_json(self._accept(json.loads(m.data), peer, "ws"))
                except (ValueError, OSError) as e:
                    log(self.engine.base, f"ws bad message from {peer}: {type(e).__name__}")
                    await ws.send_json({"ok": False, "error": str(e)})
        finally:
            self.clients -= 1
            log(self.engine.base, f"ws disconnected from {peer}")
            self._notify()
        return ws
