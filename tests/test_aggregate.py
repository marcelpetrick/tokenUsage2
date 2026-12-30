# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

import itertools
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from conftest import BERLIN
from tokenusage2.aggregate import (
    GroupBy,
    Lifetime,
    Metric,
    Period,
    Snapshot,
    Tally,
    build_snapshot,
    labels,
    lifetimes_of,
    period_start,
    periods_back,
    shift,
    usage_value,
)
from tokenusage2.model import Account, Event, QuotaWindow, Tool, Usage
from tokenusage2.pricing import Pricer
from tokenusage2.projects import project_name

ACCOUNTS = [
    Account("a", Tool.CLAUDE, Path("/a"), "alpha"),
    Account("b", Tool.CODEX, Path("/b"), "beta"),
]
TODAY = date(2026, 9, 10)
NOW = datetime.combine(TODAY, time(15), tzinfo=BERLIN).timestamp()
_keys = itertools.count()


def at(days_ago: int = 0, hour: int = 10, minute: int = 0) -> float:
    day = TODAY - timedelta(days=days_ago)
    return datetime.combine(day, time(hour, minute), tzinfo=BERLIN).timestamp()


def ev(
    ts: float,
    account: str = "a",
    *,
    model: str = "m1",
    backend: str = "anthropic",
    usage: Usage | None = None,
) -> Event:
    tool = Tool.CLAUDE if account == "a" else Tool.CODEX
    return Event(
        f"e{next(_keys)}",
        ts,
        tool,
        account,
        model,
        backend,
        "/w/alpha",
        "s",
        usage or Usage(input=100),
    )


def snap(events: list[Event], quotas: list[QuotaWindow] | None = None, **options) -> Snapshot:
    return build_snapshot(
        sorted(events, key=lambda e: e.ts), ACCOUNTS, quotas or [], now=NOW, tz=BERLIN, **options
    )


def test_period_arithmetic() -> None:
    assert period_start(Period.WEEK, TODAY) == date(2026, 9, 7)
    assert period_start(Period.MONTH, TODAY) == date(2026, 9, 1)
    assert shift(Period.MONTH, date(2026, 11, 1), 3) == date(2027, 2, 1)
    assert shift(Period.MONTH, date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert shift(Period.WEEK, date(2026, 9, 7), -1) == date(2026, 8, 31)
    assert periods_back(Period.DAY, date(2026, 9, 1), TODAY) == 9
    assert periods_back(Period.WEEK, date(2026, 9, 1), TODAY) == 1
    assert periods_back(Period.MONTH, date(2025, 12, 31), TODAY) == 9


def test_labels() -> None:
    assert labels(Period.DAY, TODAY) == ("10", "Thu 10 Sep 2026")
    assert labels(Period.WEEK, date(2026, 9, 7))[0] == "W37"
    assert labels(Period.MONTH, date(2026, 9, 1)) == ("Sep", "September 2026")


def test_year_view_uses_local_january_boundaries_and_scrolls() -> None:
    new_year = datetime(2026, 1, 1, tzinfo=BERLIN).timestamp()
    events = [ev(new_year - 1), ev(new_year, "b"), ev(NOW)]
    snapshot = snap(events, period=Period.YEAR, count=2)
    assert [(b.start, b.short, b.total.calls) for b in snapshot.buckets] == [
        (date(2025, 1, 1), "2025", 1),
        (date(2026, 1, 1), "2026", 2),
    ]
    assert snapshot.buckets[0].end_ts == new_year
    older = snap(events, period=Period.YEAR, count=1, cursor=1)
    assert older.selected_bucket is not None
    assert older.selected_bucket.long == "2025"
    assert older.breakdown[0].tally.total == 100


@pytest.mark.parametrize("year", [2026, 9999])
def test_year_cursor_stays_in_date_range(year: int) -> None:
    now = datetime(year, 9, 10, tzinfo=BERLIN).timestamp()
    for cursor, expected in [(0, year), (10**9, 1)]:
        snapshot = build_snapshot([], [], [], now=now, tz=BERLIN, period=Period.YEAR, cursor=cursor)
        assert snapshot.buckets[0].start == date(expected, 1, 1)


def test_lifetime_uses_filtered_history_and_current_time() -> None:
    old = datetime(2022, 4, 2, 12, tzinfo=BERLIN).timestamp()
    events = [
        ev(old - 86400, "b"),
        ev(old, usage=Usage(unsplit=50)),
        ev(at(5)),
        ev(NOW),
        ev(NOW + 1),
    ]
    snapshot = snap(
        events,
        period=Period.LIFETIME,
        account_filter="a",
        count=30,
        cursor=500,
        detail=GroupBy.SESSION,
    )
    assert snapshot.selected == 0
    (bucket,) = snapshot.buckets
    assert (bucket.start, bucket.long) == (date(2022, 4, 2), "Lifetime")
    assert bucket.total == snapshot.all
    assert (bucket.total.total, bucket.total.calls, bucket.total.unsplit) == (250, 2, 50)
    assert set(bucket.groups) == {"alpha"}
    (row,) = snapshot.breakdown
    assert row.extra == "2022-04-02 → 2026-09-10"
    assert row.tally.total == 250


def test_lifetime_without_visible_events_still_has_one_bucket() -> None:
    snapshot = snap([ev(NOW + 1)], period=Period.LIFETIME)
    (bucket,) = snapshot.buckets
    assert bucket.start == TODAY
    assert bucket.total.total == 0
    assert not snapshot.breakdown


def test_the_dst_change_day_is_exactly_one_bucket() -> None:
    now = datetime(2026, 10, 26, 12, tzinfo=BERLIN).timestamp()
    snapshot = build_snapshot([], [], [], now=now, tz=BERLIN, count=3)
    assert [b.end_ts - b.start_ts for b in snapshot.buckets] == [86400, 90000, 86400]


@pytest.mark.parametrize("now", [NOW, datetime(2026, 10, 26, 12, tzinfo=BERLIN).timestamp()])
@pytest.mark.parametrize("count", [1, 30])
@pytest.mark.parametrize("colliding_labels", [False, True])
@pytest.mark.parametrize("period", list(Period))
def test_account_summaries_match_request_by_request_path(
    now: float, count: int, colliding_labels: bool, period: Period
) -> None:
    accounts = ACCOUNTS
    if colliding_labels:
        # A synthetic account label can collide with a disambiguated label.
        accounts = [
            Account("a", Tool.CLAUDE, Path("/a"), "same"),
            Account("b", Tool.CODEX, Path("/b"), "same"),
            Account("c", Tool.CLAUDE, Path("/c"), "same [a]"),
        ]
    events = [
        ev(now - 12 * 86400, usage=Usage(unsplit=17)),
        ev(now - 8 * 86400, "b", usage=Usage(input=101, cache_read=11)),
        ev(now - 86400, usage=Usage(input=103, output=7)),
        ev(now, "b", usage=Usage(input=107, output=3)),
        ev(now + 1, usage=Usage(input=999)),
    ]
    if colliding_labels:
        events.insert(3, ev(now - 60, "c", usage=Usage(input=31)))
    events.sort(key=lambda event: event.ts)
    options = {
        "now": now,
        "tz": BERLIN,
        "count": count,
        "period": period,
        "group": GroupBy.ACCOUNT,
        "pricing": lambda *_: None,
    }
    fast = build_snapshot(events, accounts, [], priced=False, **options)
    reference = build_snapshot(events, accounts, [], priced=True, **options)
    for window in ("today", "week", "month", "all"):
        assert getattr(fast, window) == getattr(reference, window)
        assert [getattr(row, window) for row in fast.accounts] == [
            getattr(row, window) for row in reference.accounts
        ]


def test_totals_buckets_and_group_order() -> None:
    events = [ev(at(0, 9)), ev(at(0, 10), "b", usage=Usage(input=300)), ev(at(1)), ev(at(40))]
    snapshot = snap(events, count=7)
    assert [
        snapshot.today.total,
        snapshot.week.total,
        snapshot.month.total,
        snapshot.all.total,
    ] == [400, 500, 500, 600]
    assert len(snapshot.buckets) == 7
    assert snapshot.selected == 6
    assert snapshot.buckets[-1].total.total == 400
    assert snapshot.groups == ["beta", "alpha"]
    rows = {row.id: row for row in snapshot.accounts}
    assert rows["a"].today.total == 100
    assert rows["b"].today.total == 300
    assert rows["a"].all.calls == 3
    assert (snapshot.first_ts, snapshot.last_ts) == (at(40), at(0, 10))


def test_duplicate_account_labels_remain_separate_groups() -> None:
    accounts = [
        Account("live", Tool.CLAUDE, Path("/live"), "same"),
        Account("archived", Tool.CLAUDE, Path("/gone"), "same", origin="archive"),
    ]
    events = [
        Event("one", at(), Tool.CLAUDE, "live", "m", "", "", "", Usage(input=10)),
        Event("two", at(), Tool.CLAUDE, "archived", "m", "", "", "", Usage(input=20)),
    ]
    snapshot = build_snapshot(events, accounts, [], now=NOW, tz=BERLIN)
    assert snapshot.groups == ["same [archived]", "same [live]"]
    assert {name: tally.total for name, tally in snapshot.buckets[-1].groups.items()} == {
        "same [live]": 10,
        "same [archived]": 20,
    }


def test_cursor_scrolls_the_window_only_past_its_edge() -> None:
    inside = snap([ev(at(10))], count=5, cursor=2)
    assert inside.selected == 2
    assert inside.buckets[-1].start == TODAY
    beyond = snap([ev(at(10))], count=5, cursor=10)
    assert beyond.selected == 0
    assert beyond.buckets[0].start == date(2026, 8, 31)
    assert beyond.breakdown[0].tally.total == 100


def test_breakdowns_and_groupings() -> None:
    events = [
        ev(at(0, 9), model="big"),
        ev(at(0, 10), model="big"),
        ev(at(0, 11), model="small", backend="ollama@gpu", usage=Usage(output=50)),
    ]
    by_model = snap(events, detail=GroupBy.MODEL)
    assert [(r.name, r.extra, r.tally.calls) for r in by_model.breakdown] == [
        ("big", "anthropic", 2),
        ("small", "ollama@gpu", 1),
    ]
    by_project = snap(events, detail=GroupBy.PROJECT, metric=Metric.OUTPUT)
    assert [row.name for row in by_project.breakdown] == ["alpha"]
    assert snap(events, group=GroupBy.BACKEND).groups == ["anthropic", "ollama@gpu"]
    assert snap(events, group=GroupBy.TOOL).groups == ["claude"]
    relabelled = snap(events, group=GroupBy.BACKEND, backend=lambda e: f"via {e.route}")
    assert relabelled.groups == ["via anthropic", "via ollama@gpu"]
    assert snap(events, group=GroupBy.PROJECT).groups == ["alpha"]


def test_model_breakdown_keeps_distinct_backends_separate() -> None:
    hosted = ev(at(0, 9), model="same-model", backend="anthropic", usage=Usage(input=10))
    local = ev(at(0, 10), model="same-model", backend="ollama", usage=Usage(input=20))
    snapshot = snap([hosted, local], group=GroupBy.MODEL, detail=GroupBy.MODEL)
    rows = snapshot.breakdown
    assert {(row.name, row.extra, row.tally.total) for row in rows} == {
        ("same-model", "anthropic", 10),
        ("same-model", "ollama", 20),
    }
    assert {row.name for row in rows} == set(snapshot.groups)


def test_session_breakdown_disambiguates_matching_eight_character_prefixes() -> None:
    first = ev(at(0, 9), usage=Usage(input=10))
    second = ev(at(0, 10), usage=Usage(input=20))
    first.session, second.session = "abcdef12-first", "abcdef12-second"
    snapshot = snap([first, second], group=GroupBy.SESSION, detail=GroupBy.SESSION)
    assert set(snapshot.groups) == {"alpha · abcdef12-first", "alpha · abcdef12-second"}
    assert {row.tally.total for row in snapshot.breakdown} == {10, 20}


def test_session_disambiguation_only_uses_the_visible_timeline() -> None:
    older = ev(at(30), usage=Usage(input=30))
    current = ev(at(0), usage=Usage(input=10))
    older.session, current.session = "abcdef12-older", "abcdef12-current"
    snapshot = snap([older, current], count=1, group=GroupBy.SESSION, detail=GroupBy.SESSION)
    assert snapshot.groups == ["alpha · abcdef12"]
    assert [row.name for row in snapshot.breakdown] == snapshot.groups


def test_session_labels_resolve_each_visible_project_once_not_entire_history() -> None:
    events = [ev(at(30), usage=Usage(input=1)) for _ in range(500)]
    events.extend(ev(at(0), usage=Usage(input=1)) for _ in range(50))
    calls: list[str] = []

    def project(path: str) -> str:
        calls.append(path)
        return "alpha"

    snap(events, count=1, recent=0, group=GroupBy.SESSION, detail=GroupBy.SESSION, project=project)
    # One lookup for prefix disambiguation and one per grouping function.
    assert len(calls) == 3


def test_project_resolver_is_used_for_projects_sessions_and_recent_events() -> None:
    event = ev(at(0))
    event.project = "/work/repo/src"
    resolved = snap(
        [event],
        group=GroupBy.PROJECT,
        detail=GroupBy.SESSION,
        project=lambda _path: "repo",
    )
    assert resolved.groups == ["repo"]
    assert resolved.breakdown[0].name == "repo · s"
    assert resolved.project_labels == {"/work/repo/src": "repo"}


def test_supplied_lifetimes_replace_the_full_recount() -> None:
    events = [ev(at(40)), ev(at(0)), ev(at(0), "b")]
    recounted = snap(events)
    supplied = snap(events, lifetimes=lifetimes_of(events))
    assert (supplied.all, supplied.accounts) == (recounted.all, recounted.accounts)
    marker = snap(events, lifetimes={"a": Lifetime(Tally(calls=1, input=999), at(5))})
    assert marker.all.total == 999
    row = next(r for r in marker.accounts if r.id == "a")
    assert (row.all.total, row.last_ts) == (999, at(5))
    assert snap(events, lifetimes={}, account_filter="a").all.total == 0


def test_lifetime_cost_keeps_short_and_long_context_requests_in_separate_tiers() -> None:
    short = ev(at(1), account="b", model="gpt-6-sol", backend="openai", usage=Usage(input=100_000))
    long = ev(at(0), account="b", model="gpt-6-sol", backend="openai", usage=Usage(input=300_000))
    snapshot = snap(
        [short, long],
        metric=Metric.COST,
        pricing=Pricer().rates,
        lifetimes=lifetimes_of([short, long]),
    )
    # $0.20 for the short request + $1.20 for the >272K request at 2x input.
    assert snapshot.all.cost == pytest.approx(1.4)


def test_lifetime_cost_uses_haiku_long_context_threshold() -> None:
    short = ev(at(1), model="claude-haiku-5-5", usage=Usage(input=100_000))
    long = ev(at(0), model="claude-haiku-5-5", usage=Usage(input=150_000))
    snapshot = snap([short, long], metric=Metric.COST, pricing=Pricer().rates)
    assert snapshot.all.cost == pytest.approx(0.085)
    assert snapshot.accounts[0].all.cost == pytest.approx(0.085)


def test_codex_sol_62_cost_includes_cached_input_in_the_long_context_threshold() -> None:
    short = ev(
        at(0),
        account="b",
        model="gpt-6.2-sol",
        backend="openai",
        usage=Usage(input=2_000, cache_read=270_000, output=1_000),
    )
    long = ev(
        at(0),
        account="b",
        model="gpt-6.2-sol",
        backend="openai",
        usage=Usage(input=2_001, cache_read=270_000, output=1_000),
    )
    events = [short, long]
    snapshot = snap(
        events, metric=Metric.COST, pricing=Pricer().rates, lifetimes=lifetimes_of(events)
    )

    # At 272K: $0.004 input + $0.027 cached + $0.01 output.
    # Above 272K: $0.008004 input + $0.054 cached + $0.015 output.
    for tally in (snapshot.today, snapshot.all, snapshot.breakdown[0].tally):
        assert tally.cost == pytest.approx(0.118004)
        assert tally.unpriced == 0


def test_account_filter() -> None:
    snapshot = snap([ev(at(0)), ev(at(0), "b")], account_filter="b")
    assert [row.id for row in snapshot.accounts] == ["b"]
    assert snapshot.today.total == 100


def test_rate_hourly_running_and_last_request() -> None:
    snapshot = snap(
        [
            ev(NOW - 60, usage=Usage(input=100, cache_read=400, output=50)),
            ev(NOW - 2 * 3600),
        ],
        running={"a": 2},
    )
    row = next(r for r in snapshot.accounts if r.id == "a")
    assert (row.running, row.rate, row.fresh_rate) == (2, 110.0, 30.0)
    assert (snapshot.rate, snapshot.fresh_rate) == (110.0, 30.0)
    assert (
        snapshot.rate_window.input,
        snapshot.rate_window.cache_read,
        snapshot.rate_window.output,
    ) == (100, 400, 50)
    assert (row.hourly[23], row.hourly[21]) == (550, 100)
    assert row.last_ts == NOW - 60


def test_rate_uses_the_trailing_five_minutes_and_excludes_retained_totals() -> None:
    inside = ev(NOW - 300, usage=Usage(input=5, cache_read=10, output=15))
    too_old = ev(NOW - 300.001, usage=Usage(input=1_000_000))
    retained = ev(NOW - 60, usage=Usage(unsplit=2_000_000))
    snapshot = snap([too_old, inside, retained])

    assert (snapshot.rate, snapshot.fresh_rate) == (6.0, 4.0)
    assert snapshot.rate_window.calls == 1


def test_quota_windows_roll_over_and_sort() -> None:
    quotas = [
        QuotaWindow("a", "week", 50, NOW + 10, NOW, "x"),
        QuotaWindow("a", "5h", 90, NOW - 10, NOW - 100, "x"),
        QuotaWindow("gone", "5h", 1, None, NOW, "x"),
    ]
    row = next(r for r in snap([], quotas).accounts if r.id == "a")
    assert [(q.window, q.used, q.rolled) for q in row.quotas] == [
        ("5h", None, True),
        ("week", 50, False),
    ]


def test_heatmap_by_weekday_and_hour() -> None:
    snapshot = snap([ev(at(0, 14, 30)), ev(at(7, 14, 5)), ev(at(40, 14))])
    assert snapshot.heatmap[3][14] == 200
    assert sum(map(sum, snapshot.heatmap)) == 200


def test_heatmap_uses_the_wall_clock_hour_on_dst_days() -> None:
    def cell(moment: datetime) -> tuple[int, int]:
        ts = moment.timestamp()
        snapshot = build_snapshot([ev(ts)], ACCOUNTS, [], now=ts + 3600, tz=BERLIN)
        ((row, hour),) = [
            (row, hour)
            for row, cells in enumerate(snapshot.heatmap)
            for hour, value in enumerate(cells)
            if value
        ]
        return row, hour

    sunday = 6
    assert cell(datetime(2026, 3, 29, 10, 30, tzinfo=BERLIN)) == (sunday, 10)  # 23-hour day
    assert cell(datetime(2026, 10, 25, 10, 30, tzinfo=BERLIN)) == (sunday, 10)  # 25-hour day
    assert cell(datetime(2026, 10, 25, 2, 30, fold=1, tzinfo=BERLIN)) == (sunday, 2)  # repeated
    assert cell(datetime(2026, 10, 25, 23, 59, tzinfo=BERLIN)) == (sunday, 23)


def test_metrics_and_retained_totals() -> None:
    tally = Tally()
    tally.add(Usage(unsplit=100))
    tally.add(Usage(input=10, cache_read=30, cache_write=10, output=5))
    assert tally.calls == 1
    assert [tally.value(m) for m in Metric] == [155, 15, 5, 0.0]
    assert (tally.hatched(Metric.TOTAL), tally.hatched(Metric.FRESH)) == (100, 0)
    assert tally.cache_share == 30 / 50
    assert Tally().cache_share == 0.0
    snapshot = snap([ev(at(1), usage=Usage(unsplit=1000)), ev(at(0))])
    assert snapshot.has_hatched
    fresh = snap([ev(at(1), usage=Usage(unsplit=1000)), ev(at(0))], metric=Metric.FRESH)
    assert (fresh.has_retained, fresh.has_hatched) == (True, False)
    assert [event.usage.unsplit for event in snapshot.recent] == [0]
    assert next(r for r in snapshot.accounts if r.id == "a").last_ts == at(0)
    assert usage_value(Usage(output=3), Metric.OUTPUT) == 3
    assert usage_value(Usage(input=1, cache_read=9), Metric.FRESH) == 1


def test_project_name() -> None:
    assert project_name("") == "(unknown)"
    assert project_name("/a/b/") == "b"
    assert project_name("(retained daily total)") == "(retained daily total)"
    assert project_name("/") == "/"


def test_absurd_cursor_stays_in_date_range() -> None:
    snapshot = build_snapshot(
        [], [], [], now=NOW, tz=BERLIN, period=Period.MONTH, cursor=10**9, count=6
    )
    assert snapshot.selected == 0
    assert snapshot.buckets[0].start.year > 1500


def test_empty_snapshot() -> None:
    snapshot = build_snapshot([], [], [], now=NOW, tz=BERLIN)
    assert (snapshot.groups, snapshot.breakdown, snapshot.first_ts) == ([], [], None)
    assert len(snapshot.buckets) == 30
    assert not snapshot.has_hatched
    assert snapshot.selected_bucket is snapshot.buckets[-1]


def test_events_exactly_at_midnight_open_their_own_bucket() -> None:
    # A float epoch has no room for a 1e-9 nudge; the edge itself must bucket right.
    oldest = at(6, 0)
    snapshot = snap([ev(oldest), ev(at(1, 0))], count=7)
    assert snapshot.buckets[0].start_ts == oldest
    assert [bucket.total.calls for bucket in snapshot.buckets] == [1, 0, 0, 0, 0, 1, 0]
    assert snapshot.heatmap[period_start(Period.DAY, TODAY - timedelta(days=6)).weekday()][0] == (
        100
    )


def test_future_events_do_not_enter_current_views() -> None:
    present = ev(NOW - 60, usage=Usage(input=100))
    exact = ev(NOW, usage=Usage(input=50))
    later_today = ev(NOW + 60, usage=Usage(input=200))
    later_week = ev(NOW + 2 * 86400, usage=Usage(input=300))

    snapshot = snap([present, exact, later_today, later_week])
    row = snapshot.accounts[0]

    assert snapshot.buckets[-1].total.total == 150
    assert sum(item.tally.total for item in snapshot.breakdown) == 150
    assert (snapshot.today.total, snapshot.week.total, snapshot.month.total) == (150, 150, 150)
    assert snapshot.all.total == 150
    assert row.all.total == 150
    assert snapshot.rate == 30
    assert sum(row.hourly) == 150
    assert sum(map(sum, snapshot.heatmap)) == 150
    assert [event.key for event in snapshot.recent] == [exact.key, present.key]
    assert row.last_ts == snapshot.last_ts == NOW


def test_future_events_do_not_enter_all_time_costs_or_unpriced_counts() -> None:
    past = ev(NOW, model="claude-haiku-5-5", usage=Usage(input=150_000))
    future = ev(NOW + 1, model="claude-haiku-5-5", usage=Usage(input=200_000))
    unknown = ev(NOW + 2, model="unknown", usage=Usage(input=100))
    snapshot = snap(
        [past, future, unknown],
        metric=Metric.COST,
        pricing=Pricer().rates,
        lifetimes=lifetimes_of([past, future, unknown]),
    )
    assert snapshot.all.total == 150_000
    assert snapshot.all.cost == pytest.approx(0.075)
    assert snapshot.all.unpriced == 0
    assert snapshot.accounts[0].all.cost == pytest.approx(0.075)


def test_cost_view_prices_buckets_totals_and_lifetimes() -> None:
    events = [
        ev(at(0), model="claude-opus-5", usage=Usage(input=1_000_000)),
        ev(at(0, 11), model="north", backend="", usage=Usage(output=10)),
        ev(at(0), "b", model="gpt", backend="openai", usage=Usage(input=5)),
    ]
    rates = Pricer().rates
    cost = snap(events, metric=Metric.COST, pricing=rates)
    assert cost.buckets[-1].total.cost == pytest.approx(5.0)
    assert (cost.today.cost, cost.all.cost, cost.all.unpriced) == (
        pytest.approx(5.0),
        pytest.approx(5.0),
        15,
    )
    row = next(r for r in cost.accounts if r.id == "a")
    assert row.all.cost == pytest.approx(5.0)
    assert cost.groups == ["alpha"]
    tokens = snap(events, pricing=rates)
    assert tokens.buckets[-1].total.cost == 0.0
    assert {r.name: r.tally.cost for r in tokens.breakdown} == {
        "claude-opus-5": pytest.approx(5.0),
        "north": 0.0,
        "gpt": 0.0,
    }
    assert next(r for r in tokens.breakdown if r.name == "gpt").tally.unpriced == 5
    assert next(r for r in tokens.breakdown if r.name == "north").tally.unpriced == 10
    assert snap(events, pricing=rates, priced=True).all.cost == pytest.approx(5.0)
    assert snap(events, metric=Metric.COST).all.unpriced == sum(e.usage.total for e in events)


def test_breakdown_by_session_shows_first_and_last_request() -> None:
    def request(ts: float, session: str, project: str) -> Event:
        return Event(
            f"s{ts}", ts, Tool.CLAUDE, "a", "m", "anthropic", project, session, Usage(input=10)
        )

    events = [
        request(at(0, 9), "abcdef123456", "/w/alpha"),
        request(at(0, 11, 30), "abcdef123456", "/w/alpha"),
        request(at(0, 10), "zzz", "/w/beta"),
    ]
    snapshot = snap(events, detail=GroupBy.SESSION)
    assert [(r.name, r.extra, r.tally.calls) for r in snapshot.breakdown] == [
        ("alpha · abcdef12", "09:00 → 11:30", 2),
        ("beta · zzz", "10:00 → 10:00", 1),
    ]
    assert "alpha · abcdef12" in snap(events, group=GroupBy.SESSION).groups
    retained = [request(at(0, 8), "", "(retained daily total)")]
    assert snap(retained, detail=GroupBy.SESSION).breakdown[0].name.endswith(" · -")


def test_events_of_unlisted_accounts_count_in_totals_but_get_no_row() -> None:
    stray = ev(NOW - 60, "z", usage=Usage(input=70))
    listed = ev(NOW - 120, usage=Usage(input=30))
    snapshot = snap([listed, stray], lifetimes=lifetimes_of([listed, stray]))
    assert {row.id for row in snapshot.accounts} >= {"a"}
    assert "z" not in {row.id for row in snapshot.accounts}
    assert (snapshot.today.total, snapshot.all.total) == (100, 100)
    assert snapshot.rate_window.calls == 2


def test_future_dated_accounts_fall_back_to_their_newest_visible_request() -> None:
    events = [
        ev(NOW - 300, "a"),
        ev(NOW - 200, "b"),
        ev(NOW - 100, "b"),
        ev(NOW + 600, "a"),
        ev(NOW + 600, "b"),
    ]
    rows = {row.id: row for row in snap(events).accounts}
    assert (rows["a"].last_ts, rows["b"].last_ts) == (NOW - 300, NOW - 100)
    only_future = {row.id: row for row in snap([ev(NOW + 600, "a")]).accounts}
    assert only_future["a"].last_ts is None
