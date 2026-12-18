# Trade Portal

**One private, read-only view of all your brokerage accounts, self-hosted and open source.**

Have stocks spread across several brokers and countries? Trade Portal pulls your holdings and
trade history from each broker's official API into a single self-hosted
[Ghostfolio](https://github.com/ghostfolio/ghostfolio) dashboard on your own computer.
You keep placing trades in each broker's own app; **this portal can only read**.

| Supported broker | Region | Data |
|---|---|---|
| Tiger Brokers | SG, NZ, AU, HK, US entities | positions, full filled-order history |
| Longbridge | SG / HK | positions, execution history |
| Zerodha (Kite Connect) | India | holdings, today's trades, Console Tradebook CSV import |

More brokers welcome: see [Contributing](CONTRIBUTING.md).

## Why

- **Your keys never leave your machine.** No cloud service, no third-party aggregator.
- **Read-only by design.** Each connector is wrapped in an allow-list; order, cancel and transfer
  calls are blocked in code before any network request, and tests prove it.
- **Built security-first.** See the [security design](docs/SECURITY.md).

## How it works

```mermaid
flowchart LR
  T[Tiger API] --> C
  L[Longbridge API] --> C
  Z[Zerodha Kite API + Tradebook CSV] --> C
  C["Read-only connectors<br/>(allow-listed SDK calls)"] --> D[("Local ledger<br/>SQLite, de-duplicated")]
  D --> G["Ghostfolio<br/>127.0.0.1 only"]
  S["secrets/ (owner-only files)"] -.-> C
  D --> B["Encrypted backups (age)"]
```

1. **Connectors** read positions and trades through each broker's official SDK.
2. Trades are normalised into one format and stored in a **local ledger**, so re-running never
   creates duplicates.
3. The sync **checks holdings against trade history** and reports gaps (transfers, corporate
   actions, history older than the API returns).
4. Trades are pushed into **Ghostfolio**, one symbol at a time, each validated with a dry run first.
5. A daily job syncs and makes an **encrypted backup**.

## Security highlights

| Risk | What Trade Portal does |
|---|---|
| Portal used to trade or move money | Read-only allow-list around every broker client, with tests |
| Keys leaked from disk | One owner-only file per secret; the code refuses files others can read |
| Keys leaked via Git | `.gitignore` + pre-commit hook + **gitleaks** scan, locally and in CI |
| Dashboard reachable from your network | Ghostfolio bound to `127.0.0.1` only |
| Compromised container | Database and cache on an internal network with no internet; capabilities dropped; read-only filesystems; images pinned by digest |
| Daily-login brokers (Zerodha) | You log in on the broker's own page; passwords and TOTP are never stored or automated |
| Lost or stolen backups | Encrypted with age; the key is protected by your passphrase |

## Quick start

Full step-by-step guide, including getting API keys from each broker:
**[docs/SETUP.md](docs/SETUP.md)**.

```bash
git clone <this repo> trade-portal && cd trade-portal
scripts/setup-venv.sh                          # Python env + tests + vulnerability audit
cp config/portal.example.toml config/portal.toml
scripts/set-secret.sh tiger_id                 # …one per credential (hidden input)
scripts/init-ghostfolio-secrets.sh && scripts/ghostfolio.sh up
.venv/bin/tradeportal test all                 # read-only check, prints counts only
.venv/bin/tradeportal sync --dry-run           # preview
.venv/bin/tradeportal sync                     # import into Ghostfolio
```

## Everyday commands

```bash
scripts/ghostfolio.sh up | down | status | logs | check
.venv/bin/tradeportal zerodha-login        # once a day, for Zerodha
.venv/bin/tradeportal sync                 # safe to re-run
scripts/check-secrets.sh                   # status of credentials (never shows values)
scripts/backup.sh  /  scripts/restore-check.sh
scripts/schedule.sh on 07:30 | off | status
```

## Requirements

macOS (Apple Silicon or Intel) is what it's built and tested on. Linux should work for
everything except the `launchd` scheduler and notifications (use cron/systemd instead).
Everything used is open source: Homebrew, Colima, Docker CLI, Python, Ghostfolio, age, gitleaks.

## Roadmap

- [x] Read-only connectors, sync into Ghostfolio, encrypted backups, daily schedule
- [ ] Own web portal (single-user login with 2FA) reading the same ledger
- [ ] More brokers (Interactive Brokers, moomoo/Futu, Upstox, …)
- [ ] Fees for Longbridge executions; dividends and corporate actions

## Disclaimer

Not affiliated with, endorsed by or sponsored by Tiger Brokers, Longbridge, Zerodha or
Ghostfolio. Broker and product names are used only to describe compatibility.
This is not financial advice. You are responsible for your API keys and for complying with
your brokers' API terms. Use at your own risk; see the license for the full warranty disclaimer.

## License

[AGPL-3.0](LICENSE)
