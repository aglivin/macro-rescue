import csv
from pathlib import Path

from macro_rescue.contracts import SourceRef

CASES = Path(__file__).with_name("cases.csv")


def texts_of(*values: str) -> list[tuple[SourceRef, str]]:
    return [
        (SourceRef("cases.csv", None, row, value), value) for row, value in enumerate(values, 2)
    ]


def cases() -> tuple[list[tuple[SourceRef, str]], list[str]]:
    with CASES.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    assert all(row["herkunft"] == "synthetic" for row in rows)
    return texts_of(*(row["text"] for row in rows)), [row["marke"] for row in rows]
