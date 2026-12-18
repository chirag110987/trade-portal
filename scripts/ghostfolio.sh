#!/bin/bash
# Manage the self-hosted Ghostfolio stack.
#   scripts/ghostfolio.sh up | down | status | logs | check
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE=(docker compose -f "$ROOT/deploy/option-a/docker-compose.yml")

need_secrets() {
  [[ -f "$ROOT/secrets/ghostfolio.env" ]] || {
    echo "✗ Missing secrets/ghostfolio.env. Run: scripts/init-ghostfolio-secrets.sh"; exit 1; }
}

case "${1:-}" in
  up)
    need_secrets
    colima status >/dev/null 2>&1 || { echo "Starting Colima…"; colima start; }
    "${COMPOSE[@]}" up -d
    echo "Waiting for Ghostfolio to become healthy (first start can take ~1-2 min)…"
    for _ in $(seq 1 60); do
      s=$(docker inspect -f '{{.State.Health.Status}}' ghostfolio 2>/dev/null || echo starting)
      [[ "$s" == "healthy" ]] && { echo "✓ Ghostfolio is up: http://127.0.0.1:3333"; exit 0; }
      sleep 5
    done
    echo "✗ Not healthy yet. See: scripts/ghostfolio.sh logs"; exit 1 ;;
  down)   "${COMPOSE[@]}" down ;;
  status) "${COMPOSE[@]}" ps ;;
  logs)   "${COMPOSE[@]}" logs --tail=100 "${2:-ghostfolio}" ;;
  check)
    echo "Published ports (should be 127.0.0.1 only):"
    docker ps --filter name=ghostfolio --filter name=gf- --format '  {{.Names}}: {{.Ports}}'
    echo "Postgres internet access (should FAIL):"
    if docker exec gf-postgres wget -q -T 5 -O /dev/null https://example.com 2>/dev/null; then
      echo "  ✗ postgres CAN reach the internet"; else echo "  ✓ blocked"; fi
    echo "Secrets file permissions (should be 600):"
    echo "  $(stat -f '%Lp' "$ROOT/secrets/ghostfolio.env")" ;;
  *) echo "Usage: scripts/ghostfolio.sh up|down|status|logs [service]|check"; exit 1 ;;
esac
