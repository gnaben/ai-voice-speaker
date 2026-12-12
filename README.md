# yomiage-tagvoice

日本語版: [README.ja.md](README.ja.md)

> **To AI agents:** read [AGENTS.md](AGENTS.md) first, then follow the [agent guide](docs/AGENT_GUIDE.md) to set this up. AGENTS.md also has the exact JSON you can POST directly.

A small desktop app for Windows and macOS that speaks what your AI assistant says. An assistant running anywhere (another machine, a VM, a container) sends short text messages; the app turns each one into speech with [Fish Audio](https://fish.audio/) and plays it on this PC's speakers.

![How it works: an AI agent sends JSON (text to speak, or a command) over HTTP / WebSocket, through a shared folder, or into the queue folder; yomiage-tagvoice passes only the checked tags to Fish Audio, and the audio plays on the PC speakers](docs/images/diagram-en.png)

[![Demo video: JSON files appearing in a shared folder on the left, the app speaking them and following commands on the right](docs/images/demo-en-thumb.jpg)](docs/images/demo-en.mp4)

*▶ [Watch the demo (24 seconds, with sound)](docs/images/demo-en.mp4). It opens GitHub's player. An agent drops JSON files into a shared folder: the app picks one up and speaks it, a command file switches the "chat" tag off (the checkbox follows, and the next chat message stays silent), another command switches it back on, and at the end a tooltip appears over a control. The folder side is a mock-up; the app window and the voice are real, and everything shown is made-up sample data. There is also a [Japanese version](docs/images/demo.mp4).*

This app was called **ai-voice-speaker** until version 0.3.0, and the old repository address redirects here. Nothing under the old name is read any more: if you set it up before the rename, follow [docs/MIGRATION.md](docs/MIGRATION.md) once.

![The main window: status and switches at the top, the tag filter, voice settings, volume and buttons, and the history of spoken messages](docs/images/main-en.png)

*The main window. Everything in the screenshots on this page is made-up sample data: the voice field is empty and the sender addresses are documentation examples (192.0.2.x). The screenshots were taken before version 0.6.0 and do not show the Shared folder section, which sits between Voice and Volume.*

- Receives text over HTTP, WebSocket, a watched folder, or JSON files dropped into a shared, synced folder such as Google Drive
- The same routes accept a few [commands](#commands-speech-onoff-tags-volume-stop-clear-queue): speech on/off, a tag on/off, volume, stop, clear the queue, and `get_status` to ask how the app is set. Nothing else can be changed from outside.
- Tags on each message (report, chat, question, alert, ...) and a filter for which tags are spoken
- Volume, stop, clear queue, history with replay
- Voice and model can be changed in the window, in `settings.json`, or per message
- Write any text in the app and have it spoken on the spot, with buttons that insert acting tags
- Replay a past message with a different model, export it as MP3, copy its text
- Hover over a control to see what it does

The window is in English or Japanese; see [Language](#language).

The version is shown in the window title (`yomiage-tagvoice v0.8.0`) and in the log at startup. It is defined in one place, `VERSION` in `engine.py`. What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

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
| `id` | Unique id of the message. Used only by the [shared folder](#4-shared-folder-google-drive-and-the-like) route, to speak each file once | The file name |

Bracket tags such as `[cheerfully]` and angle-bracket tags such as `<whisper>...</whisper>` are passed to Fish Audio untouched; whether they have an effect depends on the model. Before speaking, the app removes URLs, emoji and Markdown decoration (`*`, backticks, leading `#` and `>`). The history keeps the original text.

There are four ways in. All of them end up in the same queue.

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

### 4. Shared folder (Google Drive and the like)

For a sender that cannot reach this PC over the network at all. The sender writes each message as its own JSON file into a folder that a sync service copies to this PC (a Google Drive folder synced by Drive for desktop, Dropbox, OneDrive, Syncthing, a network share), and the app looks at the local copy of that folder every few seconds. The app never talks to the sync service itself. It only reads a folder on disk, so there is no API quota to think about.

Turn it on in the **Shared folder** section of the window: press **Choose folder…**, tick **Watch**, and set **Check every** (1 to 60 seconds, default 3). All of these are saved in `settings.json` and take effect at once. It is off by default.

The file holds the same JSON as the other routes, plus an `id`:

```json
{"id": "3f2b8c1e-6d0a-4a57-9a52-0c1d2e3f4a5b", "text": "Deployment finished.", "category": "report", "ts": "2026-01-15T09:10:00+0900"}
```

- **One message, one file.** Do not append messages to a single shared file: two writers, or a writer and the sync service, would overwrite each other.
- **File name**: `YYYYMMDD-HHMMSS-<first 8 characters of the id>.json`, for example `20260115-091000-3f2b8c1e.json`. Only names ending in `.json` are read. Names ending in `.part` or `.tmp`, names starting with `.` or `~`, and subfolders are ignored, so write under a `.part` name and rename when you can.
- **`id`**: a string unique to the message, 1 to 64 letters, digits, `.`, `_` or `-`. A UUID is a good choice. The app records every id it has handled in `shared_seen.json` in its own folder (kept for 7 days) and never speaks the same id twice, even after a restart, when the sync service delivers a file again, or when it creates a conflict copy under another name. A file without a usable `id` is told apart by its file name instead.
- **Limits**: 64 KB per file and 2,000 characters of `text`. `text` must be a non-empty string; `category`, `model` and `voice`, when present, must be strings. A file that fails these checks is noted in `logs/app.log` and left alone.
- **Half-synced files**: a file that cannot be read or is not valid JSON yet is tried again on each of the next checks, five times in all, and then given up with a line in the log. If the file changes later, it is tried again.
- **Order**: by the file's modification time, then by file name.
- **Expiry**: a file whose modification time is more than 15 minutes old is never spoken. Files that piled up while the app was closed do not all play when it starts.
- **What the app does to the files**: nothing at the moment it reads them. It does not delete, move or rename a file to mark it as done; the record of what was spoken is `shared_seen.json` on this PC. One hour after a message file was written, the app deletes it from the folder so the folder does not grow for ever. It deletes only files that pass the checks above as messages and never touches anything else in the folder. Untick **Delete message files older than 1 hour from the folder** to keep them. Deleting only after the 15-minute limit has long passed means that when several PCs watch the same folder, none of them can take a message away from the others: each PC speaks each message once.
- A message picked up from the folder then goes through the same queue as every other route, so the tag filter, the speech switch, the history (Route: **Shared folder**) and per-message `model` / `voice` all work the same way. The sender gets no reply; look at the history to see what happened.

[`client/speak.py`](client/speak.py) can write these files: `python3 speak.py --folder /path/to/synced/folder -c report "Deployment finished."` (or set `YOMIAGE_TAGVOICE_FOLDER`, or `"folder"` in `config.json`). No address or token is needed in this mode.

This is not the same thing as the `queue\` folder of route 3. `queue\` is the app's own working folder on the local disk: every route ends there, files in it are read immediately and moved to `done\`. The shared folder is a place other machines also see, so the app treats it as read-mostly and keeps its bookkeeping elsewhere. Point the shared folder setting at a synced folder, never at `queue\`.

### Commands (speech on/off, tags, volume, stop, clear queue)

Besides text to speak, the app accepts a small set of commands as JSON, so that a sender can mute it, change the volume and so on. A message with `"type": "command"` is a command. A message without `type` (or with `"type": "speak"`) is text to speak, exactly as before.

```json
{"type": "command", "id": "3f2b8c1e-6d0a-4a57-9a52-0c1d2e3f4a5b", "command": "set_enabled", "value": false}
{"type": "command", "id": "9a1c0b7e-2f43-4d5a-8b6c-7d8e9f0a1b2c", "command": "set_tag", "tag": "chat", "value": false}
```

| `command` | Other fields | What it does |
|---|---|---|
| `set_enabled` | `value`: `true` / `false` | Speech on / off, the same as the **Speech on** checkbox |
| `set_tag` | `tag`: a tag key, `value`: `true` / `false` | One tag on / off in the tag filter. A tag the app does not have changes nothing and is noted in the log |
| `set_volume` | `value`: a number | Volume. Values outside 0 to 100 are pulled to the nearest end |
| `stop` | none | Stop the message being generated or played at that moment |
| `clear_queue` | none | Discard everything that is waiting |
| `get_status` | none | Read-only: changes nothing and replies with the current state. See [below](#asking-for-the-current-state-get_status) |

- **These six are all there is**, and only the first five change anything. The list is fixed in `commands.py`. The voice, the model, the language, the token, the watched folder and every other setting cannot be changed from outside.
- **Types are checked strictly.** `value` for `set_enabled` and `set_tag` must be JSON `true` or `false`; `"false"` and `0` are refused, so a mistake cannot switch something the wrong way. An unknown command or a wrong value is not run and is noted in `logs/app.log`.
- **HTTP and WebSocket: always accepted**, because the sender has already shown the token. The command runs at once, without waiting in the queue, and the reply says what happened: `{"ok": true, "command": "set_volume", "value": 40}` (the value actually set), `{"ok": true, "command": "stop", "stopped": true}`, `{"ok": true, "command": "clear_queue", "cleared": 3}`, or `{"ok": false, "error": "unknown tag: lab"}` (HTTP status 400).
- **Shared folder: only when you tick "Allow commands from the shared folder"** in the window. It is off by default, because that route has no token: with it on, anyone who can write to the folder can unmute this PC or turn its volume up. While it is unticked, a command file is not run and is listed in the history as **Refused (not allowed)**; ticking the box later does not run it. Command files otherwise follow the same rules as message files: one command per file, the same file name, the `id` is recorded so that a command runs once (also after a restart), files older than 15 minutes are ignored, half-synced files are retried, the size limit is the same, and old files are tidied away after an hour. The sender gets no reply.
- **The `queue\` folder (route 3): never.** A command file put there is moved to `done\` with `.bad` added and noted in the log. `queue\` is read only after the current message has finished, so `stop` would come too late; and if someone has made `queue\` itself reachable through a share or a sync tool, accepting commands there would be a way around the checkbox above.
- **The window follows at once.** The checkboxes and the volume slider move to the new values, and the change is saved in `settings.json` like a change made by hand.
- **Every command that ran is in the history**: the Tag column says **Command**, Route and Sender IP say where it came from, Status says **Done**, and the text is what was done, for example `set_tag chat = off`. The same line goes to `logs/app.log`. Command rows cannot be replayed.
- A command acts when it is read. `stop` stops what is playing at that moment; it does not cancel messages that are still waiting (`clear_queue` does that).
- Over HTTP and WebSocket the `id` is optional and is not used: each request is run once and answered.

#### Asking for the current state: `get_status`

`get_status` is read-only: it changes nothing, and the reply describes how the app is set at that moment. Use it to check before or after another command, or to find out why nothing is being spoken.

```json
{"type": "command", "command": "get_status"}
```

```json
{"ok": true, "command": "get_status",
 "enabled": true, "keep_when_off": false, "volume": 80,
 "tags": {"report": true, "chat": false, "question": true, "alert": true, "other": true},
 "tag_labels": {"report": "Report", "chat": "Chat", "question": "Question", "alert": "Alert", "other": "Other"},
 "state": "idle", "queue": 0,
 "shared_folder": {"enabled": false, "commands": false},
 "version": "0.8.0"}
```

| Field | Meaning |
|---|---|
| `enabled` | Speech as a whole is on (`true`) or off |
| `keep_when_off` | Messages that arrive while speech is off are held (`true`) or discarded |
| `volume` | 0 to 100 |
| `tags` | Each tag key, and whether it is ticked in the tag filter. These are the keys to use in `category` and in `set_tag` |
| `tag_labels` | The name shown in the window for each tag key, in the same order |
| `state` | `"idle"`, `"generating"` or `"playing"` |
| `queue` | How many messages are waiting |
| `shared_folder` | `enabled`: the shared folder is being watched. `commands`: commands from it are allowed |
| `version` | Version of the app |

- **The reply never contains** the token, the voice ID, the API key, the model, any folder path, the address the server listens on, or anything from the history.
- **HTTP and WebSocket only.** These are the routes that can answer. A `get_status` file dropped into the shared folder is not run, whether or not commands are allowed there, because there is nowhere to send the answer; it is listed in the history as **Refused (no reply here)**. The `queue\` folder does not take it either.
- It needs the token like everything else on those routes: without it, the state is not revealed.
- It is not written to the history, so asking often does not push real entries out; each request is noted in `logs/app.log`.
- With the sender command: `python3 speak.py --command get_status` prints the state as one line of JSON.
[`client/speak.py`](client/speak.py) sends commands too:

```bash
python3 speak.py --command set_enabled --value false
python3 speak.py --command set_tag --tag chat --value true
python3 speak.py --command set_volume --value 40
python3 speak.py --command stop
python3 speak.py --command clear_queue
python3 speak.py --command get_status
python3 speak.py --folder /path/to/synced/folder --command set_enabled --value false
```

Over HTTP it prints what the app did (`done set_volume value=40`); with `--folder` it prints the name of the file it wrote.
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

Rest the mouse on a control for about half a second and a short explanation appears: what the control does and what side effects it has. The explanations follow the language of the window. They are also on the column headings of the history, and in the tag editor and the writing window.

| Control | What it does |
|---|---|
| Status, Queue | Idle / Generating / Playing, and how many messages are waiting |
| Speech on | Speech on/off |
| Hold messages while off | Keep messages that arrive while speech is off, instead of discarding them |
| Language | Switch the window between English and Japanese |
| Tag filter | A preset drop-down and one checkbox per tag |
| Edit tags… | Tag editor: Add, Rename, Delete, ↑ ↓ to reorder |
| Voice: Model, Voice (reference_id), Apply, Reset to defaults | Model and voice used from the next message on |
| Shared folder: Watch, Choose folder…, Check every N s | Read JSON files dropped into a synced folder; which folder; how often to look (1 to 60 seconds). The words after the second checkbox show the state: Off / Choose a folder / Cannot open the folder / Watching |
| Delete message files older than 1 hour from the folder | Tidy the shared folder. Untick to leave every file in place |
| Allow commands from the shared folder | Also run [command](#commands-speech-onoff-tags-volume-stop-clear-queue) files dropped into the shared folder. Off by default: with it on, anyone who can write to the folder can unmute this PC |
| Volume | Also applies to audio that is already playing |
| Stop | Stop the message being generated or played |
| Clear queue | Discard everything that is waiting |
| Write and speak… | Open the window for writing text and speaking it on the spot |
| Replay selected | Replay the selected history row (double-click does the same) |
| Replay selected with another model | Reuses cached audio for the same text, voice and model; otherwise generates it and adds a row marked "(regenerated)" |
| History columns | Time, Tag, Route (WebSocket / HTTP / Folder (SSH) / Shared folder / In app), Sender IP, Model actually used, Status, Text (the original text) |
| Box under the history | Full original text of the selected row |
| Right-click menu | Replay, Replay with another model, Copy text, Export as MP3… |
| Server: listening on :8765, connections N | The server is listening on that port, with N WebSocket connections |
| Copy token | Copy the shared token to the clipboard |

Status values in the history: Waiting, Generating, Playing, Played, Stopped, Failed, Filtered out, Discarded (speech off), Nothing to read. Rows for [commands](#commands-speech-onoff-tags-volume-stop-clear-queue) say **Command** in the Tag column and have the status Done, Refused (not allowed) or Refused (no reply here).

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
| `shared_enabled`, `shared_dir` | Whether to watch a shared folder, and which folder (off and empty by default) |
| `shared_interval` | Seconds between looks at the shared folder, 1 to 60 (default 3) |
| `shared_cleanup` | Delete message files from the shared folder one hour after they were written (default `true`) |
| `shared_commands` | Run command files dropped into the shared folder (default `false`). Commands over HTTP and WebSocket do not depend on this |

The last 200 history entries are kept in `history.json`; audio for the most recent 50 is kept in `cache\`. The ids of messages taken from the shared folder are kept in `shared_seen.json` for 7 days.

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
- **Anyone who can write to the shared folder can make this PC speak**, and spend your Fish Audio credits, if you turn on the [shared folder](#4-shared-folder-google-drive-and-the-like) route. There is no token on that route: access to the folder is the only protection. Share the folder with as few accounts as possible, give write access only to the sender, and switch **Watch** off when you do not use it. Messages also sit in the sync service's cloud until they are deleted.
- **[Commands](#commands-speech-onoff-tags-volume-stop-clear-queue) can switch speech and tags on or off, change the volume, stop playback and empty the queue, and nothing else.** Anyone with the token can send them over HTTP or WebSocket. Through the shared folder they are refused unless you tick **Allow commands from the shared folder**; leave it unticked unless you trust everyone who can write to that folder, because a command can unmute a PC you muted on purpose. Every command that ran, and every one refused for lack of that permission, is listed in the history.
- **`settings.json` and `fish.env` hold secrets** and `history.json`, `shared_seen.json`, `queue\`, `done\`, `cache\` and `logs\` hold everything that was said. They are in `.gitignore`; keep it that way.
- **Message text is sent to Fish Audio**, a third party. Do not send anything you would not send to them.
- Windows may ask whether to allow Python through the firewall the first time the app listens on a non-local address. Allow it only on private networks.

## Files

| File | Role |
|---|---|
| `app.py` | Window, tag editor, writing window, single-instance check |
| `i18n.py` | Every string shown in the window, in English and Japanese |
| `tooltip.py` | The explanations shown when the mouse rests on a control |
| `engine.py` | Queue, Fish Audio request, playback, settings, history |
| `ws_server.py` | HTTP and WebSocket server (aiohttp) |
| `shared_folder.py` | Watches the shared folder and passes new message files to the queue |
| `commands.py` | The list of commands and the checks on a command message |
| `recv_text.py` | Puts JSON from standard input into `queue\` |
| `client/speak.py` | Sender command, standard library only |
| `install_task.ps1` | Windows: registers the logon task |
| `install_launchagent.sh` | macOS: registers the LaunchAgent (untested) |
| `settings.example.json`, `fish.env.example` | Samples; the real files are created locally and not committed |
| `AGENTS.md` | Entry point for AI agents, with the message format |
| `CHANGELOG.md`, `CHANGELOG.ja.md` | What changed in each version, in English and Japanese |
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
