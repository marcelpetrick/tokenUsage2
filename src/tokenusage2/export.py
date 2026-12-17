# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""CSV export of the current view: the timeline rows and the selected bucket's breakdown."""

import csv
import io
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from tokenusage2.aggregate import Bucket, GroupBy, Snapshot, Tally

TALLY_FIELDS = (
    "calls",
    "input",
    "cache_read",
    "cache_write",
    "cache_write_1h",
    "output",
    "reasoning",
    "unsplit",
    "total",
    "cost",
    "unpriced",
)
TIMELINE_FIELDS = ("period", "bucket_start", "bucket", "group_by", "group", *TALLY_FIELDS)
BREAKDOWN_FIELDS = ("bucket_start", "bucket", "breakdown_by", "name", "extra", *TALLY_FIELDS)


def tally_fields(tally: Tally) -> dict[str, object]:
    values: dict[str, object] = {name: getattr(tally, name) for name in TALLY_FIELDS[:-3]}
    values.update(total=tally.total, cost=round(tally.cost, 6), unpriced=tally.unpriced)
    return values


def timeline_groups(snapshot: Snapshot, bucket: Bucket, redact: bool) -> dict[str, Tally]:
    """Combine same-tool tallies when only tool names are exported as group keys."""
    if not redact or snapshot.group is not GroupBy.ACCOUNT:
        return bucket.groups
    groups: dict[str, Tally] = {}
    for name, tally in bucket.groups.items():
        groups.setdefault(snapshot.display_group(name, redact), Tally()).merge(tally)
    return groups


def timeline_rows(snapshot: Snapshot, *, redact: bool = False) -> list[dict[str, object]]:
    """One row per bucket and group, oldest bucket first."""
    return [
        {
            "period": str(snapshot.period),
            "bucket_start": bucket.start.isoformat(),
            "bucket": bucket.long,
            "group_by": str(snapshot.group),
            "group": name,
            **tally_fields(tally),
        }
        for bucket in snapshot.buckets
        for name, tally in sorted(timeline_groups(snapshot, bucket, redact).items())
    ]


def breakdown_rows(snapshot: Snapshot, *, redact: bool = False) -> list[dict[str, object]]:
    """The selected bucket broken down as on screen."""
    bucket = snapshot.selected_bucket
    return [
        {
            "bucket_start": bucket.start.isoformat() if bucket else "",
            "bucket": bucket.long if bucket else "",
            "breakdown_by": str(snapshot.detail),
            "name": snapshot.display_detail(row, redact),
            "extra": row.extra,
            **tally_fields(row.tally),
        }
        for row in snapshot.breakdown
    ]


def to_csv(rows: Iterable[Mapping[str, object]], fields: Sequence[str]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(fields), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def export(
    snapshot: Snapshot, directory: Path, stamp: str, *, redact: bool = False
) -> tuple[Path, Path]:
    """Write ``timeline-<stamp>.csv`` and ``breakdown-<stamp>.csv`` into ``directory``."""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    suffix, attempt = "", 1
    while any(
        (directory / f"{kind}-{stamp}{suffix}.csv").exists() for kind in ("timeline", "breakdown")
    ):
        attempt += 1
        suffix = f"-{attempt}"  # a second export within the same second keeps the first
    timeline = directory / f"timeline-{stamp}{suffix}.csv"
    breakdown = directory / f"breakdown-{stamp}{suffix}.csv"
    timeline.write_text(
        to_csv(timeline_rows(snapshot, redact=redact), TIMELINE_FIELDS), encoding="utf-8"
    )
    breakdown.write_text(
        to_csv(breakdown_rows(snapshot, redact=redact), BREAKDOWN_FIELDS), encoding="utf-8"
    )
    return timeline, breakdown
