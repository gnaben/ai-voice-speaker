"""アプリを操作するコマンドの JSON を検査する。

発話のメッセージと同じ入り口（WebSocket / HTTP / 共有フォルダ）に、"type": "command" を付けて送る。

    {"type": "command", "id": "<uuid>", "command": "set_enabled", "value": false}
    {"type": "command", "id": "<uuid>", "command": "set_tag", "tag": "lab", "value": false}
    {"type": "command", "id": "<uuid>", "command": "set_volume", "value": 40}
    {"type": "command", "id": "<uuid>", "command": "stop"}
    {"type": "command", "id": "<uuid>", "command": "clear_queue"}
    {"type": "command", "command": "get_status"}

get_status だけは読み取り専用で、何も変えない。今の状態（発話 ON/OFF・タグ・音量など）を返事で返す。
返事を返せる入り口（WebSocket / HTTP）でだけ実行する。

できるのは下の COMMANDS だけ（許可リスト）。声・モデル・言語・トークン・見張るフォルダなどの設定は、
遠くからは変えられない。ここに足さない限り、変えられるようにはならない。

このファイルは検査だけ。実行は Engine.run_command（engine.py）。
"""
import math

# 受け付けるコマンド。これ以外は実行しない
COMMANDS = ("set_enabled", "set_tag", "set_volume", "stop", "clear_queue", "get_status")
# 何も変えず、返事で答えるだけのコマンド。返事を返せない入り口（共有フォルダ）では実行しない
READ_ONLY = ("get_status",)
# メッセージの "type"。無ければ発話
TYPE_SPEAK, TYPE_COMMAND = "speak", "command"


def message_type(msg):
    """メッセージの種類（"speak" か "command"）。"type" が無ければ発話。知らない値は ValueError。"""
    if not isinstance(msg, dict):
        raise ValueError("not a JSON object")
    kind = msg.get("type")
    if kind is None or kind == TYPE_SPEAK:
        return TYPE_SPEAK
    if kind == TYPE_COMMAND:
        return TYPE_COMMAND
    raise ValueError("unknown type: %.40r" % (kind,))


def is_command(msg):
    return isinstance(msg, dict) and msg.get("type") == TYPE_COMMAND


def check_command(msg):
    """コマンドを検査して、実行に要るものだけの dict にして返す。だめなら ValueError。

    返す形: {"command": 名前} に、コマンドによって "value" と "tag" が付く。
    """
    if not is_command(msg):
        raise ValueError("not a command")
    name = msg.get("command")
    if not isinstance(name, str) or name not in COMMANDS:
        raise ValueError("unknown command: %.40r" % (name,))
    out = {"command": name}
    value = msg.get("value")
    if name in ("set_enabled", "set_tag"):
        if not isinstance(value, bool):  # "false" や 0 は受け付けない。取り違えると逆に動くので
            raise ValueError("value must be true or false")
        out["value"] = value
    if name == "set_tag":
        tag = msg.get("tag")
        if not isinstance(tag, str) or not tag.strip() or len(tag) > 64:
            raise ValueError("tag must be a string")
        out["tag"] = tag.strip()
    if name == "set_volume":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("value must be a number from 0 to 100")
        out["value"] = max(0, min(100, int(round(value))))  # 範囲の外は端に寄せる
    return out


def describe(cmd):
    """検査済みのコマンドを、履歴とログに出す1行にする。例: "set_tag lab = off" """
    name = cmd["command"]
    if name == "set_enabled":
        return "set_enabled = %s" % ("on" if cmd["value"] else "off")
    if name == "set_tag":
        return "set_tag %s = %s" % (cmd["tag"], "on" if cmd["value"] else "off")
    if name == "set_volume":
        return "set_volume = %d" % cmd["value"]
    return name
