# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path

import pytest

from tokenusage2.config import (
    AlertSettings,
    Config,
    ConfigError,
    ProviderStatusSettings,
    default_config_path,
    expand,
    load_config,
)
from tokenusage2.pricing import Rates


def test_missing_default_file_is_an_empty_config(tmp_path: Path) -> None:
    assert load_config(None, tmp_path, {}) == Config()


def test_explicit_missing_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.toml", tmp_path, {})


def test_invalid_utf8_is_reported_as_config_error(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_bytes(b"\xff")
    with pytest.raises(ConfigError):
        load_config(path, tmp_path, {})


def test_default_path_honours_xdg(tmp_path: Path) -> None:
    assert default_config_path(tmp_path, {}) == tmp_path / ".config/tokenusage2/config.toml"
    assert default_config_path(tmp_path, {"XDG_CONFIG_HOME": "/x"}) == Path(
        "/x/tokenusage2/config.toml"
    )


def test_full_file_is_parsed_and_expanded(tmp_path: Path) -> None:
    target = tmp_path / ".config" / "tokenusage2" / "config.toml"
    target.parent.mkdir(parents=True)
    target.write_text("""
[discovery]
claude_homes = ["~/work/.claude-client"]
codex_homes = ["$DATA/codex"]
opencode_dbs = []
ignore = ["~/.codex-old"]
scan_home = false
rc_files = ["~/.zshrc.local"]

[labels]
"~/.codex" = "private"

[backends]
"qwen*" = "gpu-box"
""")
    config = load_config(None, tmp_path, {"DATA": "/data"})
    assert config.claude_homes == (tmp_path / "work/.claude-client",)
    assert config.codex_homes == (Path("/data/codex"),)
    assert config.ignore == (tmp_path / ".codex-old",)
    assert config.scan_home is False
    assert config.rc_files == (tmp_path / ".zshrc.local",)
    assert config.labels == {str(tmp_path / ".codex"): "private"}
    assert config.backends == {"qwen*": "gpu-box"}
    assert config.source == target


@pytest.mark.parametrize(
    "content",
    [
        "discovery = 3",
        "[discovery]\nclaude_homes = 'x'",
        "[discovery]\nscan_home = 'yes'",
        "[labels]\nx = 1",
        "not toml [",
    ],
)
def test_invalid_files_raise(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content)
    with pytest.raises(ConfigError):
        load_config(path, tmp_path, {})


def test_expand() -> None:
    home = Path("/h")
    assert expand("~", home, {}) == home
    assert expand("~/a", home, {}) == Path("/h/a")
    assert expand("${HOME}/c", home, {"HOME": "/ignored"}) == Path("/h/c")
    assert expand("$X/b", home, {"X": "/x"}) == Path("/x/b")
    assert expand("$NOPE/b", home, {}) == Path("$NOPE/b")


def test_prices_are_parsed_in_order_with_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '[prices."gpt-*"]\ninput = 1\noutput = 8\ncache_read = 0.1\n'
        '[prices."qwen*"]\ninput = 0\noutput = 0\n'
    )
    config = load_config(path, tmp_path, {})
    assert config.prices == (
        ("gpt-*", Rates(1.0, 8.0, 0.1, 1.0, 1.0)),
        ("qwen*", Rates(0.0, 0.0, 0.0, 0.0, 0.0)),
    )


@pytest.mark.parametrize(
    "content",
    [
        "prices = 3",
        '[prices]\n"gpt" = 1',
        '[prices."gpt"]\ninput = 1',
        '[prices."gpt"]\ninput = 1\noutput = -2',
        '[prices."gpt"]\ninput = true\noutput = 2',
        '[prices."gpt"]\ninput = nan\noutput = 2',
        '[prices."gpt"]\ninput = 1\noutput = inf',
        '[prices."gpt"]\ninput = 1\noutput = 2\nfree = 3',
    ],
)
def test_invalid_prices_raise(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content)
    with pytest.raises(ConfigError):
        load_config(path, tmp_path, {})


def test_alert_settings(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("[alerts]\nquota_percent = 80\nburn_factor = 3\nnotify = true\n")
    assert load_config(path, tmp_path, {}).alerts == AlertSettings(
        quota_percent=80.0, burn_factor=3.0, notify=True
    )
    assert load_config(None, tmp_path, {}).alerts == AlertSettings()


@pytest.mark.parametrize(
    "content",
    [
        "alerts = 1",
        "[alerts]\nquota_percent = 120",
        "[alerts]\nburn_factor = -1",
        "[alerts]\nnotify = 'yes'",
        "[alerts]\nquota_percent = true",
        "[alerts]\nquota_percent = nan",
        "[alerts]\nburn_floor = inf",
        f"[alerts]\nburn_floor = {10**400}",
        "[alerts]\nsiren = true",
    ],
)
def test_invalid_alert_settings_raise(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content)
    with pytest.raises(ConfigError):
        load_config(path, tmp_path, {})


def test_provider_status_settings_are_opt_in_and_bounded(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        "[provider_status]\nenabled = true\nrefresh_seconds = 60\ntimeout_seconds = 1.5\n"
    )
    assert load_config(path, tmp_path, {}).provider_status == ProviderStatusSettings(
        enabled=True, refresh_seconds=60.0, timeout_seconds=1.5
    )
    assert load_config(None, tmp_path, {}).provider_status == ProviderStatusSettings()


@pytest.mark.parametrize(
    "content",
    [
        "provider_status = 1",
        "[provider_status]\nenabled = 'yes'",
        "[provider_status]\nrefresh_seconds = 10",
        "[provider_status]\nrefresh_seconds = inf",
        "[provider_status]\ntimeout_seconds = 0",
        "[provider_status]\nextra = true",
    ],
)
def test_invalid_provider_status_settings_raise(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content)
    with pytest.raises(ConfigError):
        load_config(path, tmp_path, {})


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("discovery = 3", "[discovery] must be a table"),
        ("[discovery]\nscan_home = 'yes'", "discovery.scan_home must be true or false"),
        ("[discovery]\nopencode_dbs = [1]", "discovery.opencode_dbs must be a list of paths"),
        ("[labels]\nx = 1", "[labels] must map strings to strings"),
        ("alerts = 1", "[alerts] must be a table"),
        ("[alerts]\nsiren = 1\nhorn = 2", "[alerts]: unknown keys horn, siren"),
        ("[alerts]\nbell = 1", "alerts.bell must be true or false"),
        (
            "[alerts]\nquota_percent = 100.5",
            "alerts.quota_percent must be a number between 0 and 100",
        ),
        (
            "[alerts]\nquota_percent = -0.5",
            "alerts.quota_percent must be a number between 0 and 100",
        ),
        ("[alerts]\nburn_floor = -1", "alerts.burn_floor must be a number >= 0"),
        ("provider_status = 1", "[provider_status] must be a table"),
        ("[provider_status]\nx = 1\ny = 2", "[provider_status]: unknown keys x, y"),
        ("[provider_status]\nenabled = 1", "provider_status.enabled must be true or false"),
        (
            "[provider_status]\nrefresh_seconds = 3600.5",
            "provider_status.refresh_seconds must be between 30 and 3600",
        ),
        (
            "[provider_status]\ntimeout_seconds = 10.5",
            "provider_status.timeout_seconds must be between 0.1 and 10",
        ),
        ("prices = 3", "[prices] must be a table of model globs"),
        ('[prices]\n"gpt" = 1', "prices.'gpt' must be a table"),
        ('[prices."gpt"]\nb = 1\na = 2', "prices.'gpt': unknown keys a, b"),
        ('[prices."gpt"]\ninput = -1', "prices.'gpt'.input must be a number >= 0"),
        ('[prices."gpt"]\noutput = 1', "prices.'gpt' needs at least input and output"),
    ],
)
def test_invalid_settings_say_exactly_what_is_wrong(
    tmp_path: Path, content: str, message: str
) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content)
    with pytest.raises(ConfigError) as error:
        load_config(path, tmp_path, {})
    assert str(error.value) == message


def test_an_unreadable_file_names_itself(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("not toml [")
    with pytest.raises(ConfigError) as error:
        load_config(path, tmp_path, {})
    assert str(error.value).startswith(f"{path}: ")


def test_bounds_are_inclusive(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        "[alerts]\nquota_percent = 0\nburn_factor = 0\nburn_floor = 0\nbell = true\n"
        "[provider_status]\nrefresh_seconds = 30\ntimeout_seconds = 0.1\n"
    )
    config = load_config(path, tmp_path, {})
    assert config.alerts == AlertSettings(0.0, 0.0, 0.0, notify=False, bell=True)
    assert config.provider_status == ProviderStatusSettings(False, 30.0, 0.1)
    path.write_text(
        "[alerts]\nquota_percent = 100\n[provider_status]\nrefresh_seconds = 3600\n"
        "timeout_seconds = 10\n"
    )
    config = load_config(path, tmp_path, {})
    assert config.alerts.quota_percent == 100.0
    assert config.provider_status == ProviderStatusSettings(False, 3600.0, 10.0)


def test_discovery_defaults_and_expanded_database_paths(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('[discovery]\nopencode_dbs = ["~/oc.db", "$DATA/oc2.db"]\n')
    config = load_config(path, tmp_path, {"DATA": "/data"})
    assert config.opencode_dbs == (tmp_path / "oc.db", Path("/data/oc2.db"))
    assert config.scan_home is True
    assert config.rc_files is None


def test_a_price_without_a_1h_rate_uses_the_cache_write_rate(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('[prices."m"]\ninput = 1\noutput = 2\ncache_write = 3\n')
    assert load_config(path, tmp_path, {}).prices == (("m", Rates(1.0, 2.0, 1.0, 3.0, 3.0)),)
    path.write_text('[prices."m"]\ninput = 1\noutput = 2\ncache_write_1h = 4\n')
    assert load_config(path, tmp_path, {}).prices == (("m", Rates(1.0, 2.0, 1.0, 1.0, 4.0)),)
