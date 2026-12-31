import csv
from pathlib import Path

from ..contracts import Cell, RunResult
from .rulebook import rulebook

AMOUNTS = {"Plan": "plan", "Auftrag": "order", "Agentur": "agency", "Tracking": "tracking"}
EXAMPLES = 10


def _as_golden(cell: Cell) -> dict[str, str]:
    names = {entry["status"]: entry["name"] for entry in rulebook()["R10"]["colours"].values()}
    amounts = {column: getattr(cell, part) for column, part in AMOUNTS.items()}
    return {
        "Marke": cell.key.brand,
        "Mediengattung": cell.key.media,
        "KW": str(cell.key.kw),
        **{column: "" if value is None else f"{value:.2f}" for column, value in amounts.items()},
        "Status": cell.status,
        "Farbe": names.get(cell.status, ""),
    }


def _by_key(rows) -> dict[tuple[str, ...], dict[str, str]]:
    return {(row["Marke"], row["Mediengattung"], row["KW"]): row for row in rows}


def compare_with_golden(result: RunResult, golden_csv: Path) -> dict:
    """Compare every column of every cell with the stored result of the macro."""
    with Path(golden_csv).open(encoding="utf-8", newline="") as handle:
        golden = _by_key(csv.DictReader(handle, delimiter=";"))
    engine = _by_key(map(_as_golden, result.cells))
    keys = list(dict.fromkeys([*golden, *engine]))
    different = [key for key in keys if golden.get(key) != engine.get(key)]
    return {
        "cells": len(keys),
        "equal": len(keys) - len(different),
        "different": len(different),
        "examples": [
            {"golden": golden.get(key), "engine": engine.get(key)} for key in different[:EXAMPLES]
        ],
    }
