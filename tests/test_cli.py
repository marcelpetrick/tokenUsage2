# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

import csv
import io
import json
import runpy
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import TZPATH, ZoneInfoNotFoundError

import pytest

from conftest import NOW, FakeHome
from tokenusage2 import store as store_module
from tokenusage2.aggregate import build_snapshot
from tokenusage2.cli import main, resolve_tz, snapshot_json
from tokenusage2.ingest import ScanReport
from tokenusage2.live import LiveSource
from tokenusage2.model import Account, QuotaWindow, Tool
from tokenusage2.store import Store, StoreBusyError
from tokenusage2.version import __version__


def call(
    args: list[str], env: dict[str, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[int, str, str]:
    code = main(args, env=env, proc=tmp_path / "proc", clock=lambda: NOW)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert f"tokenusage2 {__version__}" in capsys.readouterr().out


def test_import_claude_quota_updates_only_selected_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    archive = tmp_path / "archive.sqlite"
    personal = Account("claude:a", Tool.CLAUDE, tmp_path / "a", "personal")
    work = Account("claude:b", Tool.CLAUDE, tmp_path / "b", "work")
    old_work = QuotaWindow(work.id, "5h", 90, NOW - 5, NOW - 60, "statusline")
    old_personal = QuotaWindow(personal.id, "5h", 70, NOW - 5, NOW - 60, "statusline")
    with closing(Store(archive)) as store:
        store.upsert_accounts([personal, work], NOW - 60)
        store.upsert_quotas([old_work, old_personal])
        store.commit()
        payload = {
            "type": "rate_limit_event",
            "rate_limit_info": {
                "unifiedWindows": {"five_hour": {"utilization": 0, "resetsAt": NOW + 3600}}
            },
        }
        monkeypatch.setattr(
            sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode()))
        )
        args = ["--import-claude-quota", "work", "--archive", str(archive)]
        assert main(args, clock=lambda: NOW) == 0
        assert capsys.readouterr().out == "Updated 1 Claude quota windows\n"
        assert store.load_quotas() == [
            old_personal,
            QuotaWindow(work.id, "5h", 0, NOW + 3600, NOW, "claude stream"),
        ]
        monkeypatch.setattr(
            sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode()))
        )
        assert main([*args, "--no-archive"], clock=lambda: NOW) == 2
        assert main([*args, "--import-claude-quota", "unknown"], clock=lambda: NOW) == 2
        assert "unambiguous archived Claude account" in capsys.readouterr().err
        assert main(args, clock=lambda: NOW) == 1
        assert "no Claude quota utilization" in capsys.readouterr().err


def test_demo_frame(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = call(
        ["--demo", "--once", "--tz", "Europe/Berlin", "--width", "120", "--height", "40"],
        {"HOME": str(tmp_path)},
        tmp_path,
        capsys,
    )
    lines = out.rstrip("\n").split("\n")
    assert code == 0
    assert len(lines) == 40
    assert {len(line) for line in lines} == {120}
    assert "DEMO" in lines[0]


def test_demo_json_is_redactable(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = call(
        [
            "--demo",
            "--json",
            "--redact",
            "--period",
            "week",
            "--tz",
            "UTC",
            "--breakdown",
            "account",
        ],
        {"HOME": str(tmp_path)},
        tmp_path,
        capsys,
    )
    data = json.loads(out)
    assert code == 0
    assert data["period"] == "week"
    assert len(data["accounts"]) == 4
    assert [row["label"] for row in data["accounts"]] == ["claude", "codex", "codex", "opencode"]
    assert len({row["id"] for row in data["accounts"]}) == 4
    assert "codex-work" not in out
    assert data["accounts"][0]["identity"] == "y…@e….com"
    assert data["totals"]["all"]["total"] > 0
    assert data["rate_tokens_per_minute"] == data["rate"]["tokens_per_minute"]["total"]
    assert data["fresh_rate_tokens_per_minute"] == data["rate"]["tokens_per_minute"]["fresh"]
    assert data["rate"]["window_seconds"] == 300
    assert data["rate"]["tokens"]["cache_read"] > 0
    assert data["buckets"]
    assert data["breakdown"]["by"] == "account"
    assert sum(row["name"] == "codex" for row in data["breakdown"]["rows"]) == 2
    for bucket in data["buckets"]:
        assert (
            sum(tally["total"] for tally in bucket["groups"].values()) == bucket["total"]["total"]
        )


def test_redacted_unknown_account_error_hides_account_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, error = call(
        ["--demo", "--json", "--redact", "--account", "codex-private"],
        {"HOME": str(tmp_path)},
        tmp_path,
        capsys,
    )
    assert code == 2
    assert error == "tokenusage2: unknown account (known: claude, codex, opencode)\n"


def test_doctor_reports_discovery_and_reconciliation(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = call(
        ["--doctor", "--no-archive", "--tz", "Europe/Berlin"], home.env, tmp_path, capsys
    )
    assert code == 0
    for needle in (
        "found via rc:.zshrc",
        "work@corp.example",
        "ollama@10.0.0.5",
        "parsed 3.3k vs Codex threads.tokens_used 3.3k (+0.0%)",
        "1.9k from transcripts + 5.0k retained daily totals (stats-cache not scaled: no whole day"
        " shared with transcripts)",
        "quota 5h: 22%",
        "in memory",
        "database · 1 events",
        "claude-proxy",
    ):
        assert needle in out
    for secret in ("SECRET", "sk-secret", "secret@"):
        assert secret not in out


def test_doctor_redacts_identities(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = call(
        ["--doctor", "--redact", "--no-archive", "--tz", "UTC"], home.env, tmp_path, capsys
    )
    assert code == 0
    assert "w…@c….example" in out
    assert "work@corp.example" not in out
    assert "codex-work" not in out
    assert "codex-client" not in out
    assert "abtop-rate-limits.json" not in out


def test_live_frame_uses_the_archive(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    archive = tmp_path / "archive.sqlite"
    args = [
        "--once",
        "--archive",
        str(archive),
        "--tz",
        "Europe/Berlin",
        "--width",
        "160",
        "--height",
        "48",
        "--color",
        "never",
    ]
    code, out, _ = call(args, home.env, tmp_path, capsys)
    assert code == 0
    assert "work@corp.example" in out
    assert "codex-client" in out
    assert archive.exists()
    code, out, _ = call([*args, "--color", "always"], home.env, tmp_path, capsys)
    assert code == 0
    assert "\x1b[" in out


def test_account_filter(home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = call(
        ["--json", "--no-archive", "--account", "codex-work", "--tz", "UTC"],
        home.env,
        tmp_path,
        capsys,
    )
    data = json.loads(out)
    assert code == 0
    assert [account["label"] for account in data["accounts"]] == ["codex-work"]
    assert data["totals"]["all"]["total"] == 5000
    code, _, err = call(["--json", "--no-archive", "--account", "nope"], home.env, tmp_path, capsys)
    assert code == 2
    assert "unknown account" in err


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--tz", "Mars/Olympus"], "unknown time zone"),
        (["--interval", "0"], "--interval"),
        (["--interval", "nan"], "finite positive"),
        (["--interval", "inf"], "finite positive"),
        (["--width", "0"], "--width and --height"),
        (["--height", "-1"], "--width and --height"),
        (["--config", "/nonexistent/tokenusage2.toml"], "config file not found"),
    ],
)
def test_usage_errors(
    home: FakeHome,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    message: str,
) -> None:
    code, _, err = call([*args, "--once", "--no-archive"], home.env, tmp_path, capsys)
    assert code == 2
    assert message in err


def test_incompatible_archive(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "old.sqlite"
    store = Store(path)
    store.set_meta("schema", "0")
    store.commit()
    store.close()
    code, _, err = call(["--once", "--archive", str(path)], home.env, tmp_path, capsys)
    assert code == 2
    assert "schema 0" in err


def test_dashboard_needs_a_terminal(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = call(["--demo"], {"HOME": str(tmp_path)}, tmp_path, capsys)
    assert code == 2
    assert "needs a terminal" in err


def test_no_color_selects_the_plain_theme(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = call(
        [
            "--demo",
            "--once",
            "--color",
            "always",
            "--tz",
            "UTC",
            "--width",
            "100",
            "--height",
            "30",
        ],
        {"HOME": str(tmp_path), "NO_COLOR": "1"},
        tmp_path,
        capsys,
    )
    assert code == 0
    assert "\x1b[" not in out


def test_resolve_tz() -> None:
    assert str(resolve_tz(None, {"TZ": ":Europe/Berlin"})) == "Europe/Berlin"
    assert str(resolve_tz("UTC", {})) == "UTC"
    assert resolve_tz(None, {}) is not None
    with pytest.raises(ZoneInfoNotFoundError):
        resolve_tz("Mars/Olympus", {"TZ": "UTC"})


def test_tz_zone_files_and_posix_rules_are_accepted(tmp_path: Path) -> None:
    berlin = next(
        (
            Path(base, "Europe", "Berlin")
            for base in TZPATH
            if Path(base, "Europe", "Berlin").exists()
        ),
        None,
    )
    if berlin is None:
        pytest.skip("no system time zone database")
    summer = datetime(2026, 7, 1, 12)
    by_file = resolve_tz(None, {"TZ": f":{berlin}"})
    assert by_file.utcoffset(summer) == timedelta(hours=2)
    rule = resolve_tz(None, {"TZ": "CET-1CEST,M3.5.0,M10.5.0/3"}, localtime=berlin)
    assert (str(rule), rule.utcoffset(summer)) == ("localtime", timedelta(hours=2))
    missing = tmp_path / "missing"
    assert resolve_tz(None, {"TZ": f":{missing}"}, localtime=missing) is not None


@pytest.mark.parametrize("tz", [":/etc/localtime", "CET-1CEST,M3.5.0,M10.5.0/3", ":/missing"])
def test_the_environment_tz_never_stops_the_dashboard(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], tz: str
) -> None:
    code, out, err = call(
        ["--demo", "--once", "--width", "100", "--height", "30"],
        {"HOME": str(tmp_path), "TZ": tz},
        tmp_path,
        capsys,
    )
    assert (code, err) == (0, "")
    assert "DEMO" in out


def test_module_entry_point(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["tokenusage2", "--version"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_module("tokenusage2", run_name="__main__")
    assert stop.value.code == 0
    assert "tokenusage2" in capsys.readouterr().out


def test_doctor_flags_a_copied_home(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(home.root / ".claude", home.root / ".claude-backup")
    code, out, _ = call(["--doctor", "--no-archive", "--tz", "UTC"], home.env, tmp_path, capsys)
    assert code == 0
    assert "2 records already counted under claude" in out  # one per record key
    assert "treated as a copy of claude" in out


def test_backend_labels_follow_the_config_without_reingesting(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    archive = tmp_path / "archive.sqlite"
    args = ["--json", "--archive", str(archive), "--group", "backend", "--tz", "UTC"]

    def groups(extra: list[str]) -> set[str]:
        code, out, _ = call([*args, *extra], home.env, tmp_path, capsys)
        assert code == 0
        return {name for bucket in json.loads(out)["buckets"] for name in bucket["groups"]}

    assert "ollama@10.0.0.5" in groups([])
    config = tmp_path / "config.toml"
    config.write_text('[backends]\n"north-mini:*" = "gpu-box"\n')
    relabelled = groups(["--config", str(config)])
    assert "gpu-box" in relabelled
    assert "ollama@10.0.0.5" not in relabelled


def test_json_is_always_priced(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = call(["--json", "--no-archive", "--tz", "UTC"], home.env, tmp_path, capsys)
    data = json.loads(out)
    assert code == 0
    # Anthropic costs 2,425 millionths, Sol 14,550 and Astra 63,000.
    assert data["totals"]["all"]["cost"] == pytest.approx(79_975 / 1_000_000)
    # Retained Claude tokens and qwen with an unknown route cannot be priced.
    assert data["totals"]["all"]["unpriced"] == 5700


def test_json_buckets_carry_their_cache_share(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = call(
        ["--demo", "--json", "--tz", "UTC"], {"HOME": str(tmp_path)}, tmp_path, capsys
    )
    shares = [bucket["cache_share"] for bucket in json.loads(out)["buckets"]]
    assert code == 0
    assert all(0.0 <= share <= 1.0 for share in shares)
    assert any(share > 0.5 for share in shares)


def test_json_lists_active_alerts(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "config.toml"
    config.write_text("[alerts]\nquota_percent = 30\n")
    args = ["--json", "--no-archive", "--tz", "UTC", "--config", str(config)]
    code, out, _ = call(args, home.env, tmp_path, capsys)
    assert code == 0
    assert "claude 5h quota at 38%" in json.loads(out)["alerts"]


def test_breakdown_by_session(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--json", "--no-archive", "--tz", "UTC", "--breakdown", "session"]
    code, out, _ = call(args, home.env, tmp_path, capsys)
    breakdown = json.loads(out)["breakdown"]
    assert code == 0
    assert breakdown["by"] == "session"
    assert all(" · " in row["name"] and " → " in row["extra"] for row in breakdown["rows"])


def test_csv_prints_the_timeline(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = call(
        ["--demo", "--csv", "--tz", "UTC"], {"HOME": str(tmp_path)}, tmp_path, capsys
    )
    lines = out.splitlines()
    assert code == 0
    assert lines[0].startswith("period,bucket_start,bucket,group_by,group,calls,")
    assert len(lines) > 10
    assert any(",claude," in line for line in lines)


def test_exports_cover_the_whole_history(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = {"HOME": str(tmp_path)}
    code, out, _ = call(["--demo", "--json", "--tz", "UTC"], env, tmp_path, capsys)
    assert code == 0
    # 90 days of demo history plus today — not the 75 a 160-column frame fits
    assert len(json.loads(out)["buckets"]) == 91
    code, out, _ = call(["--demo", "--csv", "--tz", "UTC"], env, tmp_path, capsys)
    assert len({line.split(",")[1] for line in out.splitlines()[1:]}) == 91


@pytest.mark.parametrize(
    ("period", "labels"), [("year", ["2025", "2026"]), ("lifetime", ["Lifetime"])]
)
def test_long_period_exports_reconcile_with_filtered_all_time(
    period: str, labels: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    now = datetime(2026, 1, 5, 12, tzinfo=UTC).timestamp()
    args = ["--demo", "--tz", "UTC", "--period", period, "--metric", "cost", "--account", "codex"]
    env = {"HOME": str(tmp_path)}
    assert main([*args, "--json"], env=env, clock=lambda: now) == 0
    data = json.loads(capsys.readouterr().out)
    assert [bucket["label"] for bucket in data["buckets"]] == labels
    assert (
        sum(bucket["total"]["total"] for bucket in data["buckets"])
        == data["totals"]["all"]["total"]
    )
    assert sum(bucket["total"]["cost"] for bucket in data["buckets"]) == pytest.approx(
        data["totals"]["all"]["cost"]
    )
    assert data["breakdown"]["bucket"] == labels[-1]
    assert main([*args, "--csv"], env=env, clock=lambda: now) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert [(row["period"], row["bucket"], row["group"]) for row in rows] == [
        (period, label, "codex") for label in labels
    ]
    assert (
        main([*args, "--once", "--width", "100", "--height", "40"], env=env, clock=lambda: now) == 0
    )
    frame = capsys.readouterr().out
    assert ("Cost per year" if period == "year" else "Lifetime cost") in frame
    assert f"{labels[-1]} · by model" in frame
    assert ("←→ select" in frame.splitlines()[-1]) == (period == "year")


def test_a_corrupt_archive_is_a_clear_error_not_a_traceback(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    archive = tmp_path / "archive.sqlite"
    archive.write_bytes(b"not a database, just junk bytes" * 10)
    code, out, err = call(["--once", "--archive", str(archive)], home.env, tmp_path, capsys)
    assert (code, out) == (2, "")
    assert "file is not a database" in err
    assert "aside to rebuild it" in err


def test_archived_invalid_timestamp_has_actionable_error_without_deletion(
    home: FakeHome, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    archive = tmp_path / "archive.sqlite"
    Store(archive).close()
    with closing(sqlite3.connect(archive)) as connection, connection:
        connection.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("bad", -1e97, "opencode", "a", "m", "", "", "", 1, 0, 0, 0, 0, 0, 0),
        )
    code, out, err = call(["--once", "--archive", str(archive)], home.env, tmp_path, capsys)
    assert (code, out) == (2, "")
    assert "invalid timestamp" in err
    assert "preserve the archive" in err
    with closing(sqlite3.connect(archive)) as connection:
        assert connection.execute("SELECT ts FROM events WHERE key = 'bad'").fetchone() == (-1e97,)


def test_a_busy_archive_is_a_clear_error_not_a_traceback(
    home: FakeHome,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive = tmp_path / "archive.sqlite"
    Store(archive).close()
    monkeypatch.setattr(store_module, "BUSY_SECONDS", 0.05)
    holder = sqlite3.connect(archive, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        code, out, err = call(["--json", "--archive", str(archive)], home.env, tmp_path, capsys)
    finally:
        holder.close()
    assert (code, out) == (2, "")
    assert "is busy: another tokenusage2 is writing to it" in err


def test_a_scan_that_finds_the_archive_busy_exits_cleanly(
    home: FakeHome,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def busy(self: LiveSource, progress: object = None) -> None:
        raise StoreBusyError("archive x is busy: another tokenusage2 is writing to it; try again")

    monkeypatch.setattr(LiveSource, "scan", busy)
    code, out, err = call(["--json", "--no-archive"], home.env, tmp_path, capsys)
    assert (code, out) == (2, "")
    assert "is busy" in err


def test_a_busy_archive_while_the_source_starts_exits_cleanly(
    home: FakeHome,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def busy(*args: object, **kwargs: object) -> None:
        raise StoreBusyError("archive x is busy: another tokenusage2 is writing to it; try again")

    monkeypatch.setattr("tokenusage2.cli.LiveSource", busy)
    code, _, err = call(["--json", "--no-archive"], home.env, tmp_path, capsys)
    assert code == 2
    assert "is busy" in err


OUTDATED = "archive schema 8 was written by tokenusage2 9.0.0, newer than this build"


@pytest.mark.parametrize("mode", ["--json", "--once", "--csv", "--doctor"])
def test_a_newer_build_owning_the_archive_exits_with_its_reason(
    home: FakeHome,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    monkeypatch.setattr(
        LiveSource, "scan", lambda self, progress=None: ScanReport(outdated=OUTDATED)
    )
    code, _, err = call([mode, "--no-archive"], home.env, tmp_path, capsys)
    assert code == 2
    assert f"tokenusage2: {OUTDATED}" in err


def test_json_reports_a_rolled_quota_as_unknown_not_free() -> None:
    # Regression: Codex logged 80% weekly use resetting before "now", then only a
    # window-less limit record. The export must not claim 0% for that window.
    account = Account("c", Tool.CODEX, Path("/c"), "codex")
    quotas = [
        QuotaWindow("c", "week", 80.0, NOW - 60, NOW - 3600, "codex rollout"),
        QuotaWindow("c", "5h", 40.0, NOW + 3600, NOW - 3600, "codex rollout"),
    ]
    snapshot = build_snapshot([], [account], quotas, now=NOW, tz=UTC)
    exported = snapshot_json(snapshot, UTC, redact=True)["accounts"][0]["quotas"]
    assert [(q["window"], q["used_percent"], q["rolled"], q["resets_at"]) for q in exported] == [
        ("5h", 40.0, False, exported[0]["resets_at"]),
        ("week", None, True, None),
    ]
    assert exported[0]["resets_at"] is not None


def test_a_saved_account_that_vanished_does_not_block_the_dashboard(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    state = tmp_path / ".local" / "state" / "tokenusage2"
    state.mkdir(parents=True)
    (state / "view.json").write_text(json.dumps({"account": "removed-account"}))
    started = []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(
        "tokenusage2.cli.run", lambda source, view, *args, **kwargs: started.append(view) or 0
    )
    code, _, err = call(["--demo"], {"HOME": str(tmp_path)}, tmp_path, capsys)
    assert (code, err) == (0, "")
    assert [view.account for view in started] == [None]
