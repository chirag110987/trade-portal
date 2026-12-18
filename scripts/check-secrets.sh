#!/bin/bash
# Report which credentials exist, their permissions and length.
# Never prints any secret value.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
S="$ROOT/secrets"

printf '%-28s %-8s %-6s %s\n' "SECRET" "STATUS" "PERMS" "LENGTH"
dir_perm=$(stat -f '%Lp' "$S" 2>/dev/null || echo "---")
for n in tiger_id tiger_account tiger_private_key.pem \
         longbridge_app_key longbridge_app_secret longbridge_access_token \
         zerodha_api_key zerodha_api_secret ghostfolio_token; do
  f="$S/$n"
  if [[ -f "$f" ]]; then
    perm=$(stat -f '%Lp' "$f")
    size=$(wc -c < "$f" | tr -d ' ')
    status="ok"
    [[ "$perm" != "600" ]] && status="PERMS!"
    [[ "$size" == "0" ]] && status="EMPTY!"
    printf '%-28s %-8s %-6s %s\n' "$n" "$status" "$perm" "$size"
  else
    printf '%-28s %-8s %-6s %s\n' "$n" "missing" "-" "-"
  fi
done
echo
[[ "$dir_perm" == "700" ]] && echo "secrets/ folder: 700 (owner-only) ✓" || echo "secrets/ folder: $dir_perm  ✗ run: chmod 700 secrets"
