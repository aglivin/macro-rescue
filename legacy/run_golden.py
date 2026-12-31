"""Execute the macro of the legacy workbook and store its result as CSV."""

import argparse
import csv
import tempfile
from pathlib import Path

import openpyxl

from legacy.build.libreoffice import run_macro
from legacy.build.workbook import DATA, LABELS, ROOT, WEEKS, build

BOOK = ROOT / "legacy" / "Werbecontrolling_v7_final_NEU.xlsm"
GOLDEN = ROOT / "legacy" / "golden"
BOOK_PERIOD = "2026-Q3"
MACRO = "VBAProject.Modul1.AbgleichStarten"
AMOUNTS = ("Plan", "Auftrag", "Agentur", "Tracking")
COLUMNS = ("Marke", "Mediengattung", "KW", *AMOUNTS, "Status", "Farbe")
FILLS = {"00FF00": "gruen", "FFFF00": "gelb", "FF0000": "rot"}
STATUS = {label: status for status, label in LABELS.items()}


def read_result(path: Path) -> list[dict[str, str]]:
    book = openpyxl.load_workbook(path, data_only=True)
    listed = {row[:3]: row[3] for row in book["Status"].iter_rows(4, max_col=4, values_only=True)}
    rows = []
    for cells in book["Abgleich"].iter_rows(5, max_col=8):
        key = tuple(cell.value for cell in cells[:3])
        if key[0] is None:
            continue
        fill = cells[7].fill
        colour = FILLS[fill.fgColor.rgb[-6:]] if fill.fill_type else ""
        amounts = ["" if cell.value is None else f"{cell.value:.2f}" for cell in cells[3:7]]
        label = listed.get(key)
        values = (key[0], key[1], str(int(key[2])), *amounts, STATUS.get(label, "leer"), colour)
        rows.append(dict(zip(COLUMNS, values, strict=True)))
    return rows


def execute(book: Path) -> list[dict[str, str]]:
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "result.xlsx"
        run_macro(book, target, MACRO)
        return read_result(target)


def execute_period(
    period: str, sources: dict[str, str] | None = None, data: Path = DATA
) -> list[dict[str, str]]:
    with tempfile.TemporaryDirectory() as folder:
        book = Path(folder) / "book.xlsm"
        build(book, period, sources, data=data)
        return execute(book)


def read_golden(period: str) -> list[dict[str, str]]:
    with (GOLDEN / f"{period}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def write_golden(target: Path, rows: list[dict[str, str]]) -> None:
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, delimiter=";", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("periods", nargs="*", default=list(WEEKS))
    for period in parser.parse_args().periods:
        rows = execute_period(period)
        write_golden(GOLDEN / f"{period}.csv", rows)
        if period == BOOK_PERIOD:
            build(BOOK, period, result=rows)
        print(period, len(rows), "cells")


if __name__ == "__main__":
    main()
