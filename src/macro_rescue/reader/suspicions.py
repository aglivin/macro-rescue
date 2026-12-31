import re
from dataclasses import dataclass

from .analysis import Fact, analyse
from .locate import Place
from .vba import mask
from .workbook import Workbook

ASKED = (
    "default_week",
    "errors_ignored",
    "stale_variable",
    "integer_amount",
    "round_half_even",
    "magic_number",
    "hard_coded_name",
)
ALONE = ("default_week", "errors_ignored", "stale_variable", "integer_amount", "round_half_even")
HINTS = {
    "default_week": (
        "Die Kalenderwoche wird ohne vollständige Angaben berechnet. In VBA beginnt die Woche dann "
        "am Sonntag, und Woche 1 enthält den 1. Januar. Nach ISO 8601, in Europa üblich, beginnt "
        "die Woche am Montag."
    ),
    "errors_ignored": (
        "Ab dieser Zeile übergeht VBA jeden Laufzeitfehler. Eine Zuweisung, die scheitert, lässt "
        "den alten Wert der Variable stehen."
    ),
    "stale_variable": (
        "Die Variable {values} wird in der Schleife nur unter einer Bedingung gesetzt und danach "
        "benutzt. Ist die Bedingung nicht erfüllt, behält sie den Wert eines früheren Durchlaufs."
    ),
    "integer_amount": (
        "Die Variable {values} ist eine ganze Zahl (Integer). VBA rundet Nachkommastellen beim "
        "Zuweisen weg, und Werte über 32767 führen zu einem Fehler."
    ),
    "round_half_even": (
        "VBA Round rundet genau halbe Werte zur geraden Zahl, anders als die Excel-Funktion "
        "RUNDEN. Das ist erst dann ein Fehler, wenn der Code erkennbar kaufmännisch runden soll."
    ),
    "magic_number": "Im Code steht die feste Zahl {values} ohne Namen und ohne Begründung.",
    "exact_text": (
        "Der feste Text {values} wird Zeichen für Zeichen verglichen. Andere Schreibweisen, "
        "Abkürzungen, Leerzeichen oder Groß- und Kleinschreibung gelten als anderer Text."
    ),
    "excluded_text": (
        "Nur der feste Text {values} schließt eine Zeile aus. Jede andere Schreibweise oder "
        "Abkürzung für denselben Zustand zählt weiter mit. Überlege, wie Menschen diesen Zustand "
        "sonst noch eintragen."
    ),
    "part_of_text": (
        "Der feste Text {values} wird als Teil eines längeren Textes gesucht. Er wird auch in "
        "längeren, fremden Wörtern gefunden."
    ),
    "special_case": (
        "Nur für {values} gilt an dieser Stelle zusätzlich eine feste Grenze. Für alle anderen "
        "Werte gilt sie nicht."
    ),
    "next_to_list": (
        "Dieselbe Prozedur sucht zuerst in einer Liste auf einem Blatt. Dieser Text steht "
        "zusätzlich fest im Code."
    ),
}


@dataclass(frozen=True)
class Suspicion:
    kinds: tuple[str, ...]
    values: tuple[str, ...]
    procedure: str
    quote: str
    places: tuple[Place, ...]
    text: str


def _key(fact: Fact) -> tuple:
    if fact.kind == "round_half_even":
        return (fact.kind,)
    if fact.kind in ALONE:
        return (fact.kind, " ".join(fact.text.split()))
    return ("statement", " ".join(fact.text.split()))


def _hints(workbook: Workbook, facts: list[Fact]) -> list[str]:
    values: dict[str, list[str]] = {}
    for fact in facts:
        if fact.kind != "hard_coded_name":
            values.setdefault(fact.kind, []).append(fact.value)
    names = [f'"{f.value}"' for f in facts if f.kind == "hard_coded_name"]
    if names:
        text = mask(facts[0].text)
        partial = re.search(r"\b(?:InStr|Like)\b", text, re.IGNORECASE)
        excluded = re.search(r'<>\s*"', text)
        kind = "part_of_text" if partial else "excluded_text" if excluded else "exact_text"
        values[kind] = names
        if "magic_number" in values and " and " in text.lower():
            values["special_case"] = names
        readers = {(f.module, f.procedure) for f in analyse(workbook) if f.kind in ("sheet_read",)}
        if partial and (facts[0].module, facts[0].procedure) in readers:
            values["next_to_list"] = names
    return [HINTS[k].format(values=", ".join(dict.fromkeys(v))) for k, v in values.items()]


def _merge_names(groups: dict[tuple, list[Fact]]) -> dict[tuple, list[Fact]]:
    merged: dict[tuple, list[Fact]] = {}
    for key, facts in groups.items():
        if all(f.kind == "hard_coded_name" for f in facts):
            key = ("names", frozenset(f.value for f in facts))
        merged.setdefault(key, []).extend(facts)
    return merged


def suspicions(workbook: Workbook) -> list[Suspicion]:
    groups: dict[tuple, list[Fact]] = {}
    for fact in analyse(workbook):
        if fact.kind in ASKED and not fact.dead:
            groups.setdefault(_key(fact), []).append(fact)
    found = []
    for facts in _merge_names(groups).values():
        first = facts[0]
        places = dict.fromkeys(Place(f.module, f.line_from, f.line_to) for f in facts)
        same = [f for f in facts if (f.module, f.line_from) == (first.module, first.line_from)]
        found.append(
            Suspicion(
                tuple(dict.fromkeys(f.kind for f in same)),
                tuple(dict.fromkeys(f.value for f in same)),
                f"{first.module}.{first.procedure}" if first.procedure else first.module,
                first.text,
                tuple(places),
                "\n".join(f"- {hint}" for hint in _hints(workbook, same)),
            )
        )
    return found
