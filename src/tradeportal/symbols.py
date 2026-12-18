"""Map broker symbols to Yahoo Finance symbols (what Ghostfolio uses for prices)."""
from __future__ import annotations

CURRENCY_BY_SUFFIX = {"US": "USD", "HK": "HKD", "SG": "SGD", "SH": "CNY", "SZ": "CNY"}


def _us(sym: str) -> str:
    # BRK.B -> BRK-B on Yahoo
    return sym.replace(".", "-").upper()


def _hk(code: str) -> str:
    return f"{int(code):04d}.HK" if code.isdigit() else f"{code}.HK"


def from_longbridge(symbol: str) -> tuple[str, str]:
    """'AAPL.US' -> ('AAPL','USD'); '700.HK' -> ('0700.HK','HKD'); 'D05.SG' -> ('D05.SI','SGD')."""
    code, _, mkt = symbol.rpartition(".")
    mkt = mkt.upper()
    currency = CURRENCY_BY_SUFFIX.get(mkt, "USD")
    if mkt == "US":
        return _us(code), currency
    if mkt == "HK":
        return _hk(code), currency
    if mkt == "SG":
        return f"{code}.SI", currency
    if mkt == "SH":
        return f"{code}.SS", currency
    if mkt == "SZ":
        return f"{code}.SZ", currency
    return symbol, currency


def from_tiger(symbol: str, currency: str) -> str:
    currency = (currency or "").upper()
    if currency == "HKD":
        return _hk(symbol)
    if currency == "SGD":
        return f"{symbol}.SI"
    if currency in ("CNH", "CNY"):
        return f"{symbol}.SS" if symbol.startswith("6") else f"{symbol}.SZ"
    return _us(symbol)


def from_zerodha(tradingsymbol: str, exchange: str) -> str:
    suffix = ".BO" if (exchange or "").upper() == "BSE" else ".NS"
    return f"{tradingsymbol.upper()}{suffix}"
