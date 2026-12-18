from datetime import datetime, timezone
from decimal import Decimal

import pytest

from tradeportal import ghostfolio
from tradeportal.ledger import Ledger
from tradeportal.models import Position, Trade
from tradeportal.sync import _reconcile


def T(tid, side="BUY", qty="10", sym="AAPL"):
    return Trade(broker="tiger", trade_id=tid, symbol=sym, yahoo_symbol=sym, side=side,
                 quantity=Decimal(qty), price=Decimal("100"), currency="USD",
                 trade_time=datetime(2024, 1, 2, tzinfo=timezone.utc))


def test_ledger_is_idempotent(tmp_path):
    lg = Ledger(tmp_path / "l.db")
    assert lg.add([T("1"), T("2")], "api") == 2
    assert lg.add([T("1"), T("2"), T("3")], "api") == 1   # re-run adds only the new one
    assert len(lg.pending("tiger")) == 3
    lg.mark(["tiger:1", "tiger:2"])
    assert [t.trade_id for t in lg.pending("tiger")] == ["3"]
    assert oct((tmp_path / "l.db").stat().st_mode & 0o777) == "0o600"


def test_net_quantity_and_reconcile(tmp_path):
    lg = Ledger(tmp_path / "l.db")
    lg.add([T("1", "BUY", "10"), T("2", "SELL", "4")], "api")
    assert lg.net_quantity("tiger")["AAPL"] == Decimal("6")
    pos = [Position("tiger", "AAPL", "AAPL", Decimal("9"), Decimal("90"), "USD")]
    since = datetime(2015, 1, 1, tzinfo=timezone.utc)
    report = _reconcile("tiger", pos, lg, since, apply=False)
    assert "gap 3" in report[0]
    _reconcile("tiger", pos, lg, since, apply=True)
    assert lg.net_quantity("tiger")["AAPL"] == Decimal("9")
    assert _reconcile("tiger", pos, lg, since, apply=True) == []   # stable on re-run


def test_opening_balance_without_history_is_dated_today(tmp_path):
    lg = Ledger(tmp_path / "l.db")
    pos = [Position("zerodha", "INFY", "INFY.NS", Decimal("5"), Decimal("1500"), "INR")]
    _reconcile("zerodha", pos, lg, datetime(2015, 1, 1, tzinfo=timezone.utc), apply=True)
    (t,) = lg.pending("zerodha")
    assert t.trade_time.date() == datetime.now(timezone.utc).date()
    assert t.quantity == Decimal("5") and t.price == Decimal("1500")


@pytest.mark.parametrize("url", ["http://evil.example.com", "https://ghostfol.io", "http://192.168.1.5:3333"])
def test_ghostfolio_token_never_sent_off_machine(url):
    with pytest.raises(ghostfolio.GhostfolioError):
        ghostfolio._assert_local(url)


def test_activity_shape():
    a = ghostfolio.to_activity(T("9"), "acc-1")
    assert a["type"] == "BUY" and a["dataSource"] == "YAHOO" and a["accountId"] == "acc-1"
    assert a["date"].startswith("2024-01-02")
