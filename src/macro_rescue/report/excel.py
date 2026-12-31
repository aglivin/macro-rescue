from pathlib import Path

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.pagebreak import Break

from macro_rescue.contracts import CellKey, Finding, Rule, RunResult
from macro_rescue.report import style as s

MEDIA = ("TV", "Hörfunk", "Print", "Außenwerbung", "Kino", "Online")
TYPES = {
    "fehlt_im_report": "Fehlt im Agenturbericht",
    "nicht_beauftragt": "Nicht beauftragt",
    "nicht_geplant": "Nicht geplant",
    "getrackt_nicht_gemeldet": "Getrackt, nicht gemeldet",
    "abweichung": "Abweichung über Toleranz",
    "betrag_unlesbar": "Betrag unlesbar",
}
SEVERITIES = ("hoch", "mittel", "niedrig")
KINDS = {"rule": "Regel", "mistake": "Fehler", "question": "Offene Frage", "dead": "Toter Code"}
DECISIONS = {
    "kept": "Übernommen",
    "fixed": "Korrigiert",
    "replaced": "Ersetzt",
    "open": "Offen",
    "removed": "Entfernt",
}
PROFILES = {
    "corrected": "Prüfung mit korrigierten Regeln",
    "legacy": "Prüfung mit den Regeln des alten Makros",
}
COMMENTS = ("Geklärt", "Rückfrage Agentur", "Korrektur angefordert", "Kein Fehler", "Offen")
ROWS_PER_PAGE = 36
VOLUME_NOTE = (
    "Differenzvolumen: je Zelle die größte Differenz zwischen Erwartet und Ist, "
    "jede Zelle zählt einmal."
)


def write(result: RunResult, rules: list[Rule], path: Path) -> None:
    book = Workbook()
    _overview(book.active, result)
    _findings(book.create_sheet("Auffälligkeiten"), result)
    _brands(book.create_sheet("Marken prüfen"), result)
    _decided(book.create_sheet("Vom Modell entschieden"), result)
    _skipped(book.create_sheet("Nicht zugeordnet"), result)
    _rules(book.create_sheet("Regeln"), rules)
    _questions(book.create_sheet("Offene Fragen"), rules)
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)


def _week_order(period: str):
    return lambda kw: (period.endswith("Q4") and kw < 10, kw)


def _title(sheet, title: str, subtitle: str) -> None:
    s.put(sheet, 1, 1, title, s.TITLE)
    s.put(sheet, 2, 1, subtitle, s.SUBTITLE)
    sheet.row_dimensions[1].height = 30


def _overview(sheet, result: RunResult) -> None:
    sheet.title = "Übersicht"
    weeks = sorted({c.key.kw for c in result.cells}, key=_week_order(result.period))
    rows = f"{sum(result.rows_read.values()):,}".replace(",", ".")
    _title(
        sheet,
        f"Werbecontrolling {result.period}",
        f"{PROFILES.get(result.profile, result.profile)} · {rows} Quellzeilen gelesen",
    )
    s.widths(sheet, [18] + [9.5] * max(len(weeks), 13))
    _tiles(sheet, result)
    _matrix(sheet, result, weeks)
    s.landscape(sheet)


def _volume(findings: tuple[Finding, ...]) -> float:
    largest: dict[CellKey, float] = {}
    for finding in findings:
        difference = abs((finding.expected or 0) - (finding.actual or 0))
        largest[finding.key] = max(difference, largest.get(finding.key, 0))
    return sum(largest.values())


def _tiles(sheet, result: RunResult) -> None:
    tiles = (
        ("Auffälligkeiten", len(result.findings), "0"),
        ("davon Schwere hoch", sum(f.severity == "hoch" for f in result.findings), "0"),
        ("Zellen FEHLT", sum(c.status == "fehlt" for c in result.cells), "0"),
        ("Zellen PRÜFEN", sum(c.status == "pruefen" for c in result.cells), "0"),
        ("Differenzvolumen", _volume(result.findings), s.EURO_ROUND),
        ("Markentexte zu prüfen", sum(m.method == "review" for m in result.matches), "0"),
        ("Nicht zugeordnet", len(result.skipped), "0"),
    )
    for index, (label, value, number_format) in enumerate(tiles):
        first = 1 if index == 0 else index * 2
        last = 1 if index == 0 else first + 1
        for row, text, font in ((4, value, s.KPI_VALUE), (5, label, s.KPI_LABEL)):
            for column in range(first, last + 1):
                s.put(sheet, row, column, None, fill=s.TILE_FILL)
            s.put(
                sheet,
                row,
                first,
                text,
                font,
                fill=s.TILE_FILL,
                alignment=s.CENTER,
                number_format=number_format,
            )
            if last > first:
                sheet.merge_cells(start_row=row, end_row=row, start_column=first, end_column=last)
        for column in range(first, last + 1):
            sheet.cell(4, column).border = s.TILE_TOP
    sheet.row_dimensions[4].height = 34
    sheet.row_dimensions[5].height = 18
    s.put(sheet, 6, 1, VOLUME_NOTE, s.SUBTITLE)


def _matrix(sheet, result: RunResult, weeks: list[int]) -> None:
    s.put(sheet, 7, 1, "Status je Marke und Kalenderwoche", s.SECTION)
    s.put(sheet, 8, 1, "Legende", s.SUBTITLE)
    meanings = (("ok", "passt"), ("pruefen", "Abweichung ansehen"), ("fehlt", "Meldung fehlt"))
    for index, (status, meaning) in enumerate(meanings):
        word, fill, font = s.STATUS[status]
        s.put(sheet, 8, 2 + index * 3, word, font, fill=fill, alignment=s.CENTER)
        s.put(sheet, 8, 3 + index * 3, meaning, s.SUBTITLE)
    used = {c.key.media for c in result.cells if c.status != "leer"}
    order = [m for m in MEDIA if m in used] + sorted(used - set(MEDIA))
    status = {(c.key.media, c.key.brand, c.key.kw): c.status for c in result.cells}
    row, page_start = 10, 1
    for media in order:
        brands = sorted({brand for m, brand, _ in status if m == media})
        if row + len(brands) - page_start >= ROWS_PER_PAGE:
            sheet.row_breaks.append(Break(id=row - 1))
            page_start = row
        s.put(sheet, row, 1, media, s.HEAD, fill=s.HEAD_FILL, alignment=s.LEFT)
        for column, week in enumerate(weeks, 2):
            s.put(sheet, row, column, f"KW {week}", s.HEAD, fill=s.HEAD_FILL, alignment=s.CENTER)
        for brand in brands:
            row += 1
            s.put(sheet, row, 1, brand, s.STRONG, border=s.GRID, alignment=s.LEFT)
            for column, week in enumerate(weeks, 2):
                word, fill, font = s.STATUS[status.get((media, brand, week), "leer")]
                s.put(sheet, row, column, word, font, fill=fill, border=s.BOX, alignment=s.CENTER)
        row += 2
    if not order:
        s.put(sheet, row, 1, "Keine Werte in diesem Quartal.")


def _table(sheet, title: str, subtitle: str, columns: list[tuple], rows: list[list]) -> int:
    _title(sheet, title, subtitle)
    head = 4
    s.widths(sheet, [width for _, width, _ in columns])
    for column, (name, _, _) in enumerate(columns, 1):
        s.put(sheet, head, column, name, s.HEAD, fill=s.HEAD_FILL, alignment=s.WRAP_TEXT)
    for row, values in enumerate(rows, head + 1):
        for column, (value, (_, _, kind)) in enumerate(zip(values, columns, strict=True), 1):
            layout = s.WRAP if isinstance(value, int | float) else s.WRAP_TEXT
            cell = s.put(sheet, row, column, value, border=s.GRID, alignment=layout)
            if kind == "input":
                cell.fill = s.INPUT_FILL
                cell.border = s.BOX
            elif kind == "code":
                cell.font = s.CODE
            elif kind:
                cell.number_format = kind
    last = head + max(len(rows), 1)
    sheet.freeze_panes = sheet.cell(head + 1, 2)
    sheet.auto_filter.ref = f"A{head}:{get_column_letter(len(columns))}{last}"
    s.landscape(sheet, f"{head}:{head}")
    return last


def _dropdown(sheet, column: int, last: int, choices: tuple[str, ...]) -> None:
    validation = DataValidation(type="list", formula1=f'"{",".join(choices)}"', allow_blank=True)
    validation.showErrorMessage = False
    sheet.add_data_validation(validation)
    letter = get_column_letter(column)
    validation.add(f"{letter}5:{letter}{last}")


def _joined(finding: Finding, name: str):
    values = [getattr(source, name) for source in finding.sources]
    if len(values) == 1:
        return values[0]
    return "\n".join("–" if value is None else str(value) for value in values) or None


def _findings(sheet, result: RunResult) -> None:
    columns = [
        ("Schwere", 9, None),
        ("Art", 19, None),
        ("Marke", 11, None),
        ("Mediengattung", 14, None),
        ("KW", 5, "0"),
        ("Erwartet", 13, s.EURO),
        ("Ist", 13, s.EURO),
        ("Abweichung", 11, s.PERCENT),
        ("Beschreibung", 46, None),
        ("Quelldatei", 21, None),
        ("Blatt", 11, None),
        ("Zeile", 6, "0"),
        ("Bearbeitet von", 15, "input"),
        ("Erledigt am", 12, "input"),
        ("Kommentar", 24, "input"),
    ]
    order = _week_order(result.period)

    def rank(finding):
        key = finding.key
        severity = SEVERITIES.index(finding.severity) if finding.severity in SEVERITIES else 3
        return severity, key.brand, key.media, order(key.kw)

    findings = sorted(result.findings, key=rank)
    rows = [
        [
            f.severity.capitalize(),
            TYPES.get(f.type, f.type),
            f.key.brand,
            f.key.media,
            f.key.kw,
            f.expected,
            f.actual,
            None if f.deviation_pct is None else f.deviation_pct / 100,
            f.text_de,
            _joined(f, "file"),
            _joined(f, "sheet"),
            _joined(f, "row"),
            None,
            None,
            None,
        ]
        for f in findings
    ]
    last = _table(
        sheet,
        "Auffälligkeiten",
        "Nach Schwere sortiert. Die hellen Spalten rechts sind für die Bearbeitung.",
        columns,
        rows,
    )
    for row, finding in enumerate(findings, 5):
        if finding.severity in s.SEVERITY:
            _, fill, font = s.SEVERITY[finding.severity]
            cell = sheet.cell(row, 1)
            cell.fill, cell.font = fill, font
        sheet.cell(row, 12).alignment = s.WRAP_LEFT
        sheet.cell(row, 14).number_format = "DD.MM.YYYY"
    _dropdown(sheet, 15, last, COMMENTS)


def _brands(sheet, result: RunResult) -> None:
    columns = [
        ("Text", 55, None),
        ("Vorschlag", 14, None),
        ("Sicherheit", 11, s.SHARE),
        ("Begründung", 40, None),
        ("Quelldatei", 21, None),
        ("Blatt", 11, None),
        ("Zeile", 6, "0"),
        ("Entscheidung Marke", 20, "input"),
        ("Bearbeitet von", 15, "input"),
    ]
    review = [m for m in result.matches if m.method == "review"]
    rows = [
        [
            m.text,
            m.brand or "–",
            m.score if m.brand else None,
            m.reason,
            m.source.file,
            m.source.sheet,
            m.source.row,
            None,
            None,
        ]
        for m in review
    ]
    last = _table(
        sheet,
        "Marken prüfen",
        "Diese Texte konnte das Programm keiner Marke sicher zuordnen.",
        columns,
        rows,
    )
    brands = sorted({c.key.brand for c in result.cells})
    if brands:
        _dropdown(sheet, 8, last, (*brands, "keine Eigenmarke"))


def _decided(sheet, result: RunResult) -> None:
    columns = [
        ("Text", 55, None),
        ("Marke", 14, None),
        ("Zitat", 40, None),
        ("Begründung", 44, None),
        ("Quelldatei", 21, None),
        ("Blatt", 11, None),
        ("Zeile", 6, "0"),
        ("Bearbeitet von", 15, "input"),
        ("Kommentar", 24, "input"),
    ]
    rows = [
        [
            m.text,
            m.brand or "keine",
            m.quote,
            m.reason,
            m.source.file,
            m.source.sheet,
            m.source.row,
            None,
            None,
        ]
        for m in result.matches
        if m.method == "llm"
    ]
    subtitle = "Diese unklaren Texte hat das Modell entschieden. Bitte stichprobenartig prüfen."
    _table(
        sheet,
        "Vom Modell entschieden",
        subtitle if rows else "Das Modell hat keinen Text entschieden.",
        columns,
        rows,
    )


def _skipped(sheet, result: RunResult) -> None:
    columns = [
        ("Grund", 44, None),
        ("Quelldatei", 21, None),
        ("Blatt", 11, None),
        ("Zeile", 7, "0"),
        ("Inhalt der Zeile", 80, None),
        ("Bearbeitet von", 15, "input"),
        ("Erledigt am", 12, "input"),
    ]
    rows = [
        [
            item.reason,
            item.source.file,
            item.source.sheet,
            item.source.row,
            item.source.excerpt,
            None,
            None,
        ]
        for item in result.skipped
    ]
    subtitle = "Diese Zeilen sind nicht mitgezählt, zum Beispiel wegen Woche, Marke oder Medium."
    _table(
        sheet,
        "Nicht zugeordnet",
        subtitle if rows else "Alle Zeilen sind zugeordnet.",
        columns,
        rows,
    )


def _lines(rule: Rule) -> str:
    if rule.line_from == rule.line_to:
        return str(rule.line_from)
    return f"{rule.line_from}–{rule.line_to}"


def _rules(sheet, rules: list[Rule]) -> None:
    columns = [
        ("Regel", 7, None),
        ("Titel", 28, None),
        ("Was passiert", 52, None),
        ("Art", 13, None),
        ("Entscheidung", 13, None),
        ("Modul", 11, None),
        ("Zeilen", 9, None),
        ("Code", 46, "code"),
    ]
    rows = [
        [
            r.id,
            r.title_de,
            r.what_de,
            KINDS.get(r.kind, r.kind),
            DECISIONS.get(r.decision, r.decision),
            r.module,
            _lines(r),
            r.quote,
        ]
        for r in rules
    ]
    _table(sheet, "Regeln", "Was das alte Makro tut, mit Fundstelle im Code.", columns, rows)


def _questions(sheet, rules: list[Rule]) -> None:
    columns = [
        ("Regel", 7, None),
        ("Frage", 30, None),
        ("Hintergrund", 56, None),
        ("Modul", 11, None),
        ("Zeilen", 9, None),
        ("Code", 34, "code"),
        ("Antwort", 40, "input"),
        ("Beantwortet von", 17, "input"),
    ]
    rows = [
        [r.id, r.title_de, r.what_de, r.module, _lines(r), r.quote, None, None]
        for r in rules
        if r.kind == "question"
    ]
    _table(
        sheet,
        "Offene Fragen",
        "Das kann nur der Fachbereich entscheiden.",
        columns,
        rows,
    )
