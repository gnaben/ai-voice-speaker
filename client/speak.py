#!/usr/bin/env python3
"""Send one line of text to yomiage-tagvoice so it is spoken on the PC that runs the app.

Standard library only (Python 3.8+), so it can be dropped onto any machine.

Usage:
    speak.py "Build finished."
    speak.py -c question "Shall I go ahead and deploy?"
    speak.py -c chat -m drama-3 "[cheerfully] All tests passed!"
    echo "text from a pipe" | speak.py -c report

Where to send and the shared token come from, in this order:
    1. --url / --token options
    2. environment variables YOMIAGE_TAGVOICE_URL / YOMIAGE_TAGVOICE_TOKEN
    3. ~/.config/yomiage-tagvoice/config.json   {"url": "http://host:8765", "token": "..."}

Shared folder: when this machine cannot reach the app over the network, the text can be
written as a JSON file into a folder that a sync service (Google Drive and the like) copies
to the PC, where the app watches it. Give the folder with --folder, the environment variable
YOMIAGE_TAGVOICE_FOLDER, or "folder" in config.json. A folder, when set, is used instead of
HTTP (unless --url is given on the command line), and no address or token is needed.

Commands: instead of text, --command asks the app to do something. Only these exist:
    speak.py --command set_enabled --value false      speech off (true: on)
    speak.py --command set_tag --tag chat --value false   one tag off (true: on)
    speak.py --command set_volume --value 40          volume, 0 to 100
    speak.py --command stop                           stop what is playing now
    speak.py --command clear_queue                    drop everything that is waiting
    speak.py --command get_status                     print the app's current state as JSON
Over HTTP the app answers at once with what it did. Through a shared folder (--folder) the
command only runs when "Allow commands from the shared folder" is ticked in the app, and
there is no answer. get_status changes nothing and needs an answer, so it works over HTTP only.

Exit status: 0 when the app accepted the text, 1 otherwise. With --quiet nothing is
printed and the exit status is always 0, so a failed send never disturbs the caller.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

COMMANDS = ("set_enabled", "set_tag", "set_volume", "stop", "clear_queue", "get_status")
TRUE_WORDS, FALSE_WORDS = ("true", "on", "yes", "1"), ("false", "off", "no", "0")

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".config", "yomiage-tagvoice", "config.json")


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, ValueError):
        return {}


def send(url, token, message, timeout=5.0):
    """POST one message to <url>/speak. Returns the app's reply as a dict."""
    req = urllib.request.Request(
        url.rstrip("/") + "/speak",
        data=json.dumps(message).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except ValueError:
            return {"ok": False, "error": "HTTP %d" % e.code}


def drop(folder, message):
    """Write one message as its own JSON file in the shared folder. Returns the file name.

    The file gets a unique "id" (the app uses it to speak each message only once) and is
    written under a .part name first, so the app never reads a half-written file.
    """
    message = dict(message)
    message.setdefault("id", str(uuid.uuid4()))
    name = "%s-%s.json" % (time.strftime("%Y%m%d-%H%M%S", time.gmtime()), message["id"][:8])
    part = os.path.join(folder, name + ".part")
    with open(part, "w", encoding="utf-8") as f:
        json.dump(message, f, ensure_ascii=False)
    os.replace(part, os.path.join(folder, name))
    return name


def build_command(name, value=None, tag=None):
    """Build the JSON for one command from command-line words. Raises ValueError when they do not fit."""
    message = {"type": "command", "id": str(uuid.uuid4()), "command": name}
    if name in ("set_enabled", "set_tag"):
        word = (value or "").strip().lower()
        if word not in TRUE_WORDS + FALSE_WORDS:
            raise ValueError("--command %s needs --value true or --value false" % name)
        message["value"] = word in TRUE_WORDS
    if name == "set_tag":
        if not tag:
            raise ValueError("--command set_tag needs --tag <tag key>")
        message["tag"] = tag
    if name == "set_volume":
        try:
            message["value"] = int(round(float(value)))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("--command set_volume needs --value <0 to 100>") from None
    return message


def main(argv=None):
    p = argparse.ArgumentParser(description="Send text to yomiage-tagvoice.")
    p.add_argument("text", nargs="*", help="text to speak (read from stdin when omitted)")
    p.add_argument("-c", "--category", default="other", help="tag key, e.g. report / chat / question / alert")
    p.add_argument("-m", "--model", help="TTS model for this message only")
    p.add_argument("-v", "--voice", help="voice reference_id for this message only")
    p.add_argument("--url", help="app address, e.g. http://192.0.2.10:8765")
    p.add_argument("--token", help="shared token (prefer the environment variable or the config file)")
    p.add_argument("--folder", help="shared folder watched by the app; write a JSON file there instead of using HTTP")
    p.add_argument("--command", choices=COMMANDS, help="send a command instead of text")
    p.add_argument("--value", help="value for --command: true/false, or 0 to 100 for set_volume")
    p.add_argument("--tag", help="tag key for --command set_tag")
    p.add_argument("--timeout", type=float, default=5.0)
    p.add_argument("-q", "--quiet", action="store_true", help="print nothing and always exit 0")
    a = p.parse_args(argv)

    def fail(msg):
        if a.quiet:
            return 0
        print("speak: " + msg, file=sys.stderr)
        return 1

    cfg = load_config()
    url = a.url or os.environ.get("YOMIAGE_TAGVOICE_URL") or cfg.get("url")
    token = a.token or os.environ.get("YOMIAGE_TAGVOICE_TOKEN") or cfg.get("token")
    folder = a.folder or os.environ.get("YOMIAGE_TAGVOICE_FOLDER") or cfg.get("folder")
    if a.url and not a.folder:
        folder = None  # an address given on the command line wins over a configured folder
    if not folder and (not url or not token):
        return fail("set YOMIAGE_TAGVOICE_URL and YOMIAGE_TAGVOICE_TOKEN, or create " + CONFIG_PATH)
    if a.command:
        if a.text:
            return fail("give either text or --command, not both")
        try:
            message = build_command(a.command, a.value, a.tag)
        except ValueError as e:
            return fail(str(e))
    else:
        if a.text:
            text = " ".join(a.text)
        else:
            text = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        if not text.strip():
            return fail("nothing to say")
        message = {"text": text, "category": a.category, "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        if a.model:
            message["model"] = a.model
        if a.voice:
            message["voice"] = a.voice
    if folder and a.command == "get_status":
        return fail("get_status needs an answer, and a shared folder cannot give one: use --url (HTTP)")
    if folder:
        try:
            name = drop(folder, message)
        except OSError as e:
            return fail("could not write to the shared folder: %s" % e)
        if not a.quiet:
            print("written", name)
        return 0
    try:
        reply = send(url, token, message, a.timeout)
    except (OSError, ValueError) as e:  # connection refused, timeout, bad reply
        return fail("could not reach the app: %s" % e)
    if not reply.get("ok"):
        return fail("the app refused the message: %s" % reply.get("error", "unknown error"))
    if not a.quiet:
        if a.command == "get_status":  # the state as one line of JSON, for a program to read
            print(json.dumps({k: v for k, v in reply.items() if k not in ("ok", "command")},
                             ensure_ascii=False, sort_keys=True))
        elif a.command:  # e.g. "done set_volume value=40"
            extra = ["%s=%s" % (k, json.dumps(v)) for k, v in sorted(reply.items()) if k not in ("ok", "command")]
            print(" ".join(["done", a.command] + extra))
        else:
            print("queued", reply.get("id", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
