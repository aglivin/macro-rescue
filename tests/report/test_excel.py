from dataclasses import replace

import pytest
from openpyxl import load_workbook
from report_fakes import result, rules

from macro_rescue.report.excel import write


@pytest.fixture
def book(tmp_path):
    path = tmp_path / "out" / "bericht.xlsx"
    write(result(), rules(), path)
    return load_workbook(path)


def values(sheet):
    return [c.value for row in sheet.iter_rows() for c in row if c.value is not None]


def header(sheet, name):
    for row in sheet.iter_rows():
        for c in row:
            if c.value == name:
                return c
    raise AssertionError(name)


def column(sheet, name):
    head = header(sheet, name)
    return [sheet.cell(r, head.column) for r in range(head.row + 1, sheet.max_row + 1)]


def test_sheets(book):
    assert book.sheetnames == [
        "Übersicht",
        "Auffälligkeiten",
        "Marken prüfen",
        "Vom Modell entschieden",
        "Nicht zugeordnet",
        "Regeln",
        "Offene Fragen",
    ]


def test_overview_shows_status_as_word_and_colour(book):
    found = {c.value: c for row in book["Übersicht"].iter_rows() for c in row if c.value}
    for word in ("OK", "PRÜFEN", "FEHLT"):
        assert found[word].fill.fgColor.rgb != "00000000"
    assert "TV" in found
    assert "Online" not in found


def test_overview_sorts_week_one_after_week_53_in_q4(book):
    weeks = [v for v in values(book["Übersicht"]) if str(v).startswith("KW ")]
    assert weeks == ["KW 41", "KW 53", "KW 1"]


def test_findings_sorted_formatted_and_editable(book):
    sheet = book["Auffälligkeiten"]
    assert [c.value for c in column(sheet, "Schwere")] == ["Hoch", "Mittel"]
    expected = column(sheet, "Erwartet")[0]
    assert expected.value == 100.0
    assert "€" in expected.number_format
    deviation = column(sheet, "Abweichung")[1]
    assert deviation.value == pytest.approx(-0.2)
    assert "%" in deviation.number_format
    assert [c.value for c in column(sheet, "Zeile")] == [7, "7\n12"]
    assert column(sheet, "Quelldatei")[1].value == "auftraege.csv\nagentur_report.xlsx"
    for name in ("Bearbeitet von", "Erledigt am", "Kommentar"):
        assert all(c.value is None for c in column(sheet, name))
    assert sheet.freeze_panes
    assert sheet.auto_filter.ref
    assert sheet.data_validations.dataValidation
    assert sheet.page_setup.orientation == "landscape"


def test_subtitle_names_the_rule_set_once(book):
    assert book["Übersicht"]["A2"].value == (
        "Prüfung mit korrigierten Regeln · 12 Quellzeilen gelesen"
    )


def test_subtitle_groups_thousands_the_german_way(tmp_path):
    path = tmp_path / "bericht.xlsx"
    write(replace(result(), rows_read={"auftraege.csv": 2011}), rules(), path)
    assert load_workbook(path)["Übersicht"]["A2"].value.endswith("· 2.011 Quellzeilen gelesen")


def test_skipped_rows_are_listed_with_reason_and_source(book):
    sheet = book["Nicht zugeordnet"]
    assert column(sheet, "Grund")[0].value == "KW 12 liegt nicht in 2026-Q4."
    assert column(sheet, "Zeile")[0].value == 7
    tile = header(book["Übersicht"], "Nicht zugeordnet")
    assert book["Übersicht"].cell(tile.row - 1, tile.column).value == 1


def test_input_text_never_becomes_a_formula(book):
    text = column(book["Auffälligkeiten"], "Beschreibung")[0]
    assert text.value == '=HYPERLINK("x")'
    assert text.data_type == "s"


def test_review_rules_and_questions(book):
    assert "Tarkonna Gold" in values(book["Marken prüfen"])
    assert "Sorvelin" not in [c.value for c in column(book["Marken prüfen"], "Text")]
    assert [c.value for c in column(book["Regeln"], "Regel")] == ["R01", "R07"]
    assert column(book["Regeln"], "Modul")[0].value == "Modul1"
    assert column(book["Regeln"], "Zeilen")[0].value == "3–4"
    assert [c.value for c in column(book["Offene Fragen"], "Regel")] == ["R07"]


def test_texts_decided_by_the_model_are_listed(book):
    sheet = book["Vom Modell entschieden"]
    listed = {
        name: [c.value for c in column(sheet, name)]
        for name in ("Text", "Marke", "Zitat", "Quelldatei", "Zeile")
    }
    assert listed == {
        "Text": ["Brennhof Käse", "Brennhof Tor"],
        "Marke": ["Brenhof", "keine"],
        "Zitat": ["Brennhof", "Brennhof Tor"],
        "Quelldatei": ["auftraege.csv", "agentur_report.xlsx"],
        "Zeile": [7, 12],
    }
    assert "Brennhof Käse" not in values(book["Marken prüfen"])


def tile(sheet, name):
    label = header(sheet, name)
    return sheet.cell(label.row - 1, label.column).value


def test_difference_counts_each_cell_once_with_the_larger_deviation(tmp_path):
    source = result()
    deviation = source.findings[0]
    second = replace(deviation, id="F3", expected=80.0, actual=130.0)
    unreadable = replace(deviation, id="F4", type="betrag_unlesbar", expected=None, actual=None)
    path = tmp_path / "r.xlsx"
    write(replace(source, findings=(*source.findings, second, unreadable)), [], path)
    sheet = load_workbook(path)["Übersicht"]
    assert tile(sheet, "Differenzvolumen") == 50 + 100
    assert (
        "Differenzvolumen: je Zelle die größte Differenz zwischen Erwartet und Ist, "
        "jede Zelle zählt einmal." in values(sheet)
    )


def test_texts_use_one_term_each(book):
    texts = " ".join(str(v) for sheet in book for v in values(sheet))
    assert "Zellen FEHLT" in texts and "Zellen PRÜFEN" in texts
    assert "Fehlt im Agenturbericht" in texts
    assert "Agenturreport" not in texts and "Felder" not in texts


def test_a_text_without_a_brand_shows_no_certainty(tmp_path):
    source = result()
    match = next(m for m in source.matches if m.method == "review")
    write(
        replace(source, matches=(replace(match, brand=None, score=1.0),)), [], tmp_path / "r.xlsx"
    )
    assert (
        column(load_workbook(tmp_path / "r.xlsx")["Marken prüfen"], "Sicherheit")[0].value is None
    )


def test_empty_result_still_writes(tmp_path):
    empty = result()
    empty = type(empty)("2026-Q3", "legacy", (), (), (), {}, 0.0)
    write(empty, [], tmp_path / "leer.xlsx")
    assert load_workbook(tmp_path / "leer.xlsx")["Übersicht"]
