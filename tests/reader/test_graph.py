from macro_rescue.reader import Module, Workbook

from .helpers import book


def lines(code):
    return tuple(code.split("\n"))


def test_unreached_procedures_are_dead():
    found = book("Sub Los()\nCall Eins\nEnd Sub\nSub Eins()\nEnd Sub\nSub Alt()\nEins\nEnd Sub")
    assert [p.key for p in found.dead_procedures] == ["M.Alt"]
    assert next((c.caller, c.callee, c.line) for c in found.graph.calls) == ("M.Los", "M.Eins", 2)
    assert found.is_dead("M", 7)
    assert not found.is_dead("M", 2)


def test_same_name_in_two_modules_goes_to_the_own_module():
    old = Module("Alt", lines("Sub Start()\nPruefe\nEnd Sub\nSub Pruefe()\nEnd Sub"))
    found = book("Sub Los()\nPruefe\nEnd Sub\nSub Pruefe()\nEnd Sub", modules=(old,))
    assert {p.key for p in found.dead_procedures} == {"Alt.Start", "Alt.Pruefe"}
    assert found.graph.dead_modules == {"Alt"}


def test_qualified_call_and_call_by_name():
    other = Module("N", lines("Sub A()\nEnd Sub\nSub B()\nEnd Sub\nSub C()\nEnd Sub"))
    found = book('Sub Los()\nN.A\nApplication.Run "alt.xlsm!N.B"\nEnd Sub', modules=(other,))
    assert [p.key for p in found.dead_procedures] == ["N.C"]


def test_variable_or_text_with_a_procedure_name_is_no_call():
    code = 'Sub Los()\nDim Alt\nAlt = 1\nx = "Neu"\ny = z.Neu\nEnd Sub\nSub Alt()\nEnd Sub'
    found = book(f"{code}\nSub Neu()\nEnd Sub")
    assert found.graph.calls == []


def test_function_result_is_no_recursion_but_a_real_one_is():
    code = "Function Los(n)\nLos = 1\nIf Los = 1 Then Los = n * Los(n - 1)\nEnd Function"
    assert [c.line for c in book(code).graph.calls] == [3]
    assert book("Function Los()\nIf Los = 1 Then Los = 2\nEnd Function").graph.calls == []


def test_events_and_cell_formulas_start_code():
    sheet = Module("Tabelle1", lines("Sub Worksheet_Change(t)\nA\nEnd Sub"), "document")
    other = Module("N", lines("Sub A()\nEnd Sub\nFunction F()\nEnd Function\nSub B()\nEnd Sub"))
    found = book("Sub Los()\nEnd Sub", modules=(sheet, other), formula_functions=frozenset({"f"}))
    assert [p.key for p in found.dead_procedures] == ["N.B"]


def test_without_any_start_nothing_is_called_dead():
    found = Workbook("a.xlsm", (Module("M", lines("Sub A()\nEnd Sub")),))
    assert found.dead_procedures == []


def test_module_with_a_used_constant_is_not_dead():
    old = Module("Alt", lines("Public Const SATZ = 2\nSub X()\nEnd Sub"))
    assert book("Sub Los()\ny = satz\nEnd Sub", modules=(old,)).graph.dead_modules == set()
    assert book("Sub Los()\nEnd Sub", modules=(old,)).graph.dead_modules == {"Alt"}
