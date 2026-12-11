# Moving from ai-voice-speaker to yomiage-tagvoice

日本語版: [MIGRATION.ja.md](MIGRATION.ja.md)

The app was renamed in version 0.4.0, and since version 0.5.0 nothing under the old name is read. If you set the app or a sender up before the rename, do the steps below once. If you start fresh, you need none of this.

What changed:

| | Old | New |
|---|---|---|
| Repository | `gnaben/ai-voice-speaker` | `gnaben/yomiage-tagvoice` (the old address redirects) |
| Sender: environment variables | `AI_VOICE_SPEAKER_URL`, `AI_VOICE_SPEAKER_TOKEN` | `YOMIAGE_TAGVOICE_URL`, `YOMIAGE_TAGVOICE_TOKEN` |
| Sender: config file | `~/.config/ai-voice-speaker/config.json` | `~/.config/yomiage-tagvoice/config.json` |
| Windows autostart task | `AiVoiceSpeaker` | `YomiageTagvoice` |
| macOS LaunchAgent | `com.ai-voice-speaker.app` | `com.yomiage-tagvoice.app` |

What did **not** change: `settings.json` (including the token), `fish.env`, the history, the port, the HTTP and WebSocket addresses and the message format. A sender that posts the JSON itself, without `speak.py` or the variables above, needs no change.

## The machine that runs the app

### macOS

```sh
cd /path/to/your/clone                       # the folder that contains app.py

# 1. Remove the old LaunchAgent, if you had registered one
launchctl unload ~/Library/LaunchAgents/com.ai-voice-speaker.app.plist 2>/dev/null
rm -f ~/Library/LaunchAgents/com.ai-voice-speaker.app.plist

# 2. Point the clone at the new address and update it
git remote set-url origin https://github.com/gnaben/yomiage-tagvoice.git
git pull

# 3. Quit the app if it is running, then start it again
.venv/bin/python3 app.py
#    or, to start it at login under the new name:
sh install_launchagent.sh
```

Renaming the folder itself is optional. If you do rename it, run `sh install_launchagent.sh` again afterwards, because the LaunchAgent stores the folder's path.

### Windows

```powershell
cd C:\path\to\your\clone                     # the folder that contains app.py

# 1. Remove the old task, if you had registered one
Unregister-ScheduledTask -TaskName AiVoiceSpeaker -Confirm:$false -ErrorAction SilentlyContinue

# 2. Point the clone at the new address and update it
git remote set-url origin https://github.com/gnaben/yomiage-tagvoice.git
git pull

# 3. Close the app window, then register and start it under the new name
powershell -ExecutionPolicy Bypass -File .\install_task.ps1
Start-ScheduledTask -TaskName YomiageTagvoice
```

## Every machine that sends with `speak.py`

Do this on each sender (the agent's machine). macOS and Linux:

```sh
# 1. Config file: move it to the new folder
if [ -f ~/.config/ai-voice-speaker/config.json ]; then
    mkdir -p ~/.config/yomiage-tagvoice
    mv ~/.config/ai-voice-speaker/config.json ~/.config/yomiage-tagvoice/config.json
    chmod 600 ~/.config/yomiage-tagvoice/config.json
    rmdir ~/.config/ai-voice-speaker 2>/dev/null
fi

# 2. Environment variables: find where the old names are set...
grep -n "AI_VOICE_SPEAKER" ~/.zshrc ~/.zprofile ~/.bashrc ~/.bash_profile ~/.profile 2>/dev/null
#    ...and rename them in those files: AI_VOICE_SPEAKER_ -> YOMIAGE_TAGVOICE_

# 3. Replace speak.py with the current one from this repository
#    (if you keep it in ~/ai-voice-speaker/, move it to ~/yomiage-tagvoice/ as well)

# 4. Agent instructions: update the path and names in the block you pasted
grep -rn "ai-voice-speaker\|AI_VOICE_SPEAKER" ~/.claude/CLAUDE.md ./CLAUDE.md ./AGENTS.md ./GEMINI.md 2>/dev/null
```

Windows senders:

```powershell
$old = "$env:USERPROFILE\.config\ai-voice-speaker\config.json"
if (Test-Path $old) {
    New-Item -ItemType Directory -Force "$env:USERPROFILE\.config\yomiage-tagvoice" | Out-Null
    Move-Item $old "$env:USERPROFILE\.config\yomiage-tagvoice\config.json"
}
foreach ($n in 'URL', 'TOKEN') {             # user-level environment variables
    $v = [Environment]::GetEnvironmentVariable("AI_VOICE_SPEAKER_$n", 'User')
    if ($v) {
        [Environment]::SetEnvironmentVariable("YOMIAGE_TAGVOICE_$n", $v, 'User')
        [Environment]::SetEnvironmentVariable("AI_VOICE_SPEAKER_$n", $null, 'User')
    }
}
```

## Check that speech still works

Send one message from each sender, without `-q` so that errors are shown:

```sh
python3 ~/yomiage-tagvoice/speak.py -c chat "The move to the new name is done."
```

You should hear it and see `queued ...`. If you see `set YOMIAGE_TAGVOICE_URL and YOMIAGE_TAGVOICE_TOKEN, or create ...`, the sender is still configured under the old name: repeat the sender steps above.
