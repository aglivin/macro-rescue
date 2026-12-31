import csv
import datetime as dt
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.utils import range_boundaries
from openpyxl.worksheet._reader import ROW_TAG, WorkSheetParser
from openpyxl.xml.constants import SHEET_MAIN_NS
from openpyxl.xml.functions import iterparse

from ..contracts import SourceRef
from ..errors import InputError
from .amounts import clean, parse_amount
from .unpack import (
    MAX_BYTES,
    MAX_COLUMNS,
    MAX_ROWS,
    MAX_TEXT,
    TOO_BIG,
    check_place,
    check_size,
    plain_workbook,
)
from .weeks import PERIOD

EXCERPT = 160
MERGED_TAG = f"{{{SHEET_MAIN_NS}}}mergeCell"
SPOT_TEXTS = ("Sujettext", "Anzeigentext")
MAX_SPOT_TEXT = 500


@dataclass(frozen=True)
class Layout:
    file: str
    columns: tuple[str, ...]
    sheet: str | None = None
    header: int = 1
    may_be_empty: bool = False


PLAN = Layout(
    "mediaplan.xlsx",
    (
        "Kampagne",
        "Marke",
        "Mediengattung",
        "Werbeträger",
        "KW",
        "Schaltungen",
        "Brutto",
        "Rabatt",
        "Netto",
    ),
    "Mediaplan",
    4,
)
ORDERS = Layout(
    "auftraege.csv",
    ("Auftragsnr", "Datum", "Marke", "Mediengattung", "KW", "Netto", "Status"),
)
TRACKING = Layout(
    "werbetracking.csv",
    ("TrackingID", "Datum", "Mediengattung", "Werbeträger", "Sujettext", "Bruttowerbewert"),
)
AGENCY = Layout(
    "agentur_report.xlsx",
    ("Marke", "KW", "Mediengattung", "Schaltungen", "Netto", "Provision", "Werbeabgabe"),
    "Report",
)
CREATIVES = Layout(
    "online_sujets.csv",
    ("SujetID", "Datum", "Plattform", "Anzeigentext", "Landingpage"),
    may_be_empty=True,
)
LAYOUTS = (PLAN, ORDERS, TRACKING, AGENCY, CREATIVES)


class RowProblem(Exception):
    """A single row cannot be placed; the run goes on without it."""

    def __init__(self, source: SourceRef, reason: str):
        super().__init__(reason)
        self.source, self.reason = source, reason


@dataclass(frozen=True)
class Row:
    source: SourceRef
    values: dict[str, Any] = field(hash=False)
    identified: bool = True

    def text(self, column: str) -> str:
        return clean(self.values[column])

    def problem(self, reason: str) -> RowProblem:
        return RowProblem(self.source, reason)

    def week(self) -> int:
        number = parse_amount(re.sub(r"^KW\s*", "", self.text("KW"), flags=re.IGNORECASE))
        if number is None or number != int(number):
            raise self.problem(f"„{self.text('KW')}“ ist keine Kalenderwoche.")
        return int(number)

    def day(self) -> dt.date:
        value = self.values["Datum"]
        if isinstance(value, dt.datetime):
            return value.date()
        for pattern in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
            try:
                return dt.datetime.strptime(self.text("Datum"), pattern).date()
            except ValueError:
                continue
        raise self.problem(f"„{self.text('Datum')}“ ist kein Datum.")


@dataclass(frozen=True)
class Inputs:
    period: str
    plan: list[Row]
    orders: list[Row]
    tracking: list[Row]
    agency: list[Row]
    creatives: list[Row]

    @property
    def rows_read(self) -> dict[str, int]:
        parts = (self.plan, self.orders, self.tracking, self.agency, self.creatives)
        return {layout.file: len(rows) for layout, rows in zip(LAYOUTS, parts, strict=True)}


Lines = list[tuple[int, list]]


def _decoded(layout: Layout, content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise InputError(f"{layout.file}: Die Zeichen der Datei sind nicht lesbar.")


def _csv_lines(layout: Layout, content: bytes) -> Lines:
    if content.count(b";") > MAX_ROWS * MAX_COLUMNS:
        raise InputError(f"{layout.file}: Die Datei enthält zu viele Felder.")
    reader = csv.reader(io.StringIO(_decoded(layout, content), newline=""), delimiter=";")
    lines, start = [], 1
    try:
        for values in reader:
            if len(lines) == MAX_ROWS:
                raise InputError(f"{layout.file}: Die Datei hat mehr als {MAX_ROWS} Zeilen.")
            lines.append((start, values))
            start = reader.line_num + 1
    except csv.Error:
        raise InputError(f"{layout.file}, Zeile {start}: Die Zeile ist nicht lesbar.") from None
    return lines


def _sheet_lines(layout: Layout, content: bytes) -> Lines:
    plain = plain_workbook(layout.file, content)
    try:
        book = openpyxl.load_workbook(plain, read_only=True, data_only=True, keep_links=False)
        cells = _cells(book, layout) if layout.sheet in book.sheetnames else None
    except InputError:
        raise
    except Exception:
        raise InputError(f"{layout.file}: Die Datei ist keine lesbare Excel-Datei.") from None
    if cells is None:
        raise InputError(f"{layout.file}: Das Blatt „{layout.sheet}“ fehlt.")
    width = max((column for row in cells.values() for column in row), default=0)
    return [
        (number, [cells[number].get(column) for column in range(1, width + 1)])
        for number in sorted(cells)
    ]


def _cells(book: openpyxl.Workbook, layout: Layout) -> dict[int, dict[int, Any]]:
    sheet = book[layout.sheet]
    place = f"{layout.file}, Blatt „{layout.sheet}“"
    with sheet._get_source() as source:
        parser = WorkSheetParser(
            source,
            sheet._shared_strings,
            data_only=True,
            epoch=book.epoch,
            date_formats=book._date_formats,
            timedelta_formats=book._timedelta_formats,
        )
        found: dict[int, dict[int, Any]] = {}
        merged: list[str] = []
        letters = 0
        for _, element in iterparse(source):
            if element.tag == MERGED_TAG:
                merged.append(element.get("ref"))
            if element.tag != ROW_TAG:
                continue
            for cell in parser.parse_row(element)[1]:
                number, column, value = cell["row"], cell["column"], cell["value"]
                check_place(place, number, column)
                length = len(value) if isinstance(value, str) else 0
                if length > MAX_TEXT:
                    raise InputError(
                        f"{place}, Zeile {number}: Eine Zelle hat mehr als {MAX_TEXT} Zeichen."
                    )
                letters += length
                if letters > MAX_BYTES:
                    raise InputError(TOO_BIG)
                found.setdefault(number, {})[column] = value
            element.clear()
    _clear_merged(found, merged)
    return found


def _clear_merged(cells: dict[int, dict[int, Any]], merged: list[str]) -> None:
    area = 0
    for part in merged:
        left, top, right, bottom = range_boundaries(part)
        rows = range(top, min(bottom, MAX_ROWS) + 1)
        columns = range(left, min(right, MAX_COLUMNS) + 1)
        area += len(rows) * len(columns)
        if area > MAX_ROWS * MAX_COLUMNS:
            raise ValueError("merged ranges overlap")
        for number in rows:
            for column in columns:
                if (number, column) != (top, left) and column in cells.get(number, ()):
                    cells[number][column] = None


def _positions(layout: Layout, header: list) -> dict[str, int]:
    names = [clean(value) for value in header]
    place = layout.file + (f", Blatt „{layout.sheet}“" if layout.sheet else "")
    missing = [f"„{name}“" for name in layout.columns if name not in names]
    if missing:
        label, verb = ("Spalte", "fehlt") if len(missing) == 1 else ("Spalten", "fehlen")
        raise InputError(f"{place}: {label} {', '.join(missing)} {verb} in Zeile {layout.header}.")
    double = [name for name in layout.columns if names.count(name) > 1]
    if double:
        raise InputError(f"{place}: Spalte „{double[0]}“ kommt mehrfach vor.")
    return {name: names.index(name) for name in layout.columns}


def _excerpt(values: list) -> str:
    text = " | ".join(clean(value) for value in values if clean(value))
    return text if len(text) <= EXCERPT else text[: EXCERPT - 1] + "…"


def _rows(layout: Layout, lines: Lines) -> list[Row]:
    header = next((values for number, values in lines if number == layout.header), [])
    positions = _positions(layout, header)
    rows = []
    for number, values in lines:
        if number <= layout.header or not any(clean(value) for value in values):
            continue
        if any(clean(value) for value in values[len(header) :]):
            raise InputError(f"{layout.file}, Zeile {number}: Die Zeile hat zu viele Spalten.")
        padded = values + [None] * (len(header) - len(values))
        source = SourceRef(layout.file, layout.sheet, number, _excerpt(values))
        named = {name: padded[position] for name, position in positions.items()}
        long = [name for name in SPOT_TEXTS if len(str(named.get(name) or "")) > MAX_SPOT_TEXT]
        if long:
            raise InputError(
                f"{layout.file}, Zeile {number}: „{long[0]}“ hat mehr als {MAX_SPOT_TEXT} Zeichen."
            )
        rows.append(Row(source, named, bool(clean(padded[0]))))
    if not rows and not layout.may_be_empty:
        raise InputError(f"{layout.file}: Die Datei enthält keine Datenzeilen.")
    return rows


def _period(folder: Path, plan: Lines) -> str:
    titles = " ".join(
        clean(value) for number, values in plan if number < PLAN.header for value in values
    )
    in_title = PERIOD.search(titles)
    in_name = PERIOD.fullmatch(folder.resolve().name)
    if in_title and in_name and in_title[0] != in_name[0]:
        raise InputError(
            f"{PLAN.file}: Der Titel nennt {in_title[0]}, geprüft wird aber {in_name[0]}."
        )
    if not (in_title or in_name):
        raise InputError(f"{PLAN.file}: Im Titel fehlt das Quartal, zum Beispiel 2026-Q4.")
    return (in_name or in_title)[0]


def load(folder: Path) -> Inputs:
    folder = Path(folder)
    missing = [layout.file for layout in LAYOUTS if not (folder / layout.file).is_file()]
    if missing:
        raise InputError(f"Es fehlen Dateien: {', '.join(missing)}.")
    if sum((folder / layout.file).stat().st_size for layout in LAYOUTS) > MAX_BYTES:
        raise InputError(TOO_BIG)
    contents = {layout.file: (folder / layout.file).read_bytes() for layout in LAYOUTS}
    check_size(contents)
    lines = {}
    for layout in LAYOUTS:
        read = _sheet_lines if layout.sheet else _csv_lines
        lines[layout] = read(layout, contents.pop(layout.file))
    parts = [_rows(layout, lines[layout]) for layout in LAYOUTS]
    return Inputs(_period(folder, lines[PLAN]), *parts)
