# AGENTS.md: start here if you are an AI agent

日本語の手順は [docs/AGENT_GUIDE.ja.md](docs/AGENT_GUIDE.ja.md) にあります。

This file is the entry point for AI agents (Claude Code, Codex, Antigravity, Cursor, Gemini CLI, Muse, or your own script) that were given this repository's address and asked to set up or use **yomiage-tagvoice**. Nothing here depends on a particular agent.

## What this is

yomiage-tagvoice is a desktop app for Windows and macOS. It receives short text messages, turns each one into speech with Fish Audio, and plays it on that machine's speakers. Its purpose is to let a person hear what their AI agent is telling them. Each message carries a tag (`report`, `chat`, `question`, `alert`, ...) and the person chooses in the app which tags are spoken.

Two machines are involved. They can be the same machine.

- **The speaker machine** runs the app and has the speakers.
- **The sender** is wherever you, the agent, run commands or make HTTP requests.

## What you are probably being asked to do

| Request | Read |
|---|---|
| "Set this app up on my PC / Mac" | [README.md](README.md): Requirements, Setup, macOS |
| "Make my agent speak through this" (the usual one) | [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md), then the message format below |
| "Send a message from a script" | The message format below is all you need |
| "Change or fix the app" | [README.md](README.md): Files, Tests. Run `python -m unittest discover tests` before and after |

## Rules for agents

- **Ask the person for the address and the token.** You cannot discover them. The token is shown by the **Copy token** button in the app window and is stored in `settings.json` on the speaker machine.
- **Never print, log, commit or repeat the token or the Fish Audio API key.** Store the token in a file only the user can read (`~/.config/yomiage-tagvoice/config.json`, mode 600) or in an environment variable. `settings.json` and `fish.env` are in `.gitignore`; keep them out of commits.
- **Do not open the app to the network on your own.** By default it listens on `127.0.0.1` only. Changing `ws_host` to another address is the person's decision; read [Security](README.md#security) and ask first.
- **Speech costs money and makes noise.** Every message is billed by Fish Audio and is played aloud in the person's room. Send one short test message, not a loop.
- **A failed send must never block your real work.** Use a short timeout and ignore the result once setup is verified.
- **Message text goes to a third party** (Fish Audio). Do not send secrets, credentials or anything the person would not want read aloud.

## Message format (for sending directly)

Send one HTTP request per message. No client library is needed.

```
POST http://<host>:8765/speak
Authorization: Bearer <token>
Content-Type: application/json; charset=utf-8

{"text": "Deployment finished.", "category": "report"}
```

### Request body

A JSON object encoded as UTF-8. Unknown fields are ignored.

| Field | Type | Required | Meaning | When omitted or invalid |
|---|---|---|---|---|
| `text` | string | yes | What to say. Must contain at least one non-space character | The request is rejected with 400 |
| `category` | string | no | Tag key: lower-case letters, digits, `-` and `_`, 1 to 32 characters, starting with a letter or digit. Default tags: `report`, `chat`, `question`, `alert`, `other` | `other`. A key that is not registered in the app is also filed under `other` |
| `model` | string | no | Fish Audio model for this message only, up to 100 characters, e.g. `drama-3`, `s3-pro`, `s3-pro-free` | The model set in the app |
| `voice` | string | no | Fish Audio voice `reference_id` for this message only, up to 100 characters | The voice set in the app |
| `ts` | string | no | The sender's own timestamp. Stored, not interpreted | The time of receipt |

The whole request body may be at most 64 KB. Keep `text` to a few sentences: it is read aloud.

### Authentication

Send the shared token either as the header `Authorization: Bearer <token>` (preferred) or as the query parameter `?token=<token>`. The header wins if both are present.

### Responses

| Status | Body | Meaning |
|---|---|---|
| 200 | `{"ok": true, "id": "20260115-091000-1a2b3c4d.json"}` | Accepted and queued. `id` names the queued message |
| 400 | `{"ok": false, "error": "text is required"}` | The body is not valid JSON, is not an object, or has no usable `text` |
| 401 | `{"ok": false, "error": "unauthorized"}` | Missing or wrong token |
| 413 | (not JSON) | The body is larger than 64 KB |

**200 means queued, not spoken.** The message is spoken later, in arrival order. It is *not* spoken if speech is switched off in the app, if its tag is unticked in the filter, if it waits more than 15 minutes, or if Fish Audio rejects it. None of these is reported to the sender; the person sees the outcome in the app's history.

### What happens to the text

- Bracket tags such as `[cheerfully]` and angle-bracket tags such as `<whisper>...</whisper>` are acting directions for Fish Audio and are passed through untouched. Whether they have an effect depends on the model (`drama-3` follows them).
- Before speaking, the app removes URLs, emoji, `*`, backticks, and `#` or `>` at the start of a line. The history keeps the original text.

### Examples

curl:

```bash
curl -s --max-time 5 "http://$HOST:8765/speak" \
  -H "Authorization: Bearer $YOMIAGE_TAGVOICE_TOKEN" \
  -H "Content-Type: application/json; charset=utf-8" \
  --data-binary '{"text": "Shall I go ahead with the deploy?", "category": "question"}'
```

Python, standard library only:

```python
import json, os, urllib.request

def speak(text, category="other", model=None):
    body = {"text": text, "category": category}
    if model:
        body["model"] = model
    req = urllib.request.Request(
        os.environ["YOMIAGE_TAGVOICE_URL"].rstrip("/") + "/speak",
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + os.environ["YOMIAGE_TAGVOICE_TOKEN"],
                 "Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.load(r).get("ok", False)
    except OSError:
        return False   # never let speech break the real work
```

JavaScript (Node 18 or later, or a browser):

```js
await fetch(`${process.env.YOMIAGE_TAGVOICE_URL}/speak`, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.YOMIAGE_TAGVOICE_TOKEN}`,
    "Content-Type": "application/json; charset=utf-8",
  },
  body: JSON.stringify({ text: "Tests are green.", category: "report" }),
  signal: AbortSignal.timeout(5000),
}).catch(() => {});
```

The bundled command [`client/speak.py`](client/speak.py) does the same thing and reads the address and token from a config file, so the token never appears on a command line. See [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md).

### Other ways in

The same JSON object can also be sent as a text frame over WebSocket (`ws://<host>:8765/`, same token; each frame is answered with `{"ok": true, "id": ...}` or `{"ok": false, "error": ...}`), or dropped as a file into the app's `queue` folder. HTTP is the simplest and is what agents should use. Details: [README.md](README.md#sending-text).

## Instructions to give an agent

To make an agent speak its replies, paste the block from [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md#3-tell-the-agent-to-use-it) into whatever instruction file that agent reads: `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, a Cursor rules file, a system prompt, and so on. The block is the same for all of them.
