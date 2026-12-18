"""Minimal Ghostfolio API client (self-hosted, localhost only)."""
from __future__ import annotations

import os
from urllib.parse import urlparse

import httpx

from . import config
from .models import Trade
from .secretstore import read_secret

BASE_URL = os.environ.get("GHOSTFOLIO_URL") or config.load().ghostfolio_url


class GhostfolioError(RuntimeError):
    pass


def _assert_local(url: str) -> None:
    # The security token must never be sent anywhere except this Mac.
    host = urlparse(url).hostname
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise GhostfolioError(f"Refusing to send credentials to non-local host {host!r}")


class Ghostfolio:
    def __init__(self, base_url: str = BASE_URL) -> None:
        _assert_local(base_url)
        self._http = httpx.Client(base_url=base_url, timeout=120, follow_redirects=False)
        r = self._http.post("/api/v1/auth/anonymous", json={"accessToken": read_secret("ghostfolio_token")})
        if r.status_code != 201 and r.status_code != 200:
            raise GhostfolioError(f"Ghostfolio login failed (HTTP {r.status_code}). Check secrets/ghostfolio_token")
        self._http.headers["Authorization"] = f"Bearer {r.json()['authToken']}"

    def accounts(self) -> dict[str, dict]:
        r = self._http.get("/api/v1/account")
        r.raise_for_status()
        return {a["name"]: a for a in r.json()["accounts"]}

    def activities(self, account_id: str) -> list[dict]:
        r = self._http.get("/api/v1/activities", params={"accounts": account_id, "take": 100000})
        r.raise_for_status()
        return [a for a in r.json()["activities"] if a.get("accountId") == account_id]

    def existing_comments(self, account_id: str) -> set[str]:
        """Comments of activities already in this account (each carries 'broker trade_id')."""
        return {a.get("comment") or "" for a in self.activities(account_id)}

    def delete_activity(self, activity_id: str) -> None:
        r = self._http.delete(f"/api/v1/activities/{activity_id}")
        r.raise_for_status()

    def import_activities(self, activities: list[dict], dry_run: bool) -> tuple[bool, str]:
        try:
            r = self._http.post("/api/v1/import", params={"dryRun": str(dry_run).lower()},
                                json={"activities": activities}, timeout=600)
        except httpx.TimeoutException:
            return False, "TIMEOUT"
        if r.status_code in (200, 201):
            return True, ""
        try:
            msg = r.json().get("message", r.text)
        except ValueError:
            msg = r.text
        if isinstance(msg, list):
            msg = "; ".join(map(str, msg))
        return False, f"HTTP {r.status_code}: {str(msg)[:300]}"


def to_activity(t: Trade, account_id: str, comment: str | None = None) -> dict:
    return {
        "accountId": account_id,
        "comment": comment or f"{t.broker} {t.trade_id}",
        "currency": t.currency,
        "dataSource": "YAHOO",
        "date": t.trade_time.isoformat(),
        "fee": float(t.fee),
        "quantity": float(t.quantity),
        "symbol": t.yahoo_symbol,
        "type": t.side,
        "unitPrice": float(t.price),
    }
