import re
from bisect import bisect_right
from dataclasses import dataclass

from ..contracts import Contract
from .vba import Procedure
from .workbook import Module, Workbook

MIN_QUOTE = 5


@dataclass(frozen=True)
class Place(Contract):
    module: str
    line_from: int
    line_to: int

    def overlaps(self, other: "Place") -> bool:
        return (
            self.module == other.module
            and self.line_from <= other.line_to
            and other.line_from <= self.line_to
        )


def normal(text: str) -> str:
    lines = [re.sub(r"^\s*\d+\|", "", line) for line in text.splitlines()]
    return " ".join(re.sub(r"(?:^|\s)_\s*\n", " ", "\n".join(lines)).split())


def find_quote(module: Module, quote: str, procedure: Procedure | None = None) -> list[Place]:
    wanted = normal(quote)
    if len(wanted) < MIN_QUOTE:
        return []
    words, starts, numbers, length = [], [], [], 0
    for number, line in enumerate(module.code, 1):
        parts = line.split()
        for word in parts[:-1] if parts and parts[-1] == "_" else parts:
            words.append(word)
            starts.append(length)
            numbers.append(number)
            length += len(word) + 1
    text = " ".join(words)
    found, position = [], text.find(wanted)
    while position >= 0:
        first = numbers[bisect_right(starts, position) - 1]
        last = numbers[bisect_right(starts, position + len(wanted) - 1) - 1]
        found.append(Place(module.name, first, last))
        position = text.find(wanted, position + 1)
    if procedure is None:
        return found
    first, last = procedure.line_from, procedure.line_to
    return [p for p in found if first <= p.line_from and p.line_to <= last]


def longest_part(module: Module, quote: str, procedure: Procedure) -> tuple[str, list[Place]]:
    lines = [line for line in quote.splitlines() if line.strip()]
    for size in range(len(lines) - 1, len(lines) // 2, -1):
        for start in range(len(lines) - size + 1):
            part = "\n".join(lines[start : start + size]).strip()
            places = find_quote(module, part, procedure)
            if places:
                return part, places
    return "", []


def nearest(places: list[Place], line_from: int, line_to: int) -> Place:
    def distance(place: Place) -> int:
        if line_from <= place.line_from and place.line_to <= line_to:
            return -1
        return abs(place.line_from - line_from)

    return min(places, key=distance)


def procedures_at(workbook: Workbook, place: Place) -> list[Procedure]:
    return [
        p
        for p in workbook.procedures
        if p.module == place.module
        and p.line_from <= place.line_to
        and place.line_from <= p.line_to
    ]


def numbered(module: Module, line_from: int, line_to: int) -> str:
    return "\n".join(
        f"{number}| {line}"
        for number, line in enumerate(module.code, 1)
        if line_from <= number <= line_to and line.strip()
    )
