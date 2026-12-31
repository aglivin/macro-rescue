import pytest

from legacy.build.workbook import WEEKS
from legacy.prove_rules import REMOVALS, prove, read_effect
from legacy.run_golden import BOOK, BOOK_PERIOD, execute, execute_period, read_golden


@pytest.mark.soffice
def test_delivered_workbook_gives_the_golden_result():
    assert execute(BOOK) == read_golden(BOOK_PERIOD)


@pytest.mark.soffice
@pytest.mark.parametrize("period", WEEKS)
def test_macro_gives_the_golden_result(period):
    assert execute_period(period) == read_golden(period)


@pytest.mark.soffice
def test_every_rule_matters_in_the_first_quarter():
    expected = [row for row in read_effect() if row["Periode"] == BOOK_PERIOD]
    assert prove((BOOK_PERIOD,)) == expected


def test_stored_effect_covers_all_rules():
    cells = {}
    for row in read_effect():
        cells[row["Regel"]] = cells.get(row["Regel"], 0) + int(row["Zellen"])
    assert set(cells) == {*REMOVALS, "R15"}
    assert cells.pop("R15") == 0
    assert all(cells.values())
