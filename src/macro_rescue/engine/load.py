import csv
import datetime as dt
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from ..contracts import SourceRef
from ..errors import InputError
from .amounts import clean, parse_amount
from .weeks import PERIOD

EXCERPT = 160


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
    reader = csv.reader(io.StringIO(_decoded(layout, content), newline=""), delimiter=";")
    lines, start = [], 1
    try:
        for values in reader:
            lines.append((start, values))
            start = reader.line_num + 1
    except csv.Error:
        raise InputError(f"{layout.file}, Zeile {start}: Die Zeile ist nicht lesbar.") from None
    return lines


def _sheet_lines(layout: Layout, content: bytes) -> Lines:
    try:
        book = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, ValueError, OSError):
        raise InputError(f"{layout.file}: Die Datei ist keine lesbare Excel-Datei.") from None
    if layout.sheet not in book.sheetnames:
        raise InputError(f"{layout.file}: Das Blatt „{layout.sheet}“ fehlt.")
    rows = book[layout.sheet].iter_rows(values_only=True)
    return [(number, list(values)) for number, values in enumerate(rows, 1)]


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
    lines = {}
    for layout in LAYOUTS:
        read = _sheet_lines if layout.sheet else _csv_lines
        lines[layout] = read(layout, (folder / layout.file).read_bytes())
    parts = [_rows(layout, lines[layout]) for layout in LAYOUTS]
    return Inputs(_period(folder, lines[PLAN]), *parts)
