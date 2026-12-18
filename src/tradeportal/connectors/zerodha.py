"""Zerodha Kite (India), read-only, via the official kiteconnect SDK.

Kite access tokens expire every day (~06:00 IST). We never automate the login
(no stored password / TOTP seed). Instead `tradeportal zerodha-login` opens
Kite's own login page; you log in there with your usual 2FA, Kite redirects to
a one-shot listener on 127.0.0.1, and we store only the day's access token.

Kite's API only returns *today's* trades. Older history comes from the
Console Tradebook CSVs you download (see zerodha_csv.py).
"""
from __future__ import annotations

import json
from datetime import datetime, time as dtime, timedelta, timezone

from ..models import Position, Snapshot, Trade
from ..readonly import ReadOnly
from ..secretstore import SecretError, has_secret, read_secret
from ..symbols import from_zerodha
from .base import Connector, dec

IST = timezone(timedelta(hours=5, minutes=30))
SESSION_SECRET = "zerodha_session"
READ_METHODS = {"holdings", "trades", "profile", "margins"}


def session_is_valid(created_at: datetime, now: datetime | None = None) -> bool:
    """A Kite token is valid until the next 06:00 IST after it was created."""
    now = (now or datetime.now(IST)).astimezone(IST)
    created = created_at.astimezone(IST)
    expiry_day = created.date() if created.time() < dtime(6, 0) else created.date() + timedelta(days=1)
    expiry = datetime.combine(expiry_day, dtime(6, 0), tzinfo=IST)
    return now < expiry


def load_access_token() -> str:
    if not has_secret(SESSION_SECRET):
        raise SecretError("No Zerodha session today. Run: .venv/bin/tradeportal zerodha-login")
    data = json.loads(read_secret(SESSION_SECRET))
    if not session_is_valid(datetime.fromisoformat(data["created_at"])):
        raise SecretError("Zerodha session expired (daily at 06:00 IST). Run: .venv/bin/tradeportal zerodha-login")
    return data["access_token"]


class ZerodhaConnector(Connector):
    name = "zerodha"

    def __init__(self) -> None:
        from kiteconnect import KiteConnect

        kite = KiteConnect(api_key=read_secret("zerodha_api_key"))
        kite.set_access_token(load_access_token())
        self._kite = ReadOnly(kite, READ_METHODS, "Zerodha")

    def positions(self) -> list[Position]:
        out: list[Position] = []
        for h in self._kite.holdings():
            qty = dec(h.get("quantity")) + dec(h.get("t1_quantity"))
            if qty == 0:
                continue
            out.append(Position(
                broker=self.name,
                symbol=h["tradingsymbol"],
                yahoo_symbol=from_zerodha(h["tradingsymbol"], h.get("exchange", "NSE")),
                quantity=qty,
                avg_cost=dec(h.get("average_price")),
                currency="INR",
                market_price=dec(h.get("last_price")),
            ))
        return out

    def todays_trades(self) -> list[Trade]:
        out: list[Trade] = []
        for t in self._kite.trades():
            ts = t.get("fill_timestamp") or t.get("exchange_timestamp") or datetime.now(IST)
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=IST)
            out.append(Trade(
                broker=self.name,
                trade_id=str(t["trade_id"]),
                symbol=t["tradingsymbol"],
                yahoo_symbol=from_zerodha(t["tradingsymbol"], t.get("exchange", "NSE")),
                side="BUY" if t["transaction_type"].upper() == "BUY" else "SELL",
                quantity=dec(t["quantity"]),
                price=dec(t["average_price"]),
                currency="INR",
                trade_time=ts,
            ))
        return out

    def test(self) -> str:
        return f"{len(self.positions())} holdings, {len(self.todays_trades())} trades today"

    def snapshot(self, since: datetime) -> Snapshot:
        return Snapshot(
            self.name, self.positions(), self.todays_trades(),
            ["Zerodha API gives today's trades only; import Console Tradebook CSVs for history"],
        )
