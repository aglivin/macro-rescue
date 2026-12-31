import csv
from pathlib import Path

import pytest

from macro_rescue.engine import compare_with_golden, run
from macro_rescue.report.compare import FIXES, changed_keys, comparison, fix_runs

ROOT = Path(__file__).parents[2]
PERIODS = ("2026-Q3", "2026-Q4")


def golden(period: str) -> Path:
    return ROOT / "legacy" / "golden" / f"{period}.csv"


@pytest.mark.parametrize("period", PERIODS)
def test_legacy_profile_equals_the_executed_macro(period):
    result = run(ROOT / "data" / period, profile="legacy")
    report = compare_with_golden(result, golden(period))
    assert report == {"cells": 672, "equal": 672, "different": 0, "examples": []}


@pytest.mark.parametrize("column", ("Plan", "Auftrag", "Agentur", "Tracking", "Status", "Farbe"))
def test_golden_comparison_sees_a_change_in_every_column(column, tmp_path):
    with golden("2026-Q4").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    rows[1][column] = "x"
    changed = tmp_path / "golden.csv"
    with changed.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, rows[0], delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    report = compare_with_golden(run(ROOT / "data/2026-Q4", profile="legacy"), changed)
    assert report["different"] == 1
    assert report["examples"][0]["golden"][column] == "x"


@pytest.mark.parametrize("period", PERIODS)
def test_every_changed_cell_is_attributed_to_a_fix(period):
    runs = fix_runs(run, ROOT / "data" / period)
    single = {rule: set(changed_keys(runs["legacy"].cells, runs[rule].cells)) for rule in FIXES}
    total = set(changed_keys(runs["legacy"].cells, runs["corrected"].cells))
    assert total and total <= set().union(*single.values())
    assert all(single.values())
    summary = comparison({period: runs})
    assert sum(entry["cells_changed"] for entry in summary["fixes"]) == summary["total_changed"]
    assert "combined" not in {entry["rule"] for entry in summary["fixes"]}


@pytest.mark.parametrize("period", PERIODS)
def test_changed_cells_name_the_rule_that_changed_them(period):
    runs = fix_runs(run, ROOT / "data" / period)
    corrected = {c.key: c for c in runs["corrected"].cells}
    for rule in FIXES:
        for key in changed_keys(runs["legacy"].cells, runs[rule].cells):
            assert rule in corrected[key].rules


def test_brennhof_effect_is_countable_in_the_legacy_profile():
    with (ROOT / "legacy" / "rule_effect.csv").open(encoding="utf-8", newline="") as handle:
        effect = {
            row["Periode"]: int(row["Zellen"])
            for row in csv.DictReader(handle, delimiter=";")
            if row["Regel"] == "R03"
        }
    for period in PERIODS:
        cells = run(ROOT / "data" / period, profile="legacy").cells
        assert sum("R03" in c.rules for c in cells) == effect[period]


@pytest.mark.parametrize("profile", ("legacy", "corrected"))
@pytest.mark.parametrize("period", PERIODS)
def test_a_quarter_takes_less_than_three_seconds(period, profile):
    assert run(ROOT / "data" / period, profile=profile).seconds < 3
