from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from ..contracts import Contract, Rule
from .analysis import analyse
from .locate import Place
from .workbook import Workbook

TELLING = (
    "constant",
    "magic_number",
    "colour",
    "hidden_sheet",
    "hard_coded_name",
    "default_week",
    "errors_ignored",
    "stale_variable",
    "integer_amount",
    "round_half_even",
    "dead_procedure",
)


@dataclass(frozen=True)
class Truth(Contract):
    id: str
    title: str
    kind: str
    quote: str
    places: tuple[Place, ...]


def load_truth(path: Path) -> list[Truth]:
    entries = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["rules"]
    return [
        Truth(
            entry["id"],
            entry["title"],
            entry["kind"],
            entry["quote"],
            (
                Place(entry["module"], entry["line_from"], entry["line_to"]),
                *(Place(entry["module"], n, n) for n in entry.get("also_lines", [])),
            ),
        )
        for entry in entries
    ]


def with_copies(truth: Truth, workbook: Workbook) -> Truth:
    wanted = truth.quote.split()
    size = len(truth.quote.strip().splitlines())
    places = list(truth.places)
    for module in workbook.modules:
        for start in range(1, len(module.code) - size + 2):
            lines = module.code[start - 1 : start - 1 + size]
            place = Place(module.name, start, start + size - 1)
            if " ".join(lines).split() == wanted and place not in places:
                places.append(place)
    return replace(truth, places=tuple(places))


@dataclass(frozen=True)
class Match(Contract):
    truth: str
    title: str
    status: str
    rule: str | None
    expected_kind: str
    kind: str | None


@dataclass(frozen=True)
class Score(Contract):
    matches: tuple[Match, ...]
    extra: tuple[str, ...]

    def ids(self, status: str) -> tuple[str, ...]:
        return tuple(m.truth for m in self.matches if m.status == status)

    @property
    def found(self) -> tuple[str, ...]:
        return self.ids("found")

    @property
    def missed(self) -> tuple[str, ...]:
        return self.ids("missed")

    @property
    def wrong_kind(self) -> tuple[str, ...]:
        return self.ids("wrong_kind")

    def to_dict(self) -> dict[str, Any]:
        counts = {s: len(self.ids(s)) for s in ("found", "wrong_kind", "missed")}
        return super().to_dict() | {"counts": counts}


def _overlap(rule: Rule, truth: Truth) -> float:
    best = 0.0
    for place in truth.places:
        if place.module.lower() != rule.module.lower():
            continue
        shared = min(rule.line_to, place.line_to) - max(rule.line_from, place.line_from) + 1
        union = max(rule.line_to, place.line_to) - min(rule.line_from, place.line_from) + 1
        best = max(best, shared / union)
    return best


def _assign(rules: list[Rule], truths: list[Truth]) -> dict[int, int]:
    edges: list[list[int]] = [[] for _ in truths]
    owner: dict[int, int] = {}

    def place(truth: int, seen: set[int]) -> bool:
        for rule in edges[truth]:
            if rule in seen:
                continue
            seen.add(rule)
            if rule not in owner or place(owner[rule], seen):
                owner[rule] = truth
                return True
        return False

    for same_kind in (True, False):
        for index, truth in enumerate(truths):
            fitting = [
                (-_overlap(rule, truth), number)
                for number, rule in enumerate(rules)
                if _overlap(rule, truth) > 0 and (rule.kind == truth.kind) == same_kind
            ]
            edges[index] += [number for _, number in sorted(fitting)]
        for index in range(len(truths)):
            if index not in owner.values():
                place(index, set())
    return {truth: rule for rule, truth in owner.items()}


def seen_without_llm(workbook: Workbook, truths: Iterable[Truth]) -> dict[str, tuple[str, ...]]:
    facts = [fact for fact in analyse(workbook) if fact.kind in TELLING]
    return {
        truth.id: tuple(
            dict.fromkeys(
                fact.kind
                for fact in facts
                for place in truth.places
                if fact.module == place.module
                and fact.line_from <= place.line_to
                and place.line_from <= fact.line_to
            )
        )
        for truth in truths
    }


def score(rules: Iterable[Rule], truths: Iterable[Truth], workbook: Workbook) -> Score:
    rules, truths = list(rules), [with_copies(truth, workbook) for truth in truths]
    assigned = _assign(rules, truths)
    matches = []
    for index, truth in enumerate(truths):
        rule = rules[assigned[index]] if index in assigned else None
        status = "missed" if rule is None else "found"
        if rule and rule.kind != truth.kind:
            status = "wrong_kind"
        matches.append(
            Match(
                truth.id,
                truth.title,
                status,
                rule.id if rule else None,
                truth.kind,
                rule.kind if rule else None,
            )
        )
    extra = tuple(r.id for number, r in enumerate(rules) if number not in assigned.values())
    return Score(tuple(matches), extra)
