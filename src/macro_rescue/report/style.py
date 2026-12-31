from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ACCENT = "1F4E5F"
MUTED = "6B7280"
FONT = "Calibri"
EURO = '#,##0.00 "€";-#,##0.00 "€"'
EURO_ROUND = '#,##0 "€"'
PERCENT = "+0.0%;-0.0%;0.0%"
SHARE = "0%"

TITLE = Font(name=FONT, size=20, bold=True, color=ACCENT)
SUBTITLE = Font(name=FONT, size=10, color=MUTED)
SECTION = Font(name=FONT, size=12, bold=True, color=ACCENT)
BODY = Font(name=FONT, size=10, color="1F2937")
STRONG = Font(name=FONT, size=10, bold=True, color="1F2937")
HEAD = Font(name=FONT, size=10, bold=True, color="FFFFFF")
CODE = Font(name="Consolas", size=9, color="374151")
KPI_VALUE = Font(name=FONT, size=22, bold=True, color=ACCENT)
KPI_LABEL = Font(name=FONT, size=9, color=MUTED)

LINE = Side(style="thin", color="E5E7EB")
GRID = Border(bottom=LINE)
BOX = Border(left=LINE, right=LINE, top=LINE, bottom=LINE)
TILE_TOP = Border(top=Side(style="thick", color=ACCENT))

WRAP = Alignment(vertical="top", wrap_text=True)
WRAP_TEXT = Alignment(horizontal="left", vertical="top", wrap_text=True, indent=1)
WRAP_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)
CENTER = Alignment(horizontal="center", vertical="center")
LEFT = Alignment(horizontal="left", vertical="center")


def fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


HEAD_FILL = fill(ACCENT)
TILE_FILL = fill("F3F6F7")
INPUT_FILL = fill("FBFAF4")

STATUS = {
    "ok": ("OK", fill("DCEFE0"), Font(name=FONT, size=9, color="1E5B32")),
    "pruefen": ("PRÜFEN", fill("FCEBB6"), Font(name=FONT, size=9, bold=True, color="7A4F01")),
    "fehlt": ("FEHLT", fill("F6C9C4"), Font(name=FONT, size=9, bold=True, color="8E1B10")),
    "leer": ("–", fill("FFFFFF"), Font(name=FONT, size=9, color="9CA3AF")),
}
SEVERITY = {"hoch": STATUS["fehlt"], "mittel": STATUS["pruefen"]}


def put(sheet, row, column, value, font=BODY, **styles):
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell = sheet.cell(row, column, value)
    if isinstance(value, str):
        cell.data_type = "s"
    cell.font = font
    for name, style in styles.items():
        setattr(cell, name, style)
    return cell


def widths(sheet, values: list[float]) -> None:
    for index, width in enumerate(values):
        sheet.column_dimensions[get_column_letter(index + 1)].width = width


def landscape(sheet, title_rows: str | None = None) -> None:
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_margins.left = sheet.page_margins.right = 0.4
    sheet.page_margins.top = sheet.page_margins.bottom = 0.5
    sheet.print_options.horizontalCentered = True
    sheet.oddFooter.left.text = "&A"
    sheet.oddFooter.right.text = "Seite &P von &N"
    sheet.sheet_view.showGridLines = False
    if title_rows:
        sheet.print_title_rows = title_rows
