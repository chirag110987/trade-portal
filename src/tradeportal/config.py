"""User settings, read from config/portal.toml (never committed; copy the example).

Everything here is non-secret. Credentials live only in secrets/ (see secretstore.py).
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .secretstore import PROJECT_ROOT

CONFIG_PATH = Path(os.environ.get("TRADEPORTAL_CONFIG", PROJECT_ROOT / "config" / "portal.toml"))
BROKERS = ("tiger", "longbridge", "zerodha")
TIGER_LICENSES = ("TBSG", "TBNZ", "TBHK", "TBAU", "TBUS")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    enabled: tuple[str, ...] = BROKERS
    ghostfolio_url: str = "http://127.0.0.1:3333"
    account_names: dict[str, str] = field(default_factory=lambda: {
        "tiger": "Tiger", "longbridge": "Longbridge", "zerodha": "Zerodha"})
    tiger_license: str = "TBSG"
    zerodha_callback_port: int = 8765
    sync_since: str = "2015-01-01"


def load(path: Path = CONFIG_PATH) -> Config:
    if not path.exists():
        return Config()
    with path.open("rb") as f:
        raw = tomllib.load(f)
    d = Config()
    enabled = tuple(raw.get("brokers", {}).get("enabled", d.enabled))
    unknown = set(enabled) - set(BROKERS)
    if unknown:
        raise ConfigError(f"unknown broker(s) in config: {sorted(unknown)}; supported: {BROKERS}")
    names = {**d.account_names, **raw.get("accounts", {})}
    lic = raw.get("tiger", {}).get("license", d.tiger_license).upper()
    if lic not in TIGER_LICENSES:
        raise ConfigError(f"tiger.license must be one of {TIGER_LICENSES}")
    return Config(
        enabled=enabled,
        ghostfolio_url=raw.get("ghostfolio", {}).get("url", d.ghostfolio_url),
        account_names=names,
        tiger_license=lic,
        zerodha_callback_port=int(raw.get("zerodha", {}).get("callback_port", d.zerodha_callback_port)),
        sync_since=str(raw.get("sync", {}).get("since", d.sync_since)),
    )
