#!/bin/bash
# Turn the daily job on/off (macOS launchd, runs as YOU, not root).
#   scripts/schedule.sh on [HH:MM]   default 07:30 local time (pick a time after your markets close)
#   scripts/schedule.sh off
#   scripts/schedule.sh status
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="local.tradeportal.daily"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

case "${1:-}" in
  on)
    t="${2:-07:30}"; h=$((10#${t%%:*})); m=$((10#${t##*:}))
    mkdir -p "$HOME/Library/LaunchAgents"
    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$ROOT/scripts/daily.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>$h</integer><key>Minute</key><integer>$m</integer></dict>
  <key>StandardOutPath</key><string>/dev/null</string>
  <key>StandardErrorPath</key><string>/dev/null</string>
  <key>Umask</key><integer>63</integer>
</dict></plist>
EOF
    chmod 600 "$PLIST"
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$PLIST"
    printf '✓ Daily sync + backup scheduled at %02d:%02d (if the Mac is asleep, it runs when it wakes).\n' "$h" "$m" ;;
  off)
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"; echo "✓ Daily job removed" ;;
  status)
    launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|last exit" || echo "not scheduled" ;;
  *) echo "Usage: scripts/schedule.sh on [HH:MM] | off | status"; exit 1 ;;
esac
