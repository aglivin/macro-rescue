import pytest
import yaml

from macro_rescue.reader import (
    ReviewError,
    build_catalogue,
    extract,
    final_rules,
    load_review,
    reviewed_rules,
    to_markdown,
)

from .helpers import SMALL, TEXTS, FakeClient, item, verdict

LIMIT = "If betrag >= 50"
WEEK = 'kw = DatePart("ww", ws.Cells(r, 1).Value)'


@pytest.fixture(scope="module")
def small():
    return extract(SMALL)


@pytest.fixture(scope="module")
def report(small):
    verdicts = {13: verdict("question", "Woche")}
    return build_catalogue(small, FakeClient({"Start": [item(12, 12, LIMIT)]}, verdicts))


def entry(number, kind="rule", decision="kept", *proposals, **more):
    taken = [{"id": id_, "quote": quote} for id_, quote in proposals]
    return {"id": number, "kind": kind, "decision": decision, "proposals": taken, **more}


ALL = [
    entry("R02", "rule", "kept", ("K01", LIMIT)),
    entry("R01", "mistake", "fixed", ("K02", WEEK), note="Sonntag", title_de="Woche ab Sonntag"),
    entry("R03", "dead", "removed", ("K03", "Sub StartAlt()")),
]


def review(tmp_path, rules, dismissed=()):
    path = tmp_path / "review.yaml"
    head = {"reviewed_by": "demo", "reviewed_on": "2026-12-31"}
    path.write_text(yaml.safe_dump(head | {"rules": rules, "dismissed": list(dismissed)}))
    return load_review(path)


def test_human_sets_number_kind_and_decision(small, report, tmp_path):
    rules = final_rules(small, report, review(tmp_path, ALL))
    assert [(r.id, r.kind, r.decision) for r in rules] == [
        ("R01", "mistake", "fixed"),
        ("R02", "rule", "kept"),
        ("R03", "dead", "removed"),
    ]
    assert (rules[0].title_de, rules[0].line_from) == ("Woche ab Sonntag", 13)


def test_proposal_of_the_model_stays_visible(small, report, tmp_path):
    reviewed = reviewed_rules(small, report, review(tmp_path, ALL))
    assert (reviewed[0].model_kind, reviewed[0].proposals) == ("question", ("K02",))
    text = to_markdown(small, report, reviewed)
    assert "| R01 | Woche ab Sonntag | offene Frage | Fehler | korrigiert | K02 |" in text


def test_person_can_add_a_missed_rule(small, report, tmp_path):
    place = {"module": "Haupt", "line_from": 27, "quote": "If wert > 1000 Then Farbe = 3"}
    added = entry("R04", **TEXTS, **place)
    reviewed = reviewed_rules(small, report, review(tmp_path, [*ALL, added]))
    assert (reviewed[-1].rule.line_from, reviewed[-1].model_kind) == (27, None)


@pytest.mark.parametrize(
    ("rules", "message"),
    [
        (ALL[1:], "Noch nicht entschieden: K01"),
        ([*ALL, entry("R04", "rule", "kept", ("K09", LIMIT))], "K09: gehört nicht mehr"),
        ([*ALL, entry("R04", "rule", "kept", ("K01", "x = 1"))], "K01: gehört nicht mehr"),
        ([*ALL, ALL[0]], "steht zweimal"),
        ([*ALL, entry("R04", "maybe")], "unbekannt"),
        ([*ALL, entry("R04")], "es fehlt title_de"),
        (
            [*ALL, entry("R04", **TEXTS, module="Haupt", line_from=1, quote="erfunden")],
            "Zitat steht nicht",
        ),
    ],
)
def test_review_must_fit_the_catalogue(small, report, tmp_path, rules, message):
    with pytest.raises(ReviewError, match=message):
        final_rules(small, report, review(tmp_path, rules))


def test_dismissed_proposals_are_decided_too(small, report, tmp_path):
    dismissed = [{"id": "K01", "quote": LIMIT, "reason": "doppelt"}]
    assert len(final_rules(small, report, review(tmp_path, ALL[1:], dismissed))) == 2
