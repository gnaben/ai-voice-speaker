#!/bin/sh
# macOS: registers a LaunchAgent that starts the app (minimized) when you log in.
# Run from the app folder:   sh install_launchagent.sh
# Remove it again with:      launchctl unload ~/Library/LaunchAgents/com.yomiage-tagvoice.app.plist
#                            rm ~/Library/LaunchAgents/com.yomiage-tagvoice.app.plist
# NOTE: written from Apple's documentation and not yet tried on a real Mac.
set -eu

LABEL="com.yomiage-tagvoice.app"
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

# Use the virtual environment in this folder if there is one, otherwise python3 from PATH.
PYTHON=""
for candidate in "$APP_DIR/.venv/bin/python3" "$APP_DIR/venv/bin/python3"; do
    if [ -x "$candidate" ]; then PYTHON="$candidate"; break; fi
done
if [ -z "$PYTHON" ]; then PYTHON="$(command -v python3)"; fi

mkdir -p "$HOME/Library/LaunchAgents" "$APP_DIR/logs"
cat > "$PLIST" <<PLIST_END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON</string>
        <string>$APP_DIR/app.py</string>
        <string>--minimized</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$APP_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>ProcessType</key>
    <string>Interactive</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
    <key>StandardErrorPath</key>
    <string>$APP_DIR/logs/launchagent.err.log</string>
</dict>
</plist>
PLIST_END

launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "Registered $LABEL"
echo "  plist:  $PLIST"
echo "  python: $PYTHON"
