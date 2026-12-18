#!/bin/bash
# Daily job (run by launchd): start the stack if needed, sync, back up, notify.
# Output goes to data/logs/daily.log (owner-only). No secrets are ever logged.
set -uo pipefail
umask 077
export PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$ROOT/data/logs"; mkdir -p "$LOG_DIR"; chmod 700 "$LOG_DIR"
LOG="$LOG_DIR/daily.log"
exec >>"$LOG" 2>&1
echo; echo "===== $(date '+%Y-%m-%d %H:%M:%S %Z') ====="

notify() { osascript -e "display notification \"$2\" with title \"Trade Portal\" subtitle \"$1\"" >/dev/null 2>&1 || true; }

colima status >/dev/null 2>&1 || colima start
"$ROOT/scripts/ghostfolio.sh" up || { notify "Sync failed" "Ghostfolio did not start. See data/logs/daily.log"; exit 1; }

out="$("$ROOT/.venv/bin/tradeportal" sync 2>&1)"; rc=$?
echo "$out"
if grep -q "Zerodha session" <<<"$out"; then
  notify "Zerodha login needed" "Run: .venv/bin/tradeportal zerodha-login"
fi
[[ $rc -ne 0 ]] && notify "Sync had problems" "See data/logs/daily.log"

"$ROOT/scripts/backup.sh" || notify "Backup failed" "See data/logs/daily.log"

# keep the log small
tail -n 5000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
