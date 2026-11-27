#!/bin/bash
set -euo pipefail

PROJECT_DIR="/Users/juankpino/Desktop/Radar Operacional AFP 2.0"
PLIST_PATH="$HOME/Library/LaunchAgents/cl.radarafp.daily.plist"

mkdir -p "$HOME/Library/LaunchAgents"
mkdir -p "$PROJECT_DIR/logs"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>cl.radarafp.daily</string>
  <key>WorkingDirectory</key>
  <string>$PROJECT_DIR</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PROJECT_DIR/.venv/bin/python</string>
    <string>$PROJECT_DIR/scripts/run_poc.py</string>
    <string>--mode</string>
    <string>live</string>
    <string>--send-email</string>
    <string>--email-to</string>
    <string>juan.pinol@afpcapital.cl</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>7</integer>
    <key>Minute</key>
    <integer>30</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>$PROJECT_DIR/logs/launchd_stdout.log</string>
  <key>StandardErrorPath</key>
  <string>$PROJECT_DIR/logs/launchd_stderr.log</string>
  <key>RunAtLoad</key>
  <false/>
</dict>
</plist>
EOF

launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"
echo "LaunchAgent instalado y cargado: $PLIST_PATH"
launchctl list | grep cl.radarafp.daily || true
