import re
from dataclasses import dataclass

from ..contracts import Contract
from .cells import CONST, Scope, cell_accesses
from .risks import CONDITION, risks
from .vba import Statement, assignment, closing, mask, names, split_top
from .workbook import Workbook

COLOUR = re.compile(
    r"\.(?:Interior|Font)\.(Color|ColorIndex)\s*(?:=|<>)\s*(RGB\([^)]*\)|[\w&]+)", re.IGNORECASE
)
COLOUR_READ = re.compile(r"\.(?:Interior|Font)\.(Color|ColorIndex)$", re.IGNORECASE)
NUMBER = re.compile(r"(?<![\w.&])(?:\d+(?:\.\d+)?|\.\d+)(?![\w.])")
NO_AMOUNT = re.compile(
    r"(?<!\w)(?:Cells|Range|Rows|Columns|Offset|Resize|Worksheets|Sheets|DateSerial|RGB|DatePart|"
    r"Weekday|Mid|Left|Right|ColorIndex|WeekNum)\(",
    re.IGNORECASE,
)
ROUND = re.compile(r"(?<![\w.])Round\(", re.IGNORECASE)
NO_NUMBERS = re.compile(
    r"^(?:For|Dim|ReDim|Static|On\s+Error|(?:(?:Public|Private|Global)\s+)?Const|With|Option|Resume|"
    r"(?:Public\s+|Private\s+)?(?:Sub|Function))\b",
    re.IGNORECASE,
)
FILE = re.compile(r"\b(?:Workbooks\.Open\w*|QueryTables\.Add)\b|^Open\s", re.IGNORECASE)
INDEX_COLOURS = {
    "1": "schwarz",
    "2": "weiß",
    "3": "rot",
    "4": "grün",
    "5": "blau",
    "6": "gelb",
    "10": "grün",
    "15": "grau",
    "35": "hellgrün",
    "36": "hellgelb",
    "38": "rosa",
    "43": "grün",
    "44": "gelb",
    "45": "orange",
    "46": "orange",
    "-4142": "keine Farbe",
    "xlnone": "keine Farbe",
}
NAMED_COLOURS = {
    "vbred": "rot",
    "vbgreen": "grün",
    "vbyellow": "gelb",
    "vbblue": "blau",
    "vbblack": "schwarz",
    "vbwhite": "weiß",
}


@dataclass(frozen=True)
class Fact(Contract):
    kind: str
    module: str
    procedure: str | None
    line_from: int
    line_to: int
    text: str
    value: str
    detail: str = ""
    dead: bool = False


def _rgb_name(red: int, green: int, blue: int) -> str:
    if max(red, green, blue) - min(red, green, blue) < 32:
        return "schwarz" if red < 64 else "weiß" if red > 224 else "grau"
    if blue == max(red, green, blue) and blue > green:
        return "blau"
    if red > 1.4 * green:
        return "rot"
    return "grün" if green > 1.25 * red else "gelb"


def colour_name(kind: str, value: str) -> str:
    key = value.lower()
    if key in NAMED_COLOURS:
        return NAMED_COLOURS[key]
    if kind.lower() == "colorindex":
        return INDEX_COLOURS.get(key, "")
    parts = re.findall(r"\d+", value)
    if key.startswith("rgb(") and len(parts) == 3:
        return _rgb_name(*map(int, parts))
    if value.isdigit():
        number = int(value)
        return _rgb_name(number & 255, number >> 8 & 255, number >> 16 & 255)
    return ""


def _numbers(text: str) -> list[str]:
    masked = mask(text)
    if NO_NUMBERS.match(text) or COLOUR.search(masked):
        return []
    hidden = [(m.start(), closing(masked, m.end() - 1)) for m in NO_AMOUNT.finditer(masked)]
    for call in ROUND.finditer(masked):
        end = closing(masked, call.end() - 1)
        parts = split_top(text[call.end() : end], ",")
        if len(parts) > 1:
            hidden.append((end - len(parts[-1]) - 1, end))
    return [
        found.group()
        for found in NUMBER.finditer(masked)
        if float(found.group()) not in (0, 1)
        and not any(start <= found.start() <= end for start, end in hidden)
    ]


def _colour_variables(workbook: Workbook) -> dict[tuple[str, str | None], dict[str, str]]:
    variables: dict[tuple[str, str | None], dict[str, str]] = {}
    for statement in workbook.statements:
        used = variables.setdefault((statement.module, statement.procedure), {})
        for colour in COLOUR.finditer(statement.expanded):
            if colour[2].isidentifier() and not colour[2].lower().startswith(("vb", "xl")):
                used[colour[2].lower()] = colour[1]
        written = assignment(statement.expanded)
        read = COLOUR_READ.search(written.value) if written else None
        if read and written.variable:
            used[written.variable] = read[1]
    return variables


def _colours_by_variable(statement: Statement, variables: dict[str, str]) -> list[tuple]:
    if not variables:
        return []
    written = assignment(statement.text)
    way = "setzt" if written else "liest"
    pattern = rf"(?<![\w.])({'|'.join(variables)})\s*(?:=|<>)\s*(\w+)(?!\w|\s*[-+*/(])"
    return [
        ("colour", found[2], f"{way} {name}")
        for found in re.finditer(pattern, mask(statement.text), re.IGNORECASE)
        if (name := colour_name(variables[found[1].lower()], found[2]))
    ]


def _statement_facts(
    statement: Statement, scope: Scope, colour_variables: dict[str, str]
) -> list[tuple[str, str, str]]:
    text = statement.text
    found = []
    constant = CONST.match(text)
    if constant:
        found.append(("constant", constant[1], constant[2].strip()))
    by_variable = _colours_by_variable(statement, colour_variables)
    found += by_variable
    if not by_variable:
        found += [("magic_number", number, "") for number in _numbers(text)]
    if CONDITION.match(text) or re.search(r"(?<!\w)IIf\(", mask(text), re.IGNORECASE):
        found.append(("condition", text, ""))
    written = assignment(statement.expanded)
    for colour in COLOUR.finditer(statement.expanded):
        value = scope.constant(colour[2], statement.module)
        way = "setzt" if written else "liest"
        found.append(("colour", value, f"{way} {colour_name(colour[1], value)}".strip()))
    if FILE.search(mask(text)):
        found.append(("file", text, ""))
    return found


def analyse(workbook: Workbook) -> list[Fact]:
    scope = Scope(workbook)
    colours = _colour_variables(workbook)

    def fact(statement: Statement, kind: str, value: str, detail: str = "") -> Fact:
        return Fact(
            kind,
            statement.module,
            statement.procedure,
            statement.line_from,
            statement.line_to,
            statement.source,
            value,
            detail,
            workbook.is_dead(statement.module, statement.line_from),
        )

    facts = [
        fact(statement, *found)
        for statement in workbook.statements
        for found in _statement_facts(
            statement, scope, colours[(statement.module, statement.procedure)]
        )
    ]
    facts += [
        fact(a.statement, "sheet_write" if a.writes else "sheet_read", a.sheet, a.column)
        for a in cell_accesses(workbook)
    ]
    hidden = {s.name for s in workbook.sheets if s.visibility != "visible"}
    facts += [
        fact(a.statement, "hidden_sheet", a.sheet, a.column)
        for a in cell_accesses(workbook)
        if a.sheet in hidden
    ]
    facts += [fact(risk.statement, risk.kind, risk.value) for risk in risks(workbook.statements)]
    for procedure in workbook.dead_procedures:
        module = workbook.module(procedure.module)
        first = module.lines[procedure.line_from - 1].strip()
        facts.append(
            Fact(
                "dead_procedure",
                procedure.module,
                procedure.name,
                procedure.line_from,
                procedure.line_to,
                first,
                procedure.name,
                dead=True,
            )
        )
    order = {module.name: index for index, module in enumerate(workbook.modules)}
    return sorted(dict.fromkeys(facts), key=lambda f: (order[f.module], f.line_from, f.kind))


def output_statements(workbook: Workbook) -> list[Statement]:
    writing = {
        a.statement
        for a in cell_accesses(workbook)
        if a.writes and assignment(a.statement.expanded)
    }
    relevant: set[str] = set()
    for statement in workbook.statements:
        if statement in writing or CONDITION.match(statement.text):
            relevant |= names(statement.expanded)
    parameters = {p.name.lower() for p in workbook.procedures}
    chosen = set(writing)
    while True:
        before = len(relevant), len(chosen)
        for statement in workbook.statements:
            found = assignment(statement.expanded)
            called = names(statement.text) & parameters
            if found and not found.is_set and "." not in mask(found.target):
                base = re.match(r"\w+", found.target)
                if base and base.group().lower() in relevant:
                    chosen.add(statement)
                    relevant |= names(statement.expanded)
            elif called and statement.procedure:
                relevant |= names(statement.expanded)
        if before == (len(relevant), len(chosen)):
            return [s for s in workbook.statements if s in chosen]
