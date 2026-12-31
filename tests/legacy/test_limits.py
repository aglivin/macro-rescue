import csv
from dataclasses import replace

import pytest

from legacy.run_golden import execute_period
from limits import GOLDEN, KW, PERIOD, REPORTED, write_limits
from macro_rescue.engine import compare_with_golden, run


@pytest.fixture
def folder(tmp_path):
    write_limits(tmp_path / PERIOD)
    return tmp_path / PERIOD


def stored() -> dict[tuple[str, str, int], dict[str, str]]:
    with GOLDEN.open(encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle, delimiter=";")
        return {(row["Marke"], row["Mediengattung"], int(row["KW"])): row for row in rows}


def test_engine_equals_the_macro_exactly_on_the_limits(folder):
    result = run(folder, profile="legacy")
    filled = tuple(cell for cell in result.cells if cell.status != "leer")
    report = compare_with_golden(replace(result, cells=filled), GOLDEN)
    assert (report["different"], report["examples"]) == (0, [])
    assert report["cells"] == len(stored())


@pytest.mark.parametrize("medium", REPORTED)
def test_stored_macro_result_stands_on_the_limits(medium):
    rows = stored()
    limit = 0.05 if medium in ("TV", "Hörfunk") else 0.1
    order, agency = (float(rows["Tarkona", medium, KW][name]) for name in ("Auftrag", "Agentur"))
    assert abs(agency - order) / order == limit
    agency, tracking = (
        float(rows["Sorvelin", medium, KW][name]) for name in ("Agentur", "Tracking")
    )
    assert abs(tracking - agency) / agency == limit
    assert rows["Tarkona", medium, KW]["Status"] == "ok"
    assert rows["Sorvelin", medium, KW]["Status"] == "ok"
    assert rows["Tarkona", medium, KW + 1]["Status"] == "pruefen"
    assert rows["Feldora", medium, KW]["Status"] == "pruefen"


def test_an_amount_of_exactly_fifty_counts():
    rows = stored()
    assert rows["Almedo", "TV", KW]["Auftrag"] == "52.00"
    assert rows["Almedo", "Print", KW]["Tracking"] == "33.00"
    assert ("Almedo", "TV", KW + 1) not in rows
    assert ("Almedo", "Kino", KW) not in rows


@pytest.mark.soffice
def test_macro_gives_the_stored_result_on_the_limits(folder):
    rows = execute_period(PERIOD, data=folder.parent)
    assert [row for row in rows if row["Status"] != "leer"] == list(stored().values())
