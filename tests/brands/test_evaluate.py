from macro_rescue.brands import match
from macro_rescue.brands.evaluate import macro_baseline, score
from macro_rescue.contracts import BrandMatch

from .helpers import cases, texts_of


def test_macro_baseline_uses_instr_list_order_and_brennhof():
    texts = texts_of("Brennhofer Landmilch", "BrauwinTarkona", "Feld Ora", "")
    assert [m.brand for m in macro_baseline(texts)] == ["Brenhof", "Tarkona", None, None]
    assert macro_baseline(texts, ["Brauwin", "Tarkona"])[1].brand == "Brauwin"


def test_score_counts():
    found = [
        BrandMatch(source, text, brand, method, 1.0, "")
        for (source, text), brand, method in zip(
            texts_of("a", "b", "c", "d"),
            ["Tarkona", "Almedo", None, None],
            ["dictionary", "fuzzy", "review", "none"],
            strict=True,
        )
    ]
    assert score(found, ["Tarkona", "", "Brauwin", ""]) == {
        "precision": 0.5,
        "recall": 0.5,
        "false_hits": 1,
        "missed": 1,
        "to_review": 1,
    }


def test_dictionary_and_fuzzy_beat_the_macro():
    texts, truth = cases()
    macro = score(macro_baseline(texts), truth)
    ours = score(match(texts), truth)
    assert ours["precision"] == 1.0
    assert ours["recall"] >= 0.9
    assert ours["recall"] > macro["recall"]
    assert ours["precision"] > macro["precision"]
