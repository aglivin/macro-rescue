import re
from collections.abc import Iterable
from dataclasses import dataclass

from ..contracts import Contract, Rule
from .analysis import analyse, output_statements
from .vba import names
from .workbook import Workbook


@dataclass(frozen=True)
class Gap(Contract):
    kind: str
    module: str
    line_from: int
    line_to: int
    text: str


@dataclass(frozen=True)
class Coverage(Contract):
    total: int
    explained: int
    gaps: tuple[Gap, ...]


def points(workbook: Workbook) -> list[Gap]:
    facts = [f for f in analyse(workbook) if not f.dead]
    outputs = [
        s for s in output_statements(workbook) if not workbook.is_dead(s.module, s.line_from)
    ]
    used = {
        name
        for s in workbook.statements
        if s.procedure and not workbook.is_dead(s.module, s.line_from)
        for name in names(s.text)
    }
    found: dict[tuple[str, int], Gap] = {}
    for fact in facts:
        if fact.kind == "constant" and fact.value.lower() not in used:
            continue
        if re.match(r"(?:Case\s+Else|Select\s+Case)\b", fact.text, re.IGNORECASE):
            continue
        if fact.kind in ("condition", "constant", "magic_number", "colour"):
            place = (fact.module, fact.line_from)
            if place not in found or fact.kind == "condition":
                found[place] = Gap(fact.kind, fact.module, fact.line_from, fact.line_to, fact.text)
    for statement in outputs:
        found.setdefault(
            (statement.module, statement.line_from),
            Gap(
                "assignment",
                statement.module,
                statement.line_from,
                statement.line_to,
                statement.source,
            ),
        )
    order = {module.name: index for index, module in enumerate(workbook.modules)}
    return sorted(found.values(), key=lambda gap: (order[gap.module], gap.line_from))


def coverage(workbook: Workbook, rules: Iterable[Rule]) -> Coverage:
    cited = [(rule.module, rule.line_from, rule.line_to) for rule in rules]
    every = points(workbook)
    gaps = tuple(
        point
        for point in every
        if not any(
            module == point.module and start <= point.line_to and point.line_from <= end
            for module, start, end in cited
        )
    )
    return Coverage(len(every), len(every) - len(gaps), gaps)
