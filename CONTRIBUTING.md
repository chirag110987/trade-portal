# Contributing

Thanks for helping! A few rules keep this project safe for people's money and keys.

## Ground rules

1. **Read-only, always.** Connectors may only call broker methods that read data. Every SDK
   client is wrapped in `ReadOnly(...)` with an explicit allow-list; never add order, cancel,
   modify, transfer or withdraw methods to it.
2. **No real data anywhere.** No API keys, tokens, account numbers, holdings or real trades in
   code, tests, fixtures, screenshots or issues. Use made-up values.
3. **Secrets only via `secretstore.read_secret()`**, never environment variables printed to logs,
   never in error messages.
4. **Tests for every connector change**: mapping, the allow-list, and edge cases (fractional
   shares, paper accounts, rate limits).

## Development

```bash
scripts/setup-venv.sh          # creates .venv, runs tests and pip-audit
git config core.hooksPath scripts/git-hooks   # secret-blocking pre-commit hook (needs gitleaks)
.venv/bin/pytest -q
```

## Adding a broker

1. Create `src/tradeportal/connectors/<broker>.py` implementing `Connector`
   (`positions()`, trades, `test()`, `snapshot()`), returning `models.Trade` / `models.Position`.
2. Wrap the SDK client in `ReadOnly(client, READ_METHODS, "<Broker>")`.
3. Map symbols to Yahoo Finance format in `symbols.py`.
4. Add it to `config.BROKERS`, `cli.get_connector`, the example config and docs.
5. Add tests, including one asserting the allow-list has no trading verbs.

## Licensing of contributions

The project is licensed under AGPL-3.0. Before your first pull request can be merged, you sign
the [Contributor License Agreement](CLA.md) by posting one comment on the pull request; a bot
will tell you the exact text. You keep the copyright in your work. The CLA lets the maintainer
also offer the project under other licenses in the future, which helps keep it sustainable.
