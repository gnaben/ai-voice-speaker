#!/usr/bin/env python3
"""stdin の JSON を queue\\ に原子的に置く（ほかの機械から SSH 経由で呼ぶ受け取り口）。

使い方:
  echo {"text": "...", "category": "report"} | python recv_text.py

JSON は {"text": "...", "category": "<タグのキー>", "ts": "...",
         "model": "...", "voice": "..."}。
category と ts は省略可。model と voice も省略可で、書くとその1件だけアプリの設定より優先される。.part で書いてからリネームするので、アプリが書きかけを読むことはない。
"""
import json
import os
import sys
import time
import uuid

BASE = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(BASE, "queue")


def ssh_client_ip():
    """SSH 経由で呼ばれたときの接続元 IP。sshd が入れる環境変数から読む。無ければ None。"""
    for var in ("SSH_CONNECTION", "SSH_CLIENT"):  # どちらも "接続元IP 接続元ポート ..." の形
        parts = os.environ.get(var, "").split()
        if parts:
            return parts[0]
    return None


def main() -> int:
    raw = sys.stdin.buffer.read().decode("utf-8-sig")
    try:
        msg = json.loads(raw)
        text = msg["text"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text is empty")
    except (ValueError, KeyError, TypeError) as e:
        print(f"error: invalid JSON ({type(e).__name__}: {e})", file=sys.stderr)
        return 1
    out = {
        "text": text,
        # タグはアプリ側で設定に照らして決める。ここでは文字列かどうかだけ見る
        "category": msg["category"] if isinstance(msg.get("category"), str) else "other",
        "ts": msg.get("ts") or time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source": "folder",  # 履歴の「経路」列に出る（WebSocket 経由はアプリが "ws" を付ける）
        "source_ip": ssh_client_ip(),  # 履歴の「送信元IP」列。SSH 経由でなければ null（不明）
    }
    for key in ("model", "voice"):  # 任意。中身のある文字列のときだけ渡す
        if isinstance(msg.get(key), str) and msg[key].strip():
            out[key] = msg[key].strip()
    os.makedirs(QUEUE, exist_ok=True)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.json"
    part = os.path.join(QUEUE, name + ".part")
    with open(part, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    os.replace(part, os.path.join(QUEUE, name))
    print("queued", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
