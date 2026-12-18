#!/bin/bash
# Save one broker credential into secrets/<name>, safely.
#
#   scripts/set-secret.sh tiger_id
#
# - Input is hidden and asked twice; a mismatch (e.g. a paste with a line
#   break in it) is rejected and nothing is written.
# - The value never appears on screen, in shell history, or in a process list.
# - The file is written owner-only (600) and replaced atomically.
# - Only the value's length is printed, never the value.
set -euo pipefail
umask 077

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SECRETS="$ROOT/secrets"

name="${1:-}"
case "$name" in
  tiger_id|tiger_account)
    rule='^[0-9]+$';            hint="digits only" ;;
  longbridge_app_key|longbridge_app_secret|longbridge_access_token|zerodha_api_key|zerodha_api_secret|ghostfolio_token)
    rule='^[^[:space:]]+$';     hint="no spaces or line breaks" ;;
  *)
    echo "Usage: scripts/set-secret.sh <name>"
    echo "Names: tiger_id tiger_account longbridge_app_key longbridge_app_secret"
    echo "       longbridge_access_token zerodha_api_key zerodha_api_secret ghostfolio_token"
    echo "(The Tiger private key is saved separately, see docs.)"
    exit 1 ;;
esac

mkdir -p "$SECRETS"
chmod 700 "$SECRETS"

read -rs -p "Enter $name ($hint): " v1; echo
read -rs -p "Enter it again to confirm: " v2; echo

if [[ "$v1" != "$v2" ]]; then
  unset v1 v2
  echo "✗ The two entries don't match. Nothing saved. Try again, typing (not pasting) if you can."
  exit 1
fi
unset v2

if [[ -z "$v1" || ! "$v1" =~ $rule ]]; then
  unset v1
  echo "✗ That doesn't look right for $name ($hint). Nothing saved."
  exit 1
fi

tmp="$(mktemp "$SECRETS/.${name}.XXXXXX")"
printf '%s' "$v1" > "$tmp"
len=${#v1}
unset v1
chmod 600 "$tmp"
mv -f "$tmp" "$SECRETS/$name"

echo "✓ Saved $name ($len characters, owner-only)."
