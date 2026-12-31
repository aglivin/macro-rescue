import datetime as dt

import pytest

from macro_rescue.engine import run
from macro_rescue.engine.weeks import iso_week, macro_week, quarter
from macro_rescue.errors import InputError


@pytest.mark.parametrize(
    ("day", "macro", "iso"),
    [
        (dt.date(2026, 1, 1), 1, 1),
        (dt.date(2026, 1, 3), 1, 1),
        (dt.date(2026, 1, 4), 2, 1),
        (dt.date(2026, 9, 30), 40, 40),
        (dt.date(2026, 10, 4), 41, 40),
        (dt.date(2026, 12, 27), 53, 52),
        (dt.date(2026, 12, 28), 53, 53),
    ],
)
def test_macro_week_starts_on_sunday(day, macro, iso):
    assert (macro_week(day), iso_week(day)) == (macro, iso)


def test_weeks_of_a_quarter():
    assert quarter("2026-Q3").weeks == tuple(range(27, 41))
    assert quarter("2026-Q4").weeks == tuple(range(40, 54))
    assert quarter("2027-Q1").weeks == (53, *range(1, 14))
    assert quarter("2024-Q4").weeks == (*range(40, 53), 1)


@pytest.mark.parametrize(
    ("day", "legacy", "corrected"), [("27.12.2026", 53, 52), ("28.12.2026", 53, 53)]
)
def test_spot_lands_in_the_right_week(q4, pick, day, legacy, corrected):
    row = q4.append("werbetracking.csv", f"T-X;{day};Kino;Kinocenter Ost;Sorvelin Shampoo;9000,00")
    old = run(q4.folder, profile="legacy")
    new = run(q4.folder)
    assert pick(old, "Sorvelin", "Kino", legacy).tracking >= 5859
    assert pick(new, "Sorvelin", "Kino", corrected).tracking >= 5859
    cited = {
        finding.key.kw
        for finding in new.findings
        for source in finding.sources
        if (source.file, source.row) == ("werbetracking.csv", row)
    }
    assert cited <= {corrected}


def test_last_sunday_of_a_border_week_is_not_lost(q3, pick):
    line = "T-X;04.10.2026;Kino;Kinocenter Ost;Sorvelin Shampoo;9000,00"
    before = pick(run(q3.folder), "Sorvelin", "Kino", 40).tracking or 0
    q3.append("werbetracking.csv", line)
    assert pick(run(q3.folder), "Sorvelin", "Kino", 40).tracking > before + 5000


@pytest.mark.parametrize("day", ["05.10.2025", "04.01.2027"])
def test_spot_outside_the_quarter_is_reported_and_not_lost(q4, day):
    row = q4.append("werbetracking.csv", f"T-X;{day};Kino;Kinocenter Ost;Sorvelin Shampoo;9000,00")
    with pytest.raises(InputError) as error:
        run(q4.folder)
    assert str(error.value) == (
        f"werbetracking.csv, Zeile {row}, Spalte „Datum“: {day} liegt nicht in 2026-Q4."
    )
