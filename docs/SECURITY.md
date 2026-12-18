# Trade Portal: Security Design & Checklist

A self-hosted, **read-only** portfolio view over Tiger Brokers, Longbridge and Zerodha,
shown in Ghostfolio. Everything is open source and runs on your own computer.

## Threat model (what we defend against)

| Threat | Defence |
|---|---|
| Someone uses the portal to place trades or move money | Connectors are wrapped in a **read-only allow-list** (`src/tradeportal/readonly.py`); order/cancel/transfer calls raise before any network request. Tested in `tests/`. Trades are only ever placed in the brokers' own apps. |
| API keys leak from disk | One file per secret in `secrets/` (folder `700`, files `600`); code **refuses** to read a secret others can read; FileVault encrypts the disk. |
| API keys leak via Git | `.gitignore` + a **pre-commit hook** that blocks `secrets/`, `data/`, keys, `.env`, and runs **gitleaks** (fails closed if gitleaks is missing). |
| Keys leak via screen, shell history, logs, chat | Secrets entered only via `scripts/set-secret.sh` (hidden, typed twice, never echoed); SDK loggers silenced; errors truncated; test output shows counts only. |
| Someone on your Wi-Fi/LAN opens the portal | Ghostfolio binds to **127.0.0.1 only**; macOS firewall + stealth mode on. |
| A compromised container reaches the internet / your files | Postgres & Redis on an **internal network** (no internet, no host ports); all Linux capabilities dropped; read-only root FS; `no-new-privileges`; memory/PID limits; Colima mounts **only** this project folder. |
| Tampered / surprise container images | Images pinned to **version + sha256 digest**. |
| Vulnerable Python dependencies | Exact versions pinned; `pip-audit` clean (`scripts/setup-venv.sh`). |
| Ghostfolio token sent to the wrong host | Client refuses any host other than localhost (tested). |
| Strangers sign up on your Ghostfolio | Sign-up disabled after creating the admin account. |
| Forged Zerodha login callback | Random `state` value checked with constant-time compare; listener on 127.0.0.1, one request, 5-min timeout. Zerodha password/TOTP are **never** stored or automated. |
| Loss of data / computer | Daily **age-encrypted** backups; copy them to an external drive. |
| Stolen backup file | Useless without your backup passphrase (the private key is stored encrypted with it). |

## Credentials inventory & rotation

| Secret | Where it comes from | Rotate / renew |
|---|---|---|
| `tiger_private_key.pem`, `tiger_id`, `tiger_account` | developer.itigerup.com/profile | Regenerate the key yearly, or immediately if exposed |
| `longbridge_app_key`, `_app_secret`, `_access_token` | open.longbridge.com (live account, not paper) | Token expires ~3 months: renew before expiry |
| `zerodha_api_key`, `zerodha_api_secret` | developers.kite.trade | Regenerate secret yearly |
| `zerodha_session` | `tradeportal zerodha-login` | Expires daily 06:00 IST (automatic) |
| `ghostfolio_token` | Ghostfolio account (security token) | Rotate in Ghostfolio if exposed |
| `ghostfolio.env` | `scripts/init-ghostfolio-secrets.sh` | Generated; don't edit |
| Backup passphrase | `scripts/setup-backup-key.sh` | Only in your password manager; it unlocks `deploy/backup/backup-key.age` |

Check status any time (lengths/permissions only, never values): `scripts/check-secrets.sh`

## If you think a key is exposed (incident steps)

1. **Revoke at the broker first**: Tiger: regenerate the RSA key; Longbridge: reset the token/secret; Zerodha: regenerate the API secret.
2. Save the new values with `scripts/set-secret.sh <name>`.
3. Check the broker's order history and statements for anything you didn't do.
4. `scripts/check-secrets.sh` and `.venv/bin/tradeportal test all`.

## Backups

- Created daily by `scripts/daily.sh` → `data/backups/portal-*.tar.age` (14 kept).
- Contents: Ghostfolio DB dump, ledger, secrets, Zerodha CSVs. Encrypted to the public key in
  `deploy/backup/age-recipient.txt` (no prompt needed). The private key is stored in
  `deploy/backup/backup-key.age`, encrypted with your passphrase (scrypt).
- **Test a backup every few months:** `scripts/restore-check.sh` (type your passphrase when asked).
- For off-Mac safety, copy `data/backups/` to an external drive now and then. It's already encrypted.

## Routine

| When | What |
|---|---|
| Daily (automatic, `scripts/schedule.sh on HH:MM`) | sync all brokers + encrypted backup (`scripts/schedule.sh status`) |
| Days you want Zerodha data | `.venv/bin/tradeportal zerodha-login` (check the address bar shows kite.zerodha.com) |
| Monthly | `scripts/setup-venv.sh` (rebuild + audit) and update pinned image digests |
| Every ~3 months | Renew the Longbridge token; run `scripts/restore-check.sh` |

## Known limitations

- Longbridge executions carry no fees (recorded as 0). Zerodha fees aren't in the tradebook.
- Kite's API returns only today's trades: older Zerodha history needs Console Tradebook CSVs.
- Zerodha holdings are currently **opening balances** (dated the day they were added). To switch to
  real history: `tradeportal remove-opening-balances zerodha`, add CSVs, `tradeportal sync zerodha`.
- `kiteconnect` pins a vulnerable `autobahn`; we override it (used only by the unused websocket ticker).
