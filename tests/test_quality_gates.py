# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "quality_gates", ROOT / "scripts" / "quality_gates.py"
)
assert _spec is not None
assert _spec.loader is not None
gates = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gates)


def cobertura(tmp_path: Path, lines: str, branches: str) -> Path:
    path = tmp_path / "coverage.xml"
    path.write_text(f'<coverage line-rate="{lines}" branch-rate="{branches}"></coverage>')
    return path


def stats(tmp_path: Path, **values: object) -> Path:
    path = tmp_path / "mutmut-cicd-stats.json"
    path.write_text(json.dumps(values))
    return path


def test_coverage_requires_lines_and_branches_separately(tmp_path: Path) -> None:
    assert gates.check_coverage(cobertura(tmp_path, "0.995", "0.99"), 99) == (
        "lines 99.50%, branches 99.00% (bar 99% each)"
    )
    # A high line rate must not hide a low branch rate, as a combined total would.
    with pytest.raises(gates.GateError, match=r"branches 98\.00%"):
        gates.check_coverage(cobertura(tmp_path, "1.0", "0.98"), 99)
    with pytest.raises(gates.GateError, match=r"lines 98\.90%"):
        gates.check_coverage(cobertura(tmp_path, "0.989", "1.0"), 99)


@pytest.mark.parametrize("content", ["<coverage/>", "not xml", '<coverage line-rate="x"/>'])
def test_unreadable_coverage_reports_fail(tmp_path: Path, content: str) -> None:
    path = tmp_path / "coverage.xml"
    path.write_text(content)
    with pytest.raises(gates.GateError, match="unreadable coverage report"):
        gates.check_coverage(path, 99)
    with pytest.raises(gates.GateError, match="unreadable"):
        gates.check_coverage(tmp_path / "missing.xml", 99)


def test_mutation_score_counts_only_kills_and_excludes_skipped(tmp_path: Path) -> None:
    path = stats(tmp_path, killed=55, timeout=5, survived=35, no_tests=5, total=110, skipped=10)
    score = gates.mutation_score(path)
    assert (score.killed, score.eligible, score.percent) == (55, 100, 55.0)
    assert gates.check_mutation([path], 55) == (
        "mutation score 55.00% (55/100 killed; 35 survived, 5 timed out, 5 without tests; bar 55%)"
    )
    # Timeouts are ambiguous, so they never count as kills.
    with pytest.raises(gates.GateError, match="below the bar"):
        gates.check_mutation([path], 55.5)


def test_mutation_shards_merge_and_must_cover_every_mutant(tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    first.write_text(json.dumps({"killed": 6, "survived": 1, "total": 10}))
    second.write_text(json.dumps({"killed": 2, "suspicious": 1, "total": 10}))
    score = gates.mutation_score(first, second)
    assert (score.killed, score.eligible, score.survived) == (8, 10, 1)
    # A shard on its own leaves mutants unchecked; an overlap checks some twice.
    with pytest.raises(gates.GateError, match="7 of 10 mutants checked"):
        gates.mutation_score(first)
    with pytest.raises(gates.GateError, match="13 of 10 mutants checked"):
        gates.mutation_score(first, second, second)
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"killed": 3, "total": 3}))
    with pytest.raises(gates.GateError, match="disagree"):
        gates.mutation_score(first, other)
    with pytest.raises(gates.GateError, match="no mutation statistics"):
        gates.mutation_score()


@pytest.mark.parametrize(
    "values",
    [
        {"killed": 1},
        {"killed": "x", "total": 2},
        {"killed": 0, "total": 3, "skipped": 3},
        ["not", "an", "object"],
    ],
)
def test_unusable_mutation_statistics_fail(tmp_path: Path, values: object) -> None:
    path = tmp_path / "mutmut-cicd-stats.json"
    path.write_text(json.dumps(values))
    with pytest.raises(gates.GateError):
        gates.mutation_score(path)
    with pytest.raises(gates.GateError, match="unreadable"):
        gates.mutation_score(tmp_path / "missing.json")


def test_badges_report_measured_values_even_below_the_bar(tmp_path: Path) -> None:
    out = tmp_path / "badges"
    with pytest.raises(gates.GateError):
        gates.check_coverage(cobertura(tmp_path, "0.995", "0.98"), 99, out)
    assert json.loads((out / "coverage-lines.json").read_text()) == {
        "schemaVersion": 1,
        "label": "line coverage",
        "message": "99.50%",
        "color": "brightgreen",
    }
    branch = json.loads((out / "coverage-branches.json").read_text())
    assert (branch["message"], branch["color"]) == ("98.00%", "red")
    gates.check_mutation([stats(tmp_path, killed=81, survived=19, total=100)], 80, out)
    mutation = json.loads((out / "mutation-score.json").read_text())
    assert (mutation["label"], mutation["message"], mutation["color"]) == (
        "mutation score",
        "81.00%",
        "brightgreen",
    )
    assert gates.badge("x", 80.0, 80)["color"] == "brightgreen"
    assert gates.badge("x", 79.999, 80)["color"] == "red"


def test_cli_exit_status_and_messages(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = cobertura(tmp_path, "1.0", "1.0")
    assert gates.main(["coverage", str(good), "--bar", "99"]) == 0
    assert "lines 100.00%" in capsys.readouterr().out
    assert gates.main(["coverage", str(good), str(good), "--bar", "99"]) == 1
    assert "exactly one report" in capsys.readouterr().err
    low = stats(tmp_path, killed=1, survived=3, total=4)
    assert gates.main(["mutation", str(low), "--bar", "60"]) == 1
    assert "below the bar" in capsys.readouterr().err
    badges = tmp_path / "out"
    assert gates.main(["mutation", str(low), "--bar", "20", "--badges", str(badges)]) == 0
    assert "mutation score 25.00%" in capsys.readouterr().out
    assert (badges / "mutation-score.json").exists()
