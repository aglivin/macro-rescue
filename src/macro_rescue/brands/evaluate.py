from ..contracts import BrandMatch, SourceRef
from .vocabulary import vocabulary

MACRO_EXTRA = ("BRENNHOF", "Brenhof")


def macro_baseline(
    texts: list[tuple[SourceRef, str]], order: list[str] | None = None
) -> list[BrandMatch]:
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
