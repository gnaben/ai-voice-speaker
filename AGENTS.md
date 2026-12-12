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
| "My agent cannot reach my PC; use a shared folder / Google Drive" | [Shared folder](#shared-folder-when-you-cannot-reach-the-app-over-the-network) below |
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

The same JSON object can also be sent as a text frame over WebSocket (`ws://<host>:8765/`, same token; each frame is answered with `{"ok": true, "id": ...}` or `{"ok": false, "error": ...}`), or dropped as a file into the app's `queue` folder on the speaker machine. HTTP is the simplest and is what agents should use. Details: [README.md](README.md#sending-text).

If you cannot reach the speaker machine over the network at all, use the shared folder described next.

## Shared folder (when you cannot reach the app over the network)

Use this only when HTTP is impossible, for example when your environment has no route to the speaker machine. You write each message as a JSON file into a folder that a sync service (Google Drive, Dropbox, OneDrive, ...) copies to the speaker machine, and the app picks it up from the local copy. Expect a delay: the sync time, plus up to the app's check interval (3 seconds by default).

Setting it up:

1. **Ask the person which folder to use**, and ask them to turn the route on: in the app window, **Shared folder** section, **Choose folder…**, then tick **Watch**. It is off by default. If you are working on the speaker machine itself and the person asked you to do it, you may instead set `shared_enabled` to `true` and `shared_dir` to the folder's local path in `settings.json`; the running app re-reads the file within a second. Do not choose or create a shared folder on your own.
2. Find out how you can write to that folder from where you run: a path on your machine if the folder is synced or mounted there, or your Drive tool / the Drive API if you only have API access.
3. Send one short test message and ask the person whether they heard it. You get no reply on this route.

Writing a message:

- **One message = one file.** Never append to a file that already exists, and never keep one shared "queue" file.
- **File name**: `YYYYMMDD-HHMMSS-<first 8 characters of the id>.json` in UTC, for example `20260115-001000-3f2b8c1e.json`. The name must end in `.json`. The app ignores names ending in `.part` or `.tmp`, names starting with `.` or `~`, and subfolders.
- **Write atomically when you can**: write to `<name>.json.part` and rename it to `<name>.json`. Through an API that uploads a whole file in one call, create the file directly under its final name.
- **Content**: one JSON object, UTF-8, plain file (through the Drive API: media type `application/json`, not converted to a Google Doc).

```json
{"id": "3f2b8c1e-6d0a-4a57-9a52-0c1d2e3f4a5b", "text": "Deployment finished.", "category": "report", "ts": "2026-01-15T09:10:00+0900"}
```

| Field | Type | Required | Meaning | When omitted or invalid |
|---|---|---|---|---|
| `id` | string | recommended | Unique per message: 1 to 64 letters, digits, `.`, `_`, `-`. Generate a UUID. The app speaks each id once | The file name is used to tell messages apart |
| `text` | string | yes | What to say, at most 2,000 characters | The file is rejected |
| `category`, `model`, `voice`, `ts` | string | no | Same meaning as in the HTTP request above | Same as above. A value of the wrong type makes the app reject the file |

Limits and behavior:

- A file larger than 64 KB, or one that fails the checks in the table, is never spoken. The reason is in `logs/app.log` on the speaker machine.
- A file older than 15 minutes (by its modification time) is never spoken. Do not backfill old messages.
- To send the same sentence again, write a new file with a new `id`. A file with an id the app has already handled is skipped, even under another name.
- Do not edit a file after writing it, and do not wait for it to disappear as a sign of success. The app leaves files alone when it reads them and deletes message files about an hour later (the person can switch that off). You may delete your own files once they are more than 15 minutes old.
- Everything in **Rules for agents** still applies: every file is billed and played aloud, and the text goes to a third party. The folder has no token, so **anyone who can write to it can make the person's PC speak**. Do not share the folder further or widen its permissions.

With a folder synced or mounted on your machine, the bundled command writes the file for you:

```bash
python3 speak.py --folder "/path/to/the/shared/folder" -c report "Deployment finished."
```

Python, standard library only:

```python
import json, os, time, uuid

def speak_via_folder(folder, text, category="other"):
    msg = {"id": str(uuid.uuid4()), "text": text, "category": category,
           "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    name = time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + "-" + msg["id"][:8] + ".json"
    try:
        with open(os.path.join(folder, name + ".part"), "w", encoding="utf-8") as f:
            json.dump(msg, f, ensure_ascii=False)
        os.replace(os.path.join(folder, name + ".part"), os.path.join(folder, name))
        return True
    except OSError:
        return False   # never let speech break the real work
```

## Commands (speech on/off, tags, volume, stop, clear queue)

The app also accepts a few commands, sent the same way as text (`POST /speak`, a WebSocket frame, or a file in the shared folder) with `"type": "command"`. A message without `type` is text to speak, as before.

| JSON | Effect |
|---|---|
| `{"type": "command", "command": "set_enabled", "value": false}` | Speech off (`true`: on) |
| `{"type": "command", "command": "set_tag", "tag": "chat", "value": false}` | One tag off in the filter (`true`: on) |
| `{"type": "command", "command": "set_volume", "value": 40}` | Volume, 0 to 100 (clamped) |
| `{"type": "command", "command": "stop"}` | Stop what is playing now |
| `{"type": "command", "command": "clear_queue"}` | Discard everything that is waiting |
| `{"type": "command", "command": "get_status"}` | Read-only: changes nothing, replies with the current state |

- **Only send a command when the person asked for that change.** These switch the person's own controls: do not mute, unmute or change the volume on your own initiative.
- Nothing else exists. You cannot change the voice, the model, the language, the token or any folder this way, and an unknown command is refused.
- **`get_status` is the safe way to look before you act.** It changes nothing. The reply has `enabled` (speech on/off), `tags` (`{tag key: on/off}`; these are the valid values for `category` and `set_tag`), `tag_labels` (`{tag key: name shown in the window}`), `volume`, `state` (`"idle"` / `"generating"` / `"playing"`), `queue` (messages waiting), `shared_folder` (`{"enabled": ..., "commands": ...}`) and `version`. It never contains the token, the voice ID, the API key or a folder path. It works over HTTP and WebSocket only; through the shared folder it is refused, because no reply can be sent there. Use it to find out why a message was not spoken (`enabled` is false, or the tag is off, or `volume` is 0) instead of changing settings to find out.
- `value` for `set_enabled` and `set_tag` must be a JSON boolean, not a string or a number.
- Over HTTP and WebSocket the command runs at once and the reply tells you the result: `{"ok": true, "command": "set_volume", "value": 40}`, or `{"ok": false, "error": "unknown tag: lab"}` with HTTP status 400. No `id` is needed.
- Through the shared folder, write one file per command exactly like a message file (same file name, with an `id`). It runs only if the person has ticked **Allow commands from the shared folder** in the app; otherwise it is refused and listed in the history. You get no reply either way, so tell the person to check the history.
- With the bundled command: `python3 speak.py --command set_enabled --value false`, `--command set_tag --tag chat --value true`, `--command set_volume --value 40`, `--command stop`, `--command clear_queue`, `--command get_status` (prints the state as one line of JSON). Add `--folder <path>` to go through the shared folder (not for `get_status`).

```bash
curl -sS -m 5 -X POST "http://$HOST:8765/speak" \
  -H "Authorization: Bearer $YOMIAGE_TAGVOICE_TOKEN" -H "Content-Type: application/json" \
  -d '{"type": "command", "command": "set_volume", "value": 40}'
```
## If you change this repository

When a change raises `VERSION` in `engine.py`, updating the changelog is part of the same change, not a follow-up. A version bump without a changelog entry is incomplete.

- Add a section for the new version at the top of **both** [CHANGELOG.md](CHANGELOG.md) (English) and [CHANGELOG.ja.md](CHANGELOG.ja.md) (Japanese), with the version and the date as the heading. Keep the two files saying the same thing.
- Sort the entries under **Added**, **Changed** and **Fixed**, and write them for the person who uses the app: what they can now do, what behaves differently, and anything they must do when updating. Do not paste commit messages or list file names.
- Write only what the change really does. Leave out what you cannot confirm.
- Update the version shown in the READMEs (`yomiage-tagvoice vX.Y.Z`) in the same commit.
- Before committing, check that no token, API key, voice ID or personal path has entered any file.

## Instructions to give an agent

To make an agent speak its replies, paste the block from [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md#3-tell-the-agent-to-use-it) into whatever instruction file that agent reads: `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, a Cursor rules file, a system prompt, and so on. The block is the same for all of them.
