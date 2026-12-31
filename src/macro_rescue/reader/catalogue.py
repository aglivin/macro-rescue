import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from typing import Any

from ..contracts import Contract, Rule
from .analysis import analyse
from .coverage import Coverage, coverage
from .locate import Place, find_quote, longest_part, nearest, normal, numbered, procedures_at
from .prompts import (
    CHECK,
    CHECK_PROMPT,
    DEAD,
    DEAD_PROMPT,
    JUDGEMENT,
    JUDGEMENT_PROMPT,
    SURVEY,
    SURVEY_PROMPT,
    CheckAnswer,
    DeadAnswer,
    JudgementAnswer,
    SurveyAnswer,
    fill,
    json_lines,
)
from .suspicions import Suspicion, suspicions
from .vba import Procedure
from .workbook import Workbook

MAX_LINES = 30
WORKERS = 4
CHECK_SIZE = 6
NARROW = 8
TEXTS = ("title_de", "title_en", "what_de", "what_en")
DETAILS = ("reason_de", "reason_en", "example_de", "example_en")


@dataclass(frozen=True)
class Proposal(Contract):
    rule: Rule
    places: tuple[Place, ...]
    reason_de: str = ""
    reason_en: str = ""
    example_de: str = ""
    example_en: str = ""
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Rejected(Contract):
    module: str
    line_from: int
    line_to: int
    title: str
    quote: str
    reason: str


@dataclass(frozen=True)
class CatalogueReport(Contract):
    proposals: tuple[Proposal, ...]
    technical: tuple[Proposal, ...]
    rejected: tuple[Rejected, ...]
    merged: tuple[Rejected, ...]
    coverage: Coverage
    answered: int

    @property
    def rules(self) -> tuple[Rule, ...]:
        return tuple(proposal.rule for proposal in self.proposals)

    def to_dict(self) -> dict[str, Any]:
        counts = {"rejected_count": len(self.rejected), "merged_count": len(self.merged)}
        return super().to_dict() | counts


def _sheets(workbook: Workbook) -> str:
    return json_lines(
        [
            {"name": s.name, "visibility": s.visibility, "headers": dict(s.headers)}
            for s in workbook.sheets
        ]
    )


def _around(workbook: Workbook, place: Place, with_callers: bool = False) -> str:
    chosen = procedures_at(workbook, place)
    keys = {p.key for p in chosen}
    calls = workbook.graph.calls
    near = {c.callee for c in calls if c.caller in keys}
    if with_callers:
        near |= {c.caller for c in calls if c.callee in keys}
    chosen += [p for p in workbook.procedures if p.key in near - keys]
    if not procedures_at(workbook, place):
        module = workbook.module(place.module)
        return numbered(module, 1, len(module.lines))
    parts = [
        f"{p.key}\n{numbered(workbook.module(p.module), p.line_from, p.line_to)}" for p in chosen
    ]
    return "\n\n".join(parts)


def survey_prompt(workbook: Workbook, procedure: Procedure) -> str:
    facts = analyse(workbook)
    own = [
        {"kind": f.kind, "line": f.line_from, "value": f.value, "detail": f.detail}
        for f in facts
        if (f.module, f.procedure) == (procedure.module, procedure.name)
        and f.kind in ("sheet_read", "sheet_write", "colour")
    ]
    constants = [
        {"name": f.value, "value": f.detail} for f in facts if f.kind == "constant" and not f.dead
    ]
    module = workbook.module(procedure.module)
    return fill(
        SURVEY_PROMPT,
        procedure=procedure.key,
        sheets=_sheets(workbook),
        constants=json_lines(constants),
        facts=json_lines(own),
        code=numbered(module, procedure.line_from, procedure.line_to),
    )


def judgement_prompt(workbook: Workbook, suspicion: Suspicion) -> str:
    return fill(
        JUDGEMENT_PROMPT,
        quote=suspicion.quote,
        line=suspicion.places[0].line_from,
        suspicion=suspicion.text,
        procedure=suspicion.procedure,
        sheets=_sheets(workbook),
        code=_around(workbook, suspicion.places[0]),
    )


def dead_prompt(workbook: Workbook, procedure: Procedure) -> str:
    place = Place(procedure.module, procedure.line_from, procedure.line_to)
    return fill(
        DEAD_PROMPT,
        procedure=procedure.key,
        sheets=_sheets(workbook),
        code=_around(workbook, place),
    )


def _known(workbook: Workbook, proposals: list[Proposal]) -> str:
    places = [proposal.places[0] for proposal in proposals]
    keys = {p.key for place in places for p in procedures_at(workbook, place)}
    colours = [
        f"- Farbwert {f.value} ist {f.detail.split()[-1]}."
        for f in analyse(workbook)
        if f.kind == "colour" and " " in f.detail and f"{f.module}.{f.procedure}" in keys
    ]
    hints = [s.text for s in suspicions(workbook) if s.places[0] in places]
    return "\n".join(dict.fromkeys([*colours, *hints])) or "keines"


def check_prompt(workbook: Workbook, proposals: list[Proposal]) -> str:
    texts = [
        {"number": number}
        | {name: getattr(proposal.rule, name) for name in TEXTS}
        | {name: getattr(proposal, name) for name in DETAILS}
        for number, proposal in enumerate(proposals, 1)
    ]
    return fill(
        CHECK_PROMPT,
        known=_known(workbook, proposals),
        texts=json_lines(texts),
        sheets=_sheets(workbook),
        code=_around(workbook, proposals[0].places[0], with_callers=True),
    )


def _each(work: Callable, items: list) -> list:
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(work, items))


def _proposal(answer, kind: str, quote: str, places: tuple[Place, ...], notes=()) -> Proposal:
    first = places[0]
    texts = [normal(getattr(answer, name)) for name in TEXTS]
    rule = Rule("", *texts, kind, first.module, first.line_from, first.line_to, quote, "open")
    details = {name: normal(getattr(answer, name, "")) for name in DETAILS}
    return Proposal(rule, places, notes=tuple(notes), **details)


def _reject(proposal: Proposal, reason: str) -> Rejected:
    rule = proposal.rule
    return Rejected(rule.module, rule.line_from, rule.line_to, rule.title_de, rule.quote, reason)


def _located(workbook: Workbook, procedure: Procedure, item) -> Proposal | Rejected:
    def rejected(reason: str) -> Rejected:
        return Rejected(
            procedure.module, item.line_from, item.line_to, item.title_de, item.quote, reason
        )

    if not all(getattr(item, name).strip() for name in TEXTS):
        return rejected("Titel oder Erklärung fehlt")
    module = workbook.module(procedure.module)
    hits = find_quote(module, item.quote, procedure)
    quote, notes = item.quote.strip(), []
    if not hits:
        quote, hits = longest_part(module, item.quote, procedure)
        notes.append("Zitat auf den belegten Teil gekürzt")
    if not hits:
        return rejected("Zitat steht nicht in der Prozedur")
    place = nearest(hits, item.line_from, item.line_to)
    if place.line_to - place.line_from >= MAX_LINES:
        return rejected(f"Zitat ist länger als {MAX_LINES} Zeilen")
    inside = item.line_from <= place.line_from and place.line_to <= item.line_to
    if not inside:
        notes.append("Zeilen korrigiert")
    return _proposal(item, "rule", quote, (place,), notes)


def _mentions(rule: Rule, suspicion: Suspicion) -> bool:
    if rule.line_to - rule.line_from >= NARROW:
        return False
    text = f"{rule.title_de} {rule.what_de}".casefold().replace(",", ".")
    if "round_half_even" in suspicion.kinds:
        return "rund" in text
    for value in suspicion.values:
        spellings = [value.casefold()]
        if re.fullmatch(r"\d*\.\d+", value):
            spellings.append(f"{float(value) * 100:g}")
        if not any(re.search(rf"(?<![\w.]){re.escape(s)}(?!\w)", text) for s in spellings):
            return False
    return True


def _combine(
    surveyed: list[Proposal], judged: list[tuple[Suspicion, str, Proposal]]
) -> tuple[list[Proposal], list[Rejected]]:
    kept, merged = list(surveyed), []
    relevant = [p.places for _, _, p in judged]

    def subjects(proposal: Proposal) -> int:
        return sum(any(proposal.places[0].overlaps(q) for q in places) for places in relevant)

    for suspicion, verdict, proposal in judged:
        near = [p for p in kept if any(p.places[0].overlaps(q) for q in proposal.places)]
        if verdict == "rule":
            same = next(
                (
                    p
                    for p in near
                    if _mentions(p.rule, suspicion) or p.places[0] == proposal.places[0]
                ),
                None,
            )
            if same:
                merged.append(_reject(proposal, f"Schon enthalten in {same.rule.title_de}"))
                continue
        for other in near if verdict != "rule" else ():
            own, target = other.places[0], proposal.places[0]
            inside = target.line_from <= own.line_from and own.line_to <= target.line_to
            if inside or (subjects(other) == 1 and _mentions(other.rule, suspicion)):
                kept.remove(other)
                merged.append(_reject(other, f"Ersetzt durch {proposal.rule.title_de}"))
        kept.append(proposal)
    return kept, merged


def _corrected(proposal: Proposal, texts) -> Proposal:
    rule = replace(proposal.rule, **{n: normal(getattr(texts, n)) for n in TEXTS})
    details = {n: normal(getattr(texts, n)) for n in DETAILS if getattr(proposal, n)}
    notes = (*proposal.notes, "Text nach der Prüfung neu geschrieben")
    return replace(proposal, rule=rule, notes=notes, **details)


def _check_once(workbook: Workbook, client, proposals: list[Proposal]) -> list[tuple]:
    groups: dict[tuple, list[int]] = {}
    for index, proposal in enumerate(proposals):
        keys = tuple(p.key for p in procedures_at(workbook, proposal.places[0]))
        for part in range(len(groups) + 1):
            group = groups.setdefault((keys, part), [])
            if len(group) < CHECK_SIZE:
                group.append(index)
                break
    chosen = [[proposals[i] for i in group] for group in groups.values() if group]
    answers = _each(
        lambda group: client.ask(CHECK, check_prompt(workbook, group), CheckAnswer), chosen
    )
    results: dict[int, tuple] = {}
    for group, answer in zip([g for g in groups.values() if g], answers, strict=True):
        by_number = {text.number: text for text in answer.texts}
        for number, index in enumerate(group, 1):
            results[index] = (proposals[index], by_number.get(number))
    return [results[index] for index in range(len(proposals))]


def _second_verdict(proposal: Proposal, text) -> Proposal | Rejected:
    if text and not text.wrong:
        return proposal
    if text and proposal.example_de and all(w.field == "example" for w in text.wrong):
        notes = (*proposal.notes, "Beispiel gestrichen, nicht durch den Code belegt")
        return replace(proposal, example_de="", example_en="", notes=notes)
    claim = normal(text.wrong[0].claim) if text else "keine Antwort der Prüfung"
    return _reject(proposal, f"Nicht durch den Code belegt: {claim}")


def _checked(workbook: Workbook, client, proposals: list[Proposal]) -> list[Proposal | Rejected]:
    results: list[Proposal | Rejected] = list(proposals)
    again: list[int] = []
    for index, (proposal, text) in enumerate(_check_once(workbook, client, proposals)):
        if text and not text.wrong:
            continue
        again.append(index)
        if text and text.corrected and all(getattr(text.corrected, n).strip() for n in TEXTS):
            results[index] = _corrected(proposal, text.corrected)
    second = _check_once(workbook, client, [results[index] for index in again])
    for index, (proposal, text) in zip(again, second, strict=True):
        results[index] = _second_verdict(proposal, text)
    return results


def _survey(workbook: Workbook, client) -> tuple[list[Proposal], list[Proposal], list[Rejected]]:
    live = [p for p in workbook.procedures if p.key in workbook.graph.live]
    answers = _each(lambda p: client.ask(SURVEY, survey_prompt(workbook, p), SurveyAnswer), live)
    business, technical, rejected = [], [], []
    for procedure, answer in zip(live, answers, strict=True):
        for item in answer.items:
            found = _located(workbook, procedure, item)
            if isinstance(found, Rejected):
                rejected.append(found)
            else:
                (business if item.group == "fachlich" else technical).append(found)
    return business, technical, rejected


def _judge(workbook: Workbook, client) -> list[tuple[Suspicion, str, Proposal]]:
    asked = suspicions(workbook)
    answers = _each(
        lambda s: client.ask(JUDGEMENT, judgement_prompt(workbook, s), JudgementAnswer), asked
    )
    return [
        (s, a.verdict, _proposal(a, a.verdict, s.quote, s.places))
        for s, a in zip(asked, answers, strict=True)
    ]


def _dead(workbook: Workbook, client) -> list[Proposal]:
    procedures = workbook.dead_procedures
    answers = _each(lambda p: client.ask(DEAD, dead_prompt(workbook, p), DeadAnswer), procedures)
    return [
        _proposal(
            answer,
            "dead",
            workbook.module(p.module).code[p.line_from - 1].strip(),
            (Place(p.module, p.line_from, p.line_to),),
        )
        for p, answer in zip(procedures, answers, strict=True)
    ]


def build_catalogue(workbook: Workbook, client) -> CatalogueReport:
    if client is None:
        return CatalogueReport((), (), (), (), coverage(workbook, []), 0)
    business, technical, rejected = _survey(workbook, client)
    judged = _judge(workbook, client)
    dead = _dead(workbook, client)
    answered = len(business) + len(technical) + len(rejected) + len(judged) + len(dead)
    asked = [entry for entry in judged if entry[1] != "technical"]
    texts = [*business, *(proposal for _, _, proposal in asked), *dead]
    checked = _checked(workbook, client, texts)
    rejected += [c for c in checked if isinstance(c, Rejected)]
    first, last = len(business), len(business) + len(asked)
    confirmed = [
        (suspicion, verdict, proposal)
        for (suspicion, verdict, _), proposal in zip(asked, checked[first:last], strict=True)
        if isinstance(proposal, Proposal)
    ]
    combined, merged = _combine([c for c in checked[:first] if isinstance(c, Proposal)], confirmed)
    dead = [c for c in checked[last:] if isinstance(c, Proposal)]
    order = {module.name: index for index, module in enumerate(workbook.modules)}

    def position(proposal: Proposal) -> tuple:
        rule = proposal.rule
        return rule.kind == "dead", order[rule.module], rule.line_from, rule.line_to

    kept = sorted([*combined, *dead], key=position)
    proposals = tuple(
        replace(p, rule=replace(p.rule, id=f"K{number:02}")) for number, p in enumerate(kept, 1)
    )
    steps = tuple(sorted(technical, key=position))
    places = [place for p in (*proposals, *steps) for place in p.places]
    return CatalogueReport(
        proposals, steps, tuple(rejected), tuple(merged), coverage(workbook, places), answered
    )


def catalogue(workbook: Workbook, client) -> list[Rule]:
    report = build_catalogue(workbook, client)
    if report.rejected:
        logging.getLogger(__name__).warning(
            "%d von %d Einträgen des Modells verworfen", len(report.rejected), report.answered
        )
    return list(report.rules)
