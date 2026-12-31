from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from .graph import Graph
from .vba import Procedure, Statement, parse, without_comments


@dataclass(frozen=True)
class Module:
    name: str
    lines: tuple[str, ...]
    kind: str = "standard"

    @cached_property
    def code(self) -> tuple[str, ...]:
        return without_comments(self.lines)


@dataclass(frozen=True)
class Sheet:
    name: str
    visibility: str = "visible"
    code_name: str = ""
    headers: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Button:
    sheet: str
    caption: str
    macro: str


@dataclass(frozen=True)
class Workbook:
    file: str
    modules: tuple[Module, ...]
    sheets: tuple[Sheet, ...] = ()
    buttons: tuple[Button, ...] = ()
    formula_functions: frozenset[str] = field(default=frozenset())

    @cached_property
    def _parsed(self) -> tuple[list[Statement], list[Procedure]]:
        statements, procedures = [], []
        for module in self.modules:
            found = parse(module.name, module.lines)
            statements += found[0]
            procedures += found[1]
        return statements, procedures

    @property
    def statements(self) -> list[Statement]:
        return self._parsed[0]

    @property
    def procedures(self) -> list[Procedure]:
        return self._parsed[1]

    @cached_property
    def graph(self) -> Graph:
        return Graph(
            {module.name: module.kind for module in self.modules},
            self.statements,
            self.procedures,
            [button.macro for button in self.buttons],
            self.formula_functions,
        )

    @property
    def dead_procedures(self) -> list[Procedure]:
        return [p for p in self.procedures if p.key not in self.graph.live]

    def module(self, name: str) -> Module | None:
        return next((m for m in self.modules if m.name.lower() == name.strip().lower()), None)

    def is_dead(self, module: str, line: int) -> bool:
        for procedure in self.procedures:
            if procedure.module == module and procedure.line_from <= line <= procedure.line_to:
                return procedure.key not in self.graph.live
        return module in self.graph.dead_modules

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "modules": [
                {
                    "name": module.name,
                    "lines": list(module.lines),
                    "dead": module.name in self.graph.dead_modules,
                }
                for module in self.modules
            ],
            "sheets": [{"name": s.name, "visibility": s.visibility} for s in self.sheets],
            "buttons": [
                {"sheet": b.sheet, "caption": b.caption, "macro": b.macro} for b in self.buttons
            ],
            "entry_points": self.graph.entry_points,
            "calls": [
                {"from": call.caller, "to": call.callee, "module": call.module, "line": call.line}
                for call in self.graph.calls
            ],
        }
