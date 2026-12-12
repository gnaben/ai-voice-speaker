# Changelog

日本語版: [CHANGELOG.ja.md](CHANGELOG.ja.md)

What changed in each version of yomiage-tagvoice, newest first. The version you are running is shown in the window title and in the first line the app writes to `logs/app.log` at startup.

Each version lists what was **Added**, **Changed** or **Fixed**. "Take care when updating" marks the few changes that need you to do something.

## 0.8.0 (2026-12-12)

Senders can now ask the app how it is set.

### Added

- **`get_status` command.** It changes nothing and replies with the current state: whether speech is on, which tags are on (with the names shown in the window), the volume, whether something is being generated or played, how many messages are waiting, and whether the shared folder is watched. See [Asking for the current state](README.md#asking-for-the-current-state-get_status).
- The reply never contains the token, the voice ID, the API key or any folder path.
- It works over HTTP and WebSocket, the routes that can answer. A `get_status` file dropped into the shared folder is not run and is listed in the history as "Refused (no reply here)".
- `speak.py --command get_status` prints the state as one line of JSON.

### Changed

- Nothing changes for the existing commands. `get_status` requests are not added to the history, so asking often does not push real entries out.
## 0.7.0 (2026-12-12)

Senders can now operate the app, not only make it speak.

### Added

- **Commands.** A sender can switch speech on or off, switch one tag on or off, set the volume, stop what is playing, and empty the queue. These five are the whole list; the voice, the model, the token and every other setting still cannot be changed from outside. See [Commands](README.md#commands-speech-onoff-tags-volume-stop-clear-queue).
- Over HTTP and WebSocket a command runs at once and the reply says what happened.
- **Allow commands from the shared folder**, a new checkbox in the Shared folder section. It is off by default: commands that arrive through the shared folder are refused until you tick it, because that route has no token.
- Commands appear in the history, with the Tag column showing "Command" and the status "Done" or "Refused (not allowed)", so you can see afterwards who changed what.
- The sender command `speak.py` can send commands: `--command`, `--value` and `--tag`.

### Changed

- The window follows a command immediately: the checkboxes and the volume slider move to the new values.
- A message whose `type` is something other than `speak` or `command` is now refused instead of being spoken. Messages without `type` work exactly as before.
- The main window opens slightly taller to make room for the new checkbox.

## 0.6.0 (2026-12-12)

A way in for senders that cannot reach the PC over the network, and explanations for every control.

### Added

- **Shared folder.** The app can watch a folder that a sync service (Google Drive, Dropbox, OneDrive and the like) copies to the PC, and speak the JSON files that appear in it, one file per message. You choose the folder, switch it on or off, and set how often it is checked (1 to 60 seconds) in the window. It is off by default. See [Shared folder](README.md#4-shared-folder-google-drive-and-the-like).
- Each file is spoken once, even after a restart or when the sync service delivers it twice. Files older than 15 minutes are skipped, and message files are tidied out of the folder an hour after they were written (this can be switched off).
- **Tooltips.** Rest the mouse on a control for half a second and a short explanation appears: what it does and what side effects it has. They cover the main window, the tag editor and the writing window, in English and Japanese.
- `speak.py --folder` writes a message into the shared folder instead of sending it over HTTP.
- A diagram of how the app works and a short demo video in the READMEs.

### Changed

- The history shows "Shared folder" in the Route column for messages that came this way.

## 0.5.0 (2026-12-12)

Finishes the rename to yomiage-tagvoice and makes the app usable from any AI agent.

### Added

- **`AGENTS.md`**, a starting page for AI agents: what the app is, the rules to follow, and the exact JSON to send.
- The setup guide for agents (`docs/AGENT_GUIDE.md`) is no longer tied to one product. Its instruction block can be pasted into `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` and similar files.
- A migration guide, [docs/MIGRATION.md](docs/MIGRATION.md), for moving a setup made under the old name.

### Changed

- **Take care when updating:** the sender command no longer reads the settings saved under the old name (ai-voice-speaker). It reads only `YOMIAGE_TAGVOICE_URL`, `YOMIAGE_TAGVOICE_TOKEN` and `~/.config/yomiage-tagvoice/config.json`. If you set the sender up before 0.4.0, follow the migration guide.

## 0.4.0 (2026-12-12)

### Changed

- **The app is now called yomiage-tagvoice.** It was called AI Voice Speaker (ai-voice-speaker) before. The window title, the documents, the sender command and the names used for starting at logon all use the new name. The old repository address redirects to the new one.
- In this version the sender command still accepted the old environment variables and config file; that was removed in 0.5.0.

## 0.3.0 (2026-12-12)

### Added

- **macOS support**, from the same source as Windows. Sound is played with the `afplay` command that comes with macOS, and `install_launchagent.sh` makes the app start at login. It was released untested and confirmed on a real Mac shortly afterwards.
- Screenshots and a fuller tour of the window in the READMEs. The screenshots show made-up sample data only.

## 0.2.0 (2026-12-12)

### Added

- **English and Japanese interface.** Choose the language in the Language drop-down; the window changes at once, without a restart, and the choice is saved. English is the default. Before this version the window was in Japanese only.

### Changed

- The status of each history row is now stored in a form that does not depend on the language. History saved by 0.1.0 is converted automatically when it is loaded.

## 0.1.0 (2026-12-12)

The first public version, under the name AI Voice Speaker. Windows only, with a Japanese window.

### Added

- Speaks short text messages sent by an AI assistant, using Fish Audio for the voice.
- Three ways to send text: HTTP, WebSocket, and a watched folder. HTTP and WebSocket are protected by a shared token.
- **Tags** on each message (report, chat, question, alert and so on) and a filter for which tags are spoken. The tags can be added, renamed, deleted and reordered in the window.
- Volume, stop, and clear queue. A switch for speech as a whole, with the option to hold messages while it is off.
- The voice and the model can be set in the window, in `settings.json`, or per message.
- **History** of what was received, with replay, replay with another model, copying the text, and export as MP3.
- **Write and speak**: a window for typing text and speaking it on the spot, with buttons that insert acting tags.
- The version number, shown in the window title and the startup log.
- `client/speak.py`, a sender command that needs nothing beyond Python, and a setup guide for AI assistants.
