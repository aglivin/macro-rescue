import subprocess
import sys

import pytest

from macro_rescue.brands import match, normalise
from macro_rescue.contracts import BrandMatch

from .helpers import cases, texts_of


def one(text: str, resolver=None) -> BrandMatch:
    return match(texts_of(text), resolver)[0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("  TARKONA\u00a0 Kaffee ", "tarkona kaffee"),
        ("Gemüse, Straße!", "gemuse strasse"),
        ("Feld Ora", "feldora"),
        ("Quell-Mar", "quellmar"),
        ("Brau\u00adwin", "brauwin"),
        ("Feld Herr", "feldherr"),
        ("", ""),
    ],
)
def test_normalise(text, expected):
    assert normalise(text) == expected


@pytest.mark.parametrize("text", ["Quell-Mar", "Quell\u00a0mar", "QUELL  MAR", "Quéllmar"])
def test_writing_variants_are_the_same_brand(text):
    assert (one(text).brand, one(text).method) == ("Quellmar", "dictionary")


def test_known_variant_and_compound_are_dictionary_hits():
    assert one("Tarcona").method == "dictionary"
    assert one("Tarkonakaffee").brand == "Tarkona"


def test_typo_is_fuzzy():
    found = one("Tarknoa im Regal")
    assert (found.brand, found.method) == ("Tarkona", "fuzzy")
    assert 0.82 <= found.score < 1


@pytest.mark.parametrize(
    "text",
    ["Quelle", "Brennholz", "Brauwirt", "Feldherr", "Alm Hütte", "Brennhofer Landmilch", ""],
)
def test_false_friends_and_empty_are_none(text):
    assert (one(text).brand, one(text).method) == (None, "none")


def test_two_brands_go_to_review():
    found = one("Tarkona und Brauwin")
    assert (found.brand, found.method) == (None, "review")
    assert "Tarkona" in found.reason


@pytest.mark.parametrize("text", ["Trakonia", "Brennhof", "Brennhof Milch"])
def test_grey_zone_without_resolver_is_review(text):
    assert (one(text).brand, one(text).method) == (None, "review")


def test_product_context_raises_and_lowers_the_score():
    plain = one("Trakonia").score
    assert one("Trakonia Kaffee").score > plain > one("Trakonia Shampoo").score


def answer(source, text, brand, method="llm"):
    return BrandMatch(source, text, brand, method, 0.0, "Begründung")


def test_resolver_gets_only_grey_texts_and_order_is_kept():
    seen = []

    def resolver(batch):
        seen.extend(text for _, text in batch)
        return [answer(source, text, "Tarkona") for source, text in batch]

    texts = texts_of("Almedo", "Trakonia", "nichts")
    found = match(texts, resolver)
    assert seen == ["Trakonia"]
    assert [m.brand for m in found] == ["Almedo", "Tarkona", None]
    assert [m.source for m in found] == [source for source, _ in texts]
    assert found[1].method == "llm"
    assert found[1].score > 0


def test_resolver_may_answer_no_brand():
    found = one("Trakonia", lambda batch: [answer(s, t, None) for s, t in batch])
    assert (found.brand, found.method) == (None, "llm")


def broken(batch):
    raise RuntimeError("offline")


@pytest.mark.parametrize(
    "resolver",
    [broken, lambda batch: [], lambda batch: [answer(s, t, "Fremdmarke") for s, t in batch]],
)
def test_failing_resolver_means_review(resolver):
    found = one("Trakonia", resolver)
    assert (found.brand, found.method) == (None, "review")


def test_length_and_order_on_all_cases():
    texts, _ = cases()
    assert len(texts) >= 60
    assert [m.source for m in match(texts)] == [source for source, _ in texts]


def test_import_needs_no_pydantic():
    code = "import sys, macro_rescue.brands, macro_rescue.brands.evaluate;"
    code += "sys.exit('pydantic' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
