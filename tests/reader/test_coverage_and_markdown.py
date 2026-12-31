from macro_rescue.reader import build_catalogue, coverage, extract, to_markdown

from .helpers import SMALL, FakeClient, book, item


def test_gaps_shrink_with_rules():
    small = extract(SMALL)
    before = coverage(small, [])
    rules = build_catalogue(small, FakeClient(Haupt=[item(11, 13, "If betrag >= 50")])).rules
    after = coverage(small, rules)
    assert (before.total, before.explained) == (12, 0)
    assert (after.total, after.explained) == (12, 3)
    assert {gap.module for gap in before.gaps} == {"Haupt"}
    assert 12 not in [gap.line_from for gap in after.gaps]


def test_only_what_reaches_the_output_is_listed():
    code = "Sub Los()\nhalb = wert / 2\nCells(1, 1).Value = halb\nunbenutzt = wert\nEnd Sub"
    assert [g.line_from for g in coverage(book(code), []).gaps] == [2, 3]


def test_assignment_through_a_function_is_listed():
    code = "Sub Los()\nCells(1, 1).Value = F(2)\nEnd Sub\nFunction F(a)\nb = a\nF = b\nEnd Function"
    assert [g.line_from for g in coverage(book(code), []).gaps] == [2, 5, 6]


def test_markdown_sections():
    small = extract(SMALL)
    answers = [
        item(12, 12, "If betrag >= 50"),
        item(13, 13, 'DatePart("ww"', kind="mistake", title="Woche | <b>falsch</b>"),
        item(13, 13, "gibt es nicht", title="Erfunden"),
    ]
    client = FakeClient(Haupt=answers, Alt=[item(4, 4, "tol = 0.03", title="Alte Grenze")])
    text = to_markdown(small, build_catalogue(small, client))
    assert text.startswith("# Regelkatalog\n")
    for expected in (
        "Knopf „Los & weiter“ auf Daten startet `Start`",
        "| tmp | stark ausgeblendet | `B` | - |",
        "## Regeln\n\n### K01 Mindestbetrag",
        "Quelle: Haupt, Zeile 12\n\n```vb\nIf betrag >= 50\n```",
        "## Fehler im Makro\n\n### K02 Woche \\| \\<b\\>falsch\\</b\\>",
        "## Toter Code\n\n### K03 Alte Grenze",
        "- `StartAlt`: Alt, Zeilen 2-6",
        "## Nicht erklärt",
        "| Erfunden | Haupt, Zeile 13 | Zitat steht nicht auf den genannten Zeilen |",
        "- Verworfene Antworten des Modells: 1",
    ):
        assert expected in text


def test_quote_cannot_leave_its_code_block():
    workbook = book('Sub Los()\nx = "```"\nIf x = "```" Then y = 1\nEnd Sub')
    report = build_catalogue(workbook, FakeClient(M=[item(3, 3, 'If x = "```" Then')]))
    assert '````vb\nIf x = "```" Then\n````' in to_markdown(workbook, report)
