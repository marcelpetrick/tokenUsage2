# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Everything the dashboard shows, computed from the event list. No I/O.

Bucket edges are local midnights computed with ``zoneinfo``, so days that are
23 or 25 hours long around DST changes are still exactly one bucket.
"""

import math
from bisect import bisect_left
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, tzinfo
from enum import StrEnum

from tokenusage2.model import Account, Event, QuotaWindow, Tool, Usage
from tokenusage2.pricing import ANTHROPIC_PRICES, OPENAI_PRICES, Rates
from tokenusage2.projects import project_name

WINDOW_SECONDS = {"5h": 5 * 3600, "week": 7 * 86400}
RATE_SECONDS = 5 * 60
RATE_MINUTES = RATE_SECONDS / 60
#: Keeps date arithmetic in range however far back a cursor is pushed.
MAX_CURSOR = 5000
# All built-in pricing boundaries are retained separately for lifetime sums.
_PRICE_THRESHOLDS = tuple(
    sorted(
        {
            rates.long_context_threshold
            for _, rates in (*ANTHROPIC_PRICES, *OPENAI_PRICES)
            if rates.long_context_threshold is not None
        }
    )
)


class Period(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"
    LIFETIME = "lifetime"


class GroupBy(StrEnum):
    ACCOUNT = "account"
    TOOL = "tool"
    BACKEND = "backend"
    MODEL = "model"
    PROJECT = "project"
    SESSION = "session"


class Metric(StrEnum):
    TOTAL = "total"
    FRESH = "fresh"
    OUTPUT = "output"
    COST = "cost"


DEFAULT_BUCKETS = {
    Period.DAY: 30,
    Period.WEEK: 16,
    Period.MONTH: 12,
    Period.YEAR: 1,
    Period.LIFETIME: 1,
}
METRIC_HELP = {
    Metric.TOTAL: "all tokens incl. cache",
    Metric.FRESH: "fresh input + output",
    Metric.OUTPUT: "output tokens",
    Metric.COST: "standard-rate estimate (USD)",
}


@dataclass(slots=True)
class Tally:
    calls: int = 0
    input: int = 0
    cache_read: int = 0
    cache_write: int = 0
    output: int = 0
    reasoning: int = 0
    unsplit: int = 0
    cache_write_1h: int = 0
    cost: float = 0.0
    unpriced: int = 0

    def add(self, usage: Usage, rates: Rates | None = None) -> None:
        if not usage.unsplit:
            self.calls += 1
        self.input += usage.input
        self.cache_read += usage.cache_read
        self.cache_write += usage.cache_write
        self.output += usage.output
        self.reasoning += usage.reasoning
        self.unsplit += usage.unsplit
        self.cache_write_1h += usage.cache_write_1h
        if rates is None:
            self.unpriced += usage.total
        else:
            self.cost += rates.cost(usage)
            self.unpriced += usage.unsplit

    def remove(self, usage: Usage) -> None:
        if not usage.unsplit:
            self.calls -= 1
        self.input -= usage.input
        self.cache_read -= usage.cache_read
        self.cache_write -= usage.cache_write
        self.output -= usage.output
        self.reasoning -= usage.reasoning
        self.unsplit -= usage.unsplit
        self.cache_write_1h -= usage.cache_write_1h
        self.unpriced -= usage.total

    def merge(self, other: Tally) -> None:
        self.calls += other.calls
        self.input += other.input
        self.cache_read += other.cache_read
        self.cache_write += other.cache_write
        self.output += other.output
        self.reasoning += other.reasoning
        self.unsplit += other.unsplit
        self.cache_write_1h += other.cache_write_1h
        self.cost += other.cost
        self.unpriced += other.unpriced

    def copy(self) -> Tally:
        return replace(self)

    @property
    def total(self) -> int:
        return self.input + self.cache_read + self.cache_write + self.output + self.unsplit

    @property
    def fresh(self) -> int:
        return self.input + self.output

    @property
    def cache_share(self) -> float:
        prompt = self.input + self.cache_read + self.cache_write
        return self.cache_read / prompt if prompt else 0.0

    def value(self, metric: Metric) -> float:
        if metric is Metric.COST:
            return self.cost
        if metric is Metric.FRESH:
            return self.input + self.output
        if metric is Metric.OUTPUT:
            return self.output
        return self.total

    def hatched(self, metric: Metric) -> int:
        """The part of ``value`` that comes from retained, unsplit totals."""
        return self.unsplit if metric is Metric.TOTAL else 0


@dataclass(slots=True)
class Lifetime:
    """An account's all-time totals, kept current instead of recounted per frame."""

    tally: Tally = field(default_factory=Tally)
    last_ts: float | None = None
    #: Per (tool, model, route, pricing tier): all-time cost comes from these sums.
    #: The tier split keeps request-level long-context pricing exact after aggregation.
    models: dict[tuple[Tool, str, str, int], Tally] = field(default_factory=dict)


def lifetime_key(event: Event) -> tuple[Tool, str, str, int]:
    """The dimensions that can change one request's standard token rates."""
    usage = event.usage
    prompt = usage.input + usage.cache_read + usage.cache_write
    tier = bisect_left(_PRICE_THRESHOLDS, prompt)
    return event.tool, event.model, event.route, tier


def lifetimes_of(events: Iterable[Event]) -> dict[str, Lifetime]:
    """All-time totals and newest request per account, in one pass."""
    found: dict[str, Lifetime] = {}
    for event in events:
        lifetime = found.get(event.account)
        if lifetime is None:
            lifetime = found[event.account] = Lifetime()
        lifetime.tally.add(event.usage)
        key = lifetime_key(event)
        per_model = lifetime.models.get(key)
        if per_model is None:
            per_model = lifetime.models[key] = Tally()
        per_model.add(event.usage)
        if not event.usage.unsplit and (lifetime.last_ts is None or event.ts > lifetime.last_ts):
            lifetime.last_ts = event.ts
    return found


type Pricing = Callable[[Tool, str, str], Rates | None]


def lifetime_cost(lifetime: Lifetime, pricing: Pricing) -> tuple[float, int]:
    """All-time cost and unpriced tokens of an account, from its per-model sums."""
    cost, unpriced = 0.0, 0
    for (tool, model, route, tier), tally in lifetime.models.items():
        rates = pricing(tool, model, route)
        if rates is None:
            unpriced += tally.total
        else:
            threshold = rates.long_context_threshold
            long_context = threshold is not None and tier > bisect_left(
                _PRICE_THRESHOLDS, threshold
            )
            cost += rates.cost(tally, long_context=long_context)
            unpriced += tally.unsplit
    return cost, unpriced


def usage_value(usage: Usage, metric: Metric) -> int:
    """Per-request value for sparklines and the heatmap (tokens, also in cost mode)."""
    if metric is Metric.FRESH:
        return usage.fresh
    if metric is Metric.OUTPUT:
        return usage.output
    return usage.total


def period_start(period: Period, day: date) -> date:
    if period is Period.WEEK:
        return day - timedelta(days=day.weekday())
    if period is Period.MONTH:
        return day.replace(day=1)
    if period is Period.YEAR:
        return date(day.year, 1, 1)
    return day


def shift(period: Period, start: date, steps: int) -> date:
    if period is Period.DAY:
        return start + timedelta(days=steps)
    if period is Period.WEEK:
        return start + timedelta(weeks=steps)
    if period is Period.YEAR:
        return date(start.year + steps, 1, 1)
    months = start.year * 12 + start.month - 1 + steps
    return date(months // 12, months % 12 + 1, 1)


def periods_back(period: Period, earlier: date, later: date) -> int:
    """How many whole periods separate the buckets of ``earlier`` and ``later``."""
    first, last = period_start(period, earlier), period_start(period, later)
    if period is Period.MONTH:
        return (last.year * 12 + last.month) - (first.year * 12 + first.month)
    if period is Period.YEAR:
        return last.year - first.year
    days = (last - first).days
    return days // 7 if period is Period.WEEK else days


def midnight(day: date, tz: tzinfo) -> float:
    return datetime.combine(day, time(0), tzinfo=tz).timestamp()


def labels(period: Period, start: date) -> tuple[str, str]:
    """(short axis label, long title label) for a bucket."""
    if period is Period.WEEK:
        week = start.isocalendar().week
        return f"W{week:02d}", f"week {week} · {start:%d %b} - {start + timedelta(days=6):%d %b}"
    if period is Period.MONTH:
        return f"{start:%b}", f"{start:%B %Y}"
    if period is Period.YEAR:
        year = f"{start.year:04d}"
        return year, year
    if period is Period.LIFETIME:
        return "All", "Lifetime"
    return f"{start:%d}", f"{start:%a %d %b %Y}"


@dataclass(slots=True)
class Bucket:
    start: date
    start_ts: float
    end_ts: float
    short: str
    long: str
    groups: dict[str, Tally] = field(default_factory=dict)
    total: Tally = field(default_factory=Tally)


@dataclass(slots=True)
class QuotaView:
    window: str
    # None once the window rolled: a reset time alone does not say how much of
    # the new window is already spent, so the usage is unknown until observed.
    used: float | None
    resets_at: float | None
    observed_at: float
    source: str
    rolled: bool


@dataclass(slots=True)
class AccountRow:
    id: str
    label: str
    tool: Tool
    identity: str | None
    plan: str | None
    archived: bool
    today: Tally = field(default_factory=Tally)
    week: Tally = field(default_factory=Tally)
    month: Tally = field(default_factory=Tally)
    all: Tally = field(default_factory=Tally)
    hourly: list[int] = field(default_factory=lambda: [0] * 24)
    rate_window: Tally = field(default_factory=Tally)
    last_ts: float | None = None
    running: int = 0
    quotas: list[QuotaView] = field(default_factory=list)

    def display_label(self, redact: bool) -> str:
        return str(self.tool) if redact else self.label

    @property
    def rate(self) -> float:
        return self.rate_window.total / RATE_MINUTES

    @property
    def fresh_rate(self) -> float:
        return self.rate_window.fresh / RATE_MINUTES


@dataclass(slots=True)
class BreakdownRow:
    name: str
    extra: str
    tally: Tally
    first_ts: float | None = None
    last_ts: float | None = None


@dataclass(slots=True)
class Snapshot:
    now: float
    period: Period
    group: GroupBy
    metric: Metric
    detail: GroupBy
    buckets: list[Bucket]
    groups: list[str]
    selected: int
    breakdown: list[BreakdownRow]
    accounts: list[AccountRow]
    today: Tally
    week: Tally
    month: Tally
    all: Tally
    rate_window: Tally
    recent: list[Event]
    project_labels: dict[str, str]
    heatmap: list[list[int]]
    first_ts: float | None
    last_ts: float | None
    account_filter: str | None = None
    account_group_tools: dict[str, Tool] = field(default_factory=dict)

    def display_group(self, name: str, redact: bool) -> str:
        if redact and self.group is GroupBy.ACCOUNT:
            return str(self.account_group_tools.get(name, "account"))
        return name

    def display_detail(self, row: BreakdownRow, redact: bool) -> str:
        return row.extra if redact and self.detail is GroupBy.ACCOUNT else row.name

    @property
    def rate(self) -> float:
        return self.rate_window.total / RATE_MINUTES

    @property
    def fresh_rate(self) -> float:
        return self.rate_window.fresh / RATE_MINUTES

    @property
    def selected_bucket(self) -> Bucket | None:
        return self.buckets[self.selected] if self.buckets else None

    @property
    def has_hatched(self) -> bool:
        return self.metric is Metric.TOTAL and self.has_retained

    @property
    def has_retained(self) -> bool:
        """Some bucket holds retained daily totals, whether the metric can show them or not."""
        return any(b.total.unsplit for b in self.buckets)


def logged_route(event: Event) -> str:
    """The default backend label: the route exactly as logged."""
    return event.route


def key_function(
    group: GroupBy,
    names: Mapping[str, str],
    backend: Callable[[Event], str] = logged_route,
    project_label: Callable[[str], str] = project_name,
    session_labels: Mapping[tuple[str, str], str] | None = None,
) -> Callable[[Event], str]:
    """A grouping key specialised once per snapshot, not re-dispatched per event."""
    if group is GroupBy.ACCOUNT:
        return lambda event: names.get(event.account, event.account)
    if group is GroupBy.TOOL:
        return lambda event: event.tool.value
    if group is GroupBy.BACKEND:
        return backend
    if group is GroupBy.MODEL:
        return lambda event: event.model
    projects: dict[str, str] = {}

    def project(event: Event) -> str:
        name = projects.get(event.project)
        if name is None:
            name = projects[event.project] = project_label(event.project)
        return name

    if group is GroupBy.SESSION:

        def session(event: Event) -> str:
            name = project(event)
            short = (session_labels or {}).get((name, event.session), event.session[:8] or "-")
            return f"{name} · {short}"

        return session
    return project


def group_key(
    event: Event,
    group: GroupBy,
    names: Mapping[str, str],
    backend: Callable[[Event], str] = logged_route,
    project_label: Callable[[str], str] = project_name,
) -> str:
    return key_function(group, names, backend, project_label)(event)


def account_group_names(accounts: Sequence[Account]) -> dict[str, str]:
    """Unique display keys, even when archived and live account labels collide."""
    counts: dict[str, int] = {}
    for account in accounts:
        counts[account.label] = counts.get(account.label, 0) + 1
    return {
        account.id: account.label
        if counts[account.label] == 1
        else f"{account.label} [{account.id}]"
        for account in accounts
    }


def quota_view(quota: QuotaWindow, now: float) -> QuotaView:
    rolled = quota.resets_at is not None and quota.resets_at <= now
    return QuotaView(
        window=quota.window,
        used=None if rolled else quota.used_percent,
        resets_at=None if rolled else quota.resets_at,
        observed_at=quota.observed_at,
        source=quota.source,
        rolled=rolled,
    )


def _slice(timestamps: Sequence[float], start: float, end: float) -> range:
    return range(bisect_left(timestamps, start), bisect_left(timestamps, end))


def build_snapshot(
    events: Sequence[Event],
    accounts: Sequence[Account],
    quotas: Iterable[QuotaWindow],
    *,
    now: float,
    tz: tzinfo,
    period: Period = Period.DAY,
    group: GroupBy = GroupBy.ACCOUNT,
    metric: Metric = Metric.TOTAL,
    detail: GroupBy = GroupBy.MODEL,
    cursor: int = 0,
    count: int | None = None,
    account_filter: str | None = None,
    recent: int = 30,
    archived: Iterable[str] = (),
    running: Mapping[str, int] | None = None,
    backend: Callable[[Event], str] | None = None,
    project: Callable[[str], str] | None = None,
    lifetimes: Mapping[str, Lifetime] | None = None,
    pricing: Pricing | None = None,
    priced: bool | None = None,
) -> Snapshot:
    """Aggregate ``events`` (sorted by ``ts``) for one dashboard frame.

    ``cursor`` selects the bucket that many periods before the current one;
    the visible window scrolls only when the cursor leaves it. ``lifetimes``
    are the all-time totals per account; without them they are recounted.
    Costs are computed in the cost view (or when ``priced``); the breakdown is
    always priced.
    """
    if account_filter is not None:
        events = [event for event in events if event.account == account_filter]
    timestamps = [event.ts for event in events]
    visible_end = math.nextafter(now, math.inf)
    visible_stop = bisect_left(timestamps, visible_end)
    names = account_group_names(accounts)
    label = backend or logged_route
    label_project = project or project_name
    price = pricing or (lambda tool, model, route: None)
    priced = metric is Metric.COST if priced is None else priced

    def rates_of(event: Event) -> Rates | None:
        return price(event.tool, event.model, event.route)

    today = datetime.fromtimestamp(now, tz).date()
    if period is Period.LIFETIME:
        start_ts = timestamps[0] if visible_stop else midnight(today, tz)
        starts = [datetime.fromtimestamp(start_ts, tz).date()]
        edges = [start_ts, visible_end]
        selected = 0
    else:
        count = count or DEFAULT_BUCKETS[period]
        cursor_limit = MAX_CURSOR
        if period is Period.YEAR:
            count = min(count, today.year)
            cursor_limit = today.year - 1
        cursor = min(max(0, cursor), cursor_limit)
        window_back = max(0, cursor - (count - 1))
        newest = shift(period, period_start(period, today), -window_back)
        starts = [shift(period, newest, step) for step in range(-(count - 1), 1)]
        edges = [midnight(day, tz) for day in starts]
        if period is Period.YEAR and newest.year == date.max.year:
            edges.append(visible_end)
        else:
            edges.append(midnight(shift(period, newest, 1), tz))
        selected = count - 1 - (cursor - window_back)
    day_start = midnight(today, tz)
    week_start = midnight(period_start(Period.WEEK, today), tz)
    month_start = midnight(period_start(Period.MONTH, today), tz)

    # Unpriced daily account buckets already contain exact integer components
    # for summaries whose start coincides with a visible bucket edge. Other
    # periods, priced tallies and ambiguous labels retain the original path.
    reusable_starts: dict[str, int] = {}
    if (
        period is Period.DAY
        and group is GroupBy.ACCOUNT
        and not priced
        and edges[-1] >= visible_end
    ):
        for name, start in (("month", month_start), ("week", week_start), ("today", day_start)):
            index = bisect_left(edges, start)
            if index < len(starts) and edges[index] == start:
                reusable_starts[name] = index
    reuse_accounts = bool(reusable_starts)
    bucket_accounts: dict[str, str] = {}

    buckets = []
    for index, start in enumerate(starts):
        short, long = labels(period, start)
        buckets.append(Bucket(start, edges[index], edges[index + 1], short, long))
    session_labels: dict[tuple[str, str], str] = {}
    if GroupBy.SESSION in (group, detail):
        prefixes: dict[tuple[str, str], set[str]] = {}
        session_projects: dict[str, str] = {}
        for position in _slice(timestamps, edges[0], min(edges[-1], visible_end)):
            event = events[position]
            if event.project not in session_projects:
                session_projects[event.project] = label_project(event.project)
            project_name_ = session_projects[event.project]
            prefix = event.session[:8] or "-"
            prefixes.setdefault((project_name_, prefix), set()).add(event.session)
        for (project_name_, prefix), sessions in prefixes.items():
            for session_id in sessions:
                session_labels[project_name_, session_id] = (
                    (session_id or "(no session)") if len(sessions) > 1 else prefix
                )
    key_of = key_function(group, names, label, label_project, session_labels)
    for bucket in buckets:
        tallies = bucket.groups
        for position in _slice(timestamps, bucket.start_ts, min(bucket.end_ts, visible_end)):
            event = events[position]
            key = key_of(event)
            if reuse_accounts:
                previous = bucket_accounts.setdefault(key, event.account)
                if previous != event.account:
                    reuse_accounts = False
            tally = tallies.get(key)
            if tally is None:
                tally = tallies[key] = Tally()
            tally.add(event.usage, rates_of(event) if priced else None)
        for tally in tallies.values():
            bucket.total.merge(tally)

    weights: dict[str, int] = {}
    for bucket in buckets:
        for key, tally in bucket.groups.items():
            weights[key] = weights.get(key, 0) + tally.value(metric)
    groups = [
        key for key, weight in sorted(weights.items(), key=lambda kv: (-kv[1], kv[0])) if weight > 0
    ]

    breakdown_rows: dict[tuple[str, str], BreakdownRow] = {}
    if buckets:
        chosen = buckets[selected]
        detail_of = key_function(detail, names, label, label_project, session_labels)
        for position in _slice(timestamps, chosen.start_ts, min(chosen.end_ts, visible_end)):
            event = events[position]
            name = detail_of(event)
            key = (name, label(event) if detail is GroupBy.MODEL else "")
            row = breakdown_rows.get(key)
            if row is None:
                extra = {GroupBy.MODEL: label(event), GroupBy.ACCOUNT: str(event.tool)}.get(
                    detail, ""
                )
                row = breakdown_rows[key] = BreakdownRow(name, extra, Tally())
            row.tally.add(event.usage, rates_of(event))
            if row.first_ts is None:
                row.first_ts = event.ts
            row.last_ts = event.ts
    if detail is GroupBy.SESSION:
        stamp = "%Y-%m-%d" if period in (Period.YEAR, Period.LIFETIME) else "%H:%M"
        for row in breakdown_rows.values():
            first, last = (
                datetime.fromtimestamp(ts or 0.0, tz) for ts in (row.first_ts, row.last_ts)
            )
            row.extra = f"{first:{stamp}} → {last:{stamp}}"
    breakdown = sorted(
        breakdown_rows.values(), key=lambda row: (-row.tally.value(metric), row.name)
    )

    archived_ids = set(archived)
    live = running or {}
    rows = {
        account.id: AccountRow(
            account.id,
            account.label,
            account.tool,
            account.identity,
            account.plan,
            account.id in archived_ids,
            running=live.get(account.id, 0),
        )
        for account in accounts
        if account_filter is None or account.id == account_filter
    }
    known = lifetimes_of(events) if lifetimes is None else lifetimes
    if account_filter is not None:
        known = {account_filter: known[account_filter]} if account_filter in known else {}
    overall = {"today": Tally(), "week": Tally(), "month": Tally(), "all": Tally()}
    future: dict[str, list[Event]] = {}
    for event in events[visible_stop:]:
        future.setdefault(event.account, []).append(event)
    for account_id, lifetime in known.items():
        all_time = lifetime.tally.copy()
        if priced:
            all_time.cost, all_time.unpriced = lifetime_cost(lifetime, price)
        for event in future.get(account_id, ()):
            usage = event.usage
            rates = rates_of(event) if priced else None
            all_time.remove(usage)
            if priced and rates is not None:
                all_time.cost -= rates.cost(usage)
                all_time.unpriced += usage.total - usage.unsplit
        overall["all"].merge(all_time)
        row = rows.get(account_id)
        if row is not None:
            row.all = all_time
            row.last_ts = lifetime.last_ts
    future_accounts = {
        row.id for row in rows.values() if row.last_ts is not None and row.last_ts > now
    }
    if future_accounts:
        # Future-dated records are rare. Avoid walking the entire archive on
        # every ordinary frame; when needed, find only the affected accounts'
        # newest visible real request in one reverse pass.
        visible_last: dict[str, float] = {}
        for event in reversed(events[:visible_stop]):
            if event.account in future_accounts and not event.usage.unsplit:
                visible_last.setdefault(event.account, event.ts)
                if len(visible_last) == len(future_accounts):
                    break
        for account_id in future_accounts:
            rows[account_id].last_ts = visible_last.get(account_id)
    # Only the current month, week and day are walked; all-time totals are kept.
    for name, start in (("month", month_start), ("week", week_start), ("today", day_start)):
        per_account: dict[str, Tally] = {}
        if reuse_accounts and name in reusable_starts:
            for bucket in buckets[reusable_starts[name] :]:
                for key, subtotal in bucket.groups.items():
                    account_id = bucket_accounts[key]
                    tally = per_account.get(account_id)
                    if tally is None:
                        tally = per_account[account_id] = Tally()
                    tally.merge(subtotal)
        else:
            for position in _slice(timestamps, start, visible_end):
                event = events[position]
                tally = per_account.get(event.account)
                if tally is None:
                    tally = per_account[event.account] = Tally()
                tally.add(event.usage, rates_of(event) if priced else None)
        for account_id, tally in per_account.items():
            overall[name].merge(tally)
            row = rows.get(account_id)
            if row is not None:
                setattr(row, name, tally)

    rate_window = Tally()
    for position in _slice(timestamps, now - 24 * 3600, visible_end):
        event = events[position]
        row = rows.get(event.account)
        hours_ago = int((now - event.ts) // 3600)
        if row is not None and 0 <= hours_ago < 24 and not event.usage.unsplit:
            row.hourly[23 - hours_ago] += usage_value(event.usage, metric)
        if now - event.ts <= RATE_SECONDS and not event.usage.unsplit:
            rate_window.add(event.usage)
            if row is not None:
                row.rate_window.add(event.usage)

    for quota in quotas:
        row = rows.get(quota.account)
        if row is not None:
            row.quotas.append(quota_view(quota, now))
    for row in rows.values():
        row.quotas.sort(key=lambda view: WINDOW_SECONDS.get(view.window, 10**9))

    heat_days = [today - timedelta(days=offset) for offset in range(27, -2, -1)]
    heat_edges = [midnight(day, tz) for day in heat_days]
    heatmap = [[0] * 24 for _ in range(7)]
    for index, day in enumerate(heat_days[:-1]):
        cells = heatmap[day.weekday()]
        # Wall-clock hours, not hours since midnight: a DST day has 23 or 25.
        # The skipped hour spans nothing; the repeated one spans both passes.
        bounds = [datetime.combine(day, time(hour), tzinfo=tz).timestamp() for hour in range(24)]
        bounds.append(heat_edges[index + 1])
        for hour in range(24):
            for position in _slice(timestamps, bounds[hour], min(bounds[hour + 1], visible_end)):
                event = events[position]
                if not event.usage.unsplit:
                    cells[hour] += usage_value(event.usage, metric)

    recent_start = max(0, visible_stop - recent * 4)
    latest = [
        event for event in reversed(events[recent_start:visible_stop]) if not event.usage.unsplit
    ]
    recent_events = latest[:recent]
    return Snapshot(
        now=now,
        period=period,
        group=group,
        metric=metric,
        detail=detail,
        buckets=buckets,
        groups=groups,
        selected=selected,
        breakdown=breakdown,
        accounts=list(rows.values()),
        today=overall["today"],
        week=overall["week"],
        month=overall["month"],
        all=overall["all"],
        rate_window=rate_window,
        recent=recent_events,
        project_labels={event.project: label_project(event.project) for event in recent_events},
        heatmap=heatmap,
        first_ts=timestamps[0] if visible_stop else None,
        last_ts=timestamps[visible_stop - 1] if visible_stop else None,
        account_filter=account_filter,
        account_group_tools={names[account.id]: account.tool for account in accounts},
    )
