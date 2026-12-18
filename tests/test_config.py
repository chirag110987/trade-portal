import pytest

from tradeportal import config


def test_defaults_without_file(tmp_path):
    c = config.load(tmp_path / "missing.toml")
    assert c.enabled == ("tiger", "longbridge", "zerodha")
    assert c.ghostfolio_url.startswith("http://127.0.0.1")
    assert c.tiger_license == "TBSG"


def test_example_file_is_valid():
    c = config.load(config.PROJECT_ROOT / "config" / "portal.example.toml")
    assert set(c.account_names) == {"tiger", "longbridge", "zerodha"}


def test_overrides_and_validation(tmp_path):
    p = tmp_path / "p.toml"
    p.write_text('[brokers]\nenabled=["zerodha"]\n[accounts]\nzerodha="My Kite"\n[tiger]\nlicense="tbnz"\n')
    c = config.load(p)
    assert c.enabled == ("zerodha",) and c.account_names["zerodha"] == "My Kite"
    assert c.account_names["tiger"] == "Tiger" and c.tiger_license == "TBNZ"
    p.write_text('[brokers]\nenabled=["robinhood"]\n')
    with pytest.raises(config.ConfigError):
        config.load(p)
    p.write_text('[tiger]\nlicense="XXXX"\n')
    with pytest.raises(config.ConfigError):
        config.load(p)
