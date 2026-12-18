from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Iterator

from ..models import Snapshot

# Broker SDKs can log request details; keep them quiet so nothing sensitive
# ends up in terminal scrollback or log files.
for _name in ("tigeropen", "longport", "kiteconnect", "urllib3", "httpx"):
    logging.getLogger(_name).setLevel(logging.WARNING)


def windows(since: datetime, until: datetime | None = None, days: int = 89) -> Iterator[tuple[datetime, datetime]]:
    """Split [since, until] into <=90-day windows (broker history APIs cap the range)."""
    until = until or datetime.now(timezone.utc)
    start = since
    while start < until:
        end = min(start + timedelta(days=days), until)
        yield start, end
        start = end


def with_retry(fn, *args, attempts: int = 5, wait: float = 31.0, **kwargs):
    """Call a broker API, waiting out rate limits (HTTP 429 / 'rate limit')."""
    import time

    for i in range(attempts):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            msg = str(exc).lower()
            if i < attempts - 1 and ("429" in msg or "rate limit" in msg or "too many" in msg):
                time.sleep(wait)
                continue
            raise


def dec(value, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal(default)


class Connector:
    name: str = "base"

    def test(self) -> str:
        """One cheap read call. Returns a short human summary with counts only."""
        raise NotImplementedError

    def snapshot(self, since: datetime) -> Snapshot:
        raise NotImplementedError
