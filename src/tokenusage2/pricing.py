# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Standard-rate estimate: what the tokens would cost at published token rates.

An estimate, not an invoice — a subscription bills differently, and a local
backend costs electricity rather than tokens. Prices are resolved when
displaying, so a changed price table re-prices the whole history.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Protocol

from tokenusage2.model import Tool


class Tokens(Protocol):
    """Anything with a token split: a request's ``Usage`` or an aggregated ``Tally``."""

    input: int
    cache_read: int
    cache_write: int
    cache_write_1h: int
    output: int


@dataclass(frozen=True, slots=True)
class Rates:
    """USD per million tokens."""

    input: float
    output: float
    cache_read: float
    cache_write: float
    cache_write_1h: float
    long_context_threshold: int | None = None
    long_input_multiplier: float = 1.0
    long_output_multiplier: float = 1.0

    def cost(self, tokens: Tokens, *, long_context: bool | None = None) -> float:
        prompt = tokens.input + tokens.cache_read + tokens.cache_write
        if long_context is None:
            long_context = (
                self.long_context_threshold is not None and prompt > self.long_context_threshold
            )
        input_multiplier = self.long_input_multiplier if long_context else 1.0
        output_multiplier = self.long_output_multiplier if long_context else 1.0
        five_minute = tokens.cache_write - tokens.cache_write_1h
        return (
            tokens.input * self.input * input_multiplier
            + tokens.output * self.output * output_multiplier
            + tokens.cache_read * self.cache_read * input_multiplier
            + five_minute * self.cache_write * input_multiplier
            + tokens.cache_write_1h * self.cache_write_1h * input_multiplier
        ) / 1_000_000


FREE = Rates(0.0, 0.0, 0.0, 0.0, 0.0)
LOCAL_ROUTES = frozenset({"local", "ollama", "ollama-local", "lmstudio", "lm-studio"})


def anthropic(
    input_price: float,
    output_price: float,
    cache_read: float | None = None,
    *,
    long_context_threshold: int | None = None,
    long_input_multiplier: float = 1.0,
    long_output_multiplier: float = 1.0,
) -> Rates:
    """Anthropic's cache pricing: reads 0.1x input, writes 1.25x (5 min) or 2x (1 h)."""
    read = input_price * 0.1 if cache_read is None else cache_read
    return Rates(
        input_price,
        output_price,
        read,
        input_price * 1.25,
        input_price * 2,
        long_context_threshold,
        long_input_multiplier,
        long_output_multiplier,
    )


def openai(
    input_price: float,
    cache_read: float,
    output_price: float,
    *,
    cache_write: float = 0.0,
    long_context: bool = False,
) -> Rates:
    """OpenAI standard rates, optionally including cache writes and the >272K tier."""
    return Rates(
        input_price,
        output_price,
        cache_read,
        cache_write,
        cache_write,
        272_000 if long_context else None,
        2.0 if long_context else 1.0,
        1.5 if long_context else 1.0,
    )


#: Anthropic list prices per model glob, USD per 1M tokens.
#: Source: https://platform.claude.com/docs/en/about-claude/pricing
#: The first matching glob wins, so more specific names come first.
ANTHROPIC_PRICES: tuple[tuple[str, Rates], ...] = (
    ("claude-fable-5-2*", anthropic(8, 40, cache_read=0.2)),
    ("claude-fable-5-1*", anthropic(10, 50, cache_read=0.25)),
    ("claude-fable-5*", anthropic(10, 50)),
    ("claude-mythos-5-2*", anthropic(8, 40, cache_read=0.2)),
    ("claude-mythos-5-1*", anthropic(10, 50, cache_read=0.25)),
    ("claude-mythos-5*", anthropic(10, 50)),
    ("claude-opus-5-6", anthropic(4, 20, cache_read=0.2)),
    ("claude-opus-5-5*", anthropic(4, 20, cache_read=0.2)),
    ("claude-opus-5*", anthropic(5, 25)),
    ("claude-opus-4-8*", anthropic(5, 25)),
    ("claude-opus-4-7*", anthropic(5, 25)),
    ("claude-opus-4-6*", anthropic(5, 25)),
    ("claude-opus-4-5*", anthropic(5, 25)),
    ("claude-opus-4-1*", anthropic(15, 75)),
    ("claude-opus-4", anthropic(15, 75)),
    ("claude-opus-4-20250514", anthropic(15, 75)),
    ("claude-sonnet-5-6", anthropic(2, 10, cache_read=0.1)),
    ("claude-sonnet-5-5*", anthropic(2, 10, cache_read=0.1)),
    ("claude-sonnet-5*", anthropic(2, 10)),
    ("claude-sonnet-4-6*", anthropic(3, 15)),
    ("claude-sonnet-4-5*", anthropic(3, 15)),
    ("claude-sonnet-4", anthropic(3, 15)),
    ("claude-sonnet-4-20250514", anthropic(3, 15)),
    (
        "claude-haiku-5-5*",
        anthropic(
            0.1,
            0.5,
            long_context_threshold=100_000,
            long_input_multiplier=5,
            long_output_multiplier=5,
        ),
    ),
    ("claude-haiku-4-5*", anthropic(1, 5)),
)

#: OpenAI standard rates per model glob, USD per 1M tokens.
#: Source: https://developers.openai.com/api/docs/pricing.md (Standard pricing data).
#: Cache writes use the default 30-minute rate.
#: More specific names precede their families. Explicit exclusions below
#: prevent an unsupported variant from picking up its family's rate.
OPENAI_PRICES: tuple[tuple[str, Rates], ...] = (
    ("gpt-6.3-astra", openai(8, 0.4, 40, cache_write=10, long_context=True)),
    ("gpt-6.2-astra", openai(8, 0.4, 40, cache_write=10, long_context=True)),
    ("gpt-6.2-sol", openai(2, 0.1, 10, cache_write=2.5, long_context=True)),
    ("gpt-6.3-astra-law", openai(8, 0.4, 40, cache_write=10, long_context=True)),
    ("gpt-6.3-astra-healthcare", openai(8, 0.4, 40, cache_write=10, long_context=True)),
    ("gpt-6.2-astra-law", openai(8, 0.4, 40, cache_write=10, long_context=True)),
    ("gpt-6.2-astra-healthcare", openai(8, 0.4, 40, cache_write=10, long_context=True)),
    ("gpt-6.2-sol-healthcare", openai(2, 0.1, 10, cache_write=2.5, long_context=True)),
    ("gpt-6.2-cyber", openai(40, 2, 200, cache_write=50, long_context=True)),
    ("gpt-6-cyber", openai(20, 2, 100, cache_write=25, long_context=True)),
    ("gpt-6-rosalind", openai(10, 1, 50, cache_write=12.5, long_context=True)),
    ("gpt-6-astra-law", openai(10, 1, 50, long_context=True)),
    ("gpt-6-astra-healthcare", openai(10, 1, 50, long_context=True)),
    ("gpt-6-astra*", openai(10, 1, 50, cache_write=12.5, long_context=True)),
    ("gpt-6.1-sol-healthcare", openai(2, 0.1, 10, long_context=True)),
    ("gpt-6.1-sol*", openai(2, 0.1, 10, cache_write=2.5, long_context=True)),
    ("gpt-6.1-terra*", openai(1, 0.05, 5, cache_write=1.25, long_context=True)),
    ("gpt-6-sol*", openai(2, 0.2, 10, cache_write=2.5, long_context=True)),
    ("gpt-6-luna*", openai(0.1, 0.01, 0.5, cache_write=0.125, long_context=True)),
    ("gpt-5.6-sol", openai(5, 0.5, 30, cache_write=6.25, long_context=True)),
    ("gpt-5.6", openai(5, 0.5, 30, cache_write=6.25, long_context=True)),
    ("gpt-5.6-cyber*", openai(12.5, 1.25, 75, cache_write=15.625)),
    ("gpt-5.6-terra*", openai(2, 0.2, 12, cache_write=2.5, long_context=True)),
    ("gpt-5.6-luna*", openai(0.2, 0.02, 1.2, cache_write=0.25, long_context=True)),
    ("gpt-rosalind-research*", openai(5, 0.5, 25)),
    ("gpt-rosalind-discovery", openai(5, 0.5, 25)),
    ("gpt-5.5-cyber-preview", openai(12.5, 1.25, 75)),
    # Pro rates offer no cached-input discount.
    ("gpt-5.5-pro*", openai(30, 30, 180, long_context=True)),
    ("gpt-5.5*", openai(5, 0.5, 30, long_context=True)),
    ("daybreak-blue*", openai(4, 0.4, 20)),
    ("daybreak-red*", openai(12.5, 1.25, 75)),
    ("gpt-5.4-mini*", openai(0.75, 0.075, 4.5)),
    ("gpt-5.4-nano*", openai(0.2, 0.02, 1.25)),
    ("gpt-5.4-pro*", openai(30, 30, 180, long_context=True)),
    ("gpt-5.4*", openai(2.5, 0.25, 15, long_context=True)),
    ("gpt-5.3-codex*", openai(1.75, 0.175, 14)),
    ("gpt-5.3*", openai(1.75, 0.175, 14)),
    ("gpt-5.2-pro*", openai(21, 21, 168)),
    ("gpt-5.2*", openai(1.75, 0.175, 14)),
    ("gpt-5.1", openai(1.25, 0.125, 10)),
    # Historical Codex list rates are on the individual model pages.
    ("gpt-5.1-codex", openai(1.25, 0.125, 10)),
    ("gpt-5.1-codex-max", openai(1.25, 0.125, 10)),
    ("gpt-5.1-codex-mini", openai(0.25, 0.025, 2)),
    ("gpt-5-codex", openai(1.25, 0.125, 10)),
    ("gpt-5-search-api", openai(1.25, 0.125, 10)),
    ("chat-latest", openai(5, 0.5, 30)),
    ("gpt-4.1", openai(2, 0.5, 8)),
    ("gpt-4.1-mini", openai(0.4, 0.1, 1.6)),
    ("gpt-4.1-nano", openai(0.1, 0.025, 0.4)),
    ("gpt-4o", openai(2.5, 1.25, 10)),
    ("gpt-4o-mini", openai(0.15, 0.075, 0.6)),
)
OPENAI_UNPRICED = ("gpt-5.3-codex-spark*",)


def _match(model: str, table: Sequence[tuple[str, Rates]]) -> Rates | None:
    return next((rates for pattern, rates in table if fnmatchcase(model, pattern)), None)


class Pricer:
    """Rates for a request, from what its log says about the model and the route.

    Configured prices win. A request Anthropic's API answered uses the list
    price of its model; explicitly recognized local routes cost nothing.
    Everything else stays unpriced until the config names it.
    """

    def __init__(self, configured: Sequence[tuple[str, Rates]] = ()) -> None:
        self.configured = tuple(configured)
        self._rates: dict[tuple[Tool, str, str], Rates | None] = {}

    def rates(self, tool: Tool, model: str, route: str) -> Rates | None:
        key = (tool, model, route)
        if key not in self._rates:
            self._rates[key] = self._resolve(tool, model, route)
        return self._rates[key]

    def _resolve(self, tool: Tool, model: str, route: str) -> Rates | None:
        configured = _match(model, self.configured)
        if configured is not None:
            return configured
        if route == "anthropic":
            return _match(model, ANTHROPIC_PRICES)
        if route == "openai":
            if any(fnmatchcase(model, pattern) for pattern in OPENAI_UNPRICED):
                return None
            return _match(model, OPENAI_PRICES)
        if route.casefold() in LOCAL_ROUTES:
            return FREE
        return None
