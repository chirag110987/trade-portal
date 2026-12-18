"""Command line entry point.

  tradeportal test tiger|longbridge|zerodha|all   one read-only call; prints counts only
  tradeportal zerodha-login                        daily Kite login (opens your browser)
"""
from __future__ import annotations

import argparse
import sys

from .secretstore import SecretError


def get_connector(name: str):
    if name == "tiger":
        from .connectors.tiger import TigerConnector
        return TigerConnector()
    if name == "longbridge":
        from .connectors.longbridge import LongbridgeConnector
        return LongbridgeConnector()
    if name == "zerodha":
        from .connectors.zerodha import ZerodhaConnector
        return ZerodhaConnector()
    raise SystemExit(f"unknown broker: {name}")


def _safe_error(exc: Exception) -> str:
    """Show the error type and a trimmed message, never a full SDK dump."""
    msg = str(exc).replace("\n", " ")
    return f"{type(exc).__name__}: {msg[:200]}"


def cmd_test(brokers: list[str]) -> int:
    failed = 0
    for b in brokers:
        try:
            summary = get_connector(b).test()
            print(f"✓ {b:<11} connected: {summary}")
        except SecretError as exc:
            failed += 1
            print(f"✗ {b:<11} {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"✗ {b:<11} {_safe_error(exc)}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tradeportal")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("test", help="test read-only access to a broker")
    t.add_argument("broker", choices=["tiger", "longbridge", "zerodha", "all"])
    sub.add_parser("zerodha-login", help="daily Zerodha login via Kite's own page")
    s = sub.add_parser("sync", help="sync trades into Ghostfolio")
    s.add_argument("broker", nargs="?", default="all", choices=["tiger", "longbridge", "zerodha", "all"])
    s.add_argument("--since", default=None, help="earliest trade date to fetch (YYYY-MM-DD; default from config)")
    s.add_argument("--dry-run", action="store_true", help="validate only; send nothing to Ghostfolio")
    s.add_argument("--reconcile", action="store_true",
                   help="add an opening-balance BUY where holdings exceed the trade history")
    r = sub.add_parser("remove-opening-balances", help="delete opening-balance entries (before loading CSV history)")
    r.add_argument("broker", choices=["tiger", "longbridge", "zerodha"])
    r.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    args = p.parse_args(argv)

    from . import config
    try:
        cfg = config.load()
    except config.ConfigError as exc:
        print(f"✗ config/portal.toml: {exc}")
        return 1

    if args.cmd == "remove-opening-balances":
        from .sync import remove_opening_balances
        return remove_opening_balances(args.broker, args.yes)

    if args.cmd == "sync":
        from datetime import datetime, timezone

        from .sync import run as sync_run
        brokers = list(cfg.enabled) if args.broker == "all" else [args.broker]
        since = datetime.fromisoformat(args.since or cfg.sync_since).replace(tzinfo=timezone.utc)
        try:
            return sync_run(brokers, since, args.dry_run, args.reconcile)
        except SecretError as exc:
            print(f"✗ {exc}")
            return 1

    if args.cmd == "test":
        brokers = list(cfg.enabled) if args.broker == "all" else [args.broker]
        return cmd_test(brokers)
    if args.cmd == "zerodha-login":
        from .zerodha_login import run
        return run()
    return 2


if __name__ == "__main__":
    sys.exit(main())
