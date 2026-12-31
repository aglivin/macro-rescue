"""Write the generated numbers between the number markers of README and docs."""

import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = re.compile(r"(<!-- n:(\w+) -->)(.*?)(<!-- /n -->)")
FIXES = ("R01", "R03", "M01", "R08", "R11")
QUARTERS = {"q3": "2026-Q3", "q4": "2026-Q4"}
METHODS = {"macro": "macro", "dictionary_fuzzy": "dictionary", "with_llm": "llm"}
READER = ("rules_in_truth", "found", "wrong_kind", "missed", "rejected", "false_alarms")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def golden_numbers(root: Path) -> dict:
    golden = root / "legacy" / "golden"
    return {
        f"golden_{short}": len(read_rows(golden / f"{period}.csv")) or None
        for short, period in QUARTERS.items()
    }


def macro_numbers(root: Path) -> dict:
    rows = read_rows(root / "legacy" / "rule_effect.csv")
    return {
        f"macro_{rule}": sum(int(r["Zellen"]) for r in rows if r["Regel"] == rule) or None
        for rule in FIXES
    }


def comparison_numbers(data) -> dict:
    fixes = {entry["rule"]: entry["cells_changed"] for entry in data["fixes"]} if data else {}
    periods = {row["period"]: row for row in data["periods"]} if data else {}
    values = {f"fix_{rule}": fixes.get(rule) for rule in FIXES}
    values["fix_overlap"] = fixes.get("overlap", 0) + fixes.get("combined", 0) if data else None
    values["changed"] = data["total_changed"] if data else None
    keys = (
        [cell["key"]["period"] for entry in data["fixes"] for cell in entry.get("cells", ())]
        if data
        else []
    )
    changed = Counter(keys)
    values["compared"] = sum(row["cells"] for row in periods.values()) or None
    for short, period in QUARTERS.items():
        values[f"changed_{short}"] = changed[period] if data else None
    return values


def brand_numbers(data) -> dict:
    rows = {row["method"]: row for row in data["evaluation"]} if data else {}
    values = {}
    for method, short in METHODS.items():
        row = rows.get(method, {})
        for measure in ("precision", "recall"):
            values[f"{short}_{measure}"] = round(row[measure] * 100, 1) if row else None
        for measure in ("missed", "false_hits", "to_review"):
            values[f"{short}_{measure}"] = row.get(measure)
    return values


def reader_numbers(data) -> dict:
    score = data["Werbecontrolling"] if data else {}
    run, spread = score.get("last_run", {}), score.get("spread", {}).get("found", {})
    values = {
        "reader_runs": score.get("runs"),
        "reader_found_min": spread.get("min"),
        "reader_found_max": spread.get("max"),
    }
    for name in READER:
        value = run.get(name)
        values[f"reader_{name}"] = len(value) if isinstance(value, list) else value
    found, wrong = values["reader_found"], values["reader_wrong_kind"]
    values["reader_proposed"] = None if found is None else found + wrong
    return values


def quality_numbers(data) -> dict:
    names = {"cells": "cells", "macro": "macro_wrong", "new": "corrected_wrong"}
    return {f"quality_{short}": data and data[name] for short, name in names.items()}


def run_numbers(findings, run) -> dict:
    q4 = findings.get(QUARTERS["q4"]) if findings else None
    run = run or {}
    return {
        "findings_q4": None if q4 is None else len(q4),
        "findings_q4_high": None if q4 is None else sum(f["severity"] == "hoch" for f in q4),
        "model": run.get("model"),
        "recorded_on": run.get("recorded_on"),
    }


def numbers(root: Path) -> dict:
    data = root / "site" / "data"

    def site(name: str):
        return read_json(data / name)

    return {
        **golden_numbers(root),
        **macro_numbers(root),
        **comparison_numbers(site("comparison.json")),
        **brand_numbers(site("brands.json")),
        **quality_numbers(site("quality.json")),
        **reader_numbers(read_json(root / "docs" / "reader-score.json")),
        **run_numbers(site("findings.json"), site("run.json")),
    }


def show(value, german: bool) -> str:
    if isinstance(value, int):
        return f"{value:,}".replace(",", "." if german else ",")
    if isinstance(value, float):
        return f"{value:.1f}".replace(".", "," if german else ".")
    return str(value)


def fill(text: str, values: dict, german: bool) -> str:
    def number(match: re.Match) -> str:
        if values[match[2]] is None:
            raise ValueError(f"{match[2]}: the source file is missing")
        return match[1] + show(values[match[2]], german) + match[4]

    return MARKER.sub(number, text)


def main() -> None:
    values = numbers(ROOT)
    documents = [ROOT / "README.md", ROOT / "README.de.md", *(ROOT / "docs").rglob("*.md")]
    for document in documents:
        if not document.is_file():
            continue
        text = document.read_text(encoding="utf-8")
        filled = fill(text, values, document.name.endswith(".de.md"))
        if filled != text:
            document.write_text(filled, encoding="utf-8")
            print(document.relative_to(ROOT))


if __name__ == "__main__":
    main()
