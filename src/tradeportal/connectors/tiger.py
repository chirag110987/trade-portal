"""Tiger Brokers, read-only, via the official tigeropen SDK.
The license (TBSG, TBNZ, TBAU, TBHK, TBUS) comes from config/portal.toml."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from ..models import Position, Snapshot, Trade
from ..readonly import ReadOnly
from ..secretstore import read_secret
from ..symbols import from_tiger
from .base import Connector, dec, windows, with_retry

READ_METHODS = {"get_positions", "get_filled_orders", "get_prime_assets", "get_assets", "get_managed_accounts"}


class TigerConnector(Connector):
    name = "tiger"

    def __init__(self, license: str | None = None) -> None:
        from .. import config
        license = license or config.load().tiger_license
        from tigeropen.common.consts import Language
        from tigeropen.tiger_open_config import TigerOpenClientConfig
        from tigeropen.trade.trade_client import TradeClient

        cfg = TigerOpenClientConfig()
        cfg.private_key = read_secret("tiger_private_key.pem")
        cfg.tiger_id = read_secret("tiger_id")
        cfg.account = read_secret("tiger_account")
        cfg.license = license
        cfg.language = Language.en_US
        self._account = cfg.account
        self._client = ReadOnly(TradeClient(cfg), READ_METHODS, "Tiger")

    # -- reads ---------------------------------------------------------------
    def positions(self) -> list[Position]:
        out: list[Position] = []
        for p in self._client.get_positions(account=self._account) or []:
            c = p.contract
            cur = getattr(c, "currency", "") or "USD"
            out.append(Position(
                broker=self.name,
                symbol=c.symbol,
                yahoo_symbol=from_tiger(c.symbol, cur),
                quantity=dec(getattr(p, "position_qty", None) or p.quantity),
                avg_cost=dec(p.average_cost) if p.average_cost is not None else None,
                currency=cur,
                market_price=dec(p.market_price) if p.market_price is not None else None,
                name=getattr(c, "name", "") or "",
            ))
        return out

    def trades(self, since: datetime) -> tuple[list[Trade], list[str]]:
        trades: list[Trade] = []
        warnings: list[str] = []
        for start, end in windows(since):
            try:
                orders = with_retry(
                    self._client.get_filled_orders,
                    account=self._account,
                    start_time=int(start.timestamp() * 1000),
                    end_time=int(end.timestamp() * 1000),
                ) or []
            except Exception as exc:  # noqa: BLE001  (one bad window must not stop the sync)
                warnings.append(f"{start:%Y-%m-%d}..{end:%Y-%m-%d}: {type(exc).__name__}: {str(exc)[:120]}")
                continue
            for o in orders:
                c = o.contract
                if getattr(c, "sec_type", "STK") not in ("STK", "ETF"):
                    warnings.append(f"skipped non-stock order {o.id} ({c.sec_type})")
                    continue
                if not o.filled:
                    continue
                cur = getattr(c, "currency", "") or "USD"
                ts = o.trade_time or o.order_time
                trades.append(Trade(
                    broker=self.name,
                    trade_id=str(o.id),
                    symbol=c.symbol,
                    yahoo_symbol=from_tiger(c.symbol, cur),
                    side="BUY" if str(o.action).upper() == "BUY" else "SELL",
                    # fractional shares come back as an integer plus a decimal scale
                    quantity=dec(o.filled).scaleb(-int(getattr(o, "filled_scale", 0) or 0)),
                    price=dec(o.avg_fill_price),
                    currency=cur,
                    trade_time=datetime.fromtimestamp(ts / 1000, tz=timezone.utc),
                    fee=abs(dec(o.commission)),
                    name=getattr(c, "name", "") or "",
                ))
            time.sleep(0.3)  # stay well under rate limits
        return trades, warnings

    # -- connector API -------------------------------------------------------
    def is_paper(self) -> bool:
        for a in self._client.get_managed_accounts() or []:
            if str(a.account) == str(self._account):
                return str(getattr(a, "account_type", "")).upper() == "PAPER"
        return len(str(self._account)) >= 15  # paper accounts use long numbers

    def test(self) -> str:
        pos = self.positions()
        recent, _ = self.trades(datetime.now(timezone.utc) - timedelta(days=89))
        kind = "⚠ PAPER/DEMO account" if self.is_paper() else "live account"
        return f"{kind}: {len(pos)} positions, {len(recent)} filled orders in the last 90 days"

    def snapshot(self, since: datetime) -> Snapshot:
        trades, warnings = self.trades(since)
        return Snapshot(self.name, self.positions(), trades, warnings)
