"""Broker-neutral data model shared by every connector (and later by Option B)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

Side = Literal["BUY", "SELL"]


@dataclass(frozen=True)
class Trade:
    broker: str            # "tiger" | "longbridge" | "zerodha"
    trade_id: str          # broker's unique id for this fill/order (used to de-duplicate)
    symbol: str            # broker-native symbol, e.g. "700.HK", "RELIANCE"
    yahoo_symbol: str      # market-data symbol Ghostfolio understands, e.g. "0700.HK"
    side: Side
    quantity: Decimal
    price: Decimal
    currency: str
    trade_time: datetime   # timezone-aware
    fee: Decimal = Decimal("0")
    name: str = ""

    @property
    def uid(self) -> str:
        return f"{self.broker}:{self.trade_id}"


@dataclass(frozen=True)
class Position:
    broker: str
    symbol: str
    yahoo_symbol: str
    quantity: Decimal
    avg_cost: Optional[Decimal]
    currency: str
    market_price: Optional[Decimal] = None
    name: str = ""


@dataclass
class Snapshot:
    """What one connector returns for one sync."""
    broker: str
    positions: list[Position] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
