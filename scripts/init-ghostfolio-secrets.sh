#!/bin/bash
# Generate strong random secrets for Ghostfolio into secrets/ghostfolio.env.
# Refuses to overwrite an existing file (that would lock you out of the DB).
set -euo pipefail
umask 077

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/secrets/ghostfolio.env"

if [[ -e "$OUT" ]]; then
  echo "✗ $OUT already exists. Not overwriting it."
  exit 1
fi

mkdir -p "$ROOT/secrets" && chmod 700 "$ROOT/secrets"
rnd() { openssl rand -hex "$1"; }

PG_USER="gf_$(rnd 4)"
PG_DB="ghostfolio"
PG_PASS="$(rnd 32)"

cat > "$OUT" <<EOF
COMPOSE_PROJECT_NAME=ghostfolio
NODE_ENV=production

# Cache (internal network only)
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_PASSWORD=$(rnd 32)

# Database (internal network only)
POSTGRES_DB=$PG_DB
POSTGRES_USER=$PG_USER
POSTGRES_PASSWORD=$PG_PASS
DATABASE_URL=postgresql://$PG_USER:$PG_PASS@postgres:5432/$PG_DB?connect_timeout=300

# App signing keys
ACCESS_TOKEN_SALT=$(rnd 32)
JWT_SECRET_KEY=$(rnd 48)
EOF

chmod 600 "$OUT"
echo "✓ Generated $OUT (owner-only). Values were not printed."
