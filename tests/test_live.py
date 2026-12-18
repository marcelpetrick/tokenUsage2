# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

import shutil
from contextlib import closing
from pathlib import Path

from conftest import BERLIN, NOW, FakeHome
from test_procscan import make_process
from tokenusage2.aggregate import build_snapshot
from tokenusage2.config import Config
from tokenusage2.live import REDISCOVER_SECONDS, LiveSource
from tokenusage2.model import Account, Event, QuotaWindow, Tool, Usage
from tokenusage2.store import Store


def test_live_source_rediscovers_and_tracks_running_and_archived_homes(
    home: FakeHome, tmp_path: Path
) -> None:
    moment = [NOW]
    proc = tmp_path / "proc"
    source = LiveSource(
        Store(None), home.root, home.env, Config(), BERLIN, proc, clock=lambda: moment[0]
    )
    try:
        source.scan()
        assert {"claude", "codex", "codex-work"} <= {a.label for a in source.accounts()}
        assert source.generation() > 0
        assert source.quotas()
        assert "ACCOUNTS" in source.sources()

        (home.root / ".codex-new" / "sessions").mkdir(parents=True)
        make_process(proc, 321, "codex", ["codex"], {"CODEX_HOME": str(home.root / ".codex-new")})
        moment[0] += REDISCOVER_SECONDS
        source.scan()
        assert "codex-new" in {account.label for account in source.accounts()}
        assert source.running() == {"codex:~/.codex-new": 1}

        shutil.rmtree(home.root / ".codex-work")
        generation = source.generation()
        source.rediscover()
        assert source.generation() > generation
        assert "codex:~/.codex-work" in source.archived()
        assert "ARCHIVED (no longer on disk, history kept)" in source.sources()
    finally:
        source.close()


def test_live_source_refreshes_accounts_after_another_dashboard_commits(
    home: FakeHome, tmp_path: Path
) -> None:
    archive = tmp_path / "shared.sqlite"
    proc = tmp_path / "proc"
    first, second = (
        LiveSource(Store(archive), home.root, home.env, Config(), BERLIN, proc, clock=lambda: NOW)
        for _ in range(2)
    )
    try:
        first.scan()
        assert second.scan().external_changes
        assert {a.id for a in second.accounts()} == {a.id for a in first.accounts()}
    finally:
        first.close()
        second.close()


def test_ignored_archived_account_is_hidden_and_its_history_is_preserved(
    home: FakeHome, tmp_path: Path
) -> None:
    archive = tmp_path / "shared.sqlite"
    ignored_home = home.root / "retired-profile"
    ignored = Account("claude:~/retired-profile", Tool.CLAUDE, ignored_home, "retired-profile")
    visible_home = home.root / "kept-profile"
    visible = Account("claude:~/kept-profile", Tool.CLAUDE, visible_home, "kept-profile")
    proc = tmp_path / "proc"
    source = LiveSource(
        Store(archive),
        home.root,
        home.env,
        Config(ignore=(ignored_home,)),
        BERLIN,
        proc,
        clock=lambda: NOW,
    )
    try:
        with closing(Store(archive)) as writer:
            writer.upsert_accounts([ignored, visible], NOW)
            writer.upsert_events(
                [
                    Event(
                        label,
                        NOW,
                        Tool.CLAUDE,
                        account.id,
                        "model",
                        "anthropic",
                        "/project",
                        "session",
                        Usage(input=tokens),
                    )
                    for account, label, tokens in ((ignored, "hidden", 99), (visible, "kept", 7))
                ]
            )
            writer.upsert_quotas([QuotaWindow(ignored.id, "5h", 25, NOW + 60, NOW, "fixture")])
            writer.commit()
        assert source.scan().external_changes
        assert ignored.id not in {account.id for account in source.accounts()}
        assert visible.id in source.archived()
        events = source.events()
        assert all(event.account != ignored.id for event in events)
        assert source.events() is events
        assert all(quota.account != ignored.id for quota in source.quotas())
        assert "retired-profile" not in "\n".join(source.sources())
        assert source.store.event_counts()[ignored.id][0] == 1
        snapshot = build_snapshot(
            events,
            source.accounts(),
            source.quotas(),
            now=NOW,
            tz=BERLIN,
            lifetimes=source.lifetimes(),
        )
        assert snapshot.all.total == sum(event.usage.total for event in events if event.ts <= NOW)
    finally:
        source.close()
