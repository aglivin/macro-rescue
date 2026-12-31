import re
from dataclasses import dataclass

from .vba import Procedure, Statement, mask

EVENT = re.compile(r"^(?:Workbook|Worksheet|Chart|App)_\w+$", re.IGNORECASE)
AUTO = re.compile(r"^Auto_(?:Open|Close|Exec)$", re.IGNORECASE)
STARTED_BY_NAME = re.compile(r"\bApplication\.(?:Run|OnTime|OnKey)\b|\.OnAction\b", re.IGNORECASE)
DECLARATION = re.compile(r"^(?:Dim|Static|ReDim)\s", re.IGNORECASE)
WORD = re.compile(r"(?:([^\W\d]\w*)\s*\.\s*)?(?<!\w)([^\W\d]\w*)(?!\w|\s*:=)")
OBJECT_KINDS = ("class", "form")


@dataclass(frozen=True)
class Call:
    caller: str
    callee: str
    module: str
    line: int


def macro_name(reference: str) -> str:
    return reference.rsplit("!", 1)[-1].strip("'\" ")


class Graph:
    def __init__(
        self,
        kinds: dict[str, str],
        statements: list[Statement],
        procedures: list[Procedure],
        started: list[str],
        used_in_formulas: frozenset[str],
    ):
        self.kinds = kinds
        self.procedures = procedures
        self.by_name: dict[str, list[Procedure]] = {}
        for procedure in procedures:
            self.by_name.setdefault(procedure.name.lower(), []).append(procedure)
        self.calls = self._calls(statements)
        self.entry_points = self._entry_points(started, used_in_formulas)
        self.live = self._reachable()
        self.dead_modules = self._dead_modules(statements)

    def find(self, reference: str, module: str | None = None) -> list[Procedure]:
        qualifier, _, name = reference.rpartition(".")
        found = self.by_name.get(name.lower(), [])
        if qualifier:
            return [p for p in found if p.module.lower() == qualifier.lower()]
        own = [p for p in found if p.module == module]
        return own or [p for p in found if module is None or not p.private]

    def _targets(self, statement: Statement, hidden: set[str]) -> list[Procedure]:
        text = statement.expanded
        masked = mask(text)
        found = []
        for word in WORD.finditer(masked):
            qualifier, name = word[1], word[2]
            if name.lower() not in self.by_name:
                continue
            chained = masked[: word.start()].rstrip().endswith(".")
            if chained or (qualifier and qualifier.lower() not in map(str.lower, self.kinds)):
                found += [
                    p
                    for p in self.by_name[name.lower()]
                    if self.kinds.get(p.module) in OBJECT_KINDS
                ]
                continue
            own_result = (
                name.lower() == (statement.procedure or "").lower()
                and masked[word.end() : word.end() + 1] != "("
            )
            if own_result or (not qualifier and name.lower() in hidden):
                continue
            found += self.find(f"{qualifier}.{name}" if qualifier else name, statement.module)
        if STARTED_BY_NAME.search(masked):
            for literal in re.findall(r'"([^"]+)"', text):
                found += self.find(macro_name(literal), statement.module)
        return found

    def _hidden(self, statements: list[Statement]) -> dict[str, set[str]]:
        hidden: dict[str, set[str]] = {}
        headers = {(p.module, p.line_from) for p in self.procedures}
        for statement in statements:
            is_header = (statement.module, statement.line_from) in headers
            if statement.procedure and (is_header or DECLARATION.match(statement.text)):
                start = statement.text.find("(") if is_header else 0
                words = (
                    re.findall(r"[^\W\d]\w*", mask(statement.text)[start:]) if start >= 0 else []
                )
                key = f"{statement.module}.{statement.procedure}"
                hidden.setdefault(key, set()).update(word.lower() for word in words)
        return hidden

    def _calls(self, statements: list[Statement]) -> list[Call]:
        hidden = self._hidden(statements)
        headers = {(p.module, p.line_from) for p in self.procedures}
        calls = {}
        for statement in statements:
            if not statement.procedure or (statement.module, statement.line_from) in headers:
                continue
            if DECLARATION.match(statement.text):
                continue
            caller = f"{statement.module}.{statement.procedure}"
            for target in self._targets(statement, hidden.get(caller, set())):
                call = Call(caller, target.key, statement.module, statement.line_from)
                calls[call] = None
        return list(calls)

    def _entry_points(self, started: list[str], used_in_formulas: frozenset[str]) -> list[str]:
        found = [p.key for name in started for p in self.find(macro_name(name))]
        for procedure in self.procedures:
            kind = self.kinds[procedure.module]
            is_event = kind == "document" and EVENT.match(procedure.name)
            is_control = kind in ("document", "form") and "_" in procedure.name
            is_formula = procedure.what == "function" and procedure.name.lower() in used_in_formulas
            if is_event or is_control or is_formula or AUTO.match(procedure.name):
                found.append(procedure.key)
        return list(dict.fromkeys(found))

    def _reachable(self) -> set[str]:
        if not self.entry_points:
            return {p.key for p in self.procedures}
        live, waiting = set(), list(self.entry_points)
        while waiting:
            key = waiting.pop()
            if key not in live:
                live.add(key)
                waiting += [call.callee for call in self.calls if call.caller == key]
        return live

    def _dead_modules(self, statements: list[Statement]) -> set[str]:
        with_code = {p.module for p in self.procedures}
        candidates = with_code - {p.module for p in self.procedures if p.key in self.live}
        used = {
            word.lower()
            for s in statements
            if s.procedure and f"{s.module}.{s.procedure}" in self.live
            for word in re.findall(r"[^\W\d]\w*", mask(s.text))
        }
        public = re.compile(r"^(?:Public|Global)\s+(?:Const\s+)?(\w+)", re.IGNORECASE)
        shared = {
            s.module
            for s in statements
            if not s.procedure and (match := public.match(s.text)) and match[1].lower() in used
        }
        return candidates - shared
