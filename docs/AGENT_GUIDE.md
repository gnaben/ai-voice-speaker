# Connecting an AI agent to yomiage-tagvoice

日本語版: [AGENT_GUIDE.ja.md](AGENT_GUIDE.ja.md)

This guide connects an AI agent to yomiage-tagvoice so that what the agent tells you is also spoken on your PC or Mac.

It is not tied to one product. It works the same way for Claude Code, Codex, Antigravity, Cursor, Gemini CLI, Muse, and scripts you write yourself. All the agent needs is one of these:

- the ability to run a shell command (then use the bundled `speak.py`), or
- the ability to make an HTTP request (then POST the JSON directly; the format is in [AGENTS.md](../AGENTS.md#message-format-for-sending-directly)), or
- when the agent's machine cannot reach the speaker machine over the network: the ability to write a file into a folder that is synced to the speaker machine, such as a Google Drive folder (see [Without a network route: a shared folder](#without-a-network-route-a-shared-folder)).

There are two machines in this guide:

- **the speaker machine**: the Windows PC or Mac that runs yomiage-tagvoice and has the speakers
- **the agent's machine**: wherever the agent runs its commands (a VM, a server, a container, or the speaker machine itself)

If you are an agent reading this on someone's behalf: do steps 2 and 3 yourself, but ask the person for the address and the token in step 1, and never print the token back.

## 1. Let the agent's machine reach the app

Skip this step if the agent runs on the speaker machine itself; the address is then `http://127.0.0.1:8765`.

On the speaker machine, open `settings.json`, set `ws_host` to the address the agent's machine will connect to, and restart the app. Use the machine's address on a private, encrypted network such as a VPN or Tailscale. Read the [security notes](../README.md#security) before choosing `0.0.0.0`.

Then press **Copy token** in the app window to copy the shared token.

## 2. Install the sender on the agent's machine

Copy the single file [`client/speak.py`](../client/speak.py) to the agent's machine. It needs Python 3.8 or later and nothing else.

```bash
mkdir -p ~/yomiage-tagvoice ~/.config/yomiage-tagvoice
cp speak.py ~/yomiage-tagvoice/speak.py
```

Store the address and token in a file only your user can read:

```bash
cat > ~/.config/yomiage-tagvoice/config.json <<'CONFIG'
{"url": "http://SPEAKER-MACHINE-ADDRESS:8765", "token": "PASTE-THE-TOKEN-HERE"}
CONFIG
chmod 600 ~/.config/yomiage-tagvoice/config.json
```

Check that it works. You should hear the sentence on the speaker machine and see `queued ...` in the terminal:

```bash
python3 ~/yomiage-tagvoice/speak.py -c chat "Hello from the agent's machine."
```

If it prints `could not reach the app`, the address, the port or the network is wrong. If it prints `unauthorized`, the token is wrong.

On Windows, use `%USERPROFILE%\.config\yomiage-tagvoice\config.json` and `python` instead of `python3`.

An agent that cannot run Python can skip `speak.py` and send the HTTP request itself. The request, its fields and its replies are specified in [AGENTS.md](../AGENTS.md#message-format-for-sending-directly), with curl, Python and JavaScript examples.

## 3. Tell the agent to use it

Paste the block below into the instruction file your agent reads. The block is the same whichever file it goes into:

| Agent | Where its instructions usually live |
|---|---|
| Claude Code, Muse | `CLAUDE.md` |
| Codex and other agents that follow the AGENTS.md convention | `AGENTS.md` |
| Gemini CLI, Antigravity | `GEMINI.md` or `AGENTS.md` |
| Cursor | a rules file under `.cursor/rules/`, or `AGENTS.md` |
| Your own script or another agent | its system prompt |

File names change between versions of these tools; if yours differs, use whatever file or setting holds its standing instructions.

Adjust the tag list to match the tags you have in the app.

```markdown
## Speaking replies aloud (yomiage-tagvoice)

After you write a reply to the user, also send a spoken version of it to the user's speakers:

    python3 ~/yomiage-tagvoice/speak.py -q -c <tag> <<'SPEAK'
    <what to say>
    SPEAK

Rules:

- Write the text reply first, then send the spoken version. Never wait on the command or let it delay the reply; `-q` makes it silent and it always exits 0, so ignore its result.
- Pass the text on standard input with the quoted heredoc shown above, so quotes and special characters in the text need no escaping.
- What to say: write for the ear, not the eye. One to three short sentences with the point of your reply. Do not read out code, tables, file paths, URLs or long lists; say what they are about instead ("I've put the three options in the chat").
- Skip the spoken version when the reply is only code or a file listing, and when the user asks you to be quiet.
- `<tag>` is one of:
  - `report`: a scheduled or progress report
  - `question`: you need an answer or a confirmation from the user
  - `alert`: something went wrong or needs attention now
  - `chat`: ordinary conversation
  - `other`: anything else
- To add emotion, start a sentence with a bracket tag such as `[cheerfully]` or `[whispering]` and add `-m drama-3` to the command. Use this sparingly.
- Never print, log or repeat the contents of `~/.config/yomiage-tagvoice/config.json`.
```

If your agent sends HTTP requests instead of running commands, replace the command in the block with:

```markdown
    POST <address>/speak
    Authorization: Bearer <token>
    Content-Type: application/json; charset=utf-8

    {"text": "<what to say>", "category": "<tag>"}

  Use a timeout of 5 seconds and ignore the result.
```

and tell it where to find the address and token (for example the environment variables `YOMIAGE_TAGVOICE_URL` and `YOMIAGE_TAGVOICE_TOKEN`).

## Without a network route: a shared folder

Use this instead of steps 1 and 2 when the agent's machine cannot connect to the speaker machine at all. Messages travel as files through a sync service, so they arrive a little later than over HTTP.

1. **Pick a folder that is synced to the speaker machine.** For Google Drive: create a folder in Drive for this purpose only, and on the speaker machine install Drive for desktop so that the folder exists as a local folder. Any other sync service or a network share works the same way. Give write access to the agent's account and to nobody else: **anyone who can write to this folder can make the PC speak**.
2. **Turn the route on in the app.** In the **Shared folder** section of the window, press **Choose folder…**, select the local copy of that folder, and tick **Watch**. **Check every** sets how often the app looks (default 3 seconds; 1 second gains almost nothing).
3. **Let the agent write to the folder.**
   - If the folder is also synced or mounted on the agent's machine, use `speak.py` with the folder instead of an address and token: put `{"folder": "/path/to/the/folder"}` in `~/.config/yomiage-tagvoice/config.json`, or set `YOMIAGE_TAGVOICE_FOLDER`, or pass `--folder`. The command in the block of step 3 stays exactly the same.
   - If the agent can only reach the folder through an API or a connector (for example a Google Drive tool), tell it to create one JSON file per message there. The file name, the fields and the limits are in [AGENTS.md](../AGENTS.md#shared-folder-when-you-cannot-reach-the-app-over-the-network). In the block of step 3, replace the command with: "create a file named `YYYYMMDD-HHMMSS-<first 8 characters of the id>.json` in the shared folder, containing `{"id": "<a new UUID>", "text": "<what to say>", "category": "<tag>"}`. Do not wait for a result."
4. **Test it.** Send one message and check the history in the app: the Route column shows **Shared folder**.

The app speaks each file once, skips files older than 15 minutes, and deletes message files from the folder an hour after they were written (untick the checkbox in the app to keep them). Details: [README.md](../README.md#4-shared-folder-google-drive-and-the-like).

## 4. Options you may want

- **A different model per message**: `-m <model>` (or the `model` field) overrides the model set in the app for that message only. A common arrangement is a cheaper model as the app's default and `drama-3` only for lines with emotion tags.
- **A different voice per message**: `-v <reference_id>` (or the `voice` field).
- **Your own tags**: add them in the app with **Edit tags…**, then list the keys in the pasted block. A key the app does not know is filed under `other`, so nothing is lost if the two lists drift apart.
- **Several agents**: give each its own tag, and use the filter in the app to choose which ones you hear.
- **Environment variables instead of the config file**: set `YOMIAGE_TAGVOICE_URL` and `YOMIAGE_TAGVOICE_TOKEN` (or `YOMIAGE_TAGVOICE_FOLDER` for the shared folder). They take precedence over the file.
- **Commands**: the agent can also switch speech or one tag on and off, set the volume, stop playback and empty the queue: `speak.py --command set_enabled --value false`, `--command set_tag --tag chat --value true`, `--command set_volume --value 40`, `--command stop`, `--command clear_queue`. Nothing else can be changed this way. `--command get_status` changes nothing and prints how the app is set (speech on/off, each tag, volume, whether something is playing), which is the quickest way to see why a message was not spoken; it works over HTTP only. Over HTTP they always work (the token is the permission). Through a shared folder they work only after you tick **Allow commands from the shared folder** in the app: leave it unticked unless you trust everyone who can write to the folder, because a command can unmute a PC you muted. Tell the agent to send a command only when you ask for it. Details: [README, Commands](../README.md#commands-speech-onoff-tags-volume-stop-clear-queue).

## Troubleshooting

The labels below are the English ones; the app can also be shown in Japanese.

| What you see | Likely cause |
|---|---|
| `could not reach the app` | The app is not running, `ws_host` is still `127.0.0.1`, the address or port is wrong, or a firewall blocks it |
| `unauthorized` | The token in `config.json` does not match the app's. Copy it again |
| `queued ...` but no sound | Speech is off, the tag is unticked in the filter, or the volume is 0. The Status column of the history row shows why: "Filtered out", "Discarded (speech off)" or "Failed" |
| The history shows "Failed" | Fish Audio rejected the request: bad API key, unknown model or voice ID, or no credit left. The reason is in `logs/app.log` |
| `written ...` (shared folder) but nothing in the history | **Watch** is not ticked, the app watches a different folder, or the sync service has not delivered the file yet. Check that the file appears in the folder on the speaker machine. The words next to the checkbox in the Shared folder section show the state |
| A command sent through the shared folder changes nothing, and the history shows "Refused (not allowed)" | **Allow commands from the shared folder** is not ticked in the app. Tick it and send the command again; a refused command is not run later |
| `the app refused the message: unknown tag: ...` | `set_tag` named a tag key the app does not have. The keys are listed in **Edit tags…** |
| The file arrives but is not spoken, and the history has no row | The file was older than 15 minutes, larger than 64 KB, not valid JSON, or had an `id` that was already spoken. `logs/app.log` has a line starting with `shared:` that says which |
| Nothing arrives and nothing is printed | The command was run with `-q`. Run it once without `-q` to see the error |
