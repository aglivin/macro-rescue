import pytest

from macro_rescue.contracts import Rule
from macro_rescue.reader import load_truth, score
from macro_rescue.reader.locate import Place
from macro_rescue.reader.score import Truth

from .helpers import book

EMPTY = book("Sub Los()\nEnd Sub")


def rule(number, start, end, kind="rule", module="M"):
    return Rule(f"K{number}", "t", "t", "w", "w", kind, module, start, end, "q", "kept")


def truth(number, start, end, kind="rule", quote="nirgends"):
    return Truth(f"R{number}", "t", kind, quote, (Place("M", start, end),))


def test_found_missed_wrong_kind_and_extra():
    rules = [rule(1, 5, 6), rule(2, 10, 10), rule(3, 30, 30), rule(4, 5, 6, module="N")]
    result = score(rules, [truth(1, 6, 7), truth(2, 10, 10, "mistake"), truth(3, 20, 20)], EMPTY)
    assert (result.found, result.wrong_kind, result.missed) == (("R1",), ("R2",), ("R3",))
    assert result.extra == ("K3", "K4")
    assert result.to_dict()["counts"] == {"found": 1, "wrong_kind": 1, "missed": 1}


def test_one_wide_rule_counts_once():
    assert len(score([rule(1, 1, 20)], [truth(1, 2, 2), truth(2, 9, 9)], EMPTY).missed) == 1


def test_assignment_finds_the_best_pairs():
    result = score([rule(1, 1, 3), rule(2, 3, 9)], [truth(1, 3, 3), truth(2, 1, 1)], EMPTY)
    assert result.missed == ()


def test_same_code_in_another_place_counts():
    code = book("Sub Los()\nIf a >= 50 Then\nEnd If\n  If a >=  50 Then\nEnd If\nEnd Sub")
    assert score([rule(1, 4, 4)], [truth(1, 2, 2)], code).missed == ("R1",)
    other = book("Sub Los()\nIf a >= 50 Then\nEnd If\n  If a  >= 50 Then\nEnd If\nEnd Sub")
    same = truth(1, 2, 2, quote="If a >= 50 Then")
    assert score([rule(1, 4, 4)], [same], other).found == ("R1",)


def test_load_truth(tmp_path):
    path = tmp_path / "TRUTH.yaml"
    path.write_text(
        "rules:\n- {id: R01, title: Woche, kind: mistake, "
        "module: M, line_from: 1, line_to: 2, quote: x}\n"
    )
    assert load_truth(path) == [Truth("R01", "Woche", "mistake", "x", (Place("M", 1, 2),))]
    path.write_text("rules:\n- {id: R01}\n")
    with pytest.raises(KeyError):
        load_truth(path)
