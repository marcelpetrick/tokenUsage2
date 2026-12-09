# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

import sqlite3
from contextlib import closing
from pathlib import Path

from tokenusage2.doctor import reconcile
from tokenusage2.model import Account, Event, Tool, Usage


def increment(key: str, total: int, session: str = "t") -> Event:
    return Event(key, 1.0, Tool.CODEX, "codex:x", "m", "openai", "", session, Usage(input=total))


def test_codex_reconciliation_sets_increments_before_a_restart_apart(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "state_5.sqlite")) as connection, connection:
        connection.execute("CREATE TABLE threads (id TEXT, tokens_used INTEGER)")
        connection.executemany("INSERT INTO threads VALUES (?, ?)", [("t", 150), ("idle", 0)])
    account = Account("codex:x", Tool.CODEX, tmp_path, "x")
    events = [
        increment("codex:t:1000", 1000),  # before compaction: Codex's count dropped it
        increment("codex:t:100:r1", 100),
        increment("codex:t:150:r1", 50),
        increment("codex:gone:5", 5, "gone"),  # a thread Codex no longer lists
    ]
    assert reconcile(account, events) == (
        "parsed 150 vs Codex threads.tokens_used 150 (+0.0%); "
        "1.0k more before compaction restarted the count in 1 thread"
    )
    assert reconcile(account, events[1:3]) == "parsed 150 vs Codex threads.tokens_used 150 (+0.0%)"
    assert reconcile(account, events[3:]) is None
    assert reconcile(Account("codex:y", Tool.CODEX, tmp_path / "none", "y"), events) is None


def test_codex_reconciliation_honors_sqlite_home_and_numeric_schema_versions(
    tmp_path: Path,
) -> None:
    account_home = tmp_path / "codex"
    state_home = tmp_path / "state"
    account_home.mkdir()
    state_home.mkdir()
    (account_home / "config.toml").write_text(f'sqlite_home = "{state_home}"\n')
    # A stale default database must not override the explicitly configured root.
    with closing(sqlite3.connect(account_home / "state_99.sqlite")) as connection, connection:
        connection.execute("CREATE TABLE threads (id TEXT, tokens_used INTEGER)")
        connection.execute("INSERT INTO threads VALUES ('t', 999)")
    for version, total in ((9, 90), (10, 100)):
        with (
            closing(sqlite3.connect(state_home / f"state_{version}.sqlite")) as connection,
            connection,
        ):
            connection.execute("CREATE TABLE threads (id TEXT, tokens_used INTEGER)")
            connection.execute("INSERT INTO threads VALUES ('t', ?)", (total,))
    account = Account("codex:x", Tool.CODEX, account_home, "x")
    assert reconcile(account, [increment("codex:t:100", 100)]) == (
        "parsed 100 vs Codex threads.tokens_used 100 (+0.0%)"
    )


def test_claude_reconciliation_shows_its_sources_and_the_stats_cache_scale() -> None:
    account = Account("claude:x", Tool.CLAUDE, Path("/x"), "x")
    events = [
        Event("claude:m:req", 1.0, Tool.CLAUDE, "claude:x", "m", "", "", "", Usage(input=1500)),
        Event(
            "claude-daily:claude:x:2026-09-01:m",
            1.0,
            Tool.CLAUDE,
            "claude:x",
            "m",
            "",
            "",
            "",
            Usage(unsplit=2500),
        ),
    ]
    sources = "1.5k from transcripts + 2.5k retained daily totals"
    assert reconcile(account, events, "0.509796:26") == (
        f"{sources} (stats-cache counts every transcript line: scaled by 0.51, measured on 26 days)"
    )
    assert reconcile(account, events, "0.5:1") == (
        f"{sources} (stats-cache counts every transcript line: scaled by 0.50, measured on 1 day)"
    )
    assert reconcile(account, events, "1.000000:0") == (
        f"{sources} (stats-cache not scaled: no whole day shared with transcripts)"
    )
    assert reconcile(account, events) == sources
    assert reconcile(account, []) is None
    assert reconcile(Account("opencode:x", Tool.OPENCODE, Path("/x"), "o"), events) is None


def test_codex_reconciliation_ignores_a_non_text_sqlite_home(tmp_path: Path) -> None:
    account_home = tmp_path / "codex"
    account_home.mkdir()
    (account_home / "config.toml").write_text("sqlite_home = 42\n")
    with closing(sqlite3.connect(account_home / "state_5.sqlite")) as connection, connection:
        connection.execute("CREATE TABLE threads (id TEXT, tokens_used INTEGER)")
        connection.execute("INSERT INTO threads VALUES ('t', 100)")
    account = Account("codex:x", Tool.CODEX, account_home, "x")
    assert reconcile(account, [increment("codex:t:100", 100)]) == (
        "parsed 100 vs Codex threads.tokens_used 100 (+0.0%)"
    )


def _threads(path: Path, rows: list[tuple[str, int | None]]) -> None:
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE threads (id TEXT, tokens_used INTEGER)")
        connection.executemany("INSERT INTO threads VALUES (?, ?)", rows)


def test_codex_reconciliation_reports_the_signed_difference(tmp_path: Path) -> None:
    # A thread without a count adds nothing to Codex's total, but its events
    # still count as parsed.
    _threads(tmp_path / "state_5.sqlite", [("t", 150), ("z", None)])
    account = Account("codex:x", Tool.CODEX, tmp_path, "x")
    events = [increment("codex:t:150", 150), increment("codex:z:6", 6, "z")]
    assert reconcile(account, events) == "parsed 156 vs Codex threads.tokens_used 150 (+4.0%)"
    assert reconcile(account, [increment("codex:t:120", 120)]) == (
        "parsed 120 vs Codex threads.tokens_used 150 (-20.0%)"
    )


def test_codex_reconciliation_sums_every_increment_before_the_last_restart(
    tmp_path: Path,
) -> None:
    _threads(tmp_path / "state_5.sqlite", [("t", 30), ("u", 7)])
    account = Account("codex:x", Tool.CODEX, tmp_path, "x")
    events = [
        # The newest restart is seen first: an older increment that follows
        # must not lower the thread's restart count.
        increment("codex:t:30:r2", 30),
        increment("codex:t:1000:r1", 1000),
        increment("codex:t:500", 500),
        increment("codex:u:7:r1", 7, "u"),
        increment("codex:u:40", 40, "u"),
    ]
    assert reconcile(account, events) == (
        "parsed 37 vs Codex threads.tokens_used 37 (+0.0%); "
        "1.5k more before compaction restarted the count in 2 threads"
    )


def test_codex_reconciliation_prefers_the_newest_numeric_state_database(tmp_path: Path) -> None:
    # Codex names its database after the schema version; a numeric version
    # outranks any other name, and the highest version wins.
    _threads(tmp_path / "state_0.sqlite", [("t", 10)])
    _threads(tmp_path / "state_backup.sqlite", [("t", 99)])
    account = Account("codex:x", Tool.CODEX, tmp_path, "x")
    assert reconcile(account, [increment("codex:t:10", 10)]) == (
        "parsed 10 vs Codex threads.tokens_used 10 (+0.0%)"
    )
    for version in (2, 10, 9):
        _threads(tmp_path / f"state_{version}.sqlite", [("t", version)])
    assert reconcile(account, [increment("codex:t:10", 10)]) == (
        "parsed 10 vs Codex threads.tokens_used 10 (+0.0%)"
    )
    assert reconcile(account, [increment("codex:t:9", 9)]) == (
        "parsed 9 vs Codex threads.tokens_used 10 (-10.0%)"
    )
