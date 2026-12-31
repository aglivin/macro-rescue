import re
from pathlib import Path

import openpyxl
import pytest

from macro_rescue import InputError
from macro_rescue.engine import compare_with_golden, run

GOLDEN = Path(__file__).parents[2] / "legacy" / "golden" / "2026-Q4.csv"
COLUMNS = {
    "mediaplan.xlsx": "Brutto",
    "agentur_report.xlsx": "Werbeabgabe",
    "auftraege.csv": "Netto",
    "werbetracking.csv": "Sujettext",
    "online_sujets.csv": "Anzeigentext",
}


def message(folder) -> str:
    with pytest.raises(InputError) as error:
        run(folder)
    text = str(error.value)
    assert not re.search(r"[\\/\n]", text)
    return text


def rename_column(case, name: str, column: str) -> None:
    path = case.folder / name
    if name.endswith(".csv"):
        encoded = path.read_bytes()
        path.write_bytes(encoded.replace(column.encode(), b"Neu", 1))
        return
    book = openpyxl.load_workbook(path)
    for row in book.worksheets[0].iter_rows(max_row=4):
        for cell in row:
            if cell.value == column:
                cell.value = "Neu"
    book.save(path)


@pytest.mark.parametrize("name", COLUMNS)
def test_missing_file_is_named(q4, name):
    (q4.folder / name).unlink()
    assert message(q4.folder) == f"Es fehlen Dateien: {name}."


@pytest.mark.parametrize(("name", "column"), COLUMNS.items())
def test_renamed_column_is_named(q4, name, column):
    rename_column(q4, name, column)
    text = message(q4.folder)
    assert name in text
    assert f"„{column}“ fehlt" in text


@pytest.mark.parametrize("name", ["mediaplan.xlsx", "agentur_report.xlsx"])
def test_broken_workbook_is_named(q4, name):
    (q4.folder / name).write_bytes(b"no workbook")
    assert message(q4.folder) == f"{name}: Die Datei ist keine lesbare Excel-Datei."


def test_missing_sheet_is_named(q4):
    path = q4.folder / "agentur_report.xlsx"
    book = openpyxl.load_workbook(path)
    book["Report"].title = "Tabelle1"
    book.save(path)
    assert message(q4.folder) == "agentur_report.xlsx: Das Blatt „Report“ fehlt."


def test_file_without_rows_is_named(q4):
    q4.write_csv("werbetracking.csv", q4.csv_lines("werbetracking.csv")[:1])
    assert message(q4.folder) == "werbetracking.csv: Die Datei enthält keine Datenzeilen."


def test_wrong_quarter_is_named(q4):
    text = message(q4.folder.rename(q4.folder.parent / "2026-Q3"))
    assert "2026-Q4" in text and "2026-Q3" in text


def test_quarter_comes_from_the_title_when_the_folder_has_another_name(q4):
    folder = q4.folder.rename(q4.folder.parent / "inbox")
    assert run(folder).period == "2026-Q4"


@pytest.mark.parametrize(
    ("column", "value", "reason"),
    [
        (2, "Tarkone", "Marke „Tarkone“ ist nicht bekannt."),
        (3, "Radio", "Mediengattung „Radio“ ist nicht bekannt."),
        (4, "12", "KW 12 liegt nicht in 2026-Q4."),
        (4, "bald", "„bald“ ist keine Kalenderwoche."),
    ],
)
def test_order_that_fits_no_cell_is_kept_aside(q4, column, value, reason):
    q4.change_field("auftraege.csv", 5, column, value)
    [skipped] = run(q4.folder).skipped
    assert (skipped.source.file, skipped.source.row, skipped.reason) == ("auftraege.csv", 5, reason)
    assert run(q4.folder, profile="legacy").skipped == ()


def test_extra_separator_does_not_shift_columns(q4):
    q4.append("werbetracking.csv", "T-X;05.10.2026;Kino;Ost;Sorvelin; Shampoo;900,00")
    assert message(q4.folder).endswith("Die Zeile hat zu viele Spalten.")


@pytest.mark.parametrize("profile", ["legacy", "corrected"])
def test_bad_date_does_not_stop_the_run(q4, profile):
    q4.change_field("werbetracking.csv", 3, 1, "gestern")
    result = run(q4.folder, profile=profile)
    assert len(result.cells) == 672
    expected = [("werbetracking.csv", 3, "„gestern“ ist kein Datum.")]
    found = [(s.source.file, s.source.row, s.reason) for s in result.skipped]
    assert found == (expected if profile == "corrected" else [])


def test_delivered_quarters_have_no_skipped_rows(q3, q4):
    assert run(q3.folder).skipped == run(q4.folder).skipped == ()


def test_media_plan_of_the_whole_year_works(q3, q4):
    expected = run(q4.folder)
    old = openpyxl.load_workbook(q3.folder / "mediaplan.xlsx").worksheets[0]
    earlier = [row for row in old.iter_rows(min_row=5, values_only=True) if row[4] and row[4] < 40]
    book = openpyxl.load_workbook(q4.folder / "mediaplan.xlsx")
    sheet = book.worksheets[0]
    for row in earlier:
        sheet.append(row)
    for title in sheet.iter_rows(max_row=3):
        for cell in title:
            if cell.value and "2026-Q4" in str(cell.value):
                cell.value = "Jahr 2026"
    book.save(q4.folder / "mediaplan.xlsx")
    result = run(q4.folder)
    assert (result.cells, result.findings) == (expected.cells, expected.findings)
    assert len(result.skipped) == len(earlier) > 150
    assert {s.source.file for s in result.skipped} == {"mediaplan.xlsx"}
    assert result.skipped[0].reason == "KW 27 liegt nicht in 2026-Q4."
    legacy = run(q4.folder, profile="legacy")
    assert compare_with_golden(legacy, GOLDEN)["different"] == 0


def test_spaces_and_case_in_names_do_not_matter(q4):
    expected = run(q4.folder).cells
    fields = q4.csv_lines("auftraege.csv")[4].split(";")
    q4.change_field("auftraege.csv", 5, 2, f"\u00a0{fields[2].upper()} ")
    assert run(q4.folder).cells == expected


def test_utf8_export_gives_the_same_result(q4):
    expected = run(q4.folder)
    for name in ("auftraege.csv", "werbetracking.csv"):
        path = q4.folder / name
        path.write_bytes(path.read_bytes().decode("cp1252").encode("utf-8-sig"))
    result = run(q4.folder)
    assert (result.cells, result.findings) == (expected.cells, expected.findings)


def test_unknown_profile_and_fix_are_rejected(q4):
    with pytest.raises(ValueError, match="Profil"):
        run(q4.folder, profile="new")
    with pytest.raises(ValueError, match="R99"):
        run(q4.folder, fixes=frozenset({"R99"}))
