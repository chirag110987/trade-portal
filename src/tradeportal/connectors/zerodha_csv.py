"""Import Zerodha Console 'Tradebook' CSV files (equity) for trade history.

Download from console.zerodha.com -> Reports -> Tradebook -> Equity, one file
per financial year, and save them in data/zerodha/.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..models import Trade
from ..symbols import from_zerodha
from .base import dec

IST = timezone(timedelta(hours=5, minutes=30))


def _parse_time(row: dict) -> datetime:
    raw = (row.get("order_execution_time") or "").strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=IST)
        except ValueError:
            pass
    d = (row.get("trade_date") or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(d, fmt).replace(hour=15, minute=30, tzinfo=IST)
        except ValueError:
            pass
    raise ValueError(f"unrecognised date in row: trade_id={row.get('trade_id')}")


def read_tradebook(path: Path) -> list[Trade]:
    trades: list[Trade] = []
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [h.strip().lower().replace(" ", "_") for h in (reader.fieldnames or [])]
        for row in reader:
            if (row.get("segment") or "EQ").strip().upper() != "EQ":
                continue
            side = (row.get("trade_type") or "").strip().upper()
            if side not in ("BUY", "SELL"):
                continue
            sym = row["symbol"].strip()
            exch = (row.get("exchange") or "NSE").strip()
            trades.append(Trade(
                broker="zerodha",
                trade_id=f"{exch}-{row['trade_id'].strip()}",
                symbol=sym,
                yahoo_symbol=from_zerodha(sym, exch),
                side=side,  # type: ignore[arg-type]
                quantity=dec(row["quantity"]),
                price=dec(row["price"]),
                currency="INR",
                trade_time=_parse_time(row),
            ))
    return trades


def read_all(folder: Path) -> list[Trade]:
    out: list[Trade] = []
    for p in sorted(folder.glob("*.csv")):
        out.extend(read_tradebook(p))
    return out
