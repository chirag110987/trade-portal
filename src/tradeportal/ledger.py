"""Local ledger (SQLite, owner-only) of every trade seen and whether it was sent
to Ghostfolio. Makes the sync idempotent: re-running never duplicates, and it
is the normalized trade store that Option B's portal will read later."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .models import Trade
from .secretstore import PROJECT_ROOT

DB_PATH = Path(os.environ.get("TRADEPORTAL_DB", PROJECT_ROOT / "data" / "ledger.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS trades (
  uid          TEXT PRIMARY KEY,
  broker       TEXT NOT NULL,
  trade_id     TEXT NOT NULL,
  symbol       TEXT NOT NULL,
  yahoo_symbol TEXT NOT NULL,
  side         TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  quantity     TEXT NOT NULL,
  price        TEXT NOT NULL,
  currency     TEXT NOT NULL,
  fee          TEXT NOT NULL,
  trade_time   TEXT NOT NULL,
  source       TEXT NOT NULL,            -- api | csv | reconcile
  first_seen   TEXT NOT NULL,
  pushed_at    TEXT,                     -- NULL until accepted by Ghostfolio
  push_error   TEXT
);
CREATE INDEX IF NOT EXISTS ix_trades_broker ON trades(broker, yahoo_symbol);
"""


class Ledger:
    def __init__(self, path: Path = DB_PATH) -> None:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        new = not path.exists()
        self.db = sqlite3.connect(path)
        if new:
            os.chmod(path, 0o600)
        self.db.executescript(SCHEMA)

    def add(self, trades: list[Trade], source: str) -> int:
        now = datetime.now(timezone.utc).isoformat()
        before = self.db.total_changes
        self.db.executemany(
            "INSERT OR IGNORE INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL)",
            [(t.uid, t.broker, t.trade_id, t.symbol, t.yahoo_symbol, t.side, str(t.quantity),
              str(t.price), t.currency, str(t.fee), t.trade_time.isoformat(), source, now)
             for t in trades],
        )
        self.db.commit()
        return self.db.total_changes - before

    def pending(self, broker: str) -> list[Trade]:
        rows = self.db.execute(
            "SELECT broker,trade_id,symbol,yahoo_symbol,side,quantity,price,currency,trade_time,fee "
            "FROM trades WHERE broker=? AND pushed_at IS NULL ORDER BY trade_time", (broker,)).fetchall()
        return [Trade(broker=r[0], trade_id=r[1], symbol=r[2], yahoo_symbol=r[3], side=r[4],
                      quantity=Decimal(r[5]), price=Decimal(r[6]), currency=r[7],
                      trade_time=datetime.fromisoformat(r[8]), fee=Decimal(r[9])) for r in rows]

    def mark(self, uids: list[str], error: str | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        if error is None:
            self.db.executemany("UPDATE trades SET pushed_at=?, push_error=NULL WHERE uid=?", [(now, u) for u in uids])
        else:
            self.db.executemany("UPDATE trades SET push_error=? WHERE uid=?", [(error, u) for u in uids])
        self.db.commit()

    def net_quantity(self, broker: str) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for sym, side, qty in self.db.execute(
                "SELECT yahoo_symbol, side, quantity FROM trades WHERE broker=?", (broker,)):
            out[sym] = out.get(sym, Decimal(0)) + (Decimal(qty) if side == "BUY" else -Decimal(qty))
        return out

    def earliest(self, broker: str) -> str | None:
        r = self.db.execute("SELECT MIN(trade_time) FROM trades WHERE broker=? AND source!='reconcile'",
                            (broker,)).fetchone()
        return r[0][:10] if r and r[0] else None

    def count(self, broker: str) -> tuple[int, int]:
        total, pushed = self.db.execute(
            "SELECT COUNT(*), COUNT(pushed_at) FROM trades WHERE broker=?", (broker,)).fetchone()
        return total, pushed
