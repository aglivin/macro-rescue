import re
from collections import defaultdict
from dataclasses import dataclass

from openpyxl.utils import get_column_letter

from .vba import Statement, assignment, closing, mask, split_top
from .workbook import Workbook

REFERENCE = re.compile(r"(?<!\w)(Cells|Range|Columns|UsedRange)\b", re.IGNORECASE)
SHEET = re.compile(r"^(?:(.*)\.)?(?:Worksheets|Sheets)\((.*)\)$", re.IGNORECASE)
CONST = re.compile(
    r"^(?:(?:Public|Private|Global)\s+)?Const\s+(\w+)(?:\s+As\s+\w+)?\s*=\s*(.+)$", re.IGNORECASE
)
WRITING = re.compile(
    r"\.(?:Clear\w*|Delete|Insert|Sort|AddComment|PasteSpecial|AutoFill|Merge)\b", re.IGNORECASE
)
OWN_BOOK = ("", "thisworkbook", "activeworkbook", "application")
ACTIVE = "aktives Blatt"


@dataclass(frozen=True)
class CellAccess:
    statement: Statement
    sheet: str
    column: str
    writes: bool


class Scope:
    def __init__(self, workbook: Workbook):
        self.workbook = workbook
        self.constants: dict[tuple[str, str], str] = {}
        for statement in workbook.statements:
            constant = CONST.match(statement.text)
            if constant:
                self.constants[(statement.module, constant[1].lower())] = constant[2].strip()
        self.aliases: dict[tuple[str, str], str] = {}

    def constant(self, name: str, module: str) -> str:
        own = self.constants.get((module, name.lower()))
        others = [value for (_, other), value in self.constants.items() if other == name.lower()]
        return own or (others[0] if others else name)

    def remember(self, statement: Statement) -> None:
        found = assignment(statement.expanded)
        if found and found.is_set and found.variable:
            sheet = self.sheet(found.value, statement)
            self.aliases[(f"{statement.module}.{statement.procedure}", found.variable)] = sheet
            self.aliases[("", found.variable)] = sheet

    def sheet(self, expression: str, statement: Statement) -> str:
        expression = expression.strip()
        if not expression:
            document = next(
                (s for s in self.workbook.sheets if s.code_name == statement.module), None
            )
            return document.name if document else ACTIVE
        named = SHEET.match(expression)
        if named:
            return self._named_sheet(named[1] or "", named[2].strip(), statement)
        key = expression.lower()
        owner = f"{statement.module}.{statement.procedure}"
        for place in (owner, ""):
            if (place, key) in self.aliases:
                return self.aliases[(place, key)]
        by_code_name = {s.code_name.lower(): s.name for s in self.workbook.sheets if s.code_name}
        if key == "activesheet":
            return ACTIVE
        return by_code_name.get(key, expression)

    def _named_sheet(self, book: str, argument: str, statement: Statement) -> str:
        value = self.constant(argument, statement.module)
        if value.startswith('"') and value.endswith('"') and value.count('"') == 2:
            name = value.strip('"')
        elif value.isdigit() and book.lower() in OWN_BOOK:
            index = int(value) - 1
            sheets = self.workbook.sheets
            name = sheets[index].name if 0 <= index < len(sheets) else value
        else:
            name = value
        return name if book.lower() in OWN_BOOK else f"{book}: {name}"


def _receiver(text: str, start: int) -> str:
    masked = mask(text)
    if start == 0 or masked[start - 1] != ".":
        return ""
    position = start - 1
    while position > 0:
        char = masked[position - 1]
        if char == ")":
            depth = 0
            while position > 0:
                position -= 1
                depth += {")": 1, "(": -1}.get(masked[position], 0)
                if depth == 0:
                    break
        elif char.isalnum() or char in "_.":
            position -= 1
        else:
            break
    return text[position : start - 1]


def _column(kind: str, arguments: str, statement: Statement, scope: Scope) -> str:
    parts = split_top(arguments, ",") if arguments else []
    if kind == "range":
        letters = re.findall(r"\$?([A-Z]{1,3})(?=\$?\d|:|\"|\$)", arguments)
        letters = list(dict.fromkeys(letters))
        return "-".join(letters[:: max(len(letters) - 1, 1)]) if letters else arguments
    if kind == "usedrange" or not parts:
        return "alle"
    wanted = parts[1] if kind == "cells" and len(parts) > 1 else parts[0]
    value = scope.constant(wanted, statement.module).strip('"')
    return get_column_letter(int(value)) if value.isdigit() and 0 < int(value) < 16385 else value


def _accesses(statement: Statement, scope: Scope) -> list[CellAccess]:
    text = statement.expanded
    masked = mask(text)
    written = assignment(text)
    is_with = re.match(r"With\s", text, re.IGNORECASE)
    target_end = len(written.target) if written and not written.is_set else 0
    found = []
    for match in REFERENCE.finditer(masked):
        receiver = _receiver(text, match.start())
        if is_with or REFERENCE.search(mask(receiver)):
            continue
        end = match.end()
        arguments = ""
        if masked[end : end + 1] == "(":
            stop = closing(masked, end)
            arguments, end = text[end + 1 : stop], stop + 1
            if match[1].lower() == "range" and REFERENCE.search(mask(arguments)):
                arguments = f"{split_top(arguments, ',')[0]}"
        elif match[1].lower() not in ("usedrange", "cells"):
            continue
        outer = masked[: match.start()].count("(") == masked[: match.start()].count(")")
        starts = match.start() - len(receiver) - bool(receiver) == 0
        changes = starts and not written and WRITING.search(masked[end:])
        writes = bool((outer and match.start() < target_end) or changes)
        found.append(
            CellAccess(
                statement,
                scope.sheet(receiver, statement),
                _column(match[1].lower(), arguments, statement, scope),
                writes,
            )
        )
    return found


def cell_accesses(workbook: Workbook) -> list[CellAccess]:
    scope = Scope(workbook)
    for statement in workbook.statements:
        scope.remember(statement)
    found = []
    for statement in workbook.statements:
        scope.remember(statement)
        found += _accesses(statement, scope)
    return list(dict.fromkeys(found))


def sheet_usage(workbook: Workbook) -> dict[str, dict[str, list[str]]]:
    usage: dict[str, dict[str, list[str]]] = defaultdict(lambda: {"liest": [], "schreibt": []})
    for access in cell_accesses(workbook):
        if workbook.is_dead(access.statement.module, access.statement.line_from):
            continue
        columns = usage[access.sheet]["schreibt" if access.writes else "liest"]
        if access.column not in columns:
            columns.append(access.column)
    return dict(usage)
