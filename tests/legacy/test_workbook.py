import openpyxl
import pytest
import yaml
from oletools.olevba import VBA_Parser

from legacy.build.workbook import BRANDS, MEDIA, ROOT, SHEETS, WEEKS, read_sources
from legacy.run_golden import BOOK, BOOK_PERIOD, COLUMNS, read_golden

TRUTH = yaml.safe_load((ROOT / "legacy" / "TRUTH.yaml").read_text(encoding="utf-8"))


def test_macro_text_in_workbook_equals_sources():
    parser = VBA_Parser(str(BOOK))
    found = {name: code for _, _, name, code in parser.extract_macros()}
    parser.close()
    for name, source in read_sources().items():
        assert found[f"{name}.bas"].replace("\r\n", "\n").rstrip("\n") == source.rstrip("\n")


def test_workbook_sheets_and_hidden_list():
    book = openpyxl.load_workbook(BOOK, keep_vba=True)
    assert tuple(book.sheetnames) == SHEETS
    assert book["tmp2"].sheet_state == "veryHidden"
    assert [book["tmp2"].cell(row, 1).value for row in range(1, 9)] == list(BRANDS)


def test_truth_has_all_rules_once():
    assert [rule["id"] for rule in TRUTH["rules"]] == [f"R{n:02d}" for n in range(1, 16)]
    assert {rule["kind"] for rule in TRUTH["rules"]} == {"rule", "mistake", "question", "dead"}


@pytest.mark.parametrize("rule", TRUTH["rules"], ids=lambda rule: rule["id"])
def test_truth_quote_stands_on_its_lines(rule):
    lines = read_sources()[rule["module"]].split("\n")
    cited = lines[rule["line_from"] - 1 : rule["line_to"]]
    assert "\n".join(line.strip() for line in cited) == rule["quote"]
    assert all(lines[number - 1].strip() == rule["quote"] for number in rule["also_lines"])


@pytest.mark.parametrize("period", WEEKS)
def test_golden_has_the_full_grid(period):
    rows = read_golden(period)
    first, last = WEEKS[period]
    expected = [(b, m, str(w)) for b in BRANDS for m in MEDIA for w in range(first, last + 1)]
    assert [(row["Marke"], row["Mediengattung"], row["KW"]) for row in rows] == expected
    assert tuple(rows[0]) == COLUMNS
    pairs = {(row["Status"], row["Farbe"]) for row in rows}
    assert pairs == {("ok", "gruen"), ("pruefen", "gelb"), ("fehlt", "rot"), ("leer", "")}


def test_workbook_shows_the_golden_result():
    sheet = openpyxl.load_workbook(BOOK, keep_vba=True)["Abgleich"]
    shown = [row[6].value for row in sheet.iter_rows(5, max_col=8)]
    golden = [float(row["Tracking"]) if row["Tracking"] else None for row in read_golden(BOOK_PERIOD)]
    assert shown == golden
