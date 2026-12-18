#!/bin/bash
# Rebuild the Python environment from scratch and audit it.
#   scripts/setup-venv.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
/opt/homebrew/bin/python3.12 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -e ".[dev]" pip-audit

# Security override: kiteconnect 5.2.2 pins autobahn==19.11.2, which has known
# vulnerabilities (PYSEC-2020-25, PYSEC-2026-4027). autobahn is only used by
# Kite's websocket ticker, which this project never uses (REST only), so we
# install the patched version. `pip check` will report the pin mismatch; that
# is expected.
.venv/bin/pip install -q --no-deps "autobahn>=26.7.1"

.venv/bin/pytest -q
.venv/bin/pip-audit --skip-editable && echo "✓ No known vulnerabilities"
