# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Exact user-visible output for fixed scenarios.

Substring checks elsewhere prove that a value appears; these golden files prove
that the whole frame, report or export is unchanged: every label, number,
column, colour and boundary. The scenarios are deterministic: the synthetic
demo or the fictional test home, a fixed clock and fixed time zones.

After an intentional output change, regenerate the files and review the diff:

    TOKENUSAGE2_UPDATE_GOLDEN=1 .venv/bin/python -m pytest -q tests/test_golden.py
"""

import os
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from conftest import BERLIN, NOW, FakeHome
from tokenusage2 import about
from tokenusage2.aggregate import GroupBy, Metric, Period
from tokenusage2.cli import main
from tokenusage2.config import Config
from tokenusage2.demo import DemoSource
from tokenusage2.export import export
from tokenusage2.live import LiveSource
from tokenusage2.render import View, render
from tokenusage2.store import Store
from tokenusage2.tui import bucket_count, data_span, take_snapshot
from tokenusage2.version import __version__

GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("TOKENUSAGE2_UPDATE_GOLDEN") == "1"

FRAME = ["--once", "--width", "120", "--height", "40"]

DEMO_CASES: dict[str, list[str]] = {
    "demo-day-account-colour": [*FRAME, "--tz", "Europe/Berlin", "--color", "always"],
    "demo-week-model-cost": [
        *FRAME,
        "--tz",
        "UTC",
        "--color",
        "never",
        "--period",
        "week",
        "--group",
        "model",
        "--breakdown",
        "project",
        "--metric",
        "cost",
    ],
    "demo-month-tool-fresh-midnight": [
        *FRAME,
        "--tz",
        "America/New_York",
        "--color",
        "always",
        "--period",
        "month",
        "--group",
        "tool",
        "--breakdown",
        "backend",
        "--metric",
        "fresh",
        "--theme",
        "midnight",
    ],
    "demo-day-backend-output-amber": [
        "--once",
        "--width",
        "100",
        "--height",
        "30",
        "--tz",
        "Asia/Tokyo",
        "--color",
        "always",
        "--group",
        "backend",
        "--breakdown",
        "session",
        "--metric",
        "output",
        "--theme",
        "amber",
    ],
    "demo-wide-session-plain": [
        "--once",
        "--width",
        "180",
        "--height",
        "56",
        "--tz",
        "Europe/Berlin",
        "--color",
        "always",
        "--group",
        "session",
        "--breakdown",
        "account",
        "--theme",
        "plain",
    ],
    "demo-too-small": ["--once", "--width", "40", "--height", "10", "--color", "never"],
    "demo-json": ["--json", "--tz", "Europe/Berlin"],
    "demo-json-week-cost": ["--json", "--tz", "UTC", "--period", "week", "--metric", "cost"],
    "demo-csv": ["--csv", "--tz", "Europe/Berlin", "--group", "model"],
}

HOME_CASES: dict[str, list[str]] = {
    "home-doctor": ["--doctor", "--no-archive", "--tz", "Europe/Berlin"],
    "home-doctor-redacted": ["--doctor", "--redact", "--no-archive", "--tz", "UTC"],
    "home-json": ["--json", "--no-archive", "--tz", "Europe/Berlin"],
    "home-json-project-cost": [
        "--json",
        "--no-archive",
        "--tz",
        "UTC",
        "--group",
        "project",
        "--metric",
        "cost",
    ],
    "home-csv-backend": ["--csv", "--no-archive", "--tz", "UTC", "--group", "backend"],
    "home-frame": [
        "--once",
        "--no-archive",
        "--width",
        "160",
        "--height",
        "48",
        "--tz",
        "Europe/Berlin",
        "--color",
        "never",
    ],
}


def _normalise(text: str, tmp_path: Path) -> str:
    text = text.replace(str(tmp_path), "<tmp>").replace(__version__, "<version>")
    # The scan's wall time is the only measured, non-deterministic value.
    return re.sub(r"(· |scan )\d+ ms\b", r"\1<n> ms", text)


def _check(name: str, actual: str) -> None:
    path = GOLDEN / f"{name}.txt"
    if UPDATE:
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(actual, encoding="utf-8")
    assert path.exists(), f"missing golden file {path.name}; set TOKENUSAGE2_UPDATE_GOLDEN=1"
    expected = path.read_text(encoding="utf-8")
    assert actual == expected, f"output differs from {path.name}"


def _run(args: list[str], env: dict[str, str], tmp_path: Path, capsys) -> str:
    code = main(args, env=env, proc=tmp_path / "proc", clock=lambda: NOW)
    captured = capsys.readouterr()
    assert code == 0, captured.err
    return captured.out


@pytest.mark.parametrize("name", sorted(DEMO_CASES))
def test_demo_output_is_unchanged(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = _run(["--demo", *DEMO_CASES[name]], {"HOME": str(tmp_path)}, tmp_path, capsys)
    _check(name, _normalise(out, tmp_path))


@pytest.mark.parametrize("name", sorted(HOME_CASES))
def test_home_output_is_unchanged(
    name: str,
    home: FakeHome,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scan = LiveSource.scan

    def scan_with_fixed_duration(source, progress=None):
        return replace(scan(source, progress), seconds=0.0)

    # The duration affects footer alignment before output normalization runs.
    monkeypatch.setattr(LiveSource, "scan", scan_with_fixed_duration)
    out = _run(HOME_CASES[name], home.env, tmp_path, capsys)
    _check(name, _normalise(out, tmp_path))


def _view(**changes: object) -> Callable[[], View]:
    return lambda: View(**changes)  # type: ignore[arg-type]


OVERLAY_CASES: dict[str, Callable[[], View]] = {
    "overlay-help": _view(help=True),
    "overlay-about": _view(about=True, theme="plain"),
    "overlay-sources": _view(sources=True),
    "view-heatmap-palette": _view(heatmap=True, palette=3, period=Period.WEEK),
    "view-cursor-detail": _view(cursor=4, detail=GroupBy.BACKEND, metric=Metric.OUTPUT),
    "view-account-filter": _view(account="codex:~/.codex-work", group=GroupBy.PROJECT),
    "view-redacted-month": _view(redact=True, period=Period.MONTH, cursor=1),
}


@pytest.mark.parametrize("name", sorted(OVERLAY_CASES))
def test_view_states_render_unchanged(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if name == "overlay-about":
        # Fix the runtime string before rendering because its length affects wrapping.
        monkeypatch.setattr(about.platform, "python_version", lambda: "3.14.10")
    source = DemoSource(BERLIN, clock=lambda: NOW)
    view = OVERLAY_CASES[name]()
    width, height = 132, 44
    count = bucket_count(
        view, width, height, len(source.accounts()), data_span(source, view, NOW, BERLIN)
    )
    snapshot = take_snapshot(source, view, now=NOW, tz=BERLIN, count=count)
    lines = render(
        snapshot,
        view,
        width,
        height,
        tz=BERLIN,
        status="golden",
        sources=source.sources(),
        mode="DEMO",
        alert="",
    )
    source.close()
    assert all(len(line) >= width for line in lines)
    _check(name, _normalise("\n".join(lines) + "\n", tmp_path))


def test_csv_exports_are_unchanged_private_and_never_overwritten(tmp_path: Path) -> None:
    source = DemoSource(BERLIN, clock=lambda: NOW)
    view = View(period=Period.WEEK, cursor=2, detail=GroupBy.PROJECT)
    snapshot = take_snapshot(source, view, now=NOW, tz=BERLIN, count=6)
    source.close()
    directory = tmp_path / "exports" / "nested"
    timeline, breakdown = export(snapshot, directory, "stamp")
    assert (timeline.name, breakdown.name) == ("timeline-stamp.csv", "breakdown-stamp.csv")
    assert directory.stat().st_mode & 0o777 == 0o700
    _check("export-timeline", timeline.read_text(encoding="utf-8"))
    _check("export-breakdown", breakdown.read_text(encoding="utf-8"))
    # Either existing file of a pair claims the stamp for the next export.
    timeline.unlink()
    assert export(snapshot, directory, "stamp")[0].name == "timeline-stamp-2.csv"
    (directory / "timeline-stamp-3.csv").write_text("kept", encoding="utf-8")
    assert export(snapshot, directory, "stamp")[1].name == "breakdown-stamp-4.csv"
    assert (directory / "timeline-stamp-3.csv").read_text(encoding="utf-8") == "kept"


def test_live_sources_overlay_and_project_labels_are_unchanged(
    home: FakeHome, tmp_path: Path
) -> None:
    source = LiveSource(
        Store(tmp_path / "state" / "archive.sqlite"),
        home.root,
        home.env,
        Config(),
        BERLIN,
        tmp_path / "proc",
        clock=lambda: NOW,
    )
    try:
        source.scan()
        projects = sorted({event.project for event in source.events()})
        labels = [f"{path or '(none)'} -> {source.project_of(path)}" for path in projects]
        backends = sorted(
            {f"{e.tool}/{e.model} -> {source.backend_of(e)}" for e in source.events()}
        )
        text = "\n".join(
            [
                *source.sources(),
                "",
                "REDACTED",
                *source.sources(redact=True),
                "",
                *labels,
                *backends,
            ]
        )
    finally:
        source.close()
    _check("home-sources", _normalise(text + "\n", tmp_path))
