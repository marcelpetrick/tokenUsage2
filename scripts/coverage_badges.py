# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Create Shields endpoint JSON for measured line and branch coverage."""

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def make_badges(report: Path, destination: Path) -> None:
    root = ET.parse(report).getroot()
    badges = []
    for kind in ("lines", "branches"):
        covered = int(root.attrib[f"{kind}-covered"])
        total = int(root.attrib[f"{kind}-valid"])
        if total <= 0 or not 0 <= covered <= total:
            raise ValueError(f"invalid {kind} coverage: {covered}/{total}")
        percent = covered / total * 100
        badges.append(
            (
                kind,
                {
                    "schemaVersion": 1,
                    "label": f"{kind} coverage",
                    "message": f"{percent:.2f}%",
                    "color": "brightgreen" if percent >= 99 else "red",
                },
            )
        )
    destination.mkdir(parents=True, exist_ok=True)
    for kind, badge in badges:
        (destination / f"coverage-{kind}.json").write_text(
            json.dumps(badge, sort_keys=True) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    make_badges(args.report, args.destination)
