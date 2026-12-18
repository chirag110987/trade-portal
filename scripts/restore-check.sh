#!/bin/bash
# Prove a backup can be decrypted and is complete, WITHOUT restoring it.
# Asks for your backup passphrase (typed into age directly, never saved).
#   scripts/restore-check.sh [data/backups/portal-....tar.age]
set -euo pipefail
umask 077
export PATH="/opt/homebrew/bin:$PATH"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
KEYFILE="$ROOT/deploy/backup/backup-key.age"
FILE="${1:-$(ls -1t "$ROOT"/data/backups/portal-*.tar.age | head -1)}"

[[ -f "$KEYFILE" ]] || { echo "✗ No backup key. Run: scripts/setup-backup-key.sh"; exit 1; }

TMP="$(mktemp -d)"; trap 'rm -P "$TMP"/* 2>/dev/null; rm -rf "$TMP"' EXIT
echo "Enter your backup passphrase:"
age -d -o "$TMP/key" "$KEYFILE"

echo "Contents of $(basename "$FILE"):"
age -d -i "$TMP/key" "$FILE" | tar -tf - | sed 's/^/  /'
echo "✓ Backup decrypts and lists correctly."
