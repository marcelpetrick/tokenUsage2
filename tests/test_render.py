# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

import re
from pathlib import Path

import pytest

from conftest import BERLIN, NOW
from tokenusage2.aggregate import GroupBy, Metric, Period, QuotaView, build_snapshot
from tokenusage2.demo import DemoSource
from tokenusage2.model import Account, Event, Tool, Usage
from tokenusage2.pricing import Rates
from tokenusage2.provider_status import Health, ProviderStatus
from tokenusage2.render import (
    AXIS,
    SERIES,
    THEME_NAMES,
    THEMES,
    Canvas,
    Column,
    View,
    amount,
    clean,
    clip,
    compact,
    cost_text,
    duration,
    fit_columns,
    layout,
    mask,
    money,
    quota_cell,
    render,
    render_message,
    sparkline,
    stack_cells,
    tally_amount,
    token_text,
)
from tokenusage2.tui import bucket_count, take_snapshot
from tokenusage2.version import __version__

ANSI = re.compile(r"\x1b\[[0-9;]*m")


@pytest.fixture(scope="module")
def demo() -> DemoSource:
    return DemoSource(BERLIN, clock=lambda: NOW, days=40)


def frame(demo: DemoSource, view: View, width: int = 160, height: int = 48, **options) -> list[str]:
    count = bucket_count(view, width, height, len(demo.accounts()))
    snapshot = take_snapshot(demo, view, now=NOW, tz=BERLIN, count=count)
    return render(snapshot, view, width, height, tz=BERLIN, **options)


def visible(lines: list[str]) -> list[str]:
    return [ANSI.sub("", line) for line in lines]


@pytest.mark.parametrize("theme", THEME_NAMES)
@pytest.mark.parametrize(
    ("width", "height"), [(70, 16), (100, 30), (119, 40), (160, 48), (240, 70)]
)
def test_every_line_is_exactly_the_terminal_width(
    demo: DemoSource, theme: str, width: int, height: int
) -> None:
    lines = visible(frame(demo, View(theme=theme), width, height))
    assert len(lines) == height
    assert {len(line) for line in lines} == {width}


def test_plain_frame_shows_every_panel(demo: DemoSource) -> None:
    text = "\n".join(frame(demo, View(theme="plain"), mode="DEMO", status="status!"))
    assert "\x1b" not in text
    for needle in (
        f"◆ tokenUsage2 {__version__}  DEMO",
        "DEMO",
        "Accounts",
        "Tokens per day",
        "Live feed",
        "you@example.com",
        "codex-work",
        "5h quota",
        "claude-opus-5",
        "status!",
        "cache read",
    ):
        assert needle in text


def test_header_names_total_and_fresh_five_minute_rates(demo: DemoSource) -> None:
    wide = visible(frame(demo, View(theme="plain"), width=180))[0]
    assert "/min incl cache" in wide
    assert "/min fresh · 5m avg" in wide

    narrow = visible(frame(demo, View(theme="plain"), width=70))[0]
    assert "/min incl cache" in narrow
    assert "/min fresh" in narrow


def test_provider_health_is_compact_when_healthy_and_prominent_when_broken(
    demo: DemoSource,
) -> None:
    claude = ProviderStatus("Claude", Health.OPERATIONAL, "ok", NOW, "https://status")
    openai = ProviderStatus("OpenAI", Health.DEGRADED, "CLI: degraded", NOW, "https://status")
    healthy = "\n".join(
        frame(
            demo,
            View(theme="plain"),
            width=180,
            provider_statuses=(claude, openai),
            status="status",
        )
    )
    assert "● Claude" in healthy.splitlines()[0]
    assert "● OpenAI" in healthy.splitlines()[0]
    assert "▲ OpenAI degraded: CLI: degraded" in healthy.splitlines()[-1]

    coloured = "\n".join(
        frame(
            demo,
            View(theme="default"),
            width=180,
            provider_statuses=(claude, openai),
        )
    )
    assert "\x1b[0;1;38;5;22;48;5;114m● Claude" in coloured
    assert "\x1b[0;1;38;5;52;48;5;221m● OpenAI" in coloured

    bad = ProviderStatus(
        "OpenAI", Health.OUTAGE, "all tracked services down", NOW, "https://status"
    )
    outage = "\n".join(
        frame(
            demo,
            View(theme="default"),
            width=180,
            provider_statuses=(claude, bad),
            status="status",
        )
    )
    assert "\x1b[0;1;38;5;231;48;5;203m● OpenAI" in outage.splitlines()[0]
    assert "▲ OpenAI outage: all tracked services down" in visible(outage.splitlines())[-1]


def test_retained_history_is_drawn_hatched() -> None:
    source = DemoSource(BERLIN, clock=lambda: NOW, days=90)
    text = "\n".join(frame(source, View(theme="plain", period=Period.MONTH)))
    assert "▒ retained daily total (split unknown)" in text
    assert "▒" in text.split("Tokens per month")[1]


def test_retained_history_is_marked_where_the_metric_cannot_show_it() -> None:
    accounts = [Account("a", Tool.CLAUDE, Path("/a"), "alpha")]
    retained = Event(
        "claude-daily:a:2026-09-09:m",
        NOW - 86400,
        Tool.CLAUDE,
        "a",
        "m",
        "",
        "",
        "",
        Usage(unsplit=500),
    )
    view = View(theme="plain", metric=Metric.FRESH)

    def timeline(events: list[Event]) -> str:
        snapshot = build_snapshot(
            events, accounts, [], now=NOW, tz=BERLIN, metric=Metric.FRESH, count=7
        )
        text = "\n".join(visible(render(snapshot, view, 160, 48, tz=BERLIN)))
        return text.split("Tokens per day")[1]

    marked, empty = timeline([retained]), timeline([])
    assert marked.count("░") > empty.count("░")
    assert "░ retained daily total (only in the total view)" in marked
    assert "no usage in this range" not in marked
    assert "no usage in this range" in empty


def test_colour_themes_emit_styles(demo: DemoSource) -> None:
    assert "\x1b[0;" in frame(demo, View(theme="default"))[0]
    assert "48;5;234" in "".join(frame(demo, View(theme="midnight")))


def test_redaction_masks_identities_and_account_labels(demo: DemoSource) -> None:
    view = View(theme="plain", detail=GroupBy.ACCOUNT)
    original = "\n".join(frame(demo, view))
    view.redact = True
    text = "\n".join(frame(demo, view))
    assert "you@example.com" not in text
    assert "codex-work" in original
    assert "codex-work" not in text
    assert "y…@e….com" in text
    assert "■ codex" in text
    assert text.count("│ · codex ") + text.count("│ ● codex ") == 2
    view.account = next(account.id for account in demo.accounts() if account.label == "codex-work")
    filtered = frame(demo, view, width=180)
    assert "[codex]" in filtered[0]
    assert "codex-work" not in "\n".join(filtered)


def test_tiny_terminals_get_a_message(demo: DemoSource) -> None:
    lines = frame(demo, View(theme="plain"), 50, 10)
    assert len(lines) == 10
    assert {len(line) for line in lines} == {50}
    assert any("terminal too small" in line for line in lines)


def test_overlays(demo: DemoSource) -> None:
    help_text = "\n".join(frame(demo, View(theme="plain", help=True)))
    assert "rescan now" in help_text
    sources = "\n".join(frame(demo, View(theme="plain", sources=True), sources=["hello sources"]))
    assert "hello sources" in sources
    about_text = "\n".join(frame(demo, View(theme="plain", about=True)))
    assert "About" in about_text
    assert "GPL-3.0-or-later" in about_text
    assert "https://github.com/marcelpetrick/tokenUsage2" in about_text
    assert "i about" in about_text  # the footer advertises the key
    # Help wins over About, so two overlays never draw on top of each other.
    both = "\n".join(frame(demo, View(theme="plain", help=True, about=True)))
    assert "rescan now" in both
    assert "ABSOLUTELY NO WARRANTY" not in both


def test_heatmap_replaces_the_feed(demo: DemoSource) -> None:
    text = "\n".join(frame(demo, View(theme="plain", heatmap=True)))
    assert "Activity" in text
    assert "Thu" in text
    assert "Live feed" not in text


def test_every_combination_renders(demo: DemoSource) -> None:
    for period in Period:
        for group in GroupBy:
            for metric in Metric:
                view = View(theme="plain", period=period, group=group, metric=metric, detail=group)
                lines = frame(demo, view, 130, 40)
                assert {len(line) for line in lines} == {130}
    week = "\n".join(frame(demo, View(theme="plain", period=Period.WEEK)))
    assert "Tokens per week" in week


def test_empty_data_renders_placeholders() -> None:
    snapshot = build_snapshot([], [], [], now=NOW, tz=BERLIN)
    text = "\n".join(render(snapshot, View(theme="plain"), 130, 40, tz=BERLIN))
    for needle in (
        "no accounts found",
        "no usage in this range",
        "no usage in this bucket",
        "waiting for the first request",
    ):
        assert needle in text


def test_many_accounts_are_summarised() -> None:
    accounts = [Account(f"x{i}", Tool.CLAUDE, Path("/x"), f"acct{i}") for i in range(20)]
    snapshot = build_snapshot([], accounts, [], now=NOW, tz=BERLIN)
    text = "\n".join(render(snapshot, View(theme="plain"), 130, 30, tz=BERLIN))
    assert "more — press a to filter" in text


def test_layout() -> None:
    assert layout(160, 48, 3).right is not None
    narrow = layout(100, 40, 3)
    assert narrow.right is None
    assert narrow.left is not None
    short = layout(100, 20, 3)
    assert short.timeline is not None
    assert short.left is None
    assert layout(100, 12, 3).timeline is None
    assert layout(100, 12, 3).capacity == 1


def test_text_helpers() -> None:
    assert [compact(v) for v in (0, 999, 999.6, 12_345, 99_950, 1_234_567, 2.5e9, 3e13)] == [
        "0",
        "999",
        "1.0k",
        "12.3k",
        "100k",
        "1.2M",
        "2.5B",
        "30.0T",
    ]
    assert [duration(s) for s in (-5, 5, 125, 3900, 90000, 115 * 86400)] == [
        "0s",
        "5s",
        "2m",
        "1h05m",
        "1d01h",
        "115d",
    ]
    assert [token_text(v) for v in (0, 512, 872, 999, 999.6, 12_345)] == [
        "0tok",
        "512tok",
        "872tok",
        "999tok",
        "1.0k",
        "12.3k",
    ]
    assert mask("you@example.com") == "y…@e….com"
    assert mask("x@localhost") == "x…@localhost"
    assert mask("API key") == "API key"
    assert mask(None) == ""
    assert clean("a\tb") == "a b"
    assert clean("漢字") == "??"
    assert clean("é") == "e"
    assert clip("hello", 3) == "he…"
    assert clip("x", 0) == ""
    assert sparkline([0, 1, 8], 3) == " ▁█"
    assert sparkline([0, 0], 2) == "  "
    assert sparkline([1, 2], 0) == ""


def test_token_tables_name_fresh_input_and_unit_small_counts() -> None:
    event = Event(
        "e",
        NOW,
        Tool.CLAUDE,
        "a",
        "claude-opus-5",
        "anthropic",
        "/work/project",
        "s",
        Usage(input=512, cache_read=12_345, output=872),
    )
    account = Account("a", Tool.CLAUDE, Path("/a"), "claude")
    snapshot = build_snapshot([event], [account], [], now=NOW, tz=BERLIN, count=1)
    text = "\n".join(visible(render(snapshot, View(theme="plain"), 160, 48, tz=BERLIN)))
    assert "fresh" in text
    assert "512tok" in text
    assert "872tok" in text
    assert "12.3k" in text


def test_stack_cells() -> None:
    assert stack_cells([], 1.0, 4) == []
    assert stack_cells([(8, "s0", False)], 1.0, 4) == [("█", "s0")]
    assert stack_cells([(4, "s0", False)], 1.0, 4) == [("▄", "s0")]
    assert stack_cells([(0.1, "s0", False)], 1.0, 4) == [("▁", "s0")]
    assert stack_cells([(8, "s0", False), (8, "s1", True)], 1.0, 4) == [("█", "s0"), ("▒", "s1")]
    assert stack_cells([(4, "s1", True)], 1.0, 4) == [("░", "s1")]


def test_fit_columns_keeps_priorities_and_flexes() -> None:
    columns = [
        Column("a", 5, priority=0, flex=True),
        Column("b", 5, priority=2),
        Column("c", 5, priority=1),
    ]
    assert fit_columns(columns, 11) == [(0, 5), (2, 5)]
    assert fit_columns(columns, 20) == [(0, 8), (1, 5), (2, 5)]


def test_quota_cell_states() -> None:
    assert quota_cell(None, NOW) == [("—", "dim")]
    rolled = quota_cell(QuotaView("5h", None, None, NOW, "x", True), NOW)
    assert "".join(text for text, _ in rolled) == "░░░░░░░░   ?% reset"
    assert {style for _, style in rolled} == {"dim"}
    fresh = quota_cell(QuotaView("5h", 40.0, NOW + 60, NOW, "x", False), NOW)
    assert sum(len(text) for text, _ in rolled) == sum(len(text) for text, _ in fresh)
    high = quota_cell(QuotaView("5h", 92.0, NOW + 3900, NOW - 7200, "x", False), NOW)
    assert high == [("stale     92% 1h05m", "dim")]
    assert quota_cell(QuotaView("5h", 92.0, NOW + 3900, NOW - 3600, "x", False), NOW)[0] == (
        "███████",
        "bad",
    )
    unknown_reset = quota_cell(QuotaView("5h", 50.0, None, NOW, "x", False), NOW)
    assert unknown_reset[0][1] == "ok"


def test_series_colours_are_stable_and_repeat_only_after_twenty_categories() -> None:
    view = View()
    styles = [view.series(f"group-{index}") for index in range(SERIES + 1)]
    assert styles[:SERIES] == [f"s{index}" for index in range(SERIES)]
    assert styles[SERIES] == "s0"
    assert view.series("group-0") == "s0"
    for name in ("default", "midnight", "amber"):
        assert len({THEMES[name][f"s{index}"] for index in range(SERIES)}) == SERIES


def test_render_message() -> None:
    lines = render_message(40, 5, ["title", "sub"], "plain")
    assert len(lines) == 5
    assert "title" in lines[1]
    assert "sub" in lines[2]


def test_money_amount_and_cost_text() -> None:
    from tokenusage2.aggregate import Tally

    assert [money(v) for v in (0, 0.004, 1.234, 123.4, 12_345)] == [
        "$0",
        "<$0.01",
        "$1.23",
        "$123",
        "$12.3k",
    ]
    assert amount(2.5, Metric.COST) == "$2.50"
    assert amount(2500, Metric.TOTAL) == "2.5k"
    assert cost_text(Tally(input=5, unpriced=5)) == "—"
    assert cost_text(Tally(input=5, cost=0.5)) == "$0.50"
    assert cost_text(Tally(input=10, cost=0.5, unpriced=5)) == "≥$0.50"
    assert tally_amount(Tally(input=5, unpriced=5), Metric.COST) == "—"


def test_cost_view_marks_partial_and_wholly_unpriced_estimates() -> None:
    account = Account("a", Tool.CODEX, Path("/a"), "alpha")
    known = Event(
        "known",
        NOW - 60,
        Tool.CODEX,
        "a",
        "known",
        "openai",
        "/work/shared",
        "s",
        Usage(input=1_000_000),
    )
    unknown = Event(
        "unknown",
        NOW - 30,
        Tool.CODEX,
        "a",
        "unknown",
        "openai",
        "/work/shared",
        "s",
        Usage(input=1_000_000),
    )

    def pricing(_tool: Tool, model: str, _route: str) -> Rates | None:
        return Rates(4, 20, 0.4, 0, 0) if model == "known" else None

    view = View(theme="plain", metric=Metric.COST, detail=GroupBy.PROJECT)
    partial = build_snapshot(
        [known, unknown],
        [account],
        [],
        now=NOW,
        tz=BERLIN,
        metric=Metric.COST,
        detail=GroupBy.PROJECT,
        pricing=pricing,
    )
    partial_text = "\n".join(render(partial, view, 160, 48, tz=BERLIN))
    unavailable = build_snapshot(
        [unknown],
        [account],
        [],
        now=NOW,
        tz=BERLIN,
        metric=Metric.COST,
        detail=GroupBy.PROJECT,
        pricing=pricing,
    )
    unavailable_text = "\n".join(render(unavailable, view, 160, 48, tz=BERLIN))

    assert "today ≥$4.00" in partial_text
    assert "≥$4.00" in partial_text
    assert "today —" in unavailable_text
    assert "unpriced usage (cost unknown)" in unavailable_text


def test_cost_view_shows_dollars(demo: DemoSource) -> None:
    text = "\n".join(frame(demo, View(theme="plain", metric=Metric.COST)))
    assert "Cost per day" in text
    assert "Tokens per day" not in text
    assert "standard-rate estimate" in text
    assert "today ≥$" in text
    assert " cost" in text


def test_timeline_shows_the_cache_trend(demo: DemoSource) -> None:
    lines = frame(demo, View(theme="plain"))
    assert "cache read / prompt" in "\n".join(lines)
    row = next(line for line in lines if line.startswith("│cache%"))
    assert "█" in row or "▇" in row
    short = "\n".join(frame(demo, View(theme="plain"), 100, 16))  # timeline too short
    assert "cache read / prompt" not in short

    help_text = "\n".join(frame(demo, View(theme="plain", help=True)))
    assert "cache reads / all prompt tokens" in help_text


def test_the_selected_total_stays_visible_on_a_full_height_bar() -> None:
    """The current bucket is usually the tallest, so its bar reaches the top row
    and leaves nothing above it; the total then sits on the bar itself."""
    accounts = [Account("a", Tool.CLAUDE, Path("/a"), "alpha")]

    def event(ts: float, output: int) -> Event:
        return Event(f"e{ts:.0f}", ts, Tool.CLAUDE, "a", "m", "", "", "", Usage(output=output))

    def chart(events: list[Event]) -> tuple[str, list[str]]:
        """The selected bucket's total, and the chart rows without the y axis."""
        snapshot = build_snapshot(
            events, accounts, [], now=NOW, tz=BERLIN, period=Period.DAY, count=7
        )
        lines = visible(render(snapshot, View(theme="plain"), 160, 48, tz=BERLIN))
        top = next(index for index, line in enumerate(lines) if "Tokens per day" in line)
        rows = lines[top + 1 :]
        bottom = next(index for index, line in enumerate(rows) if line.startswith("\u2570"))
        total = tally_amount(snapshot.buckets[snapshot.selected].total, Metric.TOTAL)
        return total, [line[AXIS + 1 :] for line in rows[:bottom]]

    old, current = NOW - 3 * 86400, NOW - 60
    peak, rows = chart([event(old, 1_000), event(current, 900_000)])
    assert peak in rows[0]  # drawn over the bar, because no row is left above it

    small, rows = chart([event(old, 900_000), event(current, 1_000)])
    assert any(small in row for row in rows)
    assert small not in rows[0]  # a short bar still gets its total floated above


def test_footer_shows_an_active_alert(demo: DemoSource) -> None:
    lines = frame(demo, View(theme="plain"), alert="codex 5h quota at 95%")
    assert lines[-1].rstrip().endswith("▲ codex 5h quota at 95%")


def test_shuffled_palettes_are_stable_unique_and_change_on_each_press() -> None:
    previous = None
    permutations = set()
    for palette in range(100):
        view = View(palette=palette)
        styles = tuple(view.series(f"category-{index}") for index in range(SERIES))
        assert len(set(styles)) == SERIES
        assert styles[0] != previous
        assert view.series("category-0") == styles[0]
        assert view.series("wraparound") == styles[0]
        restored = View(palette=palette)
        assert tuple(restored.series(f"category-{i}") for i in range(SERIES)) == styles
        permutations.add(styles)
        previous = styles[0]
    assert len(permutations) == 100


@pytest.mark.parametrize("theme", THEME_NAMES)
def test_palette_changes_only_category_styles(demo: DemoSource, theme: str) -> None:
    original = frame(demo, View(theme=theme))
    shuffled = frame(demo, View(theme=theme, palette=123))
    assert visible(original) == visible(shuffled)
    if theme == "plain":
        assert shuffled == original
    else:
        assert shuffled != original


def test_canvas_clips_text_left_of_the_screen() -> None:
    canvas = Canvas(4, 1)
    assert canvas.put(-2, 0, "abcdef") == 4
    assert "".join(canvas.chars[0]) == "cdef"


def test_fixed_columns_keep_their_widths_without_a_flexible_column() -> None:
    assert fit_columns([Column("a", 3), Column("b", 4)], 20) == [(0, 3), (1, 4)]
