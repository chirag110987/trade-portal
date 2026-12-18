"""Sync broker trades into Ghostfolio.

  1. pull trades (API; plus Zerodha Tradebook CSVs from data/zerodha/)
  2. store them in the local ledger (data/ledger.db): idempotent, no duplicates
  3. compare broker holdings with the trade history and report any gaps
     (optionally add an "opening balance" BUY to close a gap: --reconcile)
  4. push not-yet-sent trades to Ghostfolio, one symbol at a time, each
     validated with a dry run first so one bad symbol can't block the rest
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from .ghostfolio import Ghostfolio, to_activity
from .ledger import Ledger
from .models import Trade
from .secretstore import PROJECT_ROOT

from . import config as _config

ACCOUNT_NAMES = _config.load().account_names  # Ghostfolio account per broker (config/portal.toml)


def _collect(broker: str, since: datetime):
    """Return (positions, [(trades, source)], warnings)."""
    from .cli import get_connector

    if broker == "zerodha":
        from .connectors.zerodha_csv import read_all

        csv_trades = read_all(PROJECT_ROOT / "data" / "zerodha")
        try:
            snap = get_connector("zerodha").snapshot(since)
            return snap.positions, [(snap.trades, "api"), (csv_trades, "csv")], snap.warnings
        except Exception as exc:  # noqa: BLE001  (expired session: still import CSVs)
            return None, [(csv_trades, "csv")], [f"live data skipped: {exc}"]
    snap = get_connector(broker).snapshot(since)
    return snap.positions, [(snap.trades, "api")], snap.warnings


def _reconcile(broker: str, positions, ledger: Ledger, since: datetime, apply: bool) -> list[str]:
    lines: list[str] = []
    if positions is None:
        return ["holdings check skipped (no live data)"]
    net = ledger.net_quantity(broker)
    earliest = ledger.earliest(broker)
    # With some history: the day before it starts. With none: today, so the
    # performance chart honestly starts now instead of inventing years of history.
    opening_day = (datetime.fromisoformat(earliest) - timedelta(days=1)) if earliest \
        else datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    new: list[Trade] = []
    for p in positions:
        gap = p.quantity - net.get(p.yahoo_symbol, Decimal(0))
        if gap == 0:
            continue
        if gap > 0 and apply and p.avg_cost:
            new.append(Trade(
                broker=broker, trade_id=f"reconcile-{p.yahoo_symbol}",
                symbol=p.symbol, yahoo_symbol=p.yahoo_symbol, side="BUY", quantity=gap,
                price=p.avg_cost, currency=p.currency,
                trade_time=opening_day.replace(tzinfo=opening_day.tzinfo or timezone.utc),
            ))
            lines.append(f"{p.yahoo_symbol}: added opening balance of {gap} @ avg cost")
        else:
            lines.append(f"{p.yahoo_symbol}: broker holds {p.quantity}, trade history gives "
                         f"{net.get(p.yahoo_symbol, Decimal(0))} (gap {gap})")
    held = {p.yahoo_symbol for p in positions}
    for sym, q in net.items():
        if sym not in held and q != 0:
            lines.append(f"{sym}: history gives {q} but broker shows none (sold before history start?)")
    if new:
        ledger.add(new, "reconcile")
    return lines


def _comment(t: Trade) -> str:
    if t.trade_id.startswith("reconcile-"):
        return f"{t.broker} {t.trade_id} (opening balance)"
    return f"{t.broker} {t.trade_id}"


def _push(broker: str, ledger: Ledger, gf: Ghostfolio, account_id: str, dry_run: bool):
    pending = ledger.pending(broker)
    # Safety net against duplicates: anything Ghostfolio already has (matched by the
    # 'broker trade_id' comment) is marked as sent instead of being imported again.
    present = gf.existing_comments(account_id)
    already = [t for t in pending if _comment(t) in present]
    if already and not dry_run:
        ledger.mark([t.uid for t in already])
    pending = [t for t in pending if _comment(t) not in present]

    by_symbol: dict[str, list[Trade]] = defaultdict(list)
    for t in pending:
        by_symbol[t.yahoo_symbol].append(t)
    ok_count, failures = 0, []
    for sym, trades in sorted(by_symbol.items()):
        acts = [to_activity(t, account_id, _comment(t)) for t in trades]
        ok, err = gf.import_activities(acts, dry_run=True)
        if ok and not dry_run:
            ok, err = gf.import_activities(acts, dry_run=False)
            if err == "TIMEOUT":  # Ghostfolio may have finished anyway: check before deciding
                now_present = gf.existing_comments(account_id)
                ok = all(_comment(t) in now_present for t in trades)
                err = "" if ok else "timed out; will retry on next sync"
        if ok:
            ok_count += len(trades)
            if not dry_run:
                ledger.mark([t.uid for t in trades])
        else:
            failures.append(f"{sym} ({len(trades)} trades): {err}")
            if not dry_run:
                ledger.mark([t.uid for t in trades], error=err)
    return len(pending), ok_count, failures


def remove_opening_balances(broker: str, assume_yes: bool) -> int:
    """Delete this broker's opening-balance activities from Ghostfolio and the ledger."""
    ledger = Ledger()
    gf = Ghostfolio()
    name = ACCOUNT_NAMES[broker]
    acc = gf.accounts().get(name)
    if not acc:
        print(f"✗ No Ghostfolio account named '{name}'")
        return 1
    targets = [a for a in gf.activities(acc["id"])
               if (a.get("comment") or "").startswith(f"{broker} reconcile-")]
    rows = ledger.db.execute("SELECT COUNT(*) FROM trades WHERE broker=? AND source='reconcile'", (broker,)).fetchone()[0]
    print(f"{name}: {len(targets)} opening-balance activities in Ghostfolio, {rows} in the local ledger.")
    print("Only opening balances are touched; real trades are kept.")
    if not targets and not rows:
        return 0
    if not assume_yes and input("Delete them? Type 'delete' to confirm: ").strip() != "delete":
        print("Cancelled. Nothing changed.")
        return 1
    for a in targets:
        gf.delete_activity(a["id"])
    ledger.db.execute("DELETE FROM trades WHERE broker=? AND source='reconcile'", (broker,))
    ledger.db.commit()
    print(f"✓ Removed {len(targets)} opening balances. Now add CSVs to data/{broker}/ and run: .venv/bin/tradeportal sync {broker}")
    return 0


def run(brokers: list[str], since: datetime, dry_run: bool, reconcile: bool) -> int:
    ledger = Ledger()
    gf = Ghostfolio()
    accounts = gf.accounts()
    exit_code = 0
    for broker in brokers:
        name = ACCOUNT_NAMES[broker]
        print(f"\n━━ {name} ━━")
        if name not in accounts:
            print(f"  ✗ No Ghostfolio account named '{name}'. Create it under Accounts, then re-run.")
            exit_code = 1
            continue
        try:
            positions, batches, warnings = _collect(broker, since)
        except Exception as exc:  # noqa: BLE001
            print(f"  ✗ could not read from broker: {type(exc).__name__}: {str(exc)[:200]}")
            exit_code = 1
            continue
        for trades, source in batches:
            added = ledger.add(trades, source)
            print(f"  {source:<4} {len(trades):>4} trades read, {added} new")
        earliest = ledger.earliest(broker)
        print(f"  history starts: {earliest or 'no trades found'}")
        for w in warnings:
            print(f"  note: {w}")

        has_csv = ledger.db.execute("SELECT 1 FROM trades WHERE broker=? AND source='csv' LIMIT 1", (broker,)).fetchone()
        has_opening = ledger.db.execute("SELECT 1 FROM trades WHERE broker=? AND source='reconcile' LIMIT 1", (broker,)).fetchone()
        if has_csv and has_opening:
            print("  ⚠ Trade history (CSV) AND opening balances both exist: holdings would be double-counted.")
            print(f"    Run: .venv/bin/tradeportal remove-opening-balances {broker}   then sync again.")
            exit_code = 1
            continue
        gaps = _reconcile(broker, positions, ledger, since, apply=reconcile and not dry_run)
        if gaps:
            print(f"  holdings vs history: {len(gaps)} difference(s)")
            for g in gaps:
                print(f"    - {g}")
        else:
            print("  holdings vs history: ✓ all match")

        pending, ok, failures = _push(broker, ledger, gf, accounts[name]["id"], dry_run)
        verb = "would import" if dry_run else "imported"
        print(f"  Ghostfolio: {verb} {ok} of {pending} pending trades")
        for f in failures:
            print(f"    ✗ {f}")
        if failures:
            exit_code = 1
        total, pushed = ledger.count(broker)
        print(f"  ledger: {total} trades known, {pushed} in Ghostfolio")
    return exit_code
