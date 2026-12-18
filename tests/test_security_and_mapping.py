import os
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

from tradeportal import secretstore, symbols
from tradeportal.connectors import longbridge, tiger, zerodha
from tradeportal.connectors.zerodha import IST, session_is_valid
from tradeportal.connectors.zerodha_csv import read_tradebook
from tradeportal.readonly import ReadOnly, ReadOnlyViolation


# ---------- read-only guard ----------
class FakeBrokerClient:
    def get_positions(self):
        return ["pos"]

    def place_order(self, *a, **k):
        raise AssertionError("must never be reached")

    submit_order = cancel_order = modify_order = place_order


def test_readonly_allows_listed_reads():
    c = ReadOnly(FakeBrokerClient(), {"get_positions"}, "Fake")
    assert c.get_positions() == ["pos"]


@pytest.mark.parametrize("method", ["place_order", "submit_order", "cancel_order", "modify_order", "anything"])
def test_readonly_blocks_everything_else(method):
    c = ReadOnly(FakeBrokerClient(), {"get_positions"}, "Fake")
    with pytest.raises(ReadOnlyViolation):
        getattr(c, method)


def test_readonly_cannot_be_modified_or_leak_client():
    c = ReadOnly(FakeBrokerClient(), {"get_positions"}, "Fake")
    with pytest.raises(ReadOnlyViolation):
        c._allowed = {"place_order"}
    assert "FakeBrokerClient" not in repr(c)


@pytest.mark.parametrize("allowed", [tiger.READ_METHODS, longbridge.READ_METHODS, zerodha.READ_METHODS])
def test_connector_allowlists_contain_no_trading_verbs(allowed):
    bad = ("order", "submit", "place", "cancel", "modify", "replace", "transfer", "withdraw")
    # get_filled_orders / today/history executions are reads; any write verb is not
    for m in allowed:
        assert not any(m.startswith(v) or m.startswith(f"{v}_") for v in bad), m
        assert not any(v in m for v in ("submit", "place", "cancel", "modify", "replace")), m


# ---------- secret store ----------
def test_secret_refused_when_world_readable(tmp_path, monkeypatch):
    d = tmp_path / "secrets"
    d.mkdir(mode=0o700)
    f = d / "k"
    f.write_text("v")
    os.chmod(f, 0o644)
    monkeypatch.setattr(secretstore, "SECRETS_DIR", d)
    with pytest.raises(secretstore.SecretError, match="readable by other users"):
        secretstore.read_secret("k")
    os.chmod(f, 0o600)
    assert secretstore.read_secret("k") == "v"


def test_secret_refused_when_folder_open(tmp_path, monkeypatch):
    d = tmp_path / "secrets"
    d.mkdir(mode=0o755)
    os.chmod(d, 0o755)
    (d / "k").write_text("v")
    os.chmod(d / "k", 0o600)
    monkeypatch.setattr(secretstore, "SECRETS_DIR", d)
    with pytest.raises(secretstore.SecretError):
        secretstore.read_secret("k")


def test_write_secret_is_owner_only(tmp_path, monkeypatch):
    d = tmp_path / "secrets"
    d.mkdir(mode=0o700)
    monkeypatch.setattr(secretstore, "SECRETS_DIR", d)
    secretstore.write_secret("tok", "abc")
    assert oct((d / "tok").stat().st_mode & 0o777) == "0o600"


# ---------- symbols ----------
@pytest.mark.parametrize("sym,expected", [
    ("AAPL.US", ("AAPL", "USD")),
    ("BRK.B.US", ("BRK-B", "USD")),
    ("700.HK", ("0700.HK", "HKD")),
    ("D05.SG", ("D05.SI", "SGD")),
])
def test_longbridge_symbols(sym, expected):
    assert symbols.from_longbridge(sym) == expected


def test_tiger_and_zerodha_symbols():
    assert symbols.from_tiger("00700", "HKD") == "0700.HK"
    assert symbols.from_tiger("D05", "SGD") == "D05.SI"
    assert symbols.from_tiger("NVDA", "USD") == "NVDA"
    assert symbols.from_zerodha("RELIANCE", "NSE") == "RELIANCE.NS"
    assert symbols.from_zerodha("RELIANCE", "BSE") == "RELIANCE.BO"


# ---------- zerodha daily token ----------
def test_zerodha_token_expires_at_6am_ist():
    made = datetime(2026, 12, 17, 9, 0, tzinfo=IST)
    assert session_is_valid(made, datetime(2026, 12, 17, 23, 0, tzinfo=IST))
    assert session_is_valid(made, datetime(2026, 12, 18, 5, 59, tzinfo=IST))
    assert not session_is_valid(made, datetime(2026, 12, 18, 6, 0, tzinfo=IST))
    early = datetime(2026, 12, 17, 5, 0, tzinfo=IST)
    assert not session_is_valid(early, datetime(2026, 12, 17, 6, 1, tzinfo=IST))


# ---------- zerodha tradebook CSV ----------
def test_tradebook_csv(tmp_path: Path):
    p = tmp_path / "tb.csv"
    p.write_text(
        "symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time\n"
        "INFY,INE009A01021,2025-04-02,NSE,EQ,EQ,buy,false,10,1500.5,111,1,2025-04-02T09:20:00\n"
        "NIFTY25APRFUT,,2025-04-02,NFO,FO,,buy,false,50,22000,112,2,2025-04-02T09:21:00\n"
        "INFY,INE009A01021,2025-05-02,BSE,EQ,EQ,sell,false,4,1600,113,3,2025-05-02T10:00:00\n"
    )
    t = read_tradebook(p)
    assert len(t) == 2  # F&O row skipped
    assert t[0].side == "BUY" and t[0].quantity == Decimal("10") and t[0].yahoo_symbol == "INFY.NS"
    assert t[1].side == "SELL" and t[1].yahoo_symbol == "INFY.BO"
    assert t[0].trade_time.tzinfo is not None
    assert t[0].uid != t[1].uid
