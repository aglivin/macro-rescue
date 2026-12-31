"""Build the legacy workbook from the VBA sources and the input files of one quarter."""

import csv
import datetime as dt
import tempfile
from pathlib import Path

import openpyxl
import xlsxwriter

from .vba_project import compile_project

ROOT = Path(__file__).parents[2]
SOURCES = ROOT / "legacy" / "src"
DATA = ROOT / "data"
WEEKS = {"2026-Q3": (27, 40), "2026-Q4": (40, 53)}
BRANDS = ("Tarkona", "Sorvelin", "Quellmar", "Brenhof", "Feldora", "Almedo", "Kestrin", "Brauwin")
GOODS = (
    "Kaffee",
    "Pflege",
    "Mineralwasser",
    "Molkerei",
    "Gemüse",
    "Snacks",
    "Reinigung",
    "Bier",
)
MEDIA = ("TV", "Hörfunk", "Print", "Außenwerbung", "Kino", "Online")
SHEETS = ("Start", "Plan", "Auftrag", "Tracking", "Online", "Agentur", "Abgleich", "Status", "tmp2")
COLOURS = {"gruen": "#00FF00", "gelb": "#FFFF00", "rot": "#FF0000"}
LABELS = {"ok": "erledigt", "pruefen": "prüfen", "fehlt": "fehlt"}


def read_sources() -> dict[str, str]:
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(SOURCES.glob("*.bas"))}


def _value(text: str) -> str | float | dt.date:
    for parse in (dt.date.fromisoformat, lambda t: dt.datetime.strptime(t, "%d.%m.%Y").date()):
        try:
            return parse(text)
        except ValueError:
            continue
    try:
        return float(text.replace(".", "").replace(",", "."))
    except ValueError:
        return text


def _csv(path: Path, encoding: str) -> list[list]:
    with path.open(encoding=encoding, newline="") as handle:
        return [[_value(cell) for cell in row] for row in csv.reader(handle, delimiter=";")]


def _xlsx(path: Path) -> list[list]:
    sheet = openpyxl.load_workbook(path, data_only=True).worksheets[0]
    return [list(row) for row in sheet.iter_rows(values_only=True)]


def read_inputs(folder: Path) -> dict[str, list[list]]:
    return {
        "Plan": _xlsx(folder / "mediaplan.xlsx"),
        "Auftrag": _csv(folder / "auftraege.csv", "cp1252"),
        "Tracking": _csv(folder / "werbetracking.csv", "cp1252"),
        "Online": _csv(folder / "online_sujets.csv", "utf-8-sig"),
        "Agentur": _xlsx(folder / "agentur_report.xlsx"),
    }


def _paste(sheet, rows, header_row, head, day, money) -> None:
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if value is None:
                continue
            if r == header_row:
                sheet.write(r, c, value, head)
            elif isinstance(value, dt.date):
                sheet.write_datetime(r, c, value, day)
            elif isinstance(value, float):
                sheet.write_number(r, c, value, money)
            else:
                sheet.write(r, c, value)
    sheet.freeze_panes(header_row + 1, 0)
    sheet.autofilter(header_row, 0, len(rows) - 1, len(rows[header_row]) - 1)


def _start(sheet, book, period: str) -> None:
    title = book.add_format({"bold": True, "font_size": 18, "font_color": "#7F0000"})
    entry = book.add_format({"bg_color": "#FFFF99", "border": 1, "bold": True})
    note = book.add_format({"italic": True, "font_color": "#FF0000"})
    first, last = WEEKS[period]
    sheet.hide_gridlines(2)
    sheet.set_column("A:A", 3)
    sheet.set_column("B:B", 34)
    sheet.set_column("C:C", 14)
    sheet.write("B2", "Werbecontrolling Eigenmarken", title)
    sheet.write("B4", "Quartal")
    sheet.write("C4", period, entry)
    sheet.write("B5", "KW von")
    sheet.write("C5", first, entry)
    sheet.write("B6", "KW bis")
    sheet.write("C6", last, entry)
    sheet.write("B9", "Lauf")
    sheet.write("B12", "1. Daten in Plan, Auftrag, Tracking, Online, Agentur einfügen (nur Werte!)")
    sheet.write("B13", "2. KW anpassen")
    sheet.write("B14", "3. Knopf drücken und warten, Excel nicht anklicken")
    sheet.write("B16", "ACHTUNG: Blätter nicht umbenennen, sonst geht nichts mehr!!", note)
    sheet.write("B17", "rot = nachfragen, gelb = anschauen, grün = passt", note)
    sheet.insert_button(
        "E4",
        {"macro": "AbgleichStarten", "caption": "Abgleich starten", "width": 170, "height": 48},
    )


def _results(compare, status, book, head, result: list[dict[str, str]]) -> None:
    compare.write(
        "A1", "Abgleich Plan / Auftrag / Agentur / Tracking", book.add_format({"bold": 1})
    )
    compare.write("A2", "Beträge inkl. Werbeabgabe, Online beim Tracking = Anzahl Sujets")
    titles = ("Marke", "Medium", "KW", "Plan", "Auftrag", "Agentur", "Tracking", "Ampel")
    compare.write_row("A4", titles, head)
    compare.freeze_panes(4, 3)
    compare.set_column("A:B", 15)
    compare.set_column("D:G", 12)
    status.write("A1", "Liste erledigt (wird überschrieben)", book.add_format({"bold": 1}))
    status.write_row("A3", ("Marke", "Medium", "KW", "Status"), head)
    status.set_column("A:D", 15)
    fills = {name: book.add_format({"bg_color": code}) for name, code in COLOURS.items()}
    line = 3
    for r, row in enumerate(result, 4):
        key = (row["Marke"], row["Mediengattung"], int(row["KW"]))
        compare.write_row(r, 0, key)
        for c, name in enumerate(("Plan", "Auftrag", "Agentur", "Tracking"), 3):
            if row[name]:
                compare.write_number(r, c, float(row[name]))
        if row["Farbe"]:
            compare.write_blank(r, 7, None, fills[row["Farbe"]])
            status.write_row(line, 0, (*key, LABELS[row["Status"]]))
            line += 1


def build(target: Path, period: str, sources=None, result=(), data: Path = DATA) -> None:
    inputs = read_inputs(data / period)
    book = xlsxwriter.Workbook(str(target))
    book.set_properties({"title": "Werbecontrolling", "created": dt.datetime(2026, 10, 9)})
    head = book.add_format({"bold": True, "bg_color": "#C0C0C0", "border": 1, "text_wrap": True})
    day = book.add_format({"num_format": "dd.mm.yyyy"})
    money = book.add_format({"num_format": "#,##0.00"})
    sheets = {name: book.add_worksheet(name) for name in SHEETS}
    _start(sheets["Start"], book, period)
    for name, rows in inputs.items():
        _paste(sheets[name], rows, 3 if name == "Plan" else 0, head, day, money)
    sheets["Plan"].set_column("A:D", 24)
    sheets["Auftrag"].set_column("A:G", 14)
    sheets["Tracking"].set_column("A:D", 18)
    sheets["Tracking"].set_column("E:E", 52)
    sheets["Tracking"].write_row(0, 7, ("KW", "Marke"), head)
    sheets["Online"].set_column("A:C", 14)
    sheets["Online"].set_column("D:E", 48)
    sheets["Online"].write_row(0, 6, ("KW", "Marke"), head)
    sheets["Agentur"].set_column("A:G", 14)
    _results(sheets["Abgleich"], sheets["Status"], book, head, list(result))
    sheets["tmp2"].write_column(0, 0, BRANDS)
    sheets["tmp2"].write_column(0, 1, GOODS)
    sheets["tmp2"].write_column(0, 3, MEDIA)
    sheets["tmp2"].very_hidden()
    colours = (
        "#7F0000",
        "#4F81BD",
        "#4F81BD",
        "#4F81BD",
        "#4F81BD",
        "#4F81BD",
        "#00B050",
        "#FFC000",
    )
    for name, colour in zip(SHEETS, colours, strict=False):
        sheets[name].set_tab_color(colour)
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder) / "vbaProject.bin"
        project.write_bytes(compile_project(sources or read_sources(), len(SHEETS)))
        book.add_vba_project(str(project))
        book.set_vba_name("ThisWorkbook")
        for number, sheet in enumerate(sheets.values(), 1):
            sheet.set_vba_name(f"Sheet{number}")
        book.close()
