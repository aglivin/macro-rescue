import pytest

from macro_rescue.reader import Sheet, analyse, extract
from macro_rescue.reader.cells import sheet_usage

from .helpers import SMALL, book


def facts(body, kind, **more):
    found = analyse(book(f"Sub Los()\n{body}\nEnd Sub", **more))
    return [(f.line_from, f.value, f.detail) for f in found if f.kind == kind]


def values(body, kind):
    return [value for _, value, _ in facts(body, kind)]


def test_small_workbook():
    found = {(f.kind, f.line_from, f.value) for f in analyse(extract(SMALL)) if f.module == "Haupt"}
    assert {
        ("constant", 3, "SATZ"),
        ("integer_amount", 7, "summe"),
        ("stale_variable", 11, "betrag"),
        ("magic_number", 12, "50"),
        ("hard_coded_name", 12, "storniert"),
        ("default_week", 13, "datepart, 2 Argumente"),
        ("round_half_even", 14, "VBA Round"),
        ("sheet_write", 20, "Ergebnis"),
        ("hidden_sheet", 31, "tmp"),
    } <= found


def test_facts_in_dead_code_are_marked():
    dead = [f for f in analyse(extract(SMALL)) if f.dead]
    assert {f.module for f in dead} == {"Alt"}
    assert {"errors_ignored", "dead_procedure", "magic_number"} <= {f.kind for f in dead}


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ('x = DatePart("ww", d)', 1),
        ('x = DatePart("ww", d, vbMonday)', 1),
        ('x = DatePart("ww", d, vbMonday, vbFirstFourDays)', 0),
        ('x = DatePart("m", d)', 0),
        ('x = Format(d, "ww")', 1),
    ],
)
def test_default_week(line, expected):
    assert len(facts(line, "default_week")) == expected


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("For r = 1 To 9\nIf a Then b = r\nc = b\nNext", ["b"]),
        ("Do While r\nIf a Then\nb = r\nEnd If\nIf b > 1 Then c = 1\nLoop", ["b"]),
        ("For r = 1 To 9\nb = 0\nIf a Then b = r\nc = b\nNext", []),
        ("For r = 1 To 9\nIf a Then b = r Else b = 0\nc = b\nNext", []),
        ("For r = 1 To 9\nIf a Then\nb = r\nc = b\nEnd If\nNext", []),
        ("For r = 1 To 9\nIf a Then n = n + 1\nc = n\nNext", []),
        ("For r = 1 To 9\nIf r > best Then best = r\nNext", []),
        ("If a Then b = r\nc = b", []),
        ("For r = 1 To 9\nIf x Then\nIf a Then b = r\nc = b\nEnd If\nNext", ["b"]),
        ("For r = 1 To 9\nb = 0\nFor i = 1 To 3\nIf a Then b = i\nNext\nc = b\nNext", []),
        ("For r = 1 To 9\nFor i = 1 To 3\nIf a Then b = i\nNext\nc = b\nNext", ["b"]),
        (
            "For r = 1 To 9\nSelect Case r\nCase 1: b = 1\nCase Else: b = 2\nEnd Select\nc = b",
            [],
        ),
        ("For r = 1 To 9\nSelect Case r\nCase 1: b = 1\nEnd Select\nc = b\nNext", ["b"]),
    ],
)
def test_stale_variable(body, expected):
    assert values(body, "stale_variable") == expected


def test_magic_numbers_leave_out_positions_and_digits():
    assert values("x = Round(ws.Cells(r, 3).Value * 0.62, 2) + 1", "magic_number") == ["0.62"]
    assert values("For i = 1 To 20\nNext", "magic_number") == []


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("c.Interior.ColorIndex = 6", ("6", "setzt gelb")),
        ("If c.Interior.ColorIndex = 3 Then x = 1", ("3", "liest rot")),
        ("c.Interior.Color = vbGreen", ("vbGreen", "setzt grün")),
        ("c.Interior.Color = RGB(255, 0, 0)", ("RGB(255, 0, 0)", "setzt rot")),
        ("c.Interior.Color = 65535", ("65535", "setzt gelb")),
        ("c.Interior.Color = 49407", ("49407", "setzt gelb")),
    ],
)
def test_colours(line, expected):
    assert facts(line, "colour") == [(2, *expected)]


def test_colour_in_a_variable():
    body = "f = 4\nIf a Then f = 3\nc.Interior.ColorIndex = f\nn = 4"
    assert [detail for _, _, detail in facts(body, "colour")][:2] == ["setzt grün", "setzt rot"]
    assert facts(body, "magic_number") == [(5, "4", "")]
    body = "f = c.Interior.ColorIndex\nIf f = 6 Then x = 1"
    assert facts(body, "colour") == [(3, "6", "liest gelb")]


@pytest.mark.parametrize(
    ("line", "kind", "expected"),
    [
        (
            'Worksheets("Daten").Range("D" & r & ":G" & r).ClearContents',
            "sheet_write",
            ("Daten", "D-G"),
        ),
        ('Sheets(2).Cells(1, "C") = 1', "sheet_write", ("tmp", "C")),
        ("Tabelle1.Cells(1, 28).Value = 1", "sheet_write", ("Daten", "AB")),
        ("Cells(1, 2).Value = 1", "sheet_write", ("aktives Blatt", "B")),
        ("x = ThisWorkbook.Worksheets(1).Columns(3).Value", "sheet_read", ("Daten", "C")),
        (
            'x = Workbooks("b.xls").Sheets(1).Cells(1, 1)',
            "sheet_read",
            ('Workbooks("b.xls"): 1', "A"),
        ),
    ],
)
def test_sheet_access(line, kind, expected):
    sheets = (Sheet("Daten", "visible", "Tabelle1"), Sheet("tmp", "veryHidden"))
    assert facts(line, kind, sheets=sheets) == [(2, *expected)]


def test_usage_leaves_out_dead_code():
    usage = sheet_usage(extract(SMALL))
    assert usage["Daten"] == {"liest": ["C", "D", "A"], "schreibt": []}
    assert usage["Ergebnis"]["schreibt"] == ["A", "B", "C", "E"]
