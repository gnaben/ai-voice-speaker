# Using yomiage-tagvoice from Muse (or any assistant that follows CLAUDE.md)

日本語版: [MUSE.ja.md](MUSE.ja.md)

This guide connects an AI assistant to yomiage-tagvoice so that what the assistant says to you is also spoken on your PC. It is written for Muse, but nothing here is specific to it: it works for any assistant that reads a `CLAUDE.md` instruction file and can run shell commands.

There are two machines in this guide:

- **the speaker PC**: the Windows PC or Mac that runs yomiage-tagvoice and has the speakers
- **the assistant's machine**: wherever the assistant runs its commands (a VM, a server, a container, or the same PC)

## 1. Let the assistant's machine reach the app

Skip this step if the assistant runs on the speaker PC itself.

On the speaker PC, open `settings.json`, set `ws_host` to the address the assistant's machine will connect to, and restart the app. Use the PC's address on a private, encrypted network such as a VPN or Tailscale. Read the [security notes](../README.md#security) before choosing `0.0.0.0`.

Then press トークンをコピー in the app window to copy the shared token.

## 2. Install the sender on the assistant's machine

Copy the single file [`client/speak.py`](../client/speak.py) to the assistant's machine. It needs Python 3.8 or later and nothing else.

```bash
mkdir -p ~/yomiage-tagvoice ~/.config/yomiage-tagvoice
cp speak.py ~/yomiage-tagvoice/speak.py
```

Store the address and token in a file only your user can read:

```bash
cat > ~/.config/yomiage-tagvoice/config.json <<'EOF'
{"url": "http://SPEAKER-PC-ADDRESS:8765", "token": "PASTE-THE-TOKEN-HERE"}
EOF
chmod 600 ~/.config/yomiage-tagvoice/config.json
```

Check that it works. You should hear the sentence on the speaker PC and see `queued ...` in the terminal:

```bash
python3 ~/yomiage-tagvoice/speak.py -c chat "Hello from the assistant's machine."
```

If it prints `could not reach the app`, the address, the port or the network is wrong. If it prints `unauthorized`, the token is wrong.

## 3. Tell the assistant to use it

Paste the block below into the assistant's `CLAUDE.md`. Adjust the tag list to match the tags you have in the app.

```markdown
## Speaking replies aloud (yomiage-tagvoice)

After you write a reply to the user, also send a spoken version of it to the user's PC speakers:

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

## 4. Options you may want

- **A different model per message**: `-m <model>` overrides the model set in the app for that message only. A common arrangement is a cheaper model as the app's default and `-m drama-3` only for lines with emotion tags.
- **A different voice per message**: `-v <reference_id>`.
- **Your own tags**: add them in the app with タグを編集…, then list the keys in the `CLAUDE.md` block. A key the app does not know is filed under `other`, so nothing is lost if the two lists drift apart.
- **Several assistants**: give each its own tag, and use the filter in the app to choose which ones you hear.
- **Environment variables instead of the config file**: set `YOMIAGE_TAGVOICE_URL` and `YOMIAGE_TAGVOICE_TOKEN`. They take precedence over the file.

## Troubleshooting

| What you see | Likely cause |
|---|---|
| `could not reach the app` | The app is not running, `ws_host` is still `127.0.0.1`, the address or port is wrong, or a firewall blocks it |
| `unauthorized` | The token in `config.json` does not match the app's. Copy it again |
| `queued ...` but no sound | Speech is off, the tag is unticked in the filter, or the volume is 0. The history row shows why (フィルタ除外 = filtered out, OFF中で破棄 = discarded while off, 失敗 = generation failed; the reason is in `logs\app.log`) |
| The app shows 失敗 (failed) | Fish Audio rejected the request: bad API key, unknown model or voice ID, or no credit left |
| Nothing arrives and nothing is printed | The command was run with `-q`. Run it once without `-q` to see the error |
