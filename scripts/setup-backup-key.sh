#!/bin/bash
# Create the backup key pair, protected by a passphrase YOU choose.
#   - public key  -> deploy/backup/age-recipient.txt  (used by daily backups, no prompt)
#   - private key -> deploy/backup/backup-key.age     (encrypted with your passphrase)
# The unencrypted private key exists only for a moment in a private temp folder
# and is shredded. Nothing secret is printed.
set -euo pipefail
umask 077
export PATH="/opt/homebrew/bin:$PATH"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$ROOT/deploy/backup"
mkdir -p "$DIR"

if [[ -f "$DIR/backup-key.age" && "${1:-}" != "--replace" ]]; then
  echo "✗ A backup key already exists. To replace it (old backups become unreadable): $0 --replace"
  exit 1
fi

TMP="$(mktemp -d)"; trap 'rm -P "$TMP"/* 2>/dev/null; rm -rf "$TMP"' EXIT
age-keygen -o "$TMP/key" 2>/dev/null

echo "Choose a strong passphrase for your backups (e.g. 5+ random words)."
echo "Save it in your password manager. Without it, backups cannot be restored."
echo
age -p -o "$DIR/backup-key.age.new" "$TMP/key"
age-keygen -y "$TMP/key" > "$DIR/age-recipient.txt.new"

mv -f "$DIR/backup-key.age.new" "$DIR/backup-key.age"
mv -f "$DIR/age-recipient.txt.new" "$DIR/age-recipient.txt"
chmod 600 "$DIR/backup-key.age" "$DIR/age-recipient.txt"
echo
echo "✓ Backup key created and protected by your passphrase."
echo "  Next: scripts/backup.sh && scripts/restore-check.sh"
