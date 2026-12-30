# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Command line entry point: live dashboard, one frame, JSON, or the sources report."""

import argparse
import json
import math
import os
import shutil
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing, suppress
from dataclasses import asdict, replace
from datetime import datetime, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tokenusage2.aggregate import (
    DEFAULT_BUCKETS,
    RATE_MINUTES,
    RATE_SECONDS,
    GroupBy,
    Metric,
    Period,
    Snapshot,
    Tally,
)
from tokenusage2.alerts import evaluate, typical_rate
from tokenusage2.config import ConfigError, load_config
from tokenusage2.demo import DemoSource
from tokenusage2.export import TIMELINE_FIELDS, timeline_groups, timeline_rows, to_csv
from tokenusage2.ingest import ScanReport
from tokenusage2.live import LiveSource, Source
from tokenusage2.model import Tool
from tokenusage2.parsers import parse_claude_quota_stream
from tokenusage2.preferences import Preferences, default_preferences_path, load_preferences
from tokenusage2.provider_status import ProviderStatus
from tokenusage2.render import THEME_NAMES, View, mask, render
from tokenusage2.store import Store, StoreError
from tokenusage2.tui import bucket_count, data_span, run, status_text, take_snapshot
from tokenusage2.version import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tokenusage2",
        description="Live token usage of Claude Code, Codex CLI and OpenCode across every "
        "local account, with daily, weekly, monthly, yearly and lifetime views.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="print one frame and exit")
    mode.add_argument("--json", action="store_true", help="print a JSON snapshot and exit")
    mode.add_argument("--csv", action="store_true", help="print the timeline as CSV and exit")
    mode.add_argument(
        "--import-claude-quota",
        metavar="ACCOUNT",
        help="read Claude Code stream-json on stdin and update an archived account's quota",
    )
    mode.add_argument(
        "--doctor",
        action="store_true",
        help="show discovered homes, sources and reconciliation, then exit",
    )
    parser.add_argument(
        "--demo", action="store_true", help="use synthetic data (safe for screenshots)"
    )
    parser.add_argument("--period", choices=[p.value for p in Period])
    parser.add_argument(
        "--group",
        choices=[g.value for g in GroupBy],
        help="what colours the timeline",
    )
    parser.add_argument(
        "--breakdown",
        choices=[g.value for g in GroupBy],
        help="how the selected bucket is broken down",
    )
    parser.add_argument("--metric", choices=[m.value for m in Metric])
    parser.add_argument("--account", help="show only this account (label or id)")
    parser.add_argument(
        "--theme", choices=THEME_NAMES, help="colour theme (default: 'plain' when NO_COLOR is set)"
    )
    parser.add_argument("--interval", type=float, help="refresh seconds")
    parser.add_argument("--archive", type=Path, help="archive database path")
    parser.add_argument(
        "--no-archive",
        action="store_true",
        help="keep everything in memory (re-reads all logs every start)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="config file (default: $XDG_CONFIG_HOME/tokenusage2/config.toml)",
    )
    parser.add_argument("--home", type=Path, help="search agent homes under this directory")
    parser.add_argument("--tz", help="IANA time zone for day boundaries (default: system)")
    parser.add_argument("--width", type=int, help="frame width for --once")
    parser.add_argument("--height", type=int, help="frame height for --once")
    parser.add_argument(
        "--color",
        choices=("auto", "always", "never"),
        default="auto",
        help="colour for --once (auto: only on a terminal)",
    )
    parser.add_argument(
        "--redact",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="mask account names and e-mail addresses",
    )
    provider_status = parser.add_mutually_exclusive_group()
    provider_status.add_argument(
        "--provider-status",
        dest="provider_status",
        action="store_true",
        help="check the official Claude and Codex status APIs",
    )
    provider_status.add_argument(
        "--no-provider-status",
        dest="provider_status",
        action="store_false",
        help="disable provider checks configured in config.toml",
    )
    parser.set_defaults(provider_status=None)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _zone_file(path: Path, key: str) -> tzinfo | None:
    try:
        with path.open("rb") as handle:
            return ZoneInfo.from_file(handle, key=key)
    except OSError, ValueError:
        return None


def resolve_tz(
    name: str | None, env: Mapping[str, str], localtime: Path = Path("/etc/localtime")
) -> tzinfo:
    """The zone for day boundaries. Only ``--tz`` must name an IANA zone.

    ``TZ`` never stops the dashboard: a zone name or a zone file
    (``TZ=:/etc/localtime``) is used, and anything else — a POSIX rule such as
    ``CET-1CEST,M3.5.0,M10.5.0/3`` — falls back to the system zone, as an unset
    ``TZ`` does.
    """
    if name:
        return ZoneInfo(name)
    value = env.get("TZ", "").removeprefix(":")
    if value.startswith("/"):
        zone = _zone_file(Path(value), value)
        if zone is not None:
            return zone
    elif value:
        with suppress(ZoneInfoNotFoundError, ValueError):
            return ZoneInfo(value)
    system = _zone_file(localtime, "localtime")
    return system or datetime.now().astimezone().tzinfo or ZoneInfo("UTC")


def default_archive(home: Path, env: Mapping[str, str]) -> Path:
    base = Path(env.get("XDG_DATA_HOME") or home / ".local" / "share")
    return base / "tokenusage2" / "archive.sqlite"


def default_exports(home: Path, env: Mapping[str, str]) -> Path:
    base = Path(env.get("XDG_DATA_HOME") or home / ".local" / "share")
    return base / "tokenusage2" / "exports"


def _tally(tally: Tally) -> dict:
    return {**asdict(tally), "total": tally.total}


def _rate(tally: Tally) -> dict:
    names = ("input", "cache_read", "cache_write", "output", "reasoning", "fresh", "total")
    return {
        "window_seconds": RATE_SECONDS,
        "requests": tally.calls,
        "tokens": {name: getattr(tally, name) for name in names},
        "tokens_per_minute": {
            name: round(getattr(tally, name) / RATE_MINUTES, 1) for name in names
        },
    }


def _iso(ts: float | None, tz: tzinfo) -> str | None:
    return datetime.fromtimestamp(ts, tz).isoformat(timespec="seconds") if ts else None


def snapshot_json(
    snapshot: Snapshot,
    tz: tzinfo,
    redact: bool,
    provider_statuses: Sequence[ProviderStatus] = (),
) -> dict:
    return {
        "generated_at": _iso(snapshot.now, tz),
        "period": str(snapshot.period),
        "group": str(snapshot.group),
        "metric": str(snapshot.metric),
        "totals": {
            name: _tally(getattr(snapshot, name)) for name in ("today", "week", "month", "all")
        },
        "rate_tokens_per_minute": round(snapshot.rate, 1),
        "fresh_rate_tokens_per_minute": round(snapshot.fresh_rate, 1),
        "rate": _rate(snapshot.rate_window),
        "provider_status": [
            {
                "provider": status.provider,
                "health": str(status.health),
                "detail": status.detail,
                "checked_at": _iso(status.checked_at, tz),
                "url": status.url,
            }
            for status in provider_statuses
        ],
        "accounts": [
            {
                "id": f"{row.tool}:{index}" if redact else row.id,
                "label": row.display_label(redact),
                "tool": str(row.tool),
                "identity": mask(row.identity) if redact else row.identity,
                "plan": row.plan,
                "running": row.running,
                "archived": row.archived,
                "last_request": _iso(row.last_ts, tz),
                **{name: _tally(getattr(row, name)) for name in ("today", "week", "month", "all")},
                "quotas": [
                    {
                        "window": q.window,
                        "used_percent": q.used,
                        "rolled": q.rolled,
                        "resets_at": _iso(q.resets_at, tz),
                        "observed_at": _iso(q.observed_at, tz),
                        "source": "local file" if redact and "/" in q.source else q.source,
                    }
                    for q in row.quotas
                ],
            }
            for index, row in enumerate(snapshot.accounts, start=1)
        ],
        "buckets": [
            {
                "start": bucket.start.isoformat(),
                "label": bucket.long,
                "total": _tally(bucket.total),
                "cache_share": round(bucket.total.cache_share, 4),
                "groups": {
                    name: _tally(tally)
                    for name, tally in timeline_groups(snapshot, bucket, redact).items()
                },
            }
            for bucket in snapshot.buckets
        ],
        "breakdown": {
            "bucket": snapshot.selected_bucket.long if snapshot.selected_bucket else None,
            "by": str(snapshot.detail),
            "rows": [
                {
                    "name": snapshot.display_detail(row, redact),
                    "extra": row.extra,
                    **_tally(row.tally),
                }
                for row in snapshot.breakdown
            ],
        },
    }


def _account_id(source: Source, wanted: str | None) -> str | None:
    if wanted is None:
        return None
    for account in source.accounts():
        if wanted in {account.id, account.label}:
            return account.id
    raise LookupError(wanted)


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    proc: Path = Path("/proc"),
    clock: Callable[[], float] = time.time,
) -> int:
    args = build_parser().parse_args(argv)
    env = dict(os.environ) if env is None else dict(env)
    home = args.home or Path(env.get("HOME") or Path.home())
    if args.import_claude_quota is not None:
        if args.demo or args.no_archive:
            print("tokenusage2: quota import requires a persistent archive", file=sys.stderr)
            return 2
        return _import_claude_quota(
            args.archive or default_archive(home, env), args.import_claude_quota, clock
        )
    try:
        tz = resolve_tz(args.tz, env)
    except ZoneInfoNotFoundError, ValueError:
        print(f"tokenusage2: unknown time zone: {args.tz}", file=sys.stderr)
        return 2
    if args.interval is not None and (not math.isfinite(args.interval) or args.interval <= 0):
        print("tokenusage2: --interval must be a finite positive number", file=sys.stderr)
        return 2
    if any(value is not None and value <= 0 for value in (args.width, args.height)):
        print("tokenusage2: --width and --height must be positive", file=sys.stderr)
        return 2

    source: Source
    if args.demo:
        source = DemoSource(tz, clock)
    else:
        try:
            config = load_config(args.config, home, env)
            archive = None if args.no_archive else args.archive or default_archive(home, env)
            store = Store(archive)
        except (ConfigError, StoreError) as error:
            print(f"tokenusage2: {error}", file=sys.stderr)
            return 2
        try:
            source = LiveSource(
                store,
                home,
                env,
                config,
                tz,
                proc,
                clock,
                provider_status=args.provider_status,
            )
        except StoreError as error:
            store.close()
            print(f"tokenusage2: {error}", file=sys.stderr)
            return 2
    try:
        return _run(
            args,
            source,
            env,
            tz,
            clock,
            default_exports(home, env),
            default_preferences_path(home, env),
        )
    except StoreError as error:
        print(f"tokenusage2: {error}", file=sys.stderr)
        return 2
    finally:
        source.close()


def _import_claude_quota(archive: Path, selector: str, clock: Callable[[], float]) -> int:
    quotas = parse_claude_quota_stream(selector, sys.stdin.buffer, clock())
    if not quotas:
        print("tokenusage2: no Claude quota utilization in the stream", file=sys.stderr)
        return 1
    try:
        with closing(Store(archive)) as store:
            store.begin()
            if outdated := store.newer_schema():
                raise StoreError(outdated)
            matches = [
                account.id
                for account in store.load_accounts()
                if account.tool is Tool.CLAUDE and selector in (account.id, account.label)
            ]
            if len(matches) != 1:
                raise StoreError("quota import requires an unambiguous archived Claude account")
            count = store.upsert_quotas(replace(quota, account=matches[0]) for quota in quotas)
            store.commit()
    except StoreError as error:
        print(f"tokenusage2: {error}", file=sys.stderr)
        return 2
    print(f"Updated {count} Claude quota windows")
    return 0


def _outdated(report: ScanReport) -> int:
    """Exit status 2, with the reason, when a newer tokenusage2 owns the archive."""
    if not report.outdated:
        return 0
    print(f"tokenusage2: {report.outdated}", file=sys.stderr)
    return 2


def _initial_view(
    args: argparse.Namespace,
    env: Mapping[str, str],
    preferences_path: Path,
    *,
    interactive: bool,
) -> tuple[View, View, str | None]:
    """Factory defaults, then saved choices, then explicit flags."""
    factory = View(theme="plain" if env.get("NO_COLOR") else "default")
    view = View()
    Preferences.from_view(factory).apply(view)
    saved = load_preferences(preferences_path) if interactive else Preferences.from_view(factory)
    if interactive:
        saved.apply(view)
    if args.period is not None:
        view.period = Period(args.period)
    if args.group is not None:
        view.group = GroupBy(args.group)
    if args.metric is not None:
        view.metric = Metric(args.metric)
    if args.breakdown is not None:
        view.detail = GroupBy(args.breakdown)
    if args.theme is not None:
        view.theme = args.theme
    elif env.get("NO_COLOR"):
        view.theme = "plain"
    if args.redact is not None:
        view.redact = args.redact
    if args.interval is not None:
        view.interval = args.interval
    wanted_account = args.account if args.account is not None else saved.account
    view.account = wanted_account
    return view, factory, wanted_account


def _run(
    args: argparse.Namespace,
    source: Source,
    env: Mapping[str, str],
    tz: tzinfo,
    clock: Callable[[], float],
    export_dir: Path,
    preferences_path: Path,
) -> int:
    interactive = not (args.doctor or args.json or args.once or args.csv)
    view, factory, wanted_account = _initial_view(
        args, env, preferences_path, interactive=interactive
    )
    try:
        view.account = _account_id(source, wanted_account)
    except LookupError:
        if args.account is None:
            view.account = None  # a removed account must not prevent restart
        else:
            labels = (
                ", ".join(
                    dict.fromkeys(
                        str(a.tool) if view.redact else a.label for a in source.accounts()
                    )
                )
                or "none"
            )
            requested = "" if view.redact else f" {args.account!r}"
            print(f"tokenusage2: unknown account{requested} (known: {labels})", file=sys.stderr)
            return 2

    if args.doctor:
        report = source.scan()
        source.wait_provider_status()
        print("\n".join(source.sources(view.redact)))
        return _outdated(report)
    if args.json or args.once or args.csv:
        report = source.scan()
        if args.json or args.once:
            source.wait_provider_status()
        if report.outdated:
            return _outdated(report)
        width, height = shutil.get_terminal_size((160, 48))
        width, height = args.width or width, args.height or height
        now = clock()
        span = data_span(source, view, now, tz)
        if args.once:
            count = bucket_count(view, width, height, len(source.accounts()), span)
        else:  # an export covers the whole history, whatever the terminal size
            count = max(1, span or DEFAULT_BUCKETS[view.period])
        snapshot = take_snapshot(
            source,
            view,
            now=now,
            tz=tz,
            count=count,
            priced=True if args.json or args.csv else None,
        )
        alerts = evaluate(
            snapshot,
            source.alert_settings(),
            typical_rate(source.events(), now),
            redact=view.redact,
        )
        if args.csv:
            print(to_csv(timeline_rows(snapshot, redact=view.redact), TIMELINE_FIELDS), end="")
            return 0
        if args.json:
            data = snapshot_json(snapshot, tz, view.redact, source.provider_statuses())
            data["alerts"] = [alert.text for alert in alerts]
            print(json.dumps(data, indent=2))
            return 0
        colored = args.color == "always" or (args.color == "auto" and sys.stdout.isatty())
        if not colored:
            view.theme = "plain"
        lines = render(
            snapshot,
            view,
            width,
            height,
            tz=tz,
            status=status_text(report, source, view),
            mode=source.mode,
            provider_statuses=source.provider_statuses(),
            alert=alerts[0].text if alerts else "",
        )
        print("\n".join(lines))
        return 0
    if not (sys.stdout.isatty() and sys.stdin.isatty()):
        print(
            "tokenusage2: the live dashboard needs a terminal; "
            "use --once, --json, --csv or --doctor",
            file=sys.stderr,
        )
        return 2
    return run(
        source,
        view,
        tz,
        clock=clock,
        export_dir=export_dir,
        preferences_path=preferences_path,
        factory=factory,
    )
