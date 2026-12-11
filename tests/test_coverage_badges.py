# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Verify badge values are derived independently from actual coverage counts."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "coverage_badges", ROOT / "scripts/coverage_badges.py"
)
assert spec is not None
assert spec.loader is not None
badges = importlib.util.module_from_spec(spec)
spec.loader.exec_module(badges)


def test_badges_use_independent_counts(tmp_path: Path) -> None:
    report = tmp_path / "coverage.xml"
    report.write_text(
        '<coverage lines-covered="999" lines-valid="1000" '
        'branches-covered="49" branches-valid="50"/>',
        encoding="utf-8",
    )
    out = tmp_path / "badges"
    badges.make_badges(report, out)
    lines = json.loads((out / "coverage-lines.json").read_text())
    branches = json.loads((out / "coverage-branches.json").read_text())
    assert (lines["message"], lines["color"]) == ("99.90%", "brightgreen")
    assert (branches["message"], branches["color"]) == ("98.00%", "red")


@pytest.mark.parametrize(("covered", "total"), [(1, 0), (11, 10), (-1, 10)])
def test_badges_reject_invalid_coverage(tmp_path: Path, covered: int, total: int) -> None:
    report = tmp_path / "coverage.xml"
    report.write_text(
        f'<coverage lines-covered="{covered}" lines-valid="{total}" '
        'branches-covered="1" branches-valid="1"/>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="invalid lines coverage"):
        badges.make_badges(report, tmp_path / "badges")
