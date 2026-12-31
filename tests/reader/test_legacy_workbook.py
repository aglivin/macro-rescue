import os
from pathlib import Path

import pytest

from macro_rescue.reader import (
    analyse,
    build_catalogue,
    extract,
    load_truth,
    score,
    seen_without_llm,
    to_markdown,
)

from .helpers import FakeClient, item

LEGACY = Path(os.environ.get("LEGACY_DIR", Path(__file__).parents[2] / "legacy"))
WORKBOOK = LEGACY / "Werbecontrolling_v7_final_NEU.xlsm"
TRUTH = LEGACY / "TRUTH.yaml"
pytestmark = pytest.mark.skipif(
    not (WORKBOOK.is_file() and TRUTH.is_file()), reason="legacy workbook is not here"
)


@pytest.fixture(scope="module")
def workbook():
    return extract(WORKBOOK)


@pytest.fixture(scope="module")
def truths():
    return load_truth(TRUTH)


def test_structure(workbook):
    assert [m.name for m in workbook.modules] == ["Modul1", "Modul2", "Modul3"]
    assert workbook.graph.dead_modules == {"Modul3"}
    assert workbook.graph.entry_points == ["Modul1.AbgleichStarten"]
    assert [s.name for s in workbook.sheets if s.visibility == "veryHidden"] == ["tmp2"]
    for module in workbook.modules:
        source = (LEGACY / "src" / f"{module.name}.bas").read_text(encoding="utf-8")
        assert module.lines == tuple(source.splitlines())


def test_traps_are_seen_without_a_model(workbook, truths):
    kinds = seen_without_llm(workbook, truths)
    assert all(kinds.values())
    assert "default_week" in kinds["R01"]
    assert "hidden_sheet" in kinds["R02"]
    assert "stale_variable" in kinds["R11"]
    assert "dead_procedure" in kinds["R15"]
    assert {f.value for f in analyse(workbook) if f.kind == "stale_variable"} == {"betrag"}


def answers(truths):
    found = {}
    for truth in truths:
        place = truth.places[0]
        answer = item(place.line_from, place.line_to, truth.quote, truth.kind, truth.title)
        found.setdefault(place.module, []).append(answer)
    return found


def test_perfect_answers_survive_the_checks(workbook, truths):
    client = FakeClient(**answers(truths))
    report = build_catalogue(workbook, client)
    result = score(report.rules, truths, workbook)
    assert report.rejected == ()
    assert len(result.found) == len(truths) == 15
    assert 0 < report.coverage.explained < report.coverage.total
    assert "## Nicht erklärt" in to_markdown(workbook, report)


def test_the_model_never_sees_the_truth(workbook, truths):
    client = FakeClient()
    build_catalogue(workbook, client)
    prompts = "\n".join(client.prompts)
    assert not [truth.id for truth in truths if truth.title in prompts]
