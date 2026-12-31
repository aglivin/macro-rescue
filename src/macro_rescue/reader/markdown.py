import re
from collections.abc import Iterable

from .analysis import analyse
from .catalogue import CatalogueReport, Proposal
from .cells import sheet_usage
from .review import ReviewedRule
from .workbook import Workbook

KINDS = {
    "rule": "Vorschlag: Regeln",
    "mistake": "Vorschlag: Fehler im Makro",
    "question": "Vorschlag: offene Fragen",
    "dead": "Vorschlag: toter Code",
}
KIND = {"rule": "Regel", "mistake": "Fehler", "question": "offene Frage", "dead": "toter Code"}
DECISION = {
    "kept": "bleibt",
    "fixed": "korrigiert",
    "open": "offen",
    "replaced": "ersetzt",
    "removed": "entfernt",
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


def _proposal(proposal: Proposal) -> list[str]:
    rule = proposal.rule
    places = "; ".join(_place(p.module, p.line_from, p.line_to) for p in proposal.places)
    lines = [f"### {rule.id} {_text(rule.title_de)}", "", _text(rule.what_de), ""]
    if proposal.reason_de:
        lines += [f"- Warum: {_text(proposal.reason_de)}"]
    if proposal.example_de:
        lines += [f"- Beispiel: {_text(proposal.example_de)}"]
    lines += [f"- Hinweis: {_text(note)}" for note in proposal.notes]
    return [*lines, f"- Quelle: {places}", "", *_block(rule.quote), ""]


def _decided(reviewed: list[ReviewedRule]) -> list[str]:
    rows = [
        [
            r.rule.id,
            _text(r.rule.title_de),
            KIND[r.model_kind] if r.model_kind else "nicht gefunden",
            KIND[r.rule.kind],
            DECISION[r.rule.decision],
            ", ".join(r.proposals) or "-",
            _place(r.rule.module, r.rule.line_from, r.rule.line_to),
        ]
        for r in reviewed
    ]
    head = ["Regel", "Titel", "Vorschlag des Modells", "Mensch", "Entscheidung", "Aus", "Quelle"]
    return ["## Entscheidung des Menschen", "", *_table(head, rows), ""] if rows else []


def _technical(report: CatalogueReport) -> list[str]:
    lines = [
        f"- {_text(p.rule.title_de)}: {_text(p.rule.what_de)} "
        f"({_place(p.rule.module, p.rule.line_from, p.rule.line_to)})"
        for p in report.technical
    ]
    return ["## Technischer Ablauf", "", *lines, ""] if lines else []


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


def to_markdown(
    workbook: Workbook, report: CatalogueReport, reviewed: Iterable[ReviewedRule] = ()
) -> str:
    covered = report.coverage
    lines = [
        "# Regelkatalog",
        "",
        f"Arbeitsmappe: {_code(workbook.file)}",
        "",
        f"- Vorschläge mit geprüftem Zitat und Text: {len(report.rules)}",
        f"- Verworfene Vorschläge des Modells: {len(report.rejected)}",
        f"- Zusammengelegte Vorschläge: {len(report.merged)}",
        f"- Erklärte Stellen im Code: {covered.explained} von {covered.total}",
        "",
        *_structure(workbook),
        *_decided(list(reviewed)),
    ]
    for kind, title in KINDS.items():
        chosen = [p for p in report.proposals if p.rule.kind == kind]
        if chosen:
            lines += [f"## {title}", "", *(line for p in chosen for line in _proposal(p))]
    lines += _technical(report) + _risks(workbook) + _dead(workbook)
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
        lines += ["", "## Verworfene Vorschläge", "", *_table(["Titel", "Quelle", "Grund"], rows)]
    return "\n".join(lines).rstrip() + "\n"
