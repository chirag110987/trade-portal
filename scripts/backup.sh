#!/bin/bash
# Encrypted backup of everything needed to rebuild the portal:
#   - Ghostfolio database (pg_dump)
#   - local trade ledger (data/ledger.db)
#   - broker + Ghostfolio secrets (secrets/)
#   - Zerodha tradebook CSVs (data/zerodha/)
#
# Encrypted with `age` to a PUBLIC key (backup/age-recipient.txt). The matching
# PRIVATE key is kept OFF this Mac (password manager), so even if this Mac is
# compromised, old backups cannot be read. Nothing unencrypted touches disk
# outside a private temp folder that is wiped on exit.
#
#   scripts/backup.sh            -> data/backups/portal-YYYYmmdd-HHMMSS.tar.age
#   KEEP=30 scripts/backup.sh    -> keep the 30 newest (default 14)
set -euo pipefail
umask 077
export PATH="/opt/homebrew/bin:$PATH"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RECIPIENT_FILE="$ROOT/deploy/backup/age-recipient.txt"
OUT_DIR="$ROOT/data/backups"
KEEP="${KEEP:-14}"

command -v age >/dev/null || { echo "✗ age not installed: brew install age"; exit 1; }
[[ -s "$RECIPIENT_FILE" ]] || { echo "✗ Missing $RECIPIENT_FILE (see docs/SECURITY.md, Backups)"; exit 1; }
grep -q '^age1' "$RECIPIENT_FILE" || { echo "✗ $RECIPIENT_FILE must hold an age PUBLIC key (age1…)"; exit 1; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/portal"

# Ghostfolio DB (runs inside the container; password never on the command line)
if docker inspect -f '{{.State.Running}}' gf-postgres 2>/dev/null | grep -q true; then
  docker exec gf-postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner' \
    > "$WORK/portal/ghostfolio.sql"
else
  echo "⚠ Ghostfolio database not running: backing up files only"
fi

# Consistent copy of the SQLite ledger
if [[ -f "$ROOT/data/ledger.db" ]]; then
  "$ROOT/.venv/bin/python" -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d)" \
    "$ROOT/data/ledger.db" "$WORK/portal/ledger.db"
fi
cp -R "$ROOT/secrets" "$WORK/portal/secrets"
[[ -d "$ROOT/data/zerodha" ]] && cp -R "$ROOT/data/zerodha" "$WORK/portal/zerodha"

mkdir -p "$OUT_DIR" && chmod 700 "$OUT_DIR"
OUT="$OUT_DIR/portal-$(date +%Y%m%d-%H%M%S).tar.age"
tar -C "$WORK" -cf - portal | age -R "$RECIPIENT_FILE" -o "$OUT"
chmod 600 "$OUT"

# Retention
ls -1t "$OUT_DIR"/portal-*.tar.age 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r old; do rm -f "$old"; done

echo "✓ Encrypted backup: $(basename "$OUT") ($(du -h "$OUT" | cut -f1)), keeping newest $KEEP"
