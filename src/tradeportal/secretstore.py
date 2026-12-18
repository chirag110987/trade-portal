"""Load credentials from the owner-only secrets/ folder.

Security rules enforced here:
  * secrets live in files, one value per file, never in code, env files in git, or logs
  * a file readable by group/others is REFUSED (fix with: chmod 600 secrets/*)
  * the folder itself must be owner-only (700)
  * values are never printed; errors name the file, never the content
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SECRETS_DIR = Path(os.environ.get("TRADEPORTAL_SECRETS", PROJECT_ROOT / "secrets"))


class SecretError(RuntimeError):
    pass


def _check_private(path: Path, want_dir: bool = False) -> None:
    st = path.stat()
    if st.st_uid != os.getuid():
        raise SecretError(f"{path} is not owned by you")
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        fix = "chmod 700" if want_dir else "chmod 600"
        raise SecretError(f"{path} is readable by other users. Fix: {fix} '{path}'")


def read_secret(name: str) -> str:
    _check_private(SECRETS_DIR, want_dir=True)
    path = SECRETS_DIR / name
    if not path.is_file():
        raise SecretError(f"Missing secret '{name}'. Save it with: scripts/set-secret.sh {name}")
    _check_private(path)
    value = path.read_text(encoding="utf-8").strip()
    if not value:
        raise SecretError(f"Secret '{name}' is empty")
    return value


def has_secret(name: str) -> bool:
    return (SECRETS_DIR / name).is_file()


def write_secret(name: str, value: str) -> None:
    """Atomically write an owner-only secret (used for the daily Zerodha token)."""
    SECRETS_DIR.mkdir(mode=0o700, exist_ok=True)
    _check_private(SECRETS_DIR, want_dir=True)
    tmp = SECRETS_DIR / f".{name}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(value)
    os.replace(tmp, SECRETS_DIR / name)


def read_json_secret(name: str) -> dict:
    return json.loads(read_secret(name))
