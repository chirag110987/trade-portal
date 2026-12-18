# Setup guide

Seven steps, about an hour in total (plus any wait for broker API approval). Every tool is
open source. Commands are for macOS; run them in the **Terminal app**.

> **Golden rule:** never paste a key, secret, token, passphrase or account number into a chat,
> issue, email or screenshot. Credentials go into `secrets/` only, through hidden prompts.

---

## Step 1: Secure the computer

```bash
fdesetup status                                   # disk encryption: should say "FileVault is On"
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setstealthmode on
```

If FileVault is off, turn it on in **System Settings → Privacy & Security → FileVault**.

Install [Homebrew](https://brew.sh) (BSD-2), then turn off its analytics:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew analytics off
```

## Step 2: Install the tools

```bash
brew install colima docker docker-compose python@3.12 git gitleaks age
mkdir -p ~/.docker && [ -f ~/.docker/config.json ] || \
  echo '{ "cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins"] }' > ~/.docker/config.json
```

Get the code, then start Colima (an open-source Docker Desktop replacement), sharing **only**
the project folder with containers:

```bash
git clone <this repo> trade-portal && cd trade-portal
colima start --cpu 2 --memory 4 --disk 30 --vm-type vz --mount-type virtiofs --mount "$PWD:w"
scripts/setup-venv.sh                       # Python env, tests, vulnerability audit
git config core.hooksPath scripts/git-hooks # blocks commits containing secrets
cp config/portal.example.toml config/portal.toml
```

## Step 3: Get read-only API credentials

Every credential is saved with `scripts/set-secret.sh <name>`: hidden input, asked twice
(catches broken pastes), owner-only file. Check the result any time with
`scripts/check-secrets.sh`, which shows lengths only, never values.

### Tiger Brokers

1. Sign in at the Developer Center (`developer.itigerup.com/profile`, typed yourself) and accept the API agreement.
2. Generate the key pair there and copy the **PKCS#1 private key**:
   ```bash
   umask 077 && pbpaste > secrets/tiger_private_key.pem && pbcopy < /dev/null
   ```
3. Save the **number** labelled `tiger_id`, and your **live** account number:
   ```bash
   scripts/set-secret.sh tiger_id
   scripts/set-secret.sh tiger_account
   ```
4. Set `[tiger] license` in `config/portal.toml` to your entity (`TBSG`, `TBNZ`, `TBAU`, `TBHK`, `TBUS`).

**Common mistakes:** saving the license code (e.g. `TBSG`) as the `tiger_id`; saving the long
(about 17-digit) **paper** account instead of the live one. `tradeportal test tiger` tells you
if you're on a paper account.

### Longbridge

1. Sign in to the OpenAPI developer centre (`open.longbridge.com`) and enable OpenAPI.
2. Make sure you're on your **live** account, not the paper-trading one, then copy App Key,
   App Secret and Access Token:
   ```bash
   scripts/set-secret.sh longbridge_app_key
   scripts/set-secret.sh longbridge_app_secret
   scripts/set-secret.sh longbridge_access_token
   ```
3. The token expires after about 3 months; set a reminder to renew it.

### Zerodha (Kite Connect)

1. Create an app at `developers.kite.trade` (the Personal type is enough for portfolio data).
2. Set the Redirect URL to `http://127.0.0.1:8765/zerodha/callback` (match `callback_port` in config).
3. Save the key and secret:
   ```bash
   scripts/set-secret.sh zerodha_api_key
   scripts/set-secret.sh zerodha_api_secret
   ```
4. Kite's API returns only **today's** trades. For history, download **Console → Reports →
   Tradebook → Equity** as CSV, one file per financial year, into `data/zerodha/`.

## Step 4: Start Ghostfolio

```bash
scripts/init-ghostfolio-secrets.sh   # strong random DB/cache/JWT secrets, never printed
scripts/ghostfolio.sh up             # http://127.0.0.1:3333
scripts/ghostfolio.sh check          # verifies localhost-only and network isolation
```

In the browser:
1. **Get Started**, then save the **Security Token** in your password manager. It's your login.
2. **Admin Control → Settings**: switch **User Signup** off.
3. **Accounts**: create one account per broker, named exactly as in `[accounts]` in your config.

Save the Ghostfolio token for the sync: `scripts/set-secret.sh ghostfolio_token`

## Step 5: Test the broker connections

```bash
.venv/bin/tradeportal zerodha-login   # opens Kite's own login page; check the address bar
.venv/bin/tradeportal test all        # prints account type and counts only
```

You want every line to say **live account**.

## Step 6: Import into Ghostfolio

```bash
.venv/bin/tradeportal sync --dry-run  # preview: trades found, history start, holdings gaps
.venv/bin/tradeportal sync            # import (safe to re-run; never duplicates)
```

**Holdings gaps** usually mean shares transferred in, a corporate action (e.g. a reverse split)
or trades older than the API returns. For a broker with no history (e.g. Zerodha without CSVs),
`sync zerodha --reconcile` adds one **opening balance** per holding at your average price, dated
today. Later, switch to real history with:

```bash
.venv/bin/tradeportal remove-opening-balances zerodha
.venv/bin/tradeportal sync zerodha
```

## Step 7: Backups and the daily job

```bash
scripts/setup-backup-key.sh   # choose a passphrase; save it in your password manager
scripts/backup.sh             # encrypted backup → data/backups/
scripts/restore-check.sh      # PROVES your passphrase opens it: do this now
scripts/schedule.sh on 07:30  # daily sync + backup; notifications on problems
```

Copy `data/backups/` to an external drive now and then; it's already encrypted.

**Remote access:** keeping the dashboard local-only is the most secure option. If you want it
on your phone, put it behind a private network such as Tailscale or a self-hosted Headscale,
ideally on an always-on machine, and never expose port 3333 to the internet.

---

Next: read [SECURITY.md](SECURITY.md) for key rotation and what to do if a key leaks.
