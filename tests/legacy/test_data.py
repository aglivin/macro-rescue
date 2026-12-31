import csv
import datetime as dt
from collections import Counter
from pathlib import Path

import openpyxl
import pytest

from legacy.build.workbook import ROOT
from tools.make_data import QUARTERS, write_quarter

PERIODS = tuple(QUARTERS)
TEXT_FILES = ("auftraege.csv", "werbetracking.csv", "online_sujets.csv", "truth.csv")
BOOKS = {"mediaplan.xlsx": 4, "agentur_report.xlsx": 1}
HEADERS = {
    "mediaplan.xlsx": "Kampagne Marke Mediengattung Werbeträger KW Schaltungen Brutto Rabatt Netto",
    "agentur_report.xlsx": "Marke KW Mediengattung Schaltungen Netto Provision Werbeabgabe",
    "auftraege.csv": "Auftragsnr Datum Marke Mediengattung KW Netto Status",
    "werbetracking.csv": "TrackingID Datum Mediengattung Werbeträger Sujettext Bruttowerbewert",
    "online_sujets.csv": "SujetID Datum Plattform Anzeigentext Landingpage",
    "truth.csv": "Quelle ID Marke Falle",
}
TRAPS = {
    "sonntag",
    "betrag_unlesbar",
    "storniert",
    "Storno",
    "unter_50",
    "fremder_brennhofer",
    "schreibweise",
    "falscher_freund",
    "zwei_marken",
    "agentur_luecke",
    "nicht_beauftragt",
    "nicht_geplant",
    "nur_getrackt",
    "abweichung_4.6",
    "abweichung_5.4",
    "abweichung_9.5",
    "abweichung_10.5",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    encoding = "utf-8-sig" if path.name in ("online_sujets.csv", "truth.csv") else "cp1252"
    with path.open(encoding=encoding, newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def read_book(path: Path) -> list[tuple]:
    sheet = openpyxl.load_workbook(path).worksheets[0]
    return list(sheet.iter_rows(values_only=True))


@pytest.mark.parametrize("period", PERIODS)
def test_generation_is_reproducible(period, tmp_path):
    write_quarter(period, tmp_path)
    for name in TEXT_FILES:
        assert (tmp_path / name).read_bytes() == (ROOT / "data" / period / name).read_bytes()
    for name in BOOKS:
        assert read_book(tmp_path / name) == read_book(ROOT / "data" / period / name)


@pytest.mark.parametrize("period", PERIODS)
def test_files_have_the_expected_columns(period):
    folder = ROOT / "data" / period
    for name, row in BOOKS.items():
        assert " ".join(read_book(folder / name)[row - 1]) == HEADERS[name]
    for name in TEXT_FILES:
        assert " ".join(read_csv(folder / name)[0]) == HEADERS[name]


@pytest.mark.parametrize("period", PERIODS)
def test_every_trap_occurs(period):
    folder = ROOT / "data" / period
    assert {row["Falle"] for row in read_csv(folder / "truth.csv")} >= TRAPS
    assert 900 <= len(read_csv(folder / "werbetracking.csv")) <= 1500


@pytest.mark.parametrize("period", PERIODS)
def test_sundays_are_marked_and_dates_stay_in_the_quarter(period):
    folder = ROOT / "data" / period
    first, last = QUARTERS[period]
    truth = {row["ID"]: row["Falle"] for row in read_csv(folder / "truth.csv")}
    for name, ident in (("werbetracking.csv", "TrackingID"), ("online_sujets.csv", "SujetID")):
        for row in read_csv(folder / name):
            day = dt.datetime.strptime(row["Datum"], "%d.%m.%Y").date()
            assert first <= day <= last
            assert (day.isoweekday() == 7) == (truth[row[ident]] == "sonntag")


def test_quarter_border_and_week_53_are_covered():
    q3 = {row["Datum"] for row in read_csv(ROOT / "data/2026-Q3/werbetracking.csv")}
    q4 = {row["Datum"] for row in read_csv(ROOT / "data/2026-Q4/werbetracking.csv")}
    assert {"30.09.2026"} <= q3
    assert {"01.10.2026", "27.12.2026", "31.12.2026"} <= q4


def test_kestrin_is_active_before_week_36():
    rows = read_book(ROOT / "data/2026-Q3/mediaplan.xlsx")[4:]
    weeks = Counter(row[4] < 36 for row in rows if row[1] == "Kestrin")
    assert weeks[True] and weeks[False]
