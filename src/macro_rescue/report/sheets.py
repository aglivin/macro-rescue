import datetime as dt
import re
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

ROWS_SHOWN = 120
BUTTON = re.compile(r"<x:Anchor>(.*?)</x:Anchor>.*?<x:FmlaMacro>(?:.*?!)?(.*?)</x:FmlaMacro>", re.S)


def _german(value: float, digits: int) -> str:
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def _shown(value: object, number_format: str) -> str:
    if isinstance(value, dt.datetime):
        return f"{value:%d.%m.%Y}"
    if isinstance(value, int | float):
        if number_format == "#,##0.00":
            return _german(value, 2)
        return f"{value:.10g}".replace(".", ",")
    return "" if value is None else str(value)


def _colour(colour) -> str | None:
    known = colour is not None and colour.type == "rgb" and colour.rgb[-6:] != "000000"
    return f"#{colour.rgb[-6:]}" if known else None


def _cell(cell) -> dict:
    entry = {
        "text": _shown(cell.value, cell.number_format),
        "number": isinstance(cell.value, int | float),
        "bold": bool(cell.font.b),
        "size": cell.font.sz if cell.font.sz and cell.font.sz > 12 else None,
        "colour": _colour(cell.font.color),
        "fill": _colour(cell.fill.fgColor) if cell.fill.fill_type == "solid" else None,
    }
    return {name: value for name, value in entry.items() if value}


def _widths(sheet) -> list[float]:
    widths = [sheet.sheet_format.defaultColWidth or 10.0] * sheet.max_column
    for dimension in sheet.column_dimensions.values():
        for column in range(dimension.min, min(dimension.max, sheet.max_column) + 1):
            widths[column - 1] = round(dimension.width, 1)
    return widths


def button_cells(xlsm: Path) -> dict[str, dict[str, int]]:
    """Find the first cell under every button, by macro name."""
    with ZipFile(xlsm) as archive:
        drawings = [n for n in archive.namelist() if n.endswith(".vml")]
        markup = "".join(archive.read(name).decode("utf-8", "replace") for name in drawings)
    places = {macro: anchor.split(",") for anchor, macro in BUTTON.findall(markup)}
    return {
        macro: {"row": int(anchor[2]) + 1, "column": int(anchor[0]) + 1}
        for macro, anchor in places.items()
    }


def workbook_view(xlsm: Path) -> dict[str, dict]:
    """Read the first rows of every sheet with the texts, colours and widths of the file."""
    book = load_workbook(xlsm, data_only=True)
    return {
        sheet.title: {
            "tab": _colour(sheet.sheet_properties.tabColor),
            "grid": sheet.sheet_view.showGridLines is not False,
            "row_count": sheet.max_row,
            "widths": _widths(sheet),
            "rows": [[_cell(cell) for cell in row] for row in sheet.iter_rows(max_row=ROWS_SHOWN)],
        }
        for sheet in book
    }
