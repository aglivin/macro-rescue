import csv
from pathlib import Path

from ..contracts import BrandMatch, SourceRef
from ..engine.load import load
from ..errors import InputError
from .matching import Resolver, match
from .vocabulary import vocabulary

MACRO_EXTRA = ("BRENNHOF", "Brenhof")
BRAND_TRAPS = ("schreibweise", "zwei_marken", "falscher_freund", "fremder_brennhofer")
METHODS = ("macro", "dictionary_fuzzy", "with_llm")
Text = tuple[SourceRef, str]


def macro_baseline(texts: list[Text], order: list[str] | None = None) -> list[BrandMatch]:
    needles = [(brand, brand) for brand in order or vocabulary().brands]
    needles.append(MACRO_EXTRA)
    matches = []
    for source, text in texts:
        haystack = text.upper()
        brand = next((brand for needle, brand in needles if needle.upper() in haystack), None)
        method = "dictionary" if brand else "none"
        score = 1.0 if brand else 0.0
        matches.append(BrandMatch(source, text, brand, method, score, "InStr wie im Makro"))
    return matches


def score(matches: list[BrandMatch], truth: list[str]) -> dict[str, float | int]:
    pairs = list(zip(matches, truth, strict=True))
    predicted = sum(found.brand is not None for found, _ in pairs)
    correct = sum(found.brand is not None and found.brand == expected for found, expected in pairs)
    positives = sum(bool(expected) for _, expected in pairs)
    return {
        "precision": correct / predicted if predicted else 0.0,
        "recall": correct / positives if positives else 0.0,
        "false_hits": predicted - correct,
        "missed": sum(bool(expected) and found.brand is None for found, expected in pairs),
        "to_review": sum(found.method == "review" for found, _ in pairs),
    }


def labelled(folder: Path) -> tuple[list[Text], list[dict[str, str]]]:
    inputs = load(folder)
    columns = (
        (inputs.tracking, "TrackingID", "Sujettext"),
        (inputs.creatives, "SujetID", "Anzeigentext"),
    )
    path = Path(folder) / "truth.csv"
    if not path.is_file():
        raise InputError("Es fehlen Dateien: truth.csv.")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        known = {(row["Quelle"], row["ID"]): row for row in csv.DictReader(handle, delimiter=";")}
    texts, truth = [], []
    for rows, identifier, column in columns:
        for row in rows:
            label = known.get((row.source.file, row.text(identifier)))
            if label is None:
                raise InputError(f"truth.csv: {row.text(identifier)} fehlt.")
            texts.append((row.source, str(row.values[column] or "")))
            truth.append(label)
    return texts, truth


def _rank(key: tuple) -> int:
    return BRAND_TRAPS.index(key[0]) if key[0] in BRAND_TRAPS else len(BRAND_TRAPS)


def _examples(found: dict[str, list[BrandMatch]], truth: list[dict[str, str]]) -> list[dict]:
    first: dict[tuple, dict] = {}
    for index, label in enumerate(truth):
        expected = label["Marke"] or None
        matches = [found[method][index] for method in METHODS]
        right = tuple(m.brand == expected for m in matches)
        if label["Falle"] not in BRAND_TRAPS and all(right):
            continue
        final = matches[-1]
        example = {
            "text": final.text,
            "source": {k: v for k, v in final.source.to_dict().items() if k != "excerpt"},
            "truth": expected,
            **{method: m.brand for method, m in zip(METHODS, matches, strict=True)},
            "method": final.method,
            "reason": final.reason,
        }
        first.setdefault((label["Falle"], right, final.method), example)
    return [first[key] for key in sorted(first, key=_rank)]


def evaluate(folder: Path, resolver: Resolver | None = None) -> dict:
    """Compare three methods on every text of a quarter with the generator truth."""
    texts, truth = labelled(folder)
    found = {
        "macro": macro_baseline(texts),
        "dictionary_fuzzy": match(texts),
        "with_llm": match(texts, resolver),
    }
    expected = [label["Marke"] for label in truth]
    return {
        "evaluation": [{"method": name, **score(found[name], expected)} for name in METHODS],
        "examples": _examples(found, truth),
    }
