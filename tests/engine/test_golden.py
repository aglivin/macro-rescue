import csv
from pathlib import Path

import pytest

from macro_rescue.contracts import CellKey
from macro_rescue.engine import compare_with_golden, run
from macro_rescue.report.compare import BASE, FIXES, changed_keys, comparison, fix_runs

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
    total = set(changed_keys(runs["legacy"].cells, runs["corrected"].cells))
    summary = comparison({period: runs})
    [share] = summary["attribution"]
    assert all(share["alone"].values())
    assert sum(share["only"].values()) + share["overlap"] + share["combined"] == share["total"]
    assert share["total"] == len(total) == summary["total_changed"]
    assert sum(entry["cells_changed"] for entry in summary["fixes"]) == summary["total_changed"]
    assert "combined" not in {entry["rule"] for entry in summary["fixes"]}


@pytest.mark.parametrize("period", PERIODS)
def test_changed_cells_name_the_rule_that_changed_them(period):
    runs = fix_runs(run, ROOT / "data" / period)
    corrected = {c.key: c for c in runs["corrected"].cells}
    for rule in FIXES:
        for key in changed_keys(runs[BASE[rule]].cells, runs[rule].cells):
            assert rule in corrected[key].rules


@pytest.mark.parametrize("period", PERIODS)
def test_a_cell_with_a_single_cause_has_its_corrected_value(period):
    runs = fix_runs(run, ROOT / "data" / period)
    corrected = {c.key: c for c in runs["corrected"].cells}
    checked = 0
    for entry in comparison({period: runs})["fixes"]:
        if entry["rule"] not in FIXES:
            continue
        single = {c.key: c for c in runs[entry["rule"]].cells}
        for hit in entry["cells"]:
            key = CellKey(**hit["key"])
            assert hit["rules"] == [entry["rule"]]
            assert changed_keys((single[key],), (corrected[key],)) == []
            checked += 1
    assert checked > 40


def test_brand_recognition_includes_the_dropped_special_case():
    folder = ROOT / "data" / "2026-Q4"
    alone = run(folder, profile="legacy", fixes=frozenset({"M01"}))
    both = run(folder, profile="legacy", fixes=frozenset({"R03", "M01"}))
    assert alone.cells == both.cells
    assert alone.matches == both.matches != ()


def test_the_special_case_alone_leaves_the_macro_search_as_it_is():
    folder = ROOT / "data" / "2026-Q4"
    assert run(folder, profile="legacy", fixes=frozenset({"R03"})).matches == ()


def test_new_brand_recognition_replaces_the_macro_search():
    folder = ROOT / "data" / "2026-Q4"
    assert any("R02" in c.rules for c in run(folder, profile="legacy").cells)
    assert not any("R02" in c.rules for c in run(folder).cells)


def test_four_mistakes_are_corrected_and_one_method_is_improved():
    fixes = comparison({"2026-Q4": fix_runs(run, ROOT / "data" / "2026-Q4")})["fixes"]
    kinds = {entry["rule"]: entry["kind"] for entry in fixes if entry["rule"] in FIXES}
    assert kinds == {
        "R01": "mistake",
        "R03": "mistake",
        "M01": "method",
        "R08": "mistake",
        "R11": "mistake",
    }
    assert all(entry["title_de"] and entry["title_en"] and entry["title_ru"] for entry in fixes)


def stored_effect(rule: str) -> dict[str, tuple[int, int]]:
    with (ROOT / "legacy" / "rule_effect.csv").open(encoding="utf-8", newline="") as handle:
        return {
            row["Periode"]: (int(row["Zellen"]), int(row["Status"]))
            for row in csv.DictReader(handle, delimiter=";")
            if row["Regel"] == rule
        }


@pytest.mark.parametrize("rule", ("R01", "R03", "R11"))
@pytest.mark.parametrize("period", PERIODS)
def test_a_fix_alone_equals_the_macro_without_that_line(period, rule):
    folder = ROOT / "data" / period
    legacy = {c.key: c for c in run(folder, profile="legacy").cells}
    single = run(folder, profile="legacy", fixes=frozenset({rule})).cells
    changed = changed_keys(legacy.values(), single)
    status = sum(c.key in changed and c.status != legacy[c.key].status for c in single)
    assert (len(changed), status) == stored_effect(rule)[period]


def test_brennhof_effect_is_countable_in_the_legacy_profile():
    for period in PERIODS:
        cells = run(ROOT / "data" / period, profile="legacy").cells
        assert sum("R03" in c.rules for c in cells) == stored_effect("R03")[period][0]


@pytest.mark.parametrize("profile", ("legacy", "corrected"))
@pytest.mark.parametrize("period", PERIODS)
def test_a_quarter_takes_less_than_three_seconds(period, profile):
    assert run(ROOT / "data" / period, profile=profile).seconds < 3
