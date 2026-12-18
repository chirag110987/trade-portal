"""Longbridge (SG), read-only, via the official longport SDK (API-key auth)."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from ..models import Position, Snapshot, Trade
from ..readonly import ReadOnly
from ..secretstore import read_secret
from ..symbols import from_longbridge
from .base import Connector, dec, windows, with_retry

READ_METHODS = {"stock_positions", "history_executions", "today_executions", "account_balance"}


class LongbridgeConnector(Connector):
    name = "longbridge"

    def __init__(self) -> None:
        from longport.openapi import Config, TradeContext

        cfg = Config.from_apikey(
            app_key=read_secret("longbridge_app_key"),
            app_secret=read_secret("longbridge_app_secret"),
            access_token=read_secret("longbridge_access_token"),
            enable_print_quote_packages=False,
        )
        self._ctx = ReadOnly(TradeContext(cfg), READ_METHODS, "Longbridge")

    def positions(self) -> list[Position]:
        out: list[Position] = []
        for channel in self._ctx.stock_positions().channels:
            for p in channel.positions:
                ysym, _ = from_longbridge(p.symbol)
                out.append(Position(
                    broker=self.name,
                    symbol=p.symbol,
                    yahoo_symbol=ysym,
                    quantity=dec(p.quantity),
                    avg_cost=dec(p.cost_price),
                    currency=p.currency,
                    name=p.symbol_name or "",
                ))
        return out

    def trades(self, since: datetime) -> tuple[list[Trade], list[str]]:
        trades: list[Trade] = []
        warnings: list[str] = []
        for start, end in windows(since):
            try:
                executions = with_retry(self._ctx.history_executions, start_at=start, end_at=end)
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"{start:%Y-%m-%d}..{end:%Y-%m-%d}: {type(exc).__name__}: {str(exc)[:120]}")
                continue
            for e in executions:
                side = str(e.side).rsplit(".", 1)[-1].upper()
                if side not in ("BUY", "SELL"):
                    continue
                ysym, cur = from_longbridge(e.symbol)
                ts = e.trade_done_at
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                trades.append(Trade(
                    broker=self.name,
                    trade_id=str(e.trade_id),
                    symbol=e.symbol,
                    yahoo_symbol=ysym,
                    side=side,  # type: ignore[arg-type]
                    quantity=dec(e.quantity),
                    price=dec(e.price),
                    currency=cur,
                    trade_time=ts,
                    fee=dec(0),  # fees aren't on executions; see order_detail if needed
                ))
            time.sleep(1.0)
        return trades, warnings

    def is_paper(self) -> bool:
        return any("paper" in (c.account_channel or "").lower()
                   for c in self._ctx.stock_positions().channels)

    def test(self) -> str:
        pos = self.positions()
        recent, _ = self.trades(datetime.now(timezone.utc) - timedelta(days=89))
        kind = "⚠ PAPER/DEMO account" if self.is_paper() else "live account"
        return f"{kind}: {len(pos)} positions, {len(recent)} executions in the last 90 days"

    def snapshot(self, since: datetime) -> Snapshot:
        trades, warnings = self.trades(since)
        return Snapshot(self.name, self.positions(), trades,
                        warnings + ["fees recorded as 0 (not included in Longbridge execution data)"])
