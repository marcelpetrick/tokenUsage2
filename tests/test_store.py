# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The archive's own contract: what it stores, returns and refuses."""

import sqlite3
import stat
from pathlib import Path

import pytest

from tokenusage2.model import Account, Event, QuotaWindow, Tool, Usage
from tokenusage2.store import SCHEMA_VERSION, Store, StoreError, unusable_archive_message


def event(key: str, ts: float, account: str = "codex:a", **usage: int) -> Event:
    return Event(key, ts, Tool.CODEX, account, "m", "openai", "p", "s", Usage(**usage))


def test_a_new_archive_directory_is_private_and_may_be_nested(tmp_path: Path) -> None:
    path = tmp_path / "data" / "tokenusage2" / "archive.sqlite"
    store = Store(path)
    store.close()
    assert path.exists()
    # Missing parents are created too; the archive's own directory is private.
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_a_non_numeric_schema_is_refused_and_never_migrated(tmp_path: Path) -> None:
    path = tmp_path / "archive.sqlite"
    store = Store(path)
    store.set_meta("schema", "beta")
    store.commit()
    assert store.newer_schema() is None
    store.close()
    with pytest.raises(StoreError, match=r"archive schema beta is not supported \(expected 7\)"):
        Store(path)


def test_only_a_numerically_newer_schema_blocks_writes(tmp_path: Path) -> None:
    store = Store(tmp_path / "archive.sqlite")
    assert store.newer_schema() is None
    store.set_meta("schema", str(SCHEMA_VERSION + 1))
    store.set_meta("writer", "9.9.9")
    message = store.newer_schema()
    assert message is not None
    assert message.startswith(
        f"archive schema {SCHEMA_VERSION + 1} was written by tokenusage2 9.9.9"
    )
    store.close()


def test_unusable_archive_messages_name_the_archive_and_the_cause() -> None:
    path = Path("/data/archive.sqlite")
    assert unusable_archive_message(path, PermissionError(13, "Permission denied")) == (
        "archive /data/archive.sqlite cannot be used: Permission denied"
    )
    assert unusable_archive_message(None, OSError("disk gone")) == (
        "the in-memory archive cannot be used: disk gone"
    )
    assert unusable_archive_message(path, sqlite3.DatabaseError("file is not a database")) == (
        "archive /data/archive.sqlite cannot be opened (file is not a database); "
        "move it aside to rebuild it"
    )


def test_delete_events_treats_like_wildcards_in_the_prefix_literally() -> None:
    store = Store(None)
    store.upsert_events(
        [
            event("codex:a_b:1", 10.0),
            event("codex:aXb:1", 10.0),
            event("codex:a%b:1", 10.0),
            event("codex:a\\b:1", 10.0),
            event("codex:a_b:2", 5.0),
        ]
    )
    assert store.delete_events("codex:a_b:", 10.0) == 1
    assert store.delete_events("codex:a%", 0.0) == 1
    assert store.delete_events("codex:a\\", 0.0) == 1
    assert sorted(e.key for e in store.load_events()) == ["codex:aXb:1", "codex:a_b:2"]
    store.close()


def test_upsert_quotas_counts_only_newer_observations() -> None:
    store = Store(None)
    first = QuotaWindow("codex:a", "5h", 20.0, 100.0, 50.0, "rollout", "plus")
    assert store.upsert_quotas([first, QuotaWindow("codex:a", "week", 5.0, None, 50.0, "r")]) == 2
    older = QuotaWindow("codex:a", "5h", 90.0, 100.0, 40.0, "rollout", "plus")
    assert store.upsert_quotas([older]) == 0
    newer = QuotaWindow("codex:a", "5h", 30.0, 200.0, 60.0, "snapshot", "pro")
    assert store.upsert_quotas([newer, older]) == 1
    assert store.load_quotas() == [newer, QuotaWindow("codex:a", "week", 5.0, None, 50.0, "r")]
    store.close()


def test_archived_accounts_and_event_counts_round_trip() -> None:
    store = Store(None)
    store.upsert_accounts(
        [
            Account("codex:b", Tool.CODEX, Path("/h/b"), "work", "w@corp.example", "team", "rc"),
            Account("claude:a", Tool.CLAUDE, Path("/h/a"), "main"),
        ],
        now=1.0,
    )
    assert store.load_accounts() == [
        Account("claude:a", Tool.CLAUDE, Path("/h/a"), "main", None, None, "archive"),
        Account("codex:b", Tool.CODEX, Path("/h/b"), "work", "w@corp.example", "team", "archive"),
    ]
    store.upsert_events([event("k1", 30.0), event("k2", 10.0), event("k3", 20.0, "codex:z")])
    assert store.event_counts() == {"codex:a": (2, 10.0, 30.0), "codex:z": (1, 20.0, 20.0)}
    store.close()


def _schema_6_archive(path: Path, keys: list[tuple[str, str, float]]) -> None:
    store = Store(path)
    store.upsert_events(
        [Event(k, ts, Tool.CODEX, "codex:a", "m", "", "", s, Usage(input=1)) for k, s, ts in keys]
    )
    store.set_meta("schema", "6")
    store.commit()
    store.close()


def test_the_restart_migration_numbers_each_drop_per_thread(tmp_path: Path) -> None:
    path = tmp_path / "archive.sqlite"
    _schema_6_archive(
        path,
        [
            ("codex:t:100", "t", 1.0),
            ("codex:t:note", "t", 1.5),  # no cumulative total: left alone, scan goes on
            ("codex:t:40", "t", 2.0),  # first restart
            ("codex:t:90", "t", 3.0),
            ("codex:t:10", "t", 4.0),  # second restart
            ("codex:u:0", "u", 1.0),  # a thread starting at zero has not restarted
            ("codex:u:5", "u", 2.0),
            ("codex:w:7", "w", 1.0),
            ("codex:w-copy:7", "w", 2.0),  # an unchanged total is not a restart
        ],
    )
    migrated = Store(path)
    assert sorted(e.key for e in migrated.load_events()) == sorted(
        [
            "codex:t:100",
            "codex:t:note",
            "codex:t:40:r1",
            "codex:t:90:r1",
            "codex:t:10:r2",
            "codex:u:0",
            "codex:u:5",
            "codex:w:7",
            "codex:w-copy:7",
        ]
    )
    migrated.close()
