import pytest

from macro_rescue.reader.vba import assignment, parse, split_top, without_comments


def texts(code):
    return [s.text for s in parse("M", tuple(code.split("\n")))[0]]


def test_comments_go_but_strings_stay():
    lines = ("a = \"it's\" ' weg", "Rem weg", "' weg _", "auch weg", "b = 1: Rem weg", "Remise = 2")
    assert without_comments(lines) == ('a = "it\'s"', "", "", "", "b = 1", "Remise = 2")


def test_continued_line_keeps_its_range():
    statement = parse("M", ("x = 1 + _", "    2 + _", "    3", "y = 4"))[0][0]
    assert (statement.line_from, statement.line_to, statement.text) == (1, 3, "x = 1 + 2 + 3")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ('a = 1: b = "x:y"', ["a = 1", 'b = "x:y"']),
        ("If a Then b = 1: c = 2", ["If a Then", "b = 1", "c = 2", "End If"]),
        ("If a Then b = 1 Else c = 2", ["If a Then", "b = 1", "Else", "c = 2", "End If"]),
        ("x = 1: If a Then b = 1: c = 2", ["x = 1", "If a Then", "b = 1", "c = 2", "End If"]),
        ("Case 1: b = 1", ["Case 1", "b = 1"]),
        ("Else: b = 1", ["Else", "b = 1"]),
        ("weiter: b = 1", ["b = 1"]),
        ("weiter:", []),
        ("Foo Wert:=1, Art:=2", ["Foo Wert:=1, Art:=2"]),
    ],
)
def test_statements_are_split(line, expected):
    assert texts(line) == expected


def test_with_blocks_are_expanded():
    code = 'With Worksheets("A")\nWith .Range("B1")\n.Value = .Row + 0.5\nEnd With\n.Name = 1'
    expanded = [s.expanded for s in parse("M", tuple(code.split("\n")))[0]]
    assert (
        expanded[2] == 'Worksheets("A").Range("B1").Value = Worksheets("A").Range("B1").Row + 0.5'
    )
    assert expanded[4] == 'Worksheets("A").Name = 1'


@pytest.mark.parametrize(
    ("text", "target"),
    [
        ("x = 1", "x"),
        ("Set ws = Sheets(1)", "ws"),
        ("a(i = 1) = 2", "a(i = 1)"),
        ("Foo x = 1", None),
        ("If x = 1 Then", None),
        ("Foo Art:=1", None),
        ('MsgBox "a = b"', None),
    ],
)
def test_assignment(text, target):
    found = assignment(text)
    assert (found.target if found else None) == target


def test_procedures_with_unfinished_end():
    found = parse("M", ("Private Sub A()", "End Sub", "Public Function Prüfe(x) As Double"))[1]
    assert [(p.name, p.private, p.line_from, p.line_to) for p in found] == [
        ("A", True, 1, 2),
        ("Prüfe", False, 3, 3),
    ]


def test_split_top_ignores_nested_commas():
    assert split_top('a(1, 2), "x,y", b', ",") == ["a(1, 2)", '"x,y"', "b"]
