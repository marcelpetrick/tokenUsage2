# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from conftest import NOW, claude_line, codex_meta, codex_tokens, codex_turn
from tokenusage2.discover import BackendMap
from tokenusage2.model import Event, Tool, Usage
from tokenusage2.parsers import (
    MAX_TOKEN_COMPONENT,
    ClaudeParser,
    CodexParser,
    cache_write_1h,
    claude_route,
    codex_usage,
    count,
    parse_claude_quota,
    parse_claude_quota_stream,
    parse_opencode_message,
    parse_stats_cache,
    parse_ts,
    stats_cache_scale,
    thread_from_filename,
)


def encode(record: dict | str) -> bytes:
    return (record if isinstance(record, str) else json.dumps(record)).encode() + b"\n"


def test_claude_record_becomes_an_event() -> None:
    parser = ClaudeParser("acct")
    event = parser.feed(encode(claude_line("msg_a", "2026-09-10T08:00:00Z")))
    assert event is not None
    assert event.key == "claude:msg_a:req_1"
    assert event.usage == Usage(input=10, cache_read=1000, cache_write=100, output=50)
    assert event.route == "anthropic"
    assert event.project == "/work/alpha"
    assert event.ts == parse_ts("2026-09-10T08:00:00Z")


def test_claude_stream_retains_each_latest_measured_quota_window() -> None:
    def event(info: object) -> bytes:
        return encode({"type": "rate_limit_event", "rate_limit_info": info})

    quotas = parse_claude_quota_stream(
        "claude:work",
        [
            encode({"type": "assistant"}),
            b'{"type":"rate_limit_event"\n',
            encode({"type": "other", "name": "rate_limit_event"}),
            event(None),
            event({"rateLimitType": "five_hour", "utilization": 0.25}),
            event(
                {
                    "unifiedWindows": {
                        "five_hour": {"utilization": 0, "resetsAt": NOW + 60},
                        "seven_day": {"utilization": 0.92, "resetsAt": NOW + 3600},
                    }
                }
            ),
            event({"rateLimitType": "five_hour"}),
            event({"rateLimitType": "seven_day", "utilization": 10}),
            event({"rateLimitType": "seven_day_sonnet", "utilization": 1}),
        ],
        NOW,
    )
    assert [
        (q.account, q.window, q.used_percent, q.resets_at, q.observed_at, q.source) for q in quotas
    ] == [
        ("claude:work", "5h", 0.0, NOW + 60, NOW, "claude stream"),
        ("claude:work", "week", 92.0, NOW + 3600, NOW, "claude stream"),
    ]


def test_claude_ignores_non_usage_synthetic_and_junk() -> None:
    parser = ClaudeParser("acct")
    assert parser.feed(b'{"type": "user"}\n') is None
    assert parser.feed(encode({"type": "user", "message": {"usage": {}}})) is None
    assert (
        parser.feed(encode(claude_line("m", "2026-09-10T08:00:00Z", model="<synthetic>"))) is None
    )
    assert parser.feed(encode(claude_line("m", "not-a-time"))) is None
    zero = claude_line("m", "2026-09-10T08:00:00Z", inp=0, cache_read=0, cache_write=0, out=0)
    assert parser.feed(encode(zero)) is None
    assert parser.feed(b'{"usage": broken\n') is None
    assert parser.feed(b'["usage"]\n') is None
    assert parser.errors == 2


@pytest.mark.parametrize(
    ("model", "route", "expected"),
    [
        ("claude-opus-5", "anthropic", "anthropic"),
        ("north", "", "ollama@gpu"),
        ("claude-x", "", "anthropic-compatible"),
        ("qwen:7b", "", "ollama"),
        ("qwen/coder", "", "gateway"),
        ("mystery", "", "local"),
    ],
)
def test_claude_backend_labels(model: str, route: str, expected: str) -> None:
    assert BackendMap({"north": "ollama@gpu"}).label(Tool.CLAUDE, model, route) == expected


def test_config_globs_beat_the_logged_route() -> None:
    backends = BackendMap({}, (("claude-*", "bedrock"),))
    assert backends.label(Tool.CLAUDE, "claude-opus-5", "anthropic") == "bedrock"
    assert backends.label(Tool.CLAUDE, "claude-opus-5", "anthropic") == "bedrock"
    assert BackendMap().label(Tool.CODEX, "gpt", "openai") == "openai"
    assert BackendMap().label(Tool.OPENCODE, "m", "") == "unknown"
    assert (claude_route("req_1"), claude_route("")) == ("anthropic", "")


def test_codex_usage_splits_cached_input() -> None:
    usage = codex_usage(
        {
            "input_tokens": 1000,
            "cached_input_tokens": 600,
            "output_tokens": 100,
            "reasoning_output_tokens": 30,
        }
    )
    assert usage == Usage(input=400, cache_read=600, output=100, reasoning=30)
    assert usage.total == 1100
    clamped = codex_usage(
        {"input_tokens": 10, "cached_input_tokens": 50, "cache_write_input_tokens": 5}
    )
    assert (clamped.input, clamped.cache_read, clamped.cache_write) == (0, 10, 0)


@pytest.mark.parametrize("limit_id", [[], {}])
def test_codex_ignores_malformed_limit_id_without_dropping_usage(limit_id: object) -> None:
    parser = CodexParser("acct", {}, "thread")
    record = codex_tokens("2026-09-10T10:00:05Z", 1100, inp=1000, cached=600, out=100)
    record["payload"]["rate_limits"] = {"limit_id": limit_id}
    event = parser.feed(encode(record))
    assert event is not None
    assert event.usage.total == 1100
    assert parser.quotas == []


def test_codex_parser_carries_context_and_collapses_repeats() -> None:
    parser = CodexParser("acct", {}, "fallback")
    assert parser.feed(encode(codex_meta("thread-1"))) is None
    assert parser.feed(encode(codex_meta("thread-2"))) is None
    assert parser.feed(encode(codex_turn("gpt-5.6-sol"))) is None
    assert parser.feed(encode(codex_tokens("2026-09-10T10:00:00Z", None, primary=20.0))) is None
    first = parser.feed(
        encode(codex_tokens("2026-09-10T10:00:05Z", 1100, inp=1000, cached=600, out=100))
    )
    repeat = parser.feed(
        encode(
            codex_tokens("2026-09-10T10:00:06Z", 1100, inp=1000, cached=600, out=100, primary=22.0)
        )
    )
    assert first is not None
    assert repeat is not None
    assert first.key == repeat.key == "codex:thread-1:1100"
    assert (first.model, first.project, first.session) == ("gpt-5.6-sol", "/work/beta", "thread-1")
    assert [(q.window, q.used_percent, q.plan) for q in parser.quotas] == [
        ("5h", 22.0, "plus"),
        ("week", 60.0, "plus"),
    ]
    resumed = CodexParser("acct", parser.ctx, "fallback")
    later = resumed.feed(
        encode(codex_tokens("2026-09-10T10:05:00Z", 3300, inp=2000, cached=1500, out=200))
    )
    assert later is not None
    assert later.session == "thread-1"
    assert later.model == "gpt-5.6-sol"


def test_codex_turn_context_updates_the_request_working_directory() -> None:
    parser = CodexParser("acct", {}, "fallback")
    parser.feed(encode(codex_meta("thread-1", "/work/original")))
    parser.feed(
        encode(
            {
                "type": "turn_context",
                "payload": {"model": "gpt-6-sol", "cwd": "/work/after-cd"},
            }
        )
    )
    event = parser.feed(encode(codex_tokens("2026-09-10T10:00:05Z", 100, inp=100)))
    assert event is not None
    assert (event.model, event.project) == ("gpt-6-sol", "/work/after-cd")


def test_codex_increments_after_a_counter_restart_keep_their_own_keys() -> None:
    parser = CodexParser("acct", {}, "t")
    first = parser.feed(encode(codex_tokens("2026-09-10T10:00:00Z", 1100, inp=1100)))
    assert parser.feed(encode(codex_tokens("2026-09-10T10:00:30Z", 3300, inp=2200))) is not None
    assert parser.feed(encode(codex_tokens("2026-09-10T10:01:00Z", 0))) is None  # compaction
    resumed = CodexParser("acct", parser.ctx, "t")
    again = resumed.feed(encode(codex_tokens("2026-09-10T10:02:00Z", 1100, inp=1100)))
    repeat = resumed.feed(encode(codex_tokens("2026-09-10T10:02:01Z", 1100, inp=1100)))
    later = resumed.feed(encode(codex_tokens("2026-09-10T10:03:00Z", 3300, inp=2200)))
    assert first is not None
    assert again is not None
    assert repeat is not None
    assert later is not None
    assert first.key == "codex:t:1100"
    assert again.key == repeat.key == "codex:t:1100:r1"
    assert later.key == "codex:t:3300:r1"


def test_codex_compaction_context_size_does_not_count_as_usage() -> None:
    parser = CodexParser("acct", {}, "t")
    first = parser.feed(encode(codex_tokens("2026-09-10T10:00:00Z", 50_000, inp=50_000)))
    assert first is not None
    assert first.key == "codex:t:50000"

    compacted = codex_tokens("2026-09-10T10:01:00Z", 50_000)
    last_usage = compacted["payload"]["info"]["last_token_usage"]
    last_usage.update(
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=0,
        reasoning_output_tokens=0,
        total_tokens=12_000,
    )
    assert parser.feed(encode(compacted)) is None

    next_request = codex_tokens("2026-09-10T10:02:00Z", 50_500, inp=475, cached=400, out=25)
    final = parser.feed(encode(next_request))
    assert final is not None
    assert (final.key, final.usage.total) == ("codex:t:50500", 500)


def test_codex_parser_ignores_model_limits_and_junk() -> None:
    parser = CodexParser("acct", {}, "fallback")
    parser.feed(
        encode(codex_tokens("2026-09-10T10:00:00Z", None, primary=5.0, limit_id="codex_other"))
    )
    assert parser.quotas == []
    assert parser.feed(b'{"token_count": oops\n') is None
    assert parser.feed(b'{"turn_context": oops\n') is None
    assert parser.errors == 2
    assert (
        parser.feed(
            encode(
                {
                    "type": "response_item",
                    "payload": {"type": "token_count"},
                    "timestamp": "2026-09-10T10:00:00Z",
                }
            )
        )
        is None
    )
    assert (
        parser.feed(
            encode(
                {
                    "type": "event_msg",
                    "timestamp": "2026-09-10T10:00:00Z",
                    "payload": {"type": "agent_message", "text": "token_count"},
                }
            )
        )
        is None
    )
    empty = codex_tokens("2026-09-10T10:00:00Z", 0)
    assert parser.feed(encode(empty)) is None
    no_meta = parser.feed(encode(codex_tokens("2026-09-10T10:00:01Z", 10, inp=10)))
    assert no_meta is not None
    assert no_meta.session == "fallback"
    assert no_meta.model == "unknown"


def test_thread_from_filename() -> None:
    uuid = "0199aaaa-bbbb-7ccc-8ddd-eeeeeeeeeeee"
    assert thread_from_filename(Path(f"rollout-2026-09-10T10-00-00-{uuid}.jsonl")) == uuid
    assert thread_from_filename(Path("short.jsonl")) == "short"


def test_opencode_message() -> None:
    data = {
        "role": "assistant",
        "modelID": "m",
        "providerID": "p",
        "path": {"cwd": "/w"},
        "time": {"created": 1_000_000},
        "tokens": {"input": 100, "output": 20, "reasoning": 5, "cache": {"read": 7, "write": 3}},
    }
    event = parse_opencode_message("acct", "row", json.dumps(data))
    assert event is not None
    assert event.usage == Usage(input=100, cache_read=7, cache_write=3, output=25, reasoning=5)
    assert event.ts == 1000.0
    data["tokens"]["total"] = 130
    included = parse_opencode_message("acct", "row", json.dumps(data))
    assert included is not None
    assert included.usage.output == 20
    assert parse_opencode_message("acct", "row", '{"role": "user"}') is None
    assert parse_opencode_message("acct", "row", '{"role": "assistant", "tokens": {}}') is None
    assert parse_opencode_message("acct", "row", "junk") is None
    zero = {"role": "assistant", "time": {"created": 1}, "tokens": {}}
    assert parse_opencode_message("acct", "row", json.dumps(zero)) is None


def test_an_opencode_row_that_is_not_text_is_skipped() -> None:
    """SQLite stores what was written, not what the column type promises."""
    assert parse_opencode_message("acct", "row", None) is None
    assert parse_opencode_message("acct", "row", 17) is None
    assert parse_opencode_message("acct", "row", 1.5) is None
    assert parse_opencode_message("acct", "row", b'{"role": "user"}') is None


def test_opencode_rejects_non_finite_or_unrepresentable_timestamps() -> None:
    for created in (float("nan"), float("inf"), float("-inf"), 10**1000, -1e100, 1e100):
        data = {
            "role": "assistant",
            "time": {"created": created},
            "tokens": {"input": 1},
        }
        assert parse_opencode_message("acct", "row", json.dumps(data)) is None


def test_stats_cache_backfill_only_before_the_first_transcript() -> None:
    data = {
        "dailyModelTokens": [
            {"date": "2026-09-01", "tokensByModel": {"claude-opus-4-7": 5000, "qwen:7b": 7}},
            {"date": "2026-09-10", "tokensByModel": {"claude-opus-5": 9999}},
            {"date": "bad", "tokensByModel": {}},
            {"date": "2026-09-02", "tokensByModel": {"zero": 0}},
            {"date": "0001-01-01", "tokensByModel": {"ancient": 3}},
            {"date": "9999-01-01", "tokensByModel": {"future": 3}},
            "junk",
        ]
    }
    events = parse_stats_cache("acct", data, date(2026, 9, 10))
    assert [(e.model, e.route, e.usage.unsplit) for e in events] == [
        ("claude-opus-4-7", "anthropic", 5000),
        ("qwen:7b", "", 7),
    ]
    assert events[0].key == "claude-daily:acct:2026-09-01:claude-opus-4-7"
    assert events[0].ts == datetime(2026, 9, 1, 12, tzinfo=UTC).timestamp()  # a UTC day
    assert len(parse_stats_cache("acct", data, None)) == 3
    assert parse_stats_cache("acct", {"dailyModelTokens": 3}, None) == []


def test_stats_cache_scale_is_measured_on_whole_shared_days() -> None:
    def request(ts: str, model: str, total: int) -> Event:
        moment = parse_ts(ts)
        assert moment is not None
        return Event(
            f"claude:{ts}", moment, Tool.CLAUDE, "a", model, "", "", "", Usage(input=total)
        )

    requests = [
        request("2026-09-01T23:30:00Z", "m", 100),  # the first day: cleanup may have cut it
        request("2026-09-02T10:00:00Z", "m", 300),
        request("2026-09-02T11:00:00Z", "q", 50),
        request("2026-09-03T10:00:00Z", "m", 999),  # the day last computed: maybe partial
    ]
    data = {
        "lastComputedDate": "2026-09-03",
        "dailyModelTokens": [
            {"date": "2026-09-01", "tokensByModel": {"m": 1000}},
            {"date": "2026-09-02", "tokensByModel": {"m": 600, "q": 100, "gone": 5000}},
            {"date": "2026-09-03", "tokensByModel": {"m": 1}},
        ],
    }
    assert stats_cache_scale(data, requests) == (0.5, 1)
    assert stats_cache_scale(data, []) == (1.0, 0)
    assert stats_cache_scale({"dailyModelTokens": []}, requests) == (1.0, 0)
    smaller = {"dailyModelTokens": [{"date": "2026-09-03", "tokensByModel": {"m": 1}}]}
    assert stats_cache_scale(smaller, requests) == (1.0, 1)  # never scaled up
    scaled = parse_stats_cache("a", data, None, 0.5)
    assert [(e.model, e.usage.unsplit) for e in scaled] == [
        ("m", 500),
        ("m", 300),
        ("q", 50),
        ("gone", 2500),
    ]


def test_claude_quota_snapshot() -> None:
    quotas = parse_claude_quota(
        "acct",
        {
            "updated_at": NOW,
            "five_hour": {"used_percentage": 38, "resets_at": NOW + 60},
            "seven_day": {"used_percent": 49},
        },
        1.0,
        "file",
    )
    assert [(q.window, q.used_percent, q.resets_at, q.observed_at) for q in quotas] == [
        ("5h", 38.0, NOW + 60, NOW),
        ("week", 49.0, None, NOW),
    ]
    fallback = parse_claude_quota("acct", {"five_hour": {"used_percentage": True}}, 5.0, "f")
    assert fallback == []
    invalid = parse_claude_quota(
        "acct",
        {
            "updated_at": float("nan"),
            "five_hour": {"used_percentage": float("nan"), "resets_at": float("nan")},
            "seven_day": {"used_percent": 10, "resets_at": float("inf")},
        },
        5.0,
        "f",
    )
    assert [(q.used_percent, q.resets_at, q.observed_at) for q in invalid] == [(10.0, None, 5.0)]


def test_parse_ts_and_count() -> None:
    assert parse_ts("2026-09-10T08:00:00") == parse_ts("2026-09-10T08:00:00Z")
    assert parse_ts("nope") is None
    assert parse_ts(5) is None
    assert parse_ts("0001-01-01T00:00:00+14:00") is None
    assert parse_ts("9999-12-31T23:59:59-14:00") is None
    assert (
        count(True),
        count(-3),
        count(2.9),
        count("5"),
        count(float("inf")),
        count(float("-inf")),
        count(float("nan")),
    ) == (0, 0, 2, 0, 0, 0, 0)
    assert count(MAX_TOKEN_COMPONENT) == MAX_TOKEN_COMPONENT
    assert count(MAX_TOKEN_COMPONENT + 1) == 0
    assert count(10**30) == 0
    assert count(1e100) == 0


def test_non_finite_token_counts_do_not_abort_a_parser() -> None:
    parser = ClaudeParser("acct")
    record = claude_line("m", "2026-09-10T08:00:00Z")
    record["message"]["usage"]["input_tokens"] = float("inf")

    event = parser.feed(encode(record))

    assert event is not None
    assert event.usage.input == 0


def test_claude_records_the_cache_ttl_split() -> None:
    parser = ClaudeParser("acct")
    line = claude_line("m", "2026-09-10T08:00:00Z", cache_write=100, cache_1h=80)
    event = parser.feed(encode(line))
    assert event is not None
    assert (event.usage.cache_write, event.usage.cache_write_1h) == (100, 80)
    assert (
        cache_write_1h(
            {"cache_creation_input_tokens": 5, "cache_creation": {"ephemeral_1h_input_tokens": 9}}
        )
        == 5
    )
    assert cache_write_1h({"cache_creation": "junk"}) == 0


def test_stats_cache_scale_leaves_out_days_cleanup_has_cut() -> None:
    def request(day: int, total: int) -> Event:
        moment = parse_ts(f"2026-09-{day:02d}T10:00:00Z")
        assert moment is not None
        return Event(f"claude:{day}", moment, Tool.CLAUDE, "a", "m", "", "", "", Usage(input=total))

    # Every cached day counts 1000; transcripts hold half of that, except on the days
    # right after the first, whose shorter sessions cleanup had already removed.
    held = {1: 1, 2: 50, 3: 10, 4: 500, 5: 510, 6: 490, 7: 1}
    data = {
        "lastComputedDate": "2026-09-07",
        "dailyModelTokens": [
            {"date": f"2026-09-{day:02d}", "tokensByModel": {"m": 1000}} for day in held
        ],
    }
    assert stats_cache_scale(data, [request(day, total) for day, total in held.items()]) == (0.5, 3)


def test_codex_context_without_thread_id_or_model_keeps_fallbacks() -> None:
    parser = CodexParser("codex:a", {}, "fallback-thread")
    parser.feed(json.dumps({"type": "session_meta", "payload": {"cwd": "/w"}}).encode())
    parser.feed(json.dumps({"type": "turn_context", "payload": {"cwd": ""}}).encode())
    assert parser.ctx["thread"] == "fallback-thread"
    assert parser.ctx["cwd"] == "/w"
    assert "model" not in parser.ctx
