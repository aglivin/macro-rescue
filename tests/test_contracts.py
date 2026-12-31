import json
from dataclasses import FrozenInstanceError

import pytest
from typer.testing import CliRunner

from macro_rescue.cli import app
from macro_rescue.contracts import (
    BrandMatch,
    Cell,
    CellKey,
    Finding,
    Rule,
    RunResult,
    SourceRef,
)

SOURCE = SourceRef(file="auftraege.csv", sheet=None, row=2, excerpt="A1;TV")
KEY = CellKey(period="2026-Q4", brand="Tarkona", media="TV", kw=41)


def make_result() -> RunResult:
    cell = Cell(KEY, 100.0, 100.0, None, 90.0, "pruefen", ("R04",))
    finding = Finding(
        "F1", "abweichung", "mittel", KEY, 100.0, 90.0, -10.0, "Abweichung", "Deviation", (SOURCE,)
    )
    match = BrandMatch(SOURCE, "tarkona", "Tarkona", "dictionary", 1.0, "exact")
    return RunResult(
        "2026-Q4", "corrected", (cell,), (finding,), (match,), {"auftraege.csv": 1}, 0.1
    )


def test_to_dict_is_nested_and_json_ready():
    data = make_result().to_dict()
    assert json.loads(json.dumps(data)) == data
    assert data["cells"][0]["key"]["brand"] == "Tarkona"
    assert data["cells"][0]["rules"] == ["R04"]
    assert data["findings"][0]["sources"][0]["row"] == 2
    assert data["matches"][0]["source"]["sheet"] is None


def test_rule_to_dict():
    rule = Rule("R01", "t", "t", "w", "w", "mistake", "Modul1", 1, 2, "q", "fixed")
    assert rule.to_dict()["line_to"] == 2


def test_contracts_are_frozen():
    with pytest.raises(FrozenInstanceError):
        KEY.kw = 1


def test_cli_version():
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "0.1.0"
