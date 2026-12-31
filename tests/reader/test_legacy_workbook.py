import os
import re
from pathlib import Path

import pytest
import yaml

from macro_rescue.reader import (
    analyse,
    build_catalogue,
    extract,
    load_truth,
    prompts,
    seen_without_llm,
    suspicions,
)

from .helpers import FakeClient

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


def test_the_model_never_sees_the_truth(workbook):
    effects = [rule["effect"] for rule in yaml.safe_load(TRUTH.read_text("utf-8"))["rules"]]
    client = FakeClient()
    build_catalogue(workbook, client)
    prompts = "\n".join(prompt for _, prompt in client.asked)
    assert not [effect for effect in effects if effect[:40] in prompts]


def test_prompt_templates_know_nothing_about_the_workbook(workbook):
    templates = " ".join(
        [v for v in vars(prompts).values() if isinstance(v, str)] + list(suspicions.HINTS.values())
    ).lower()
    literals = {f.value for f in analyse(workbook) if f.kind == "hard_coded_name"}
    names = {s.name for s in workbook.sheets} | {
        text for s in workbook.sheets for _, text in s.headers
    }
    known = {word.lower() for word in literals | names if len(word) > 3 and word != "Status"}
    assert not [word for word in known if re.search(rf"\b{re.escape(word)}\b", templates)]
