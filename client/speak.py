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

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".config", "yomiage-tagvoice", "config.json")
# The app used to be called ai-voice-speaker. Settings under the old names are still read.
OLD_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".config", "ai-voice-speaker", "config.json")
OLD_ENV_PREFIX = "AI_VOICE_SPEAKER_"


def env(name):
    """YOMIAGE_TAGVOICE_<name>, or the variable under the old name."""
    return os.environ.get("YOMIAGE_TAGVOICE_" + name) or os.environ.get(OLD_ENV_PREFIX + name)


def load_config():
    for path in (CONFIG_PATH, OLD_CONFIG_PATH):
        try:
            with open(path, encoding="utf-8") as f:
                cfg = json.load(f)
            if isinstance(cfg, dict):
                return cfg
        except (OSError, ValueError):
            pass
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


def main(argv=None):
    p = argparse.ArgumentParser(description="Send text to yomiage-tagvoice.")
    p.add_argument("text", nargs="*", help="text to speak (read from stdin when omitted)")
    p.add_argument("-c", "--category", default="other", help="tag key, e.g. report / chat / question / alert")
    p.add_argument("-m", "--model", help="TTS model for this message only")
    p.add_argument("-v", "--voice", help="voice reference_id for this message only")
    p.add_argument("--url", help="app address, e.g. http://192.0.2.10:8765")
    p.add_argument("--token", help="shared token (prefer the environment variable or the config file)")
    p.add_argument("--timeout", type=float, default=5.0)
    p.add_argument("-q", "--quiet", action="store_true", help="print nothing and always exit 0")
    a = p.parse_args(argv)

    def fail(msg):
        if a.quiet:
            return 0
        print("speak: " + msg, file=sys.stderr)
        return 1

    cfg = load_config()
    url = a.url or env("URL") or cfg.get("url")
    token = a.token or env("TOKEN") or cfg.get("token")
    if not url or not token:
        return fail("set YOMIAGE_TAGVOICE_URL and YOMIAGE_TAGVOICE_TOKEN, or create " + CONFIG_PATH)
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
    try:
        reply = send(url, token, message, a.timeout)
    except (OSError, ValueError) as e:  # connection refused, timeout, bad reply
        return fail("could not reach the app: %s" % e)
    if not reply.get("ok"):
        return fail("the app refused the message: %s" % reply.get("error", "unknown error"))
    if not a.quiet:
        print("queued", reply.get("id", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
