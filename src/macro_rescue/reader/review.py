from dataclasses import dataclass
from pathlib import Path

import yaml

from ..contracts import Contract, Rule
from .catalogue import TEXTS, CatalogueReport, Proposal
from .locate import find_quote, nearest, normal
from .workbook import Workbook

KINDS = ("rule", "mistake", "question", "dead")
DECISIONS = ("kept", "fixed", "replaced", "open", "removed")


class ReviewError(ValueError):
    """The review does not fit the catalogue."""


@dataclass(frozen=True)
class ReviewedRule(Contract):
    rule: Rule
    proposals: tuple[str, ...]
    model_kind: str | None
    note: str
    model_title_de: str | None = None
    model_title_en: str | None = None


@dataclass(frozen=True)
class Review(Contract):
    reviewed_by: str
    reviewed_on: str
    rules: tuple[dict, ...]
    dismissed: tuple[dict, ...]


def load_review(path: Path) -> Review:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return Review(
        data["reviewed_by"],
        str(data["reviewed_on"]),
        tuple(data["rules"]),
        tuple(data.get("dismissed", ())),
    )


def _taken(entry: dict, known: dict[str, Proposal]) -> list[Proposal]:
    found = []
    for item in entry.get("proposals", ()):
        proposal = known.get(item["id"])
        if proposal is None or normal(item["quote"]) != normal(proposal.rule.quote):
            raise ReviewError(
                f"{item['id']}: gehört nicht mehr zu diesem Katalog, bitte neu prüfen"
            )
        found.append(proposal)
    return found


def _by_hand(workbook: Workbook, entry: dict) -> Rule:
    missing = [name for name in (*TEXTS, "module", "line_from", "quote") if not entry.get(name)]
    if missing:
        raise ReviewError(f"{entry['id']}: es fehlt {', '.join(missing)}")
    module = workbook.module(entry["module"])
    places = find_quote(module, entry["quote"]) if module else []
    if not places:
        raise ReviewError(f"{entry['id']}: Zitat steht nicht im Modul {entry['module']}")
    place = nearest(places, entry["line_from"], entry.get("line_to", entry["line_from"]))
    texts = (entry[name] for name in TEXTS)
    lines = place.line_from, place.line_to
    return Rule(entry["id"], *texts, entry["kind"], module.name, *lines, entry["quote"], "open")


def _reviewed(workbook: Workbook, entry: dict, known: dict[str, Proposal]) -> ReviewedRule:
    if entry["kind"] not in KINDS or entry["decision"] not in DECISIONS:
        raise ReviewError(f"{entry['id']}: Art oder Entscheidung ist unbekannt")
    taken = _taken(entry, known)
    base = taken[0].rule if taken else _by_hand(workbook, entry)
    values = base.to_dict() | {name: entry[name] for name in TEXTS if entry.get(name)}
    values |= {"id": entry["id"], "kind": entry["kind"], "decision": entry["decision"]}
    return ReviewedRule(
        Rule(**values),
        tuple(p.rule.id for p in taken),
        base.kind if taken else None,
        entry.get("note", ""),
        base.title_de if taken else None,
        base.title_en if taken else None,
    )


def reviewed_rules(
    workbook: Workbook, report: CatalogueReport, review: Review
) -> list[ReviewedRule]:
    known = {proposal.rule.id: proposal for proposal in report.proposals}
    result = [_reviewed(workbook, entry, known) for entry in review.rules]
    ids = [reviewed.rule.id for reviewed in result]
    if len(ids) != len(set(ids)):
        raise ReviewError("Eine Regelnummer steht zweimal in der Prüfung")
    dismissed = _taken({"proposals": review.dismissed}, known)
    decided = {p.rule.id for p in dismissed} | {i for r in result for i in r.proposals}
    waiting = [id_ for id_ in known if id_ not in decided]
    if waiting:
        raise ReviewError(f"Noch nicht entschieden: {', '.join(waiting)}")
    return sorted(result, key=lambda reviewed: reviewed.rule.id)


def final_rules(workbook: Workbook, report: CatalogueReport, review: Review) -> list[Rule]:
    return [reviewed.rule for reviewed in reviewed_rules(workbook, report, review)]
