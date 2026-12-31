import re

from ..contracts import Rule
from .analysis import analyse
from .catalogue import CatalogueReport
from .cells import sheet_usage
from .workbook import Workbook

KINDS = {
    "rule": "Regeln",
    "mistake": "Fehler im Makro",
    "question": "Offene Fragen",
    "dead": "Toter Code",
}
GAPS = {
    "condition": "Bedingung",
    "constant": "Konstante",
    "magic_number": "Feste Zahl",
    "colour": "Farbe",
    "assignment": "Zuweisung",
}
RISKS = {
    "hidden_sheet": "Nutzt ein ausgeblendetes Blatt",
    "default_week": "Kalenderwoche ohne ISO-Einstellung",
    "errors_ignored": "Fehler werden übergangen",
    "stale_variable": "Variable behält den Wert der vorigen Zeile",
    "hard_coded_name": "Name fest im Code",
    "integer_amount": "Betrag als ganze Zahl",
    "round_half_even": "VBA rundet halbe Werte zur geraden Zahl",
}
VISIBILITY = {"visible": "sichtbar", "hidden": "ausgeblendet", "veryHidden": "stark ausgeblendet"}


def _text(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", " ".join(text.split()))


def _code(text: str) -> str:
    text = " ".join(text.split()).replace("|", "\\|")
    fence = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    space = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{space}{text}{space}{fence}"


def _block(text: str) -> list[str]:
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return [f"{fence}vb", *text.splitlines(), fence]


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    lines = [head, ["---"] * len(head), *rows]
    return [f"| {' | '.join(line)} |" for line in lines]


def _place(module: str, start: int, end: int) -> str:
    lines = f"Zeile {start}" if start == end else f"Zeilen {start}-{end}"
    return f"{_text(module)}, {lines}"


def _rule(rule: Rule) -> list[str]:
    return [
        f"### {rule.id} {_text(rule.title_de)}",
        "",
        _text(rule.what_de),
        "",
        f"Quelle: {_place(rule.module, rule.line_from, rule.line_to)}",
        "",
        *_block(rule.quote),
        "",
    ]


def _structure(workbook: Workbook) -> list[str]:
    usage = sheet_usage(workbook)
    known = {sheet.name: VISIBILITY.get(sheet.visibility, "") for sheet in workbook.sheets}
    names = [*known, *(name for name in usage if name not in known)]
    nothing = {"liest": [], "schreibt": []}
    rows = []
    for name in names:
        used = usage.get(name, nothing)
        columns = [", ".join(map(_code, used[way])) or "-" for way in ("liest", "schreibt")]
        rows.append([_text(name), known.get(name, "nicht in der Mappe"), *columns])
    starts = [
        f"- Knopf „{_text(b.caption)}“ auf {_text(b.sheet)} startet {_code(b.macro)}"
        for b in workbook.buttons
    ]
    return [
        "## Aufbau",
        "",
        *(starts or ["- Kein Knopf gefunden"]),
        "",
        *_table(["Blatt", "Sichtbarkeit", "liest Spalten", "schreibt Spalten"], rows),
        "",
    ]


def _risks(workbook: Workbook) -> list[str]:
    rows = [
        [
            RISKS[fact.kind],
            _place(fact.module, fact.line_from, fact.line_to),
            _code(fact.value),
            _code(fact.text),
        ]
        for fact in analyse(workbook)
        if fact.kind in RISKS and not fact.dead
    ]
    if not rows:
        return []
    head = ["Hinweis", "Quelle", "Wert", "Code"]
    return ["## Hinweise aus der Codeprüfung", "", *_table(head, rows), ""]


def _dead(workbook: Workbook) -> list[str]:
    lines = [
        f"- {_code(p.name)}: {_place(p.module, p.line_from, p.line_to)}"
        for p in workbook.dead_procedures
    ]
    return ["## Nie aufgerufene Prozeduren", "", *lines, ""] if lines else []


def to_markdown(workbook: Workbook, report: CatalogueReport) -> str:
    covered = report.coverage
    lines = [
        "# Regelkatalog",
        "",
        f"Arbeitsmappe: {_code(workbook.file)}",
        "",
        f"- Regeln mit geprüftem Zitat: {len(report.rules)}",
        f"- Verworfene Antworten des Modells: {len(report.rejected)}",
        f"- Zusammengelegte Doppelte: {len(report.merged)}",
        f"- Erklärte Stellen im Code: {covered.explained} von {covered.total}",
        "",
        *_structure(workbook),
    ]
    for kind, title in KINDS.items():
        rules = [rule for rule in report.rules if rule.kind == kind]
        if rules:
            lines += [f"## {title}", "", *(line for rule in rules for line in _rule(rule))]
    lines += _risks(workbook) + _dead(workbook)
    lines += ["## Nicht erklärt", ""]
    if covered.gaps:
        rows = [
            [GAPS[g.kind], _place(g.module, g.line_from, g.line_to), _code(g.text)]
            for g in covered.gaps
        ]
        lines += _table(["Art", "Quelle", "Code"], rows)
    else:
        lines.append("Jede geprüfte Stelle gehört zu einer Regel.")
    if report.rejected:
        rows = [
            [_text(r.title), _place(r.module, r.line_from, r.line_to), _text(r.reason)]
            for r in report.rejected
        ]
        lines += ["", "## Verworfene Antworten", "", *_table(["Titel", "Quelle", "Grund"], rows)]
    return "\n".join(lines).rstrip() + "\n"
