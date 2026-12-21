# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Enforce the pipeline's coverage and mutation-score bars from tool reports.

``coverage`` reads a Cobertura ``coverage.xml`` and requires the line rate and
the branch rate to reach the bar separately; pytest-cov's own gate only checks
their combined total. ``mutation`` reads one or more mutmut
``mutmut-cicd-stats.json`` files - one per shard when the run is split - and
requires killed mutants to reach the bar among all eligible mutants. Survived,
timed-out, suspicious, segfaulting and untested mutants count against the
score; only mutants mutmut skipped on purpose are not eligible. Every mutant
must have been checked by exactly one of the given files.

With ``--badges DIR`` each check also writes shields.io endpoint JSON for the
measured values, whether or not they reach the bar.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import NamedTuple

# Statuses of mutmut-cicd-stats.json that a shard may leave for another shard.
_OUTCOMES = (
    "killed",
    "survived",
    "no_tests",
    "timeout",
    "suspicious",
    "segfault",
    "skipped",
    "caught_by_type_check",
    "check_was_interrupted_by_user",
)


class GateError(ValueError):
    """A report is missing, malformed or below its bar."""


class MutationScore(NamedTuple):
    killed: int
    eligible: int
    timeout: int
    survived: int
    no_tests: int

    @property
    def percent(self) -> float:
        return self.killed * 100 / self.eligible


def coverage_rates(path: Path) -> tuple[float, float]:
    """(line %, branch %) from a Cobertura report."""
    try:
        root = ET.parse(path).getroot()
        return float(root.attrib["line-rate"]) * 100, float(root.attrib["branch-rate"]) * 100
    except (OSError, ET.ParseError, KeyError, ValueError) as error:
        raise GateError(f"unreadable coverage report {path}: {error}") from error


def _read_stats(path: Path) -> dict[str, int]:
    try:
        stats = json.loads(path.read_text(encoding="utf-8"))
        counts = {key: int(stats.get(key, 0)) for key in (*_OUTCOMES, "not_checked")}
        counts["total"] = int(stats["total"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise GateError(f"unreadable mutation statistics {path}: {error}") from error
    return counts


def mutation_score(*paths: Path) -> MutationScore:
    """Merge shard statistics; every mutant must be checked by exactly one shard."""
    if not paths:
        raise GateError("no mutation statistics given")
    shards = [_read_stats(path) for path in paths]
    total = shards[0]["total"]
    if any(shard["total"] != total for shard in shards):
        raise GateError("mutation statistics disagree on the number of mutants")
    merged = {key: sum(shard[key] for shard in shards) for key in _OUTCOMES}
    checked = sum(merged.values())
    if checked != total:
        raise GateError(f"{checked} of {total} mutants checked; every mutant needs one result")
    eligible = total - merged["skipped"]
    if eligible <= 0:
        raise GateError("no tested mutants in the mutation statistics")
    return MutationScore(
        killed=merged["killed"],
        eligible=eligible,
        timeout=merged["timeout"],
        survived=merged["survived"],
        no_tests=merged["no_tests"],
    )


def badge(label: str, percent: float, bar: float) -> dict[str, object]:
    """A shields.io endpoint document; red below the bar."""
    colour = "brightgreen" if percent >= bar else "red"
    return {"schemaVersion": 1, "label": label, "message": f"{percent:.2f}%", "color": colour}


def _write_badges(directory: Path | None, badges: dict[str, dict[str, object]]) -> None:
    if directory is None:
        return
    directory.mkdir(parents=True, exist_ok=True)
    for name, document in badges.items():
        (directory / f"{name}.json").write_text(json.dumps(document) + "\n", encoding="utf-8")


def check_coverage(path: Path, bar: float, badges: Path | None = None) -> str:
    lines, branches = coverage_rates(path)
    _write_badges(
        badges,
        {
            "coverage-lines": badge("line coverage", lines, bar),
            "coverage-branches": badge("branch coverage", branches, bar),
        },
    )
    summary = f"lines {lines:.2f}%, branches {branches:.2f}% (bar {bar:g}% each)"
    if lines < bar or branches < bar:
        raise GateError(f"coverage below the bar: {summary}")
    return summary


def check_mutation(paths: list[Path], bar: float, badges: Path | None = None) -> str:
    score = mutation_score(*paths)
    _write_badges(badges, {"mutation-score": badge("mutation score", score.percent, bar)})
    summary = (
        f"mutation score {score.percent:.2f}% ({score.killed}/{score.eligible} killed; "
        f"{score.survived} survived, {score.timeout} timed out, {score.no_tests} without "
        f"tests; bar {bar:g}%)"
    )
    if score.percent < bar:
        raise GateError(f"mutation score below the bar: {summary}")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("kind", choices=("coverage", "mutation"))
    parser.add_argument("reports", type=Path, nargs="+", metavar="report")
    parser.add_argument("--bar", type=float, required=True, help="minimum percentage")
    parser.add_argument("--badges", type=Path, help="write shields.io endpoint JSON here")
    args = parser.parse_args(argv)
    try:
        if args.kind == "coverage":
            if len(args.reports) != 1:
                raise GateError("coverage takes exactly one report")
            print(check_coverage(args.reports[0], args.bar, args.badges))
        else:
            print(check_mutation(args.reports, args.bar, args.badges))
    except GateError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
