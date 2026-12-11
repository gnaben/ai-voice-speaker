# yomiage-tagvoice

日本語版: [README.ja.md](README.ja.md)

> **To AI agents:** read [AGENTS.md](AGENTS.md) first, then follow the [agent guide](docs/AGENT_GUIDE.md) to set this up. AGENTS.md also has the exact JSON you can POST directly.

A small desktop app for Windows and macOS that speaks what your AI assistant says. An assistant running anywhere (another machine, a VM, a container) sends short text messages; the app turns each one into speech with [Fish Audio](https://fish.audio/) and plays it on this PC's speakers.

![How it works: an AI agent sends text with a tag; yomiage-tagvoice passes only the checked tags to Fish Audio, and the audio plays on the PC speakers](docs/images/diagram-en.png)

[![Demo video: a chat with an agent on the left, the app speaking each reply on the right](docs/images/demo-thumb.jpg)](docs/images/demo.mp4)

*▶ [Watch the demo (29 seconds, with sound)](docs/images/demo.mp4). It opens GitHub's player. The demo is in Japanese: the agent's replies are spoken one by one, and the reply tagged "chat" stays silent because that tag is unchecked. The chat side is a mock-up; the app window and the voice are real.*

This app was called **ai-voice-speaker** until version 0.3.0, and the old repository address redirects here. Nothing under the old name is read any more: if you set it up before the rename, follow [docs/MIGRATION.md](docs/MIGRATION.md) once.

![The main window: status and switches at the top, the tag filter, voice settings, volume and buttons, and the history of spoken messages](docs/images/main-en.png)

*The main window. Everything in the screenshots on this page is made-up sample data: the voice field is empty and the sender addresses are documentation examples (192.0.2.x).*

- Receives text over HTTP, WebSocket, or a watched folder
- Tags on each message (report, chat, question, alert, ...) and a filter for which tags are spoken
- Volume, stop, clear queue, history with replay
- Voice and model can be changed in the window, in `settings.json`, or per message
- Write any text in the app and have it spoken on the spot, with buttons that insert acting tags
- Replay a past message with a different model, export it as MP3, copy its text

The window is in English or Japanese; see [Language](#language).

The version is shown in the window title (`yomiage-tagvoice v0.5.0`) and in the log at startup. It is defined in one place, `VERSION` in `engine.py`.

## Requirements

- Windows 10 or 11, or macOS (verified on a real Mac, macOS 27.2 on Apple silicon, 2026-12-12).
- Python 3.10 or later, with Tk (included in the python.org installer for both systems)
- [ffmpeg](https://ffmpeg.org/): `winget install Gyan.FFmpeg` on Windows, `brew install ffmpeg` on macOS
- A Fish Audio account and API key. Speech generation is billed by Fish Audio.

## Setup

These are the steps for Windows. For a Mac, see [macOS](#macos).

```powershell
git clone <this repository> yomiage-tagvoice
cd yomiage-tagvoice
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy fish.env.example fish.env
notepad fish.env                    # paste your key after FISH_API_KEY=
.venv\Scripts\pythonw.exe app.py
```

On first start the app creates `settings.json` (including a random shared token) and the folders `queue\`, `done\`, `cache\` and `logs\`. All of these are in `.gitignore`.

To try it, send a message from the same PC:

```powershell
$env:YOMIAGE_TAGVOICE_URL = "http://127.0.0.1:8765"
$env:YOMIAGE_TAGVOICE_TOKEN = "<token>"      # the Copy token button copies it
python client\speak.py -c chat "Hello. Can you hear me?"
```

### macOS

The same source files run on both systems; the app checks the operating system when it starts and picks the right way to play sound, to prevent double starts and so on. The window (Tk) is the same.

> **Verified on a real Mac** (macOS 27.2, Apple silicon, 2026-12-12): installing with Homebrew, starting the window, generating speech and playing it through `afplay`, and receiving a message over HTTP all worked. The LaunchAgent script has not been tried yet.

```sh
brew install ffmpeg python-tk       # python-tk only if you use Homebrew's Python
git clone <this repository> yomiage-tagvoice
cd yomiage-tagvoice
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp fish.env.example fish.env
nano fish.env                       # paste your key after FISH_API_KEY=
.venv/bin/python3 app.py
```

To try it from the same Mac:

```sh
export YOMIAGE_TAGVOICE_URL="http://127.0.0.1:8765"
export YOMIAGE_TAGVOICE_TOKEN="<token>"      # the Copy token button copies it
python3 client/speak.py -c chat "Hello. Can you hear me?"
```

How macOS differs from Windows:

| | Windows | macOS |
|---|---|---|
| Playback | ffmpeg converts to WAV, the Windows MCI API plays it | ffmpeg converts to WAV, `afplay` (part of macOS) plays it |
| Volume | Changes at once, even in the middle of a message | Set when a message starts; a change applies from the next message |
| Stop | Stops at once | Stops at once (the `afplay` process is ended) |
| ffmpeg | Found on `PATH` | Found on `PATH`, or in `/opt/homebrew/bin` or `/usr/local/bin` |
| Second copy of the app | Refused by a named mutex | Refused by a lock file, `.app.lock`, in the app folder |
| Right-click menu | Right button | Right button or Control-click |
| Generate and play | Ctrl+Enter | Ctrl+Return or Command+Return |
| Start at login | Task Scheduler (`install_task.ps1`) | LaunchAgent (`install_launchagent.sh`) |
| Paths in this README | `queue\`, `logs\app.log` | `queue/`, `logs/app.log` |

To start the app when you log in:

```sh
sh install_launchagent.sh
```

This writes `~/Library/LaunchAgents/com.yomiage-tagvoice.app.plist`, pointing at the Python in `.venv` and at `app.py --minimized`, and loads it. The plist sets `PATH` to include the Homebrew folders, because programs started by `launchd` do not get your shell's `PATH`. Errors at startup go to `logs/launchagent.err.log`. To remove it:

```sh
launchctl unload ~/Library/LaunchAgents/com.yomiage-tagvoice.app.plist
rm ~/Library/LaunchAgents/com.yomiage-tagvoice.app.plist
```

macOS may ask whether Python may accept incoming network connections the first time the app listens on a non-local address.

### Getting a Fish Audio API key

1. Sign in at <https://fish.audio/>.
2. Open the API keys page (<https://fish.audio/app/api-keys/>) and create a key.
3. Put it in `fish.env` as `FISH_API_KEY=...`, or set the environment variable `FISH_API_KEY` (the variable wins if both exist).

The key is only ever sent to `api.fish.audio` in the `Authorization` header. It is not written to logs or to `settings.json`.

### Choosing a voice and a model

- **Voice**: a Fish Audio voice has an ID (the `reference_id`), the long hexadecimal string in the voice's page address. Paste it into the Voice (reference_id) field and press Apply. If the field is empty, no `reference_id` is sent and Fish Audio uses its default voice.
- **Model**: pick one from the Model drop-down or type any model name. The drop-down lists `drama-3`, `s3-pro`, `s2.1-pro`, `s3-pro-free` and `s2.1-pro-free`. Model names and prices change; check the [Fish Audio documentation](https://docs.fish.audio/) for what your account can use. To change the list, edit `MODEL_PRESETS` in `app.py`.

Both take effect from the next message, without a restart. The app does not check the values: a wrong model name or voice ID makes Fish Audio return an error and that message is marked Failed in the history.

## Sending text

A message is a JSON object. Only `text` is required.

```json
{"text": "[cheerfully] All tests passed!", "category": "report", "model": "drama-3"}
```

| Field | Meaning | When omitted |
|---|---|---|
| `text` | What to say | (required) |
| `category` | Tag key, see [Tags](#tags) | `other` |
| `model` | Model for this message only | The model set in the app |
| `voice` | Voice `reference_id` for this message only | The voice set in the app |
| `ts` | Sender's timestamp, any string | Time of receipt |

Bracket tags such as `[cheerfully]` and angle-bracket tags such as `<whisper>...</whisper>` are passed to Fish Audio untouched; whether they have an effect depends on the model. Before speaking, the app removes URLs, emoji and Markdown decoration (`*`, backticks, leading `#` and `>`). The history keeps the original text.

There are three ways in. All of them end up in the same queue.

### 1. HTTP (simplest)

`POST /speak` with the JSON as the body and the token in the `Authorization` header.

```bash
curl -s http://HOST:8765/speak \
  -H "Authorization: Bearer $YOMIAGE_TAGVOICE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"text": "Deployment finished.", "category": "report"}'
```

The reply is `{"ok": true, "id": "..."}`, or `{"ok": false, "error": "..."}` with status 400 (bad message), 401 (bad token) or 413 (over 64 KB). The full specification, with Python and JavaScript examples, is in [AGENTS.md](AGENTS.md#message-format-for-sending-directly).

[`client/speak.py`](client/speak.py) wraps this in a command. It needs only the Python standard library, so you can copy that one file to the sending machine:

```bash
python3 speak.py -c question "Shall I go ahead?"
echo "text from a pipe" | python3 speak.py -c report -m drama-3
```

It reads the address and token from `--url` / `--token`, then the environment variables `YOMIAGE_TAGVOICE_URL` / `YOMIAGE_TAGVOICE_TOKEN`, then `~/.config/yomiage-tagvoice/config.json`. With `-q` it prints nothing and always exits 0, so a failed send never interrupts the caller.

### 2. WebSocket

Connect to `ws://HOST:8765/` (or `/ws`) with the same `Authorization: Bearer <token>` header, and send one JSON text frame per message. Each frame gets a reply frame, `{"ok": true, "id": "..."}` or `{"ok": false, "error": "..."}`; a bad message does not close the connection. Use this when you want to keep one connection open.

### 3. Watched folder

Any `.json` file that appears in `queue\` is read. Write to a name ending in `.part` and rename when done; `.part` files are ignored. `recv_text.py` does this for JSON arriving on standard input, which is convenient over SSH:

```bash
echo '{"text": "Hello", "category": "chat"}' | ssh windows-pc 'python C:\path\to\yomiage-tagvoice\recv_text.py'
```

### What happens to a message

- Messages are spoken one at a time in arrival order. Processed files move to `done\` and are deleted after 7 days.
- A message that has waited more than 15 minutes is dropped unspoken.
- While speech is switched off, incoming messages are discarded by default (they still appear in the history). Tick **Hold messages while off** to keep them and speak them when speech is switched back on; the 15-minute limit still applies.
- Messages whose tag is filtered out are not spoken but appear in the history, where you can play them later.

## Tags

Every message carries a tag in `category`. The window has a checkbox per tag; unticked tags are not spoken.

The default tags are `report`, `chat`, `question`, `alert` and `other`. Press **Edit tags…** to add tags, delete them, change their display names or reorder them. A tag has a key (what senders write in `category`: lower-case letters, digits, `-` and `_`, up to 32 characters) and a display name (anything).

`other` is the catch-all: a message with no `category`, an unknown key or a deleted tag is treated as `other`. It can be renamed but not deleted.

![The tag editor: a list of keys and display names, with fields and buttons to add, rename, delete and reorder](docs/images/tags-en.png)

In the editor, select a row to load it into the fields below. **Add** creates a tag from the Key and Display name fields, **Rename** changes the display name of the selected tag, **Delete** removes it, and ↑ ↓ change the order in which the checkboxes appear. Every change is saved at once and the main window follows; messages already in the history keep their tag.

Tags are stored in `settings.json` under `category_labels`; the on/off state of the filter is under `categories`.

## Language

The window is in English by default. Choose 日本語 or English in the **Language** drop-down at the top right; every button, label, menu, dialog and message changes at once, with no restart. Open windows (tag editor, writing window) are redrawn too, and text you were typing is kept.

The choice is saved in `settings.json` as `"language": "en"` or `"ja"`. Editing that value while the app is running switches the window as well.

What does not change with the language:

- The text of messages, tag keys, model names and the log file (`logs\app.log` is always in English).
- Tag display names you typed yourself. The five built-in tags (Report, Chat, Question, Alert, Other) follow the language until you rename them.
- The error text returned to senders over HTTP and WebSocket.

All strings are in `i18n.py`, one entry per string with both languages side by side. To change the default language, edit `DEFAULT_LANGUAGE` in `engine.py`.

## The window

From top to bottom:

1. **Status line.** What the app is doing now (Idle, Generating, Playing) and how many messages are waiting. On the right are the two switches, **Speech on** and **Hold messages while off**, and the **Language** drop-down.
2. **Tag filter.** One checkbox per tag; an unticked tag is not spoken. The drop-down on the left holds ready-made combinations ("All", "Report only", "All but Chat", "None (mute all)", ...) built from your current tags, and shows "Custom" when the checkboxes match none of them.
3. **Voice.** The model and the voice used for messages that do not name their own. A change applies from the next message; audio already generated is not redone.
4. **Volume and buttons.** The slider also changes audio that is playing right now. **Stop** ends the current message only; **Clear queue** discards everything that is waiting.
5. **History.** The newest message is at the top. Each row shows when it arrived, its tag, how it arrived, who sent it, the model that was actually used and what became of it. Messages that were not spoken (filtered out, discarded while speech was off, failed) are listed too, so nothing disappears silently.
6. **Text box.** The full original text of the selected row, with acting tags and line breaks as they were sent.
7. **Server line.** The port the server listens on and the number of open WebSocket connections, or the reason if it could not start.

### History and its right-click menu

![Right-clicking a history row opens a menu: Replay, Replay with another model, Copy text, Export as MP3](docs/images/menu-en.png)

Right-click a row (or select it and use the buttons above the list):

- **Replay** plays the stored audio again without calling Fish Audio. Double-clicking the row does the same. If the row was never spoken (for example "Filtered out"), it is generated now.
- **Replay with another model** uses the model in the "Replay selected with another model" box. If audio for the same text, voice and model is already cached it is reused; otherwise it is generated and a new row marked "(regenerated)" is added, so you can compare models side by side.
- **Copy text** puts the original text on the clipboard, acting tags included.
- **Export as MP3…** converts the cached audio to MP3 and asks where to save it. The suggested file name contains the date, time, tag and model. The item is greyed out when the audio is no longer cached (only the newest 50 are kept); replay the row once to create it again.

In the Model column, "(requested)" marks a model the sender asked for in the message, and "(regenerated)" a row made by replaying with another model.

### All controls

| Control | What it does |
|---|---|
| Status, Queue | Idle / Generating / Playing, and how many messages are waiting |
| Speech on | Speech on/off |
| Hold messages while off | Keep messages that arrive while speech is off, instead of discarding them |
| Language | Switch the window between English and Japanese |
| Tag filter | A preset drop-down and one checkbox per tag |
| Edit tags… | Tag editor: Add, Rename, Delete, ↑ ↓ to reorder |
| Voice: Model, Voice (reference_id), Apply, Reset to defaults | Model and voice used from the next message on |
| Volume | Also applies to audio that is already playing |
| Stop | Stop the message being generated or played |
| Clear queue | Discard everything that is waiting |
| Write and speak… | Open the window for writing text and speaking it on the spot |
| Replay selected | Replay the selected history row (double-click does the same) |
| Replay selected with another model | Reuses cached audio for the same text, voice and model; otherwise generates it and adds a row marked "(regenerated)" |
| History columns | Time, Tag, Route (WebSocket / HTTP / Folder (SSH) / In app), Sender IP, Model actually used, Status, Text (the original text) |
| Box under the history | Full original text of the selected row |
| Right-click menu | Replay, Replay with another model, Copy text, Export as MP3… |
| Server: listening on :8765, connections N | The server is listening on that port, with N WebSocket connections |
| Copy token | Copy the shared token to the clipboard |

Status values in the history: Waiting, Generating, Playing, Played, Stopped, Failed, Filtered out, Discarded (speech off), Nothing to read.

## Writing text in the app

Press **Write and speak…** to open a small window where you can type any text and have it generated and played on the spot. It is handy for trying a voice or hearing what a tag does.

![The writing window: a text box, buttons that insert acting tags, buttons that wrap the selection, and tag and model drop-downs](docs/images/compose-en.png)

- The text box takes several lines. Choose a tag and a model (pick from the drop-down or type a name), then press **Generate and play**, or Ctrl+Enter.
- The **Acting tags** buttons insert a bracket tag such as `[cheerfully]` at the cursor. The buttons differ by language (`[明るく]` and so on in Japanese), because the tag is part of the text that is read. The **Wrap** buttons wrap the selected text in a pair such as `<soft>...</soft>`; with nothing selected they insert an empty pair and put the cursor inside. Change the buttons by editing `ACTING_TAGS` in `i18n.py` and `WRAP_TAGS` in `app.py`.
- Because you pressed the button yourself, the text is spoken even when speech is off or the tag is filtered out.
- The result is kept in the history and the cache like any other message. Its route is shown as "In app", and you can replay it, replay it with another model or export it as MP3.
- A model different from the one in the settings applies to that one message only. The voice is the one in the settings.

## Settings

`settings.json` is written by the app; [`settings.example.json`](settings.example.json) shows every key with its default. You can edit the file while the app is running: it is re-read within about half a second and the window follows. Only the `ws_*` keys need a restart.

| Key | Meaning |
|---|---|
| `enabled`, `keep_when_off` | Speech on/off, and whether to keep messages while off |
| `category_labels`, `categories` | Tags (key to display name) and which are spoken |
| `volume` | 0 to 100 |
| `language` | Language of the window: `"en"` (default) or `"ja"` |
| `tts_model`, `tts_reference_id` | Default model and voice |
| `export_dir` | Folder last used for MP3 export |
| `ws_enabled`, `ws_host`, `ws_port` | Whether to run the HTTP/WebSocket server, and where it listens |
| `ws_token` | Shared token. Generated on first start. Set it to `""` and restart to get a new one |

The last 200 history entries are kept in `history.json`; audio for the most recent 50 is kept in `cache\`.

## Start at logon

On Windows (for a Mac, see [macOS](#macos)):

```powershell
powershell -ExecutionPolicy Bypass -File .\install_task.ps1
```

This registers a Task Scheduler task named `YomiageTagvoice` that starts the app minimized when you log on. A second copy of the app exits immediately, so starting it twice is harmless. Closing the window quits the app; minimize it to keep it running.

## Using it from an AI agent

Any agent that can run a shell command or make an HTTP request can use this app: Claude Code, Codex, Antigravity, Cursor, Gemini CLI, Muse, or a script of your own.

- [AGENTS.md](AGENTS.md) is the entry point for agents. It says what the app is, what an agent must and must not do, and gives the exact request to POST.
- [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) is the step-by-step setup: where to put `speak.py`, how to store the token, and a block of instructions to paste into the agent's instruction file. The same block works in `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, a Cursor rules file or a system prompt.

The quickest way to set it up is to give your agent this repository's address and ask it to connect itself.

## Security

Read this before you let another machine send to the app.

- **By default the server listens on `127.0.0.1` only**, so nothing outside this PC can reach it. To accept messages from another machine, set `ws_host` in `settings.json` to the address of a private network interface (for example your VPN or Tailscale address), or to `0.0.0.0` for all interfaces, and restart.
- **`0.0.0.0` exposes the port to your whole LAN**, and to anything else that can route to the PC. Prefer binding to a VPN address. Do not forward the port from your router, and do not put it on the public internet.
- **Traffic is not encrypted** (`http://` and `ws://`). The token and every message travel in clear text. Use it on the same machine, or inside an encrypted tunnel such as WireGuard, Tailscale or SSH port forwarding.
- **The token is the only protection.** Anyone who has it can make your PC speak arbitrary text and spend your Fish Audio credits. Keep it out of chat logs, screenshots and repositories. If it leaks, set `ws_token` to `""` and restart to generate a new one.
- **Send the token in the `Authorization` header.** `?token=` in the address also works, but addresses tend to end up in shell history and proxy logs.
- **`settings.json` and `fish.env` hold secrets** and `history.json`, `queue\`, `done\`, `cache\` and `logs\` hold everything that was said. They are in `.gitignore`; keep it that way.
- **Message text is sent to Fish Audio**, a third party. Do not send anything you would not send to them.
- Windows may ask whether to allow Python through the firewall the first time the app listens on a non-local address. Allow it only on private networks.

## Files

| File | Role |
|---|---|
| `app.py` | Window, tag editor, writing window, single-instance check |
| `i18n.py` | Every string shown in the window, in English and Japanese |
| `engine.py` | Queue, Fish Audio request, playback, settings, history |
| `ws_server.py` | HTTP and WebSocket server (aiohttp) |
| `recv_text.py` | Puts JSON from standard input into `queue\` |
| `client/speak.py` | Sender command, standard library only |
| `install_task.ps1` | Windows: registers the logon task |
| `install_launchagent.sh` | macOS: registers the LaunchAgent (untested) |
| `settings.example.json`, `fish.env.example` | Samples; the real files are created locally and not committed |
| `AGENTS.md` | Entry point for AI agents, with the message format |
| `docs/` | Setup guide for AI agents, and the screenshots used on this page |
| `tests/` | Unit tests |

Playback converts the audio to WAV with ffmpeg. On Windows it is played through the MCI API, which is what allows volume changes and stopping in the middle of a message. On macOS it is played by `afplay`.

## Tests

```powershell
.venv\Scripts\python -m unittest discover tests -v
```

The tests replace Fish Audio and the audio player with fakes: they make no sound, call no API and need no key. The server and client tests listen on a free port on `127.0.0.1`. The MP3 tests need ffmpeg and are skipped without it.

## Limitations

- Windows and macOS only. Linux is not supported: there is no playback code for it.
- On macOS the volume cannot be changed in the middle of a message.
- One voice service (Fish Audio).

## License

No license is granted. All rights reserved. You may read the code, but this repository does not give you permission to copy, modify or redistribute it.
