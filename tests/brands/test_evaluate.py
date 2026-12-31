import shutil
from pathlib import Path

import pytest

from macro_rescue.brands import match
from macro_rescue.brands.evaluate import evaluate, macro_baseline, score
from macro_rescue.brands.llm import make_resolver
from macro_rescue.contracts import BrandMatch
from macro_rescue.errors import InputError
from macro_rescue.llm import RecordedClient

from .helpers import cases, texts_of

ROOT = Path(__file__).parents[2]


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


@pytest.mark.parametrize("period", ["2026-Q3", "2026-Q4"])
def test_evaluation_on_the_real_quarters_is_replayed_offline(period):
    data = evaluate(ROOT / "data" / period, make_resolver(RecordedClient(ROOT / "recordings")))
    rows = {row["method"]: row for row in data["evaluation"]}
    assert list(rows) == ["macro", "dictionary_fuzzy", "with_llm"]
    assert rows["dictionary_fuzzy"]["recall"] > rows["macro"]["recall"]
    assert rows["with_llm"]["to_review"] <= rows["dictionary_fuzzy"]["to_review"]
    assert data == evaluate(
        ROOT / "data" / period, make_resolver(RecordedClient(ROOT / "recordings"))
    )


def test_examples_include_losses_and_a_text_for_a_person():
    examples = evaluate(ROOT / "data" / "2026-Q4")["examples"]
    assert any(e["macro"] == e["truth"] for e in examples)
    assert any(e["macro"] != e["truth"] for e in examples)
    assert any(e["with_llm"] != e["truth"] for e in examples)
    assert any(e["method"] == "review" for e in examples)
    assert set(examples[0]["source"]) == {"file", "sheet", "row"}


def test_text_without_truth_is_named(tmp_path):
    folder = Path(shutil.copytree(ROOT / "data" / "2026-Q4", tmp_path / "2026-Q4"))
    (folder / "truth.csv").write_text("Quelle;ID;Marke;Falle\n", encoding="utf-8")
    with pytest.raises(InputError, match=r"truth\.csv: T26Q4-00001 fehlt"):
        evaluate(folder)
